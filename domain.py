"""Validation, judging workflow and visibility-safe reporting."""

import json
import re
import secrets
from datetime import UTC, datetime
from urllib.parse import urlsplit

from storage import timestamp


class Problem(Exception):
    def __init__(self, status, message):
        super().__init__(message)
        self.status = status


def require(condition, message, status=400):
    if not condition:
        raise Problem(status, message)


def records(db, sql, params=()):
    return [dict(row) for row in db.execute(sql, params)]


def string(value, label, limit, optional=False):
    require(isinstance(value, str), f"{label}을(를) 입력해 주세요.")
    value = value.strip()
    require(
        (optional or value)
        and len(value) <= limit
        and not any(0xD800 <= ord(char) <= 0xDFFF for char in value)
        and not re.search(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", value),
        f"{label}을(를) 확인해 주세요. 최대 {limit}자입니다.",
    )
    return value


def integer(value, label, minimum, maximum):
    require(
        type(value) is int and minimum <= value <= maximum,
        f"{label}은(는) {minimum}~{maximum} 사이 정수여야 합니다.",
    )
    return value


def state(db):
    contest = dict(db.execute("SELECT * FROM contest").fetchone())
    phase = contest["state"]
    if phase == "open":
        stamp = timestamp()
        if stamp < contest["starts_at"]:
            phase = "scheduled"
        elif stamp >= contest["ends_at"]:
            phase = "closed"
    return {**contest, "phase": phase}


def catalog(db):
    fields = records(db, "SELECT * FROM categories ORDER BY position,id")
    for field in fields:
        field["criteria"] = records(
            db,
            "SELECT * FROM criteria WHERE category_id=? ORDER BY position",
            (field["id"],),
        )
    return fields


def projects(db, admin=False):
    columns = "*" if admin else "id,category_id,code,name,link,position"
    return records(
        db, f"SELECT {columns} FROM projects ORDER BY category_id,position,code"
    )


def submission(db, judge):
    return dict(
        db.execute(
            "SELECT status,submitted_at,reopened_at,reason FROM submissions WHERE judge_id=?",
            (judge,),
        ).fetchone()
        or {"status": "draft"}
    )


def progress(db):
    return records(
        db,
        """
        SELECT j.id,j.name,j.active,j.last_login,s.status AS submission_status,
               CASE WHEN s.status='submitted' THEN s.submitted_at END AS submitted_at,
               (SELECT COUNT(*) FROM completed_evaluations c WHERE c.judge_id=j.id) AS completed,
               (SELECT COUNT(*) FROM evaluations e WHERE e.judge_id=j.id) AS saved,
               (SELECT MAX(updated_at) FROM evaluations e WHERE e.judge_id=j.id) AS last_saved
        FROM judges j LEFT JOIN submissions s ON s.judge_id=j.id ORDER BY j.id
    """,
    )


def judge_workspace(db, judge):
    evaluations = records(
        db,
        "SELECT project_id,comment,revision,updated_at FROM evaluations WHERE judge_id=?",
        (judge,),
    )
    scores = {}
    for item in records(
        db,
        "SELECT project_id,criterion_id,score FROM scores WHERE judge_id=?",
        (judge,),
    ):
        scores.setdefault(item["project_id"], {})[item["criterion_id"]] = item["score"]
    for item in evaluations:
        item["scores"] = scores.get(item["project_id"], {})
    return {
        "contest": state(db),
        "categories": catalog(db),
        "projects": projects(db),
        "submission": submission(db, judge),
        "evaluations": evaluations,
    }


def active_judge(db, judge):
    require(
        db.execute("SELECT 1 FROM judges WHERE id=? AND active=1", (judge,)).fetchone(),
        "심사위원 세션을 확인해 주세요.",
        403,
    )


def writable(db, judge):
    active_judge(db, judge)
    require(state(db)["phase"] == "open", "현재 심사 기간이 아닙니다.", 409)


def save(db, judge, pid, payload):
    writable(db, judge)
    require(
        submission(db, judge)["status"] != "submitted",
        "제출된 평가는 읽기 전용입니다.",
        409,
    )
    project = db.execute(
        "SELECT category_id FROM projects WHERE id=?", (pid,)
    ).fetchone()
    require(project, "출품작을 찾을 수 없습니다.", 404)
    category = project["category_id"]
    maxima = {
        str(row["id"]): row["maximum"]
        for row in db.execute(
            "SELECT id,maximum FROM criteria WHERE category_id=?", (category,)
        )
    }
    scores = payload.get("scores")
    require(
        isinstance(scores, dict) and scores.keys() <= maxima.keys(),
        "평가 항목을 확인해 주세요.",
    )
    for key, value in scores.items():
        integer(value, "점수", 0, maxima[key])
    comment = string(payload.get("comment", ""), "심사 의견", 2000, optional=True)
    revision = integer(payload.get("revision"), "저장 버전", 0, 2**31 - 2)
    current = db.execute(
        "SELECT revision FROM evaluations WHERE judge_id=? AND project_id=?",
        (judge, pid),
    ).fetchone()
    require(
        revision == (current["revision"] if current else 0),
        "다른 화면에서 먼저 변경했습니다. 입력값을 확인한 뒤 새로고침해 주세요.",
        409,
    )
    at = timestamp()
    db.execute(
        """INSERT INTO evaluations(judge_id,project_id,category_id,comment,revision,updated_at)
                  VALUES (?,?,?,?,?,?) ON CONFLICT (judge_id,project_id) DO UPDATE SET
                  comment=excluded.comment,revision=excluded.revision,updated_at=excluded.updated_at""",
        (judge, pid, category, comment, revision + 1, at),
    )
    db.execute("DELETE FROM scores WHERE judge_id=? AND project_id=?", (judge, pid))
    db.executemany(
        "INSERT INTO scores VALUES (?,?,?,?,?)",
        [(judge, pid, category, int(key), value) for key, value in scores.items()],
    )
    return {
        "project_id": pid,
        "revision": revision + 1,
        "updated_at": at,
        "comment": comment,
        "scores": scores,
    }


def submit(db, judge):
    active_judge(db, judge)
    current = submission(db, judge)
    if current["status"] == "submitted":
        return current
    writable(db, judge)
    expected = db.execute("SELECT COUNT(*) FROM projects").fetchone()[0]
    complete = db.execute(
        "SELECT COUNT(*) FROM completed_evaluations WHERE judge_id=?", (judge,)
    ).fetchone()[0]
    require(
        expected > 0 and complete == expected,
        "모든 과제의 점수를 저장한 뒤 제출할 수 있습니다.",
        409,
    )
    versions = json.dumps({field["id"]: field["version"] for field in catalog(db)})
    db.execute(
        """INSERT INTO submissions(judge_id,status,submitted_at,rubric_versions)
                  VALUES (?,'submitted',?,?) ON CONFLICT (judge_id) DO UPDATE SET
                  status='submitted',submitted_at=excluded.submitted_at,rubric_versions=excluded.rubric_versions,
                  reopened_at=NULL,reopened_by=NULL,reason=NULL""",
        (judge, timestamp(), versions),
    )
    return submission(db, judge)


def audit(db, admin, action, entity, metadata=None):
    db.execute(
        "INSERT INTO audit(admin_id,action,entity,metadata,at) VALUES (?,?,?,?,?)",
        (
            admin,
            action,
            str(entity),
            json.dumps(metadata or {}, ensure_ascii=False),
            timestamp(),
        ),
    )


def project_data(db, data, pid=None):
    categories = {c["id"]: c["id"] for c in catalog(db)}
    categories.update({c["name"]: c["id"] for c in catalog(db)})
    field = categories.get(string(data.get("category_id"), "참가 분야", 60))
    require(field, "존재하지 않는 참가 분야입니다.")
    code = string(data.get("code"), "과제번호", 40).upper()
    require(
        re.fullmatch(r"[A-Z0-9][A-Z0-9_-]*", code),
        "과제번호는 영문, 숫자, 하이픈, 밑줄을 사용해 주세요.",
    )
    exists = db.execute("SELECT id FROM projects WHERE code=?", (code,)).fetchone()
    require(not exists or exists["id"] == pid, "이미 등록된 과제번호입니다.", 409)
    link = string(data.get("link", ""), "게시판 링크", 1000, optional=True)
    if link:
        try:
            parsed = urlsplit(link)
            valid = (
                parsed.scheme in ("http", "https")
                and parsed.hostname
                and not parsed.username
            )
        except ValueError:
            valid = False
        require(
            valid and not any(c.isspace() for c in link),
            "http 또는 https 게시판 링크를 입력해 주세요.",
        )
    return {
        "category_id": field,
        "code": code,
        "name": string(data.get("name"), "과제명", 180),
        "link": link,
        "note": string(data.get("note", ""), "비고", 500, optional=True),
        "participant": string(
            data.get("participant", ""), "참가자·부서", 120, optional=True
        ),
        "position": integer(data.get("position", 0), "표시 순서", 0, 99999),
    }


def unlocked(db):
    require(not state(db)["locked"], "심사 구성이 확정되어 변경할 수 없습니다.", 409)


def project_write(db, admin, method, payload, pid=None):
    unlocked(db)
    if pid:
        require(
            db.execute("SELECT 1 FROM projects WHERE id=?", (pid,)).fetchone(),
            "출품작을 찾을 수 없습니다.",
            404,
        )
    if method == "DELETE":
        db.execute("DELETE FROM projects WHERE id=?", (pid,))
        audit(db, admin, "project.delete", pid)
        return {}
    data = project_data(db, payload, pid)
    fields = (*data.values(), timestamp())
    if pid:
        db.execute(
            """UPDATE projects SET category_id=?,code=?,name=?,link=?,note=?,participant=?,position=?,
                   updated_at=? WHERE id=?""",
            (*fields, pid),
        )
    else:
        pid = db.execute(
            """INSERT INTO projects(category_id,code,name,link,note,participant,position,updated_at)
                         VALUES (?,?,?,?,?,?,?,?)""",
            fields,
        ).lastrowid
    audit(db, admin, "project.update" if method == "PATCH" else "project.create", pid)
    return {"id": pid}


def rubric_write(db, admin, field, payload):
    unlocked(db)
    current = db.execute("SELECT id FROM categories WHERE id=?", (field,)).fetchone()
    name = string(payload.get("name"), "참가 분야명", 60)
    require(
        not db.execute(
            "SELECT 1 FROM categories WHERE name=? AND id<>?", (name, field)
        ).fetchone(),
        "이미 사용 중인 참가 분야명입니다.",
        409,
    )
    position = integer(payload.get("position", 0), "표시 순서", 0, 99999)
    cutoff = integer(payload.get("cutoff", 0), "후보 수", 0, 99999)
    items = payload.get("criteria")
    require(
        isinstance(items, list)
        and 1 <= len(items) <= 30
        and all(isinstance(i, dict) for i in items),
        "평가 항목을 1~30개 입력해 주세요.",
    )
    data = [
        (
            field,
            index,
            string(item.get("name"), "평가 항목명", 100),
            string(item.get("short_name"), "약칭", 40),
            string(item.get("description"), "세부 평가 기준", 500),
            integer(item.get("maximum"), "최대 배점", 1, 100),
        )
        for index, item in enumerate(items)
    ]
    require(sum(item[-1] for item in data) == 100, "배점 합계는 100점이어야 합니다.")
    if current:
        db.execute(
            "UPDATE categories SET name=?,position=?,cutoff=?,version=version+1 WHERE id=?",
            (name, position, cutoff, field),
        )
        db.execute("DELETE FROM criteria WHERE category_id=?", (field,))
    else:
        db.execute(
            "INSERT INTO categories(id,name,position,cutoff) VALUES (?,?,?,?)",
            (field, name, position, cutoff),
        )
    db.executemany(
        "INSERT INTO criteria(category_id,position,name,short_name,description,maximum) VALUES(?,?,?,?,?,?)",
        data,
    )
    audit(db, admin, "rubric.save", field)
    return {"id": field}


def settings_write(db, admin, payload):
    current = state(db)
    name = string(payload.get("name", current["name"]), "콘테스트명", 120)
    contact = string(payload.get("contact", current["contact"]), "문의처", 150)

    def date(key):
        try:
            value = datetime.fromisoformat(
                string(payload.get(key, current[key]), "심사 일시", 40)
            )
            if value.tzinfo is None:
                raise ValueError()
            return value.astimezone(UTC).isoformat(timespec="milliseconds")
        except (ValueError, OverflowError):
            raise Problem(400, "시간대가 포함된 심사 일시를 입력해 주세요.") from None

    start, end = date("starts_at"), date("ends_at")
    require(start < end, "종료 시각은 시작 시각 이후여야 합니다.")
    desired = payload.get("state", current["state"])
    require(
        desired in ("draft", "open", "closed")
        and (not current["locked"] or desired != "draft"),
        "운영 상태를 확인해 주세요.",
    )
    locked = current["locked"] or desired == "open"
    if desired == "open" and not current["locked"]:
        fields = catalog(db)
        require(
            fields
            and all(sum(c["maximum"] for c in f["criteria"]) == 100 for f in fields),
            "모든 분야의 배점 합계를 100점으로 설정해 주세요.",
        )
        require(
            db.execute("SELECT 1 FROM projects").fetchone()
            and db.execute("SELECT 1 FROM judges WHERE active=1").fetchone(),
            "출품작 및 활성 심사위원을 한 명 이상 등록해 주세요.",
        )
    cutoff_map = payload.get("cutoffs", {})
    require(
        isinstance(cutoff_map, dict)
        and cutoff_map.keys() <= {f["id"] for f in catalog(db)},
        "본선 후보 분야를 확인해 주세요.",
    )
    for field, cutoff in cutoff_map.items():
        db.execute(
            "UPDATE categories SET cutoff=? WHERE id=?",
            (integer(cutoff, "본선 후보 수", 0, 99999), field),
        )
    db.execute(
        "UPDATE contest SET name=?,starts_at=?,ends_at=?,state=?,locked=?,contact=?",
        (name, start, end, desired, locked, contact),
    )
    audit(
        db,
        admin,
        "contest.settings",
        1,
        {"state": desired, "starts_at": start, "ends_at": end, "cutoffs": cutoff_map},
    )
    return state(db)


def judge_write(db, storage, admin, action, pid, payload):
    if action == "create":
        code = "AX-" + secrets.token_urlsafe(20)
        name = string(payload.get("name"), "심사위원 이름", 80)
        pid = db.execute(
            "INSERT INTO judges(name,code_digest) VALUES (?,?)",
            (name, storage.hash_code(code)),
        ).lastrowid
        audit(db, admin, "judge.create", pid)
        return {"id": pid, "code": code}
    judge = db.execute(
        "SELECT id,name,active FROM judges WHERE id=?", (pid,)
    ).fetchone()
    require(judge, "심사위원을 찾을 수 없습니다.", 404)
    if action == "reset-code":
        code = "AX-" + secrets.token_urlsafe(20)
        db.execute(
            "UPDATE judges SET code_digest=? WHERE id=?", (storage.hash_code(code), pid)
        )
        db.execute("DELETE FROM sessions WHERE judge_id=?", (pid,))
        audit(db, admin, "judge.reset-code", pid)
        return {"id": pid, "code": code}
    if action == "reopen":
        reason = string(payload.get("reason"), "재평가 사유", 500)
        require(
            submission(db, pid)["status"] == "submitted",
            "최종 제출된 평가를 선택해 주세요.",
            409,
        )
        db.execute(
            "UPDATE submissions SET status='reopened',reopened_at=?,reopened_by=?,reason=? WHERE judge_id=?",
            (timestamp(), admin, reason, pid),
        )
        audit(db, admin, "judge.reopen", pid, {"reason": reason})
        return submission(db, pid)
    active = payload.get("active", bool(judge["active"]))
    require(type(active) is bool, "활성 상태를 확인해 주세요.")
    name = string(payload.get("name", judge["name"]), "심사위원 이름", 80)
    db.execute("UPDATE judges SET name=?,active=? WHERE id=?", (name, active, pid))
    if not active:
        db.execute("DELETE FROM sessions WHERE judge_id=?", (pid,))
    audit(db, admin, "judge.update", pid, {"active": active})
    return {"id": pid}


def results(db):
    fields = catalog(db)
    roster = [j for j in progress(db) if j["active"]]
    submitted = sum(j["submission_status"] == "submitted" for j in roster)
    evaluations = {}
    scores = {}
    for row in records(db, "SELECT * FROM submitted_scores"):
        scores.setdefault((row["judge_id"], row["project_id"]), {})[
            row["criterion_id"]
        ] = row["score"]
    for row in records(db, "SELECT * FROM submitted_evaluations ORDER BY judge_id"):
        row["scores"] = scores.get((row["judge_id"], row["project_id"]), {})
        row["rubric_versions"] = json.loads(row["rubric_versions"])
        evaluations.setdefault(row["project_id"], []).append(row)
    all_projects = projects(db)
    for field in fields:
        field["results"] = []
        for project in all_projects:
            if project["category_id"] != field["id"]:
                continue
            items = evaluations.get(project["id"], [])
            score_sum = sum(e["total"] for e in items)
            field["results"].append(
                {
                    **project,
                    "evaluations": items,
                    "sum": score_sum,
                    "count": len(items),
                    "average": score_sum / len(items) if items else None,
                }
            )
        # All projects share the same submitted judges, so their denominators are equal.
        field["results"].sort(key=lambda row: (-row["sum"], row["code"]))
        previous = None
        rank = None
        for index, row in enumerate(field["results"], 1):
            if row["count"] and row["sum"] != previous:
                rank = index
                previous = row["sum"]
            row["rank"] = rank if row["count"] else None
            row["candidate"] = (
                row["rank"] is not None and row["rank"] <= field["cutoff"]
            )
        field["cutoff_tie"] = (
            sum(row["candidate"] for row in field["results"]) > field["cutoff"]
        )
    return {
        "contest": state(db),
        "judges": roster,
        "categories": fields,
        "submitted": submitted,
        "final": bool(roster) and submitted == len(roster),
        "total_projects": len(all_projects),
    }
