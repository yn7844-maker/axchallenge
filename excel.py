"""Bounded XLSX imports and visibility-safe exports."""

import io
import zipfile

import openpyxl
from defusedxml import ElementTree
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from domain import Problem, project_data, project_write, require

HEADERS = ("과제번호", "참여 분야", "과제명", "게시판 링크", "비고")
MAX_UPLOAD = 2 * 1024 * 1024
SHEET_NS = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"


def check_row_limit(raw_xml):
    root = ElementTree.fromstring(raw_xml)
    for row in root.iter(SHEET_NS + "row"):
        row_index = row.get("r")
        if row_index and int(row_index) > 501:
            nonempty = any(
                cell.find(SHEET_NS + tag) is not None
                for cell in row
                for tag in ("v", "is", "f")
            )
            require(not nonempty, "한 번에 최대 500건까지 등록할 수 있습니다.")


def read_rows(contents):
    try:
        with zipfile.ZipFile(io.BytesIO(contents)) as package:
            parts = package.infolist()
            names = {part.filename for part in parts}
            require(
                len(parts) <= 100
                and sum(part.file_size for part in parts) <= 12 * 1024 * 1024
                and len(names) == len(parts)
                and "xl/workbook.xml" in names
                and not any(
                    "vbaProject" in item or "externalLink" in item for item in names
                ),
                "지원하는 .xlsx 양식인지 확인해 주세요.",
            )
            for part in parts:
                if part.filename.startswith(
                    "xl/worksheets/"
                ) and part.filename.endswith(".xml"):
                    check_row_limit(package.read(part))
        wb = openpyxl.load_workbook(
            io.BytesIO(contents), read_only=True, keep_links=False
        )
        try:
            worksheet = wb.worksheets[0]
            rows = worksheet.iter_rows(max_row=502, max_col=5)
            require(
                tuple(c.value for c in next(rows)) == HEADERS,
                "첫 행이 등록 양식과 일치해야 합니다.",
            )
            parsed = []
            for index, row in enumerate(rows, 2):
                values = [cell.value for cell in row]
                if not any(value is not None for value in values):
                    continue
                require(index <= 501, "한 번에 최대 500건까지 등록할 수 있습니다.")
                strings = ["" if value is None else value for value in values]
                error = (
                    "수식 및 텍스트 이외의 값은 등록할 수 없습니다."
                    if any(
                        cell.data_type == "f" or not isinstance(value, str)
                        for cell, value in zip(row, strings)
                    )
                    else None
                )
                data = dict(
                    zip(("code", "category_id", "name", "link", "note"), strings)
                )
                parsed.append((index, data, error))
            require(parsed, "등록할 출품작 행이 없습니다.")
            return parsed
        finally:
            wb.close()
    except Problem:
        raise
    except Exception:  # noqa: BLE001 - isolate the third-party parser at the upload boundary.
        raise Problem(
            400, "Excel 파일을 읽을 수 없습니다. .xlsx 등록 양식을 사용해 주세요."
        ) from None


def inspect(db, contents):
    raw = read_rows(contents)
    duplicates = {}
    for _, data, error in raw:
        if not error:
            code = data["code"].strip().upper()
            if code:
                duplicates[code] = duplicates.get(code, 0) + 1
    rows = []
    for index, data, error in raw:
        clean = None
        if not error:
            try:
                require(
                    duplicates.get(data["code"].strip().upper(), 0) <= 1,
                    "파일에 중복된 과제번호가 있습니다.",
                )
                clean = project_data(db, data)
            except Problem as problem:
                error = str(problem)
        preview = {
            key: (value if isinstance(value, str) else str(value))[:180]
            for key, value in data.items()
        }
        rows.append({"row": index, "project": clean or preview, "error": error})
    invalid = sum(bool(row["error"]) for row in rows)
    return {"rows": rows, "invalid": invalid, "valid": len(rows) - invalid}


def register(db, admin, contents):
    from domain import unlocked

    unlocked(db)
    preview = inspect(db, contents)
    require(
        not preview["invalid"], "오류가 있는 행을 수정한 후 다시 등록해 주세요.", 409
    )
    for row in preview["rows"]:
        project_write(db, admin, "POST", row["project"])
    return {"registered": preview["valid"]}


def sheet(wb, title, headers, rows, avg_columns=(), percentage_columns=(), status=None):
    ws = wb.create_sheet(title)
    if status:
        ws.append([status])
        ws.cell(1, 1).font = Font(bold=True, color="6045D6")
    ws.append(list(headers))
    header_row = ws.max_row
    for cell in ws[header_row]:
        cell.fill = PatternFill("solid", fgColor="6045D6")
        cell.font = Font(bold=True, color="FFFFFF")
        cell.alignment = Alignment(vertical="center")
    ws.row_dimensions[header_row].height = 26
    for data in rows:
        ws.append(list(data))
        for cell in ws[ws.max_row]:
            if isinstance(cell.value, str):
                cell.data_type = "s"  # Treat all user input as a literal Excel string.
            if cell.column in avg_columns:
                cell.number_format = "0.00"
            if cell.column in percentage_columns:
                cell.number_format = "0.0%"
    ws.freeze_panes = f"A{header_row + 1}"
    ws.auto_filter.ref = f"A{header_row}:{get_column_letter(len(headers))}{ws.max_row}"
    for index, header in enumerate(headers, 1):
        ws.column_dimensions[get_column_letter(index)].width = (
            48
            if header in ("과제명", "심사 의견", "게시판 링크")
            else 30
            if header in ("제출 시각", "최종 제출 시각", "평가 항목")
            else max(13, len(str(header)) * 2 + 3)
        )
    return ws


