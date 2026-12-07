"""Opt-in Chromium tests. Run with python3 -m tests.browser_flow from the project root."""

import json
import os
import tempfile
import threading
from pathlib import Path

from openpyxl import load_workbook
from playwright.sync_api import expect, sync_playwright

from app import Application, QuietHandler, ThreadedServer, make_server
from storage import demo_login_path


def login_judge(page, origin, code):
    page.goto(origin)
    page.get_by_label("개인 접속코드").fill(code)
    page.get_by_role("button", name="평가 시작하기").click()
    expect(page.get_by_role("heading", name="출품작 평가")).to_be_visible()


def run_browser(origin, screenshot_dir, credentials):
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        judge_a = browser.new_context(viewport={"width": 1360, "height": 950})
        judge_b = browser.new_context(viewport={"width": 1280, "height": 850})
        administrator = browser.new_context(
            viewport={"width": 1440, "height": 930}, accept_downloads=True
        )
        failures = []
        for context in (judge_a, judge_b, administrator):
            context.on(
                "page",
                lambda page: page.on(
                    "pageerror", lambda error: failures.append(str(error))
                ),
            )
        one, two, admin = [
            context.new_page() for context in (judge_a, judge_b, administrator)
        ]
        login_judge(one, origin, credentials["judge_codes"][1])
        login_judge(two, origin, credentials["judge_codes"][2])
        first = one.locator('tr[data-project="1"]')
        second = two.locator('tr[data-project="1"]')
        score = first.get_by_role("textbox", name="A-001 문제 정의, 0~15점")
        original = second.get_by_role(
            "textbox", name="A-001 문제 정의, 0~15점"
        ).input_value()
        score.fill("16")
        expect(score).to_have_attribute("aria-invalid", "true")
        score.fill("0")
        score.press("Enter")
        expect(
            first.get_by_role("textbox", name="A-001 AI 활용 적절성, 0~20점")
        ).to_be_focused()
        expect(one.locator("#save-indicator")).to_contain_text("저장 완료")
        expect(
            second.get_by_role("textbox", name="A-001 문제 정의, 0~15점")
        ).to_have_value(original)
        one.get_by_role("button", name="A-001 의견 열기").click()
        one.locator("textarea[name=comment]").fill("브라우저 테스트 의견")
        one.get_by_role("button", name="의견 저장").click()
        one.get_by_role("button", name="업무 혁신 아이디어").click()
        expect(one.locator('tr[data-project="19"]')).to_be_visible()
        one.get_by_role("button", name="업무 개선 사례").click()
        expect(score).to_have_value("0")
        one.reload()
        expect(score).to_have_value("0")
        admin.goto(origin + "/admin/login")
        admin.get_by_label("관리자 아이디").fill("admin")
        admin.get_by_label("비밀번호").fill(credentials["admin_password"])
        admin.get_by_role("button", name="관리자 로그인").click()
        expect(admin.get_by_role("heading", name="심사 운영 대시보드")).to_be_visible()
        if screenshot_dir:
            admin.screenshot(path=str(screenshot_dir / "dashboard.png"), full_page=True)
            one.screenshot(path=str(screenshot_dir / "evaluation.png"), full_page=True)
        admin.get_by_role("link", name="심사 결과", exact=True).click()
        expect(admin.get_by_text("반영 1 / 활성 5명")).to_be_visible()
        one.get_by_role("button", name="제출 내역 검토").click()
        expect(one.get_by_role("heading", name="평가 내역 검토")).to_be_visible()
        one.get_by_role("button", name="최종 제출").click()
        one.get_by_role("dialog").get_by_role("button", name="최종 제출").click()
        expect(
            one.get_by_role("heading", name="최종 제출이 완료되었습니다")
        ).to_be_visible()
        admin.reload()
        expect(admin.get_by_text("반영 2 / 활성 5명")).to_be_visible()
        admin.get_by_role("link", name="AI 보고서 자동화").click()
        expect(admin.get_by_text("브라우저 테스트 의견")).to_be_visible()
        admin.get_by_role("link", name="결과 목록").click()
        with admin.expect_download() as download:
            admin.get_by_role("link", name="Excel 다운로드").click()
        assert download.value.suggested_filename.endswith(".xlsx")
        phone = browser.new_page(
            viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True
        )
        phone.goto(origin)
        expect(phone.get_by_role("heading", name="심사위원 로그인")).to_be_visible()
        if screenshot_dir:
            phone.screenshot(
                path=str(screenshot_dir / "mobile-login.png"), full_page=True
            )
        login_judge(phone, origin, credentials["judge_codes"][3])
        expect(phone.locator(".score-wrap")).to_be_visible()
        assert phone.locator(".score-wrap").evaluate(
            "(element)=>element.scrollWidth>element.clientWidth"
        )
        assert phone.evaluate(
            "document.documentElement.scrollWidth === window.innerWidth"
        )
        assert not failures, failures
        browser.close()
        print("Chromium E2E passed: 2 judges, admin, mobile viewport, Excel download")


