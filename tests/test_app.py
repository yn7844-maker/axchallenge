"""Integration tests through the real WSGI entry point and isolated file-backed database."""

import io
import json
import secrets
import sqlite3
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from itertools import pairwise
from pathlib import Path
from unittest.mock import patch
from wsgiref.util import setup_testing_defaults

import openpyxl

from app import XLSX, Application
from excel import HEADERS
from storage import demo_login_path

ORIGIN = "http://localhost:8000"
KEY = secrets.token_urlsafe(32)


class Client:
    def __init__(self, app, address="127.0.0.1"):
        self.app = app
        self.address = address
        self.cookie = ""

    def request(self, route, method="GET", data=None, origin=ORIGIN):
        env = {}
        setup_testing_defaults(env)
        if isinstance(data, bytes):
            body, kind = data, XLSX
        else:
            body, kind = (
                (json.dumps(data).encode() if data is not None else b""),
                "application/json",
            )
        env.update(
            {
                "PATH_INFO": route,
                "REQUEST_METHOD": method,
                "CONTENT_TYPE": kind,
                "HTTP_ORIGIN": origin,
                "HTTP_COOKIE": self.cookie,
                "REMOTE_ADDR": self.address,
                "CONTENT_LENGTH": str(len(body)),
                "wsgi.input": io.BytesIO(body),
            }
        )
        output = {}

        def start(status, headers):
            output.update(status=int(status.split()[0]), headers=dict(headers))

        content = b"".join(self.app(env, start))
        if "Set-Cookie" in output["headers"]:
            self.cookie = output["headers"]["Set-Cookie"].split(";", 1)[0]
        return output["status"], output["headers"], content

    def json(self, route, method="GET", data=None, expect=200):
        result = self.request(route, method, data)
        if result[0] != expect:
            raise AssertionError(
                f"{method} {route}: expected {expect}, got {result[0]}, {result[2]!r}"
            )
        return json.loads(result[2])

    def judge(self, code):
        return self.json("/api/auth/judge/login", "POST", {"code": code})

    def admin(self):
        return self.json(
            "/api/auth/admin/login",
            "POST",
            {
                "username": "admin",
                "password": json.loads(
                    demo_login_path(self.app.storage.path).read_text()
                )["admin_password"],
            },
        )


def upload(*rows):
    wb = openpyxl.Workbook()
    wb.active.append(HEADERS)
    for row in rows:
        wb.active.append(row)
    data = io.BytesIO()
    wb.save(data)
    return data.getvalue()


