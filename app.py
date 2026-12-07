"""WSGI entry point and same-origin application routes."""

import hmac
import json
import logging
import os
import re
import secrets
import time
from http import HTTPStatus
from http.cookies import CookieError, SimpleCookie
from socketserver import ThreadingMixIn
from urllib.parse import quote
from wsgiref.simple_server import WSGIRequestHandler, WSGIServer, make_server

import domain as d
import excel
from storage import ROOT, Storage, digest, password_hash, timestamp, transaction

LOGGER = logging.getLogger(__name__)
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
CSS = "text/css; charset=utf-8"
JS = "text/javascript; charset=utf-8"
DUMMY_HASH = password_hash(secrets.token_urlsafe(24))
COOKIE_LIFETIME = 12 * 60 * 60


class Request:
    def __init__(self, env):
        self.method = env["REQUEST_METHOD"]
        self.path = env["PATH_INFO"]
        self.env = env
        self.content = None

    def body(self, limit, kind):
        d.require(
            self.env.get("CONTENT_TYPE", "").split(";")[0] == kind,
            "지원하지 않는 요청 형식입니다.",
            415,
        )
        try:
            length = int(self.env.get("CONTENT_LENGTH") or 0)
        except ValueError:
            raise d.Problem(400, "요청 크기를 확인해 주세요.") from None
        d.require(
            0 < length <= limit, "요청이 허용 크기를 초과했거나 비어 있습니다.", 413
        )
        if self.content is None:
            self.content = self.env["wsgi.input"].read(length)
        d.require(len(self.content) == length, "요청 본문을 읽을 수 없습니다.")
        return self.content

    def json(self):
        try:
            value = json.loads(self.body(128 * 1024, "application/json"))
        except (ValueError, RecursionError):
            raise d.Problem(400, "JSON 요청을 확인해 주세요.") from None
        d.require(isinstance(value, dict), "JSON 객체를 입력해 주세요.")
        return value


def response(
    data, status=200, content_type="application/json; charset=utf-8", headers=()
):
    if not isinstance(data, bytes):
        data = json.dumps(data, ensure_ascii=False, allow_nan=False).encode()
    return (
        status,
        [("Content-Type", content_type), ("Content-Length", str(len(data))), *headers],
        data,
    )


def redirect(path):
    return response(b"", 303, headers=[("Location", path)])


def attachment(name, body):
    return response(
        body,
        content_type=XLSX,
        headers=[
            ("Content-Disposition", "attachment; filename*=UTF-8''" + quote(name))
        ],
    )