def workbook_bytes(wb):
    stream = io.BytesIO()
    wb.save(stream)
    return stream.getvalue()


def template():
    wb = openpyxl.Workbook()
    wb.remove(wb.active)
    sheet(
        wb,
        "출품작 등록",
        HEADERS,
        [("A-DEMO", "업무 개선 사례", "가상 출품작 예시", "", "")],
    )
    return workbook_bytes(wb)


def export(result, roster):
    wb = openpyxl.Workbook()
    wb.remove(wb.active)
    status = "최종 결과" if result["final"] else "잠정 결과"
    status_line = (
        f"{status} · 반영 {result['submitted']} / 활성 {len(result['judges'])}명"
    )
    judge_headers = [f"{j['name']} ({j['id']})" for j in result["judges"]]
    overall, original, comments = [], [], []
    for index, field in enumerate(result["categories"], 2):
        field_rows = []
        for row in field["results"]:
            evaluations = {item["judge_id"]: item for item in row["evaluations"]}
            totals = [
                evaluations.get(j["id"], {}).get("total") for j in result["judges"]
            ]
            summary = (row["rank"], row["code"], row["name"])
            overall.append(
                (
                    field["name"],
                    *summary,
                    *totals,
                    row["average"],
                    row["count"],
                    "후보" if row["candidate"] else "",
                )
            )
            means = []
            for criterion in field["criteria"]:
                values = [
                    item["scores"][criterion["id"]] for item in evaluations.values()
                ]
                means.append(sum(values) / len(values) if values else None)
            field_rows.append((*summary, *means, *totals, row["average"], row["count"]))
            for item in evaluations.values():
                for criterion in field["criteria"]:
                    original.append(
                        (
                            item["judge_id"],
                            item["judge_name"],
                            field["name"],
                            row["code"],
                            row["name"],
                            criterion["name"],
                            criterion["maximum"],
                            item["scores"][criterion["id"]],
                            item["rubric_versions"][field["id"]],
                            item["submitted_at"],
                        )
                    )
                if item["comment"]:
                    comments.append(
                        (
                            field["name"],
                            row["code"],
                            row["name"],
                            item["judge_name"],
                            item["comment"],
                        )
                    )
        headings = (
            "순위",
            "과제번호",
            "과제명",
            *[c["short_name"] + " 평균" for c in field["criteria"]],
            *judge_headers,
            "평균 점수",
            "평가 반영 인원",
        )
        safe_name = "".join(c for c in field["name"] if c not in "[]:*?/\\")
        sheet(
            wb,
            f"{index:02d}. {safe_name}"[:31],
            headings,
            field_rows,
            {*range(4, 4 + len(field["criteria"])), len(headings) - 1},
            status=status_line,
        )
    headlines = (
        "참가 분야",
        "순위",
        "과제번호",
        "과제명",
        *judge_headers,
        "평균 점수",
        "평가 반영 인원",
        "본선 후보",
    )
    overview = sheet(
        wb,
        "01. 종합 결과",
        headlines,
        overall,
        {len(headlines) - 2},
        status=status_line,
    )
    wb.move_sheet(overview, offset=-wb.index(overview))
    next_sheet = len(result["categories"]) + 2
    sheet(
        wb,
        f"{next_sheet:02d}. 평가 원본",
        (
            "심사위원 ID",
            "심사위원명",
            "참가 분야",
            "과제번호",
            "과제명",
            "평가 항목",
            "최대 배점",
            "실제 입력 점수",
            "평가 기준 버전",
            "제출 시각",
        ),
        original,
        status=status_line,
    )
    sheet(
        wb,
        f"{next_sheet + 1:02d}. 심사 의견",
        ("참가 분야", "과제번호", "과제명", "심사위원", "심사 의견"),
        comments,
        status=status_line,
    )
    count = result["total_projects"]
    sheet(
        wb,
        f"{next_sheet + 2:02d}. 제출 현황",
        (
            "심사위원명",
            "전체 평가 대상 수",
            "평가 완료 수",
            "진행률",
            "제출 상태",
            "최종 제출 시각",
        ),
        [
            (
                j["name"],
                count,
                j["completed"],
                j["completed"] / count if count else 0,
                "비활성"
                if not j["active"]
                else {"submitted": "제출 완료", "reopened": "재평가"}.get(
                    j["submission_status"], "진행 중" if j["saved"] else "미시작"
                ),
                j["submitted_at"],
            )
            for j in roster
        ],
        percentage_columns={4},
        status=status_line,
    )
    return f"AX_Challenge_서류심사_{status.replace(' ', '')}.xlsx", workbook_bytes(wb)