class Integration(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.path = Path(self.directory.name) / "demo.sqlite3"
        self.app = Application(self.path, "", ORIGIN, demo=True)
        self.codes = json.loads(demo_login_path(self.path).read_text())["judge_codes"]
        self.admin = Client(self.app)
        self.admin.admin()

    def test_auth_role_and_rotation(self):
        judge = Client(self.app)
        judge.json("/api/auth/judge/login", "POST", {"code": "wrong"}, expect=401)
        self.assertEqual(
            judge.request(
                "/api/auth/judge/login",
                "POST",
                {"code": self.codes[0]},
                origin="http://offsite.invalid",
            )[0],
            403,
        )
        judge.judge(self.codes[0])
        self.assertEqual(judge.request("/admin/dashboard")[0], 303)
        judge.json("/api/admin/dashboard", expect=403)
        self.admin.json("/api/judge/workspace", expect=403)
        code = self.admin.json("/api/admin/judges/1/reset-code", "POST", {})["code"]
        judge.json("/api/auth/me", expect=401)
        judge.json("/api/auth/judge/login", "POST", {"code": self.codes[0]}, expect=401)
        judge.judge(code)
        self.admin.json("/api/admin/judges/1", "PATCH", {"active": False})
        judge.json("/api/auth/me", expect=401)
        judge.json("/api/auth/judge/login", "POST", {"code": code}, expect=401)

    def test_normal_database_and_https_cookie(self):
        path = Path(self.directory.name) / "normal.sqlite3"
        normal_password = secrets.token_urlsafe(24)
        with patch.dict(
            "os.environ",
            {
                "AX_ADMIN_USER": "operator",
                "AX_ADMIN_PASSWORD": normal_password,
            },
        ):
            app = Application(path, KEY, "https://intranet.example", secure=True)
        admin = Client(app)
        status, headers, _ = admin.request(
            "/api/auth/admin/login",
            "POST",
            {"username": "operator", "password": normal_password},
            origin="https://intranet.example",
        )
        self.assertEqual(status, 200)
        self.assertTrue(headers["Set-Cookie"].startswith("__Host-ax_session="))
        for attribute in ("Secure", "HttpOnly", "SameSite=Lax", "Path=/"):
            self.assertIn(attribute, headers["Set-Cookie"])
        self.assertEqual(admin.json("/api/admin/dashboard")["projects"], [])
        with self.assertRaises(ValueError):
            Application(path, KEY, ORIGIN, demo=True)

    def test_rate_limit(self):
        client = Client(self.app)
        for _ in range(12):
            client.json(
                "/api/auth/judge/login", "POST", {"code": "invalid"}, expect=401
            )
        client.json(
            "/api/auth/judge/login", "POST", {"code": self.codes[0]}, expect=429
        )

    def test_score_validation_and_device_isolation(self):
        first, second, device = Client(self.app), Client(self.app), Client(self.app)
        first.judge(self.codes[3])
        second.judge(self.codes[2])
        device.judge(self.codes[3])
        p = first.json("/api/judge/workspace")["projects"][0]
        before = second.json("/api/judge/workspace")["evaluations"][0]
        url = "/api/judge/evaluations/" + str(p["id"])
        payload = {
            "revision": 0,
            "comment": "=1+1",
            "scores": {"1": 0, "2": 20},
            "judge_id": 3,
        }
        for invalid in (16, -1, 1.5, True, "0"):
            first.json(url, "PUT", {**payload, "scores": {"1": invalid}}, expect=400)
        first.json(url, "PUT", {**payload, "scores": {"6": 1}}, expect=400)
        first.json(url, "PUT", payload)
        self.assertEqual(second.json("/api/judge/workspace")["evaluations"][0], before)
        evaluation = device.json("/api/judge/workspace")["evaluations"][0]
        self.assertEqual(evaluation["scores"], {"1": 0, "2": 20})
        self.assertNotIn("3", evaluation["scores"])
        first.json(url, "PUT", payload, expect=409)
        first.json("/api/judge/submit", "POST", expect=409)
        restart = Client(Application(self.path, "", ORIGIN, demo=True))
        restart.judge(self.codes[3])
        self.assertEqual(
            restart.json("/api/judge/workspace")["evaluations"][0], evaluation
        )

    def test_concurrent_saves_and_submission_minimum(self):
        first, other, same = Client(self.app), Client(self.app), Client(self.app)
        first.judge(self.codes[1])
        same.judge(self.codes[1])
        other.judge(self.codes[2])
        url = "/api/judge/evaluations/1"
        payload = {
            "revision": 1,
            "scores": {"1": 0, "2": 20, "3": 19, "4": 21, "5": 12},
            "comment": "별도 평가",
        }
        with ThreadPoolExecutor() as pool:
            statuses = list(
                pool.map(
                    lambda client: client.request(url, "PUT", payload)[0],
                    (first, same, other),
                )
            )
        self.assertEqual(sorted(statuses), [200, 200, 409])
        with ThreadPoolExecutor() as pool:
            submit_future = pool.submit(first.request, "/api/judge/submit", "POST")
            save_future = pool.submit(
                same.request,
                url,
                "PUT",
                {**payload, "revision": 2, "comment": "동시 제출"},
            )
            self.assertEqual(submit_future.result()[0], 200)
            self.assertIn(save_future.result()[0], (200, 409))
        submitted = first.json("/api/judge/workspace")
        first.json(
            url,
            "PUT",
            {**payload, "revision": submitted["evaluations"][0]["revision"]},
            expect=409,
        )
        with (
            self.app.storage.connection() as db,
            self.assertRaises(sqlite3.IntegrityError),
        ):
            db.execute("DELETE FROM scores WHERE judge_id=2 AND project_id=1")

    def test_submission_results_and_literal_excel(self):
        judge = Client(self.app)
        judge.judge(self.codes[1])
        url = "/api/judge/evaluations/1"
        judge.json(
            url,
            "PUT",
            {
                "revision": 1,
                "scores": {"1": 0, "2": 20, "3": 19, "4": 21, "5": 12},
                "comment": "=1+1",
            },
        )
        route = "/api/admin/results"
        before = self.admin.json(route)
        self.assertEqual(before["submitted"], 1)
        self.assertFalse(before["final"])
        self.assertEqual(before["categories"][0]["results"][0]["count"], 1)
        overview = before["categories"][0]["results"]
        self.assertTrue(any(a["rank"] == b["rank"] for a, b in pairwise(overview)))
        hidden = self.admin.request("/api/admin/export")
        wb = openpyxl.load_workbook(io.BytesIO(hidden[2]), data_only=False)
        self.assertEqual(
            {
                row[0]
                for row in wb["04. 평가 원본"].iter_rows(min_row=3, values_only=True)
            },
            {1},
        )
        saved = judge.json("/api/judge/submit", "POST")
        self.assertEqual(saved, judge.json("/api/judge/submit", "POST"))
        report = self.admin.json(route)
        self.assertEqual(report["submitted"], 2)
        p = next(p for p in report["categories"][0]["results"] if p["id"] == 1)
        self.assertEqual(p["average"], sum(e["total"] for e in p["evaluations"]) / 2)
        self.assertEqual(
            next(e["total"] for e in p["evaluations"] if e["judge_id"] == 2), 72
        )
        res = self.admin.request("/api/admin/export")
        self.assertEqual(res[0], 200)
        self.assertEqual(res[1]["Content-Type"], XLSX)
        wb = openpyxl.load_workbook(io.BytesIO(res[2]), data_only=False)
        self.assertEqual(
            wb.sheetnames,
            [
                "01. 종합 결과",
                "02. 업무 개선 사례",
                "03. 업무 혁신 아이디어",
                "04. 평가 원본",
                "05. 심사 의견",
                "06. 제출 현황",
            ],
        )
        comment = next(
            row[-1]
            for row in wb["05. 심사 의견"].iter_rows(min_row=3)
            if row[-1].value == "=1+1"
        )
        self.assertEqual(comment.data_type, "s")
        row = next(
            row
            for row in wb["01. 종합 결과"].iter_rows(min_row=3)
            if row[2].value == "A-001"
        )
        self.assertEqual(row[9].value, p["average"])
        self.assertEqual(row[9].number_format, "0.00")
        self.admin.json("/api/admin/judges/2/reopen", "POST", {"reason": "자료 재확인"})
        self.assertEqual(self.admin.json(route)["submitted"], 1)
        self.assertEqual(
            judge.json(url, "PUT", {"revision": 2, "scores": {"1": 0}})["revision"], 3
        )

    def test_final_and_closed_status(self):
        for judge_id in [3, 4]:
            self.admin.json(f"/api/admin/judges/{judge_id}", "PATCH", {"active": False})
        for i in (1, 4):
            client = Client(self.app)
            client.judge(self.codes[i])
            client.json("/api/judge/submit", "POST")
        report = self.admin.json("/api/admin/results")
        self.assertTrue(report["final"])
        self.assertEqual(report["submitted"], 3)
        self.assertIn(
            "최종 결과",
            openpyxl.load_workbook(
                io.BytesIO(self.admin.request("/api/admin/export")[2])
            )
            .worksheets[0]["A1"]
            .value,
        )
        self.admin.json("/api/admin/settings", "PATCH", {"state": "closed"})
        judge = Client(self.app)
        judge.judge(self.codes[4])
        self.admin.json("/api/admin/judges/5/reopen", "POST", {"reason": "확인"})
        judge.json(
            "/api/judge/evaluations/1", "PUT", {"revision": 1, "scores": {}}, expect=409
        )

    def test_xlsx_and_configuration(self):
        draft = Application(
            Path(self.directory.name) / "draft.sqlite3",
            KEY,
            ORIGIN,
            demo=True,
            draft_demo=True,
        )
        admin = Client(draft)
        admin.admin()
        template = admin.request("/api/admin/projects/template")
        self.assertEqual(template[0], 200)
        self.assertEqual(
            tuple(
                c.value
                for c in openpyxl.load_workbook(io.BytesIO(template[2])).active[1]
            ),
            HEADERS,
        )
        valid = ("A-801", "A", "가상 프로젝트", "https://example.invalid/project", "")
        data = upload(
            valid,
            ("A-801", "A", "중복", "", ""),
            ("A-802", "X", "분야 오류", "", ""),
            ("A-803", "A", None, "", ""),
            ("A-001", "A", "중복", "", ""),
            ("A-804", "A", "=1+1", "", ""),
        )
        wb = openpyxl.Workbook()
        wb.active.append(HEADERS)
        for column, value in enumerate(valid, 1):
            wb.active.cell(750, column, value)
        late = io.BytesIO()
        wb.save(late)
        admin.json("/api/admin/projects/preview", "POST", late.getvalue(), expect=400)
        preview = admin.json("/api/admin/projects/preview", "POST", data)
        self.assertEqual(preview["invalid"], 6)
        self.assertEqual([r["row"] for r in preview["rows"]], list(range(2, 8)))
        admin.json("/api/admin/projects/import", "POST", data, expect=409)
        self.assertEqual(len(admin.json("/api/admin/dashboard")["projects"]), 30)
        self.assertEqual(
            admin.json("/api/admin/projects/import", "POST", upload(valid)),
            {"registered": 1},
        )
        admin.json("/api/admin/projects/import", "POST", upload(valid), expect=409)
        settings = admin.json("/api/admin/dashboard")
        field = settings["categories"][0]
        changed = {
            "name": field["name"],
            "position": 0,
            "cutoff": 3,
            "criteria": field["criteria"][:1],
        }
        admin.json("/api/admin/criteria/A", "PUT", changed, expect=400)
        changed["criteria"][0]["maximum"] = 100
        admin.json("/api/admin/criteria/A", "PUT", changed)
        admin.json("/api/admin/settings", "PATCH", {"state": "open"})
        admin.json("/api/admin/criteria/A", "PUT", changed, expect=409)
        admin.json(
            "/api/admin/projects/import",
            "POST",
            upload(("N-1", "A", "잠금", "", "")),
            expect=409,
        )


if __name__ == "__main__":
    unittest.main()