class Application:
    def __init__(self, path, key, origin, demo=False, secure=False, draft_demo=False):
        self.storage = Storage(path, key, demo, draft_demo)
        self.origin = origin.rstrip("/")
        self.secure = secure
        self.cookie_name = "__Host-ax_session" if secure else "ax_session"

    def cookie(self, value, age):
        flag = "; Secure" if self.secure else ""
        return (
            "Set-Cookie",
            f"{self.cookie_name}={value}; Path=/; Max-Age={age}; HttpOnly; SameSite=Lax{flag}",
        )

    def token(self, req):
        cookies = SimpleCookie()
        try:
            cookies.load(req.env.get("HTTP_COOKIE", ""))
        except CookieError:
            return ""
        return cookies[self.cookie_name].value if self.cookie_name in cookies else ""

    def user(self, db, req):
        token = self.token(req)
        if not re.fullmatch(r"[A-Za-z0-9_-]{43}", token):
            return None
        return db.execute(
            """SELECT s.judge_id,s.admin_id,COALESCE(j.name,a.username) AS name
                             FROM sessions s LEFT JOIN judges j ON j.id=s.judge_id
                             LEFT JOIN admins a ON a.id=s.admin_id
                             WHERE s.digest=? AND s.expires>? AND (s.admin_id IS NOT NULL OR j.active=1)""",
            (digest(token), int(time.time())),
        ).fetchone()

    def login(self, db, req, role):
        data = req.json()
        ip = req.env.get("REMOTE_ADDR", "unknown")
        bucket_ip = f"{role}:ip:{ip}"
        stamp = int(time.time())
        username = data.get("username", "") if role == "admin" else ""
        if not isinstance(username, str) or len(username) > 120:
            username = ""
        bucket_subject = (
            f"admin:user:{digest(username.casefold())}"
            if role == "admin"
            else "judge:all"
        )
        limits = ((bucket_ip, 12), (bucket_subject, 15 if role == "admin" else 120))
        with transaction(db, write=True):
            db.execute("DELETE FROM login_limits WHERE until<=?", (stamp,))
            for bucket, threshold in limits:
                hits = db.execute(
                    "SELECT failures FROM login_limits WHERE bucket=?", (bucket,)
                ).fetchone()
                d.require(
                    not hits or hits["failures"] < threshold,
                    "로그인 시도가 많습니다. 잠시 후 다시 시도해 주세요.",
                    429,
                )
            if role == "admin":
                entry = db.execute(
                    "SELECT id,password_hash FROM admins WHERE username=?", (username,)
                ).fetchone()
                secret = data.get("password", "")
                secret = (
                    secret if isinstance(secret, str) and len(secret) <= 256 else ""
                )
                expected = entry["password_hash"] if entry else DUMMY_HASH
                computed = password_hash(secret, expected.split(":", 1)[0])
                match = hmac.compare_digest(computed, expected) and entry
            else:
                code = data.get("code", "")
                code = (
                    code.strip() if isinstance(code, str) and len(code) <= 128 else ""
                )
                match = db.execute(
                    "SELECT id FROM judges WHERE code_digest=? AND active=1",
                    (self.storage.hash_code(code),),
                ).fetchone()
            if not match:
                for bucket, _ in limits:
                    db.execute(
                        """INSERT INTO login_limits VALUES (?,1,?) ON CONFLICT(bucket)
                                  DO UPDATE SET failures=failures+1""",
                        (bucket, stamp + 900),
                    )
                return response({"error": "로그인 정보를 확인해 주세요."}, 401)
            db.execute("DELETE FROM login_limits WHERE bucket=?", (bucket_ip,))
            if role == "admin":
                db.execute("DELETE FROM login_limits WHERE bucket=?", (bucket_subject,))
            db.execute(
                "DELETE FROM sessions WHERE expires<=? OR digest=?",
                (stamp, digest(self.token(req))),
            )
            token = secrets.token_urlsafe(32)
            judge = match["id"] if role == "judge" else None
            admin = match["id"] if role == "admin" else None
            db.execute(
                "INSERT INTO sessions VALUES (?,?,?,?)",
                (digest(token), judge, admin, stamp + COOKIE_LIFETIME),
            )
            if judge:
                db.execute(
                    "UPDATE judges SET last_login=? WHERE id=?", (timestamp(), judge)
                )
        return response(
            {
                "role": role,
                "redirect": "/judge/evaluations" if judge else "/admin/dashboard",
            },
            headers=[self.cookie(token, COOKIE_LIFETIME)],
        )

    def api(self, db, req):
        path, method = req.path, req.method
        if method not in ("GET", "HEAD"):
            d.require(
                req.env.get("HTTP_ORIGIN") == self.origin,
                "요청 출처를 확인할 수 없습니다.",
                403,
            )
        if method == "GET" and path == "/api/public":
            contest = d.state(db)
            return response(
                {
                    "name": contest["name"],
                    "contact": contest["contact"],
                    "demo": self.storage.demo,
                }
            )
        match = re.fullmatch(r"/api/auth/(judge|admin)/login", path)
        if method == "POST" and match:
            return self.login(db, req, match[1])
        if method == "POST" and path == "/api/auth/logout":
            db.execute(
                "DELETE FROM sessions WHERE digest=?", (digest(self.token(req)),)
            )
            return response({}, headers=[self.cookie("", 0)])
        user = self.user(db, req)
        d.require(user, "로그인이 필요합니다.", 401)
        if method == "GET" and path == "/api/auth/me":
            return response(
                {
                    "name": user["name"],
                    "role": "admin" if user["admin_id"] else "judge",
                    "demo": self.storage.demo,
                }
            )
        if method in ("POST", "PUT", "PATCH") and req.env.get(
            "CONTENT_LENGTH", ""
        ) not in ("", "0"):
            if (
                path in ("/api/admin/projects/preview", "/api/admin/projects/import")
                and user["admin_id"]
            ):
                req.body(excel.MAX_UPLOAD, XLSX)
            elif (path.startswith("/api/admin/") and user["admin_id"]) or (
                path.startswith("/api/judge/") and user["judge_id"]
            ):
                req.body(128 * 1024, "application/json")
        with transaction(
            db, write=method != "GET" and path != "/api/admin/projects/preview"
        ):
            # Recheck the session within the same snapshot or transaction as its operation.
            user = self.user(db, req)
            d.require(user, "로그인이 필요합니다.", 401)
            if path.startswith("/api/judge/"):
                d.require(user["judge_id"], "심사위원 권한이 필요합니다.", 403)
                return self.judge_api(db, req, user["judge_id"])
            if path.startswith("/api/admin/"):
                d.require(user["admin_id"], "관리자 권한이 필요합니다.", 403)
                return self.admin_api(db, req, user["admin_id"])
        raise d.Problem(404, "요청을 찾을 수 없습니다.")

    def judge_api(self, db, req, judge):
        route = req.path.removeprefix("/api/judge/")
        if req.method == "GET" and route == "workspace":
            return response(d.judge_workspace(db, judge))
        match = re.fullmatch(r"evaluations/([0-9]{1,15})", route)
        if req.method == "PUT" and match:
            return response(d.save(db, judge, int(match[1]), req.json()))
        if req.method == "POST" and route == "submit":
            return response(d.submit(db, judge))
        raise d.Problem(404, "요청을 찾을 수 없습니다.")

    def admin_api(self, db, req, admin):
        route, method = req.path.removeprefix("/api/admin/"), req.method
        if method == "GET":
            if route == "dashboard":
                return response(
                    {
                        "contest": d.state(db),
                        "categories": d.catalog(db),
                        "judges": d.progress(db),
                        "projects": d.projects(db),
                    }
                )
            if route == "results":
                return response(d.results(db))
            if route == "export":
                name, body = excel.export(d.results(db), d.progress(db))
                return attachment(name, body)
            if route == "projects/template":
                return attachment("AX_출품작_등록양식.xlsx", excel.template())
        if method == "POST" and route in ("projects/preview", "projects/import"):
            data = req.body(excel.MAX_UPLOAD, XLSX)
            operation = (
                excel.register(db, admin, data)
                if route.endswith("import")
                else excel.inspect(db, data)
            )
            return response(operation)
        if method == "POST" and route == "projects":
            return response(d.project_write(db, admin, method, req.json()), 201)
        match = re.fullmatch(r"projects/([0-9]{1,15})", route)
        if match and method in ("PATCH", "DELETE"):
            return response(
                d.project_write(
                    db,
                    admin,
                    method,
                    req.json() if method == "PATCH" else {},
                    int(match[1]),
                )
            )
        if method == "POST" and route == "judges":
            return response(
                d.judge_write(db, self.storage, admin, "create", None, req.json()), 201
            )
        match = re.fullmatch(r"judges/([0-9]{1,15})(?:/(reset-code|reopen))?", route)
        if match and (
            (match[2] and method == "POST") or (not match[2] and method == "PATCH")
        ):
            return response(
                d.judge_write(
                    db,
                    self.storage,
                    admin,
                    match[2] or "update",
                    int(match[1]),
                    req.json(),
                )
            )
        match = re.fullmatch(r"criteria/([A-Z0-9_-]{1,12})", route)
        if method == "PUT" and match:
            return response(d.rubric_write(db, admin, match[1], req.json()))
        if method == "PATCH" and route == "settings":
            return response(d.settings_write(db, admin, req.json()))
        raise d.Problem(404, "요청을 찾을 수 없습니다.")

    def dispatch(self, req):
        path = req.path
        static = {"/app.js": ("app.js", JS), "/styles.css": ("styles.css", CSS)}
        if path in static and req.method == "GET":
            name, mime = static[path]
            return response((ROOT / "static" / name).read_bytes(), content_type=mime)
        with self.storage.connection() as db:
            if path.startswith("/api/"):
                return self.api(db, req)
            pages = path in (
                "/",
                "/admin/login",
                "/judge",
                "/judge/evaluations",
                "/judge/review",
                "/judge/submission",
                "/admin",
                "/admin/dashboard",
                "/admin/projects",
                "/admin/judges",
                "/admin/criteria",
                "/admin/results",
                "/admin/settings",
            ) or re.fullmatch(r"/admin/results/[0-9]{1,15}", path)
            d.require(req.method == "GET" and pages, "페이지를 찾을 수 없습니다.", 404)
            if path not in ("/", "/admin/login"):
                user = self.user(db, req)
                if path.startswith("/admin") and (not user or not user["admin_id"]):
                    return redirect("/admin/login")
                if path.startswith("/judge") and (not user or not user["judge_id"]):
                    return redirect("/")
            return response(
                (ROOT / "static" / "index.html").read_bytes(),
                content_type="text/html; charset=utf-8",
            )

    def __call__(self, env, start_response):
        try:
            status, headers, body = self.dispatch(Request(env))
        except d.Problem as problem:
            status, headers, body = response({"error": str(problem)}, problem.status)
        except Exception:
            LOGGER.exception("AX request failed")
            status, headers, body = response(
                {"error": "처리 중 오류가 발생했습니다. 잠시 후 다시 시도해 주세요."},
                500,
            )
        headers.extend(
            [
                ("Cache-Control", "no-store"),
                ("X-Content-Type-Options", "nosniff"),
                ("Referrer-Policy", "same-origin"),
                ("X-Frame-Options", "DENY"),
                (
                    "Content-Security-Policy",
                    (
                        "default-src 'self'; object-src 'none'; base-uri 'none'; "
                        "frame-ancestors 'none'; form-action 'self'; style-src 'self' 'unsafe-inline'"
                    ),
                ),
            ]
        )
        if self.secure:
            headers.append(("Strict-Transport-Security", "max-age=31536000"))
        start_response(f"{status} {HTTPStatus(status).phrase}", headers)
        return [body]