def run_setup_browser(origin, folder, credentials):
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        admin = browser.new_page(
            viewport={"width": 1280, "height": 860}, accept_downloads=True
        )
        admin.goto(origin + "/admin/login")
        admin.get_by_label("관리자 아이디").fill("admin")
        admin.get_by_label("비밀번호").fill(credentials["admin_password"])
        admin.get_by_role("button", name="관리자 로그인").click()
        admin.get_by_role("link", name="출품작 관리", exact=True).click()
        with admin.expect_download() as template:
            admin.get_by_role("link", name="등록 양식").click()
        path = folder / "등록시나리오.xlsx"
        template.value.save_as(str(path))
        workbook = load_workbook(path)
        worksheet = workbook.active
        worksheet["A2"] = "A-777"
        worksheet["C2"] = "브라우저 Excel 등록"
        workbook.save(path)
        admin.locator("#project-file").set_input_files(str(path))
        admin.get_by_role("button", name="미리보기").click()
        expect(admin.get_by_text("정상 1건 · 오류 0건")).to_be_visible()
        admin.get_by_role("button", name="최종 등록").click()
        admin.get_by_role("dialog").get_by_role("button", name="최종 등록").click()
        expect(admin.get_by_role("cell", name="브라우저 Excel 등록")).to_be_visible()
        admin.get_by_role("link", name="평가 기준 관리", exact=True).click()
        admin.get_by_role("button", name="평가표 수정").first.click()
        expect(admin.get_by_text("배점 합계 100 / 100점")).to_be_visible()
        admin.get_by_role("button", name="평가표 저장").click()
        expect(admin.get_by_text("버전 2", exact=False)).to_be_visible()
        admin.get_by_role("link", name="환경 설정", exact=True).click()
        admin.get_by_label("운영 상태").select_option("open")
        admin.get_by_role("button", name="설정 저장").click()
        admin.get_by_role("dialog").get_by_role("button", name="심사 오픈").click()
        expect(admin.get_by_text("심사 진행 중", exact=True)).to_be_visible()
        admin.get_by_role("link", name="출품작 관리", exact=True).click()
        expect(
            admin.get_by_text("출품작 목록이 확정되었습니다.", exact=False)
        ).to_be_visible()
        browser.close()
        print(
            "Chromium E2E passed: XLSX preview/import, rubric update and contest opening"
        )


def main():
    screen = os.environ.get("AX_TEST_SCREENSHOTS")
    screen = Path(screen) if screen else None
    if screen:
        screen.mkdir(parents=True, exist_ok=True)
    with (
        tempfile.TemporaryDirectory() as temp,
        make_server(
            "127.0.0.1",
            0,
            lambda *_: [],
            server_class=ThreadedServer,
            handler_class=QuietHandler,
        ) as server,
    ):
        origin = "http://127.0.0.1:" + str(server.server_port)
        server.set_app(
            Application(
                Path(temp) / "test.sqlite3",
                "",
                origin,
                demo=True,
            )
        )
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            run_browser(
                origin,
                screen,
                json.loads(demo_login_path(Path(temp) / "test.sqlite3").read_text()),
            )
            server.set_app(
                Application(
                    Path(temp) / "draft.sqlite3",
                    "",
                    origin,
                    demo=True,
                    draft_demo=True,
                )
            )
            run_setup_browser(
                origin,
                Path(temp),
                json.loads(demo_login_path(Path(temp) / "draft.sqlite3").read_text()),
            )
        finally:
            server.shutdown()
            thread.join()


if __name__ == "__main__":
    main()