def create_app():
    demo = os.getenv("AX_DEMO", "0") == "1"
    draft_demo = demo and os.getenv("AX_DEMO_DRAFT", "0") == "1"
    port = os.getenv("AX_PORT", "8000")
    host = os.getenv("AX_HOST", "127.0.0.1")
    origin = os.getenv("AX_ORIGIN", f"http://{host}:{port}")
    secure = os.getenv("AX_SECURE_COOKIE", "0") == "1"
    key = os.environ.get("AX_CODE_KEY", "")
    if not demo and (not secure or not origin.startswith("https://")):
        raise ValueError(
            "Non-demo requires a trusted HTTPS AX_ORIGIN and AX_SECURE_COOKIE=1"
        )
    default_db = (
        ("data/demo-draft.sqlite3" if draft_demo else "data/demo.sqlite3")
        if demo
        else "data/ax.sqlite3"
    )
    return Application(
        os.getenv("AX_DATABASE", default_db), key, origin, demo, secure, draft_demo
    )


class ThreadedServer(ThreadingMixIn, WSGIServer):
    daemon_threads = True


class QuietHandler(WSGIRequestHandler):
    def log_message(self, *_args):
        pass


if __name__ == "__main__":
    application = create_app()
    host = os.getenv("AX_HOST", "127.0.0.1")
    port = int(os.getenv("AX_PORT", "8000"))
    with make_server(
        host, port, application, server_class=ThreadedServer, handler_class=QuietHandler
    ) as server:
        print(f"AX Challenge · {application.origin}", flush=True)
        server.serve_forever()
