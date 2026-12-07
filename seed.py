"""Development fixtures for the AX Challenge."""

import json
from datetime import timedelta

NAMES = (
    (
        "AI 보고서 자동화",
        "행사상품 바코드 자동 생성",
        "VOC 자동 분류",
        "점포 재고 관리 자동화",
        "사내 업무 매뉴얼 챗봇",
        "엑셀 데이터 분석 자동화",
        "매출 리포트 자동 생성",
        "문서 OCR 자동 처리",
        "업무 일정 요약",
        "인수인계 문서 초안",
        "발주 자료 검증",
        "공급 일정 알림",
        "점검 사진 분류",
        "판매 일보 정리",
        "업무 문의 접수 분류",
        "상품 안내 문구 생성",
        "배송 예외 감지",
        "운영 점검표 자동화",
    ),
    (
        "AI 인바운드 쇼핑 가이드",
        "스마트 발주 서비스",
        "점포 운영 AI 비서",
        "고객 맞춤형 상품 추천",
        "AI 기반 상품 진열 최적화",
        "외국인 고객 다국어 지원",
        "상권 수요 예측",
        "개인 맞춤 쿠폰",
        "친환경 재고 공유",
        "혼잡 예측 서비스",
        "신상품 탐색 도우미",
        "소형 점포 동선 분석",
    ),
)
RUBRICS = (
    (
        ("문제 정의", "문제 정의", "기존 업무의 문제점과 개선 필요성이 명확한가?", 15),
        ("AI 활용 적절성", "AI 활용", "문제 해결에 AI를 효과적으로 활용하였는가?", 20),
        (
            "개선 내용 구체성",
            "개선 내용",
            "AI 활용 과정과 업무 개선 내용이 구체적인가?",
            20,
        ),
        (
            "업무 개선 성과",
            "개선 성과",
            "시간 절감, 업무 자동화, 오류 감소 등 실질적인 성과가 확인되는가?",
            30,
        ),
        (
            "확장 가능성",
            "확장성",
            "타 업무 및 부서로 확대하거나 추가 고도화할 수 있는가?",
            15,
        ),
    ),
    (
        (
            "문제·기회 정의",
            "문제·기회",
            "해결하려는 문제 또는 사업 기회가 명확한가?",
            15,
        ),
        (
            "AI 활용 적절성",
            "AI 활용",
            "AI 활용 방식이 문제 해결 및 가치 창출에 적절한가?",
            20,
        ),
        (
            "아이디어 구체성",
            "아이디어",
            "제안한 사업 또는 서비스의 내용이 구체적인가?",
            20,
        ),
        (
            "사업·업무 기대효과",
            "기대 효과",
            "예상되는 효율화 또는 사업 가치가 구체적인가?",
            30,
        ),
        ("실행 가능성", "실행 가능성", "실행 계획과 필요한 자원이 현실적인가?", 15),
    ),
)


def seed(db, now, hash_code, hash_password, credentials, draft=False):
    stamp = now.isoformat(timespec="milliseconds")
    db.execute(
        "INSERT INTO contest VALUES (1,?,?,?,?,?,?)",
        (
            "2026 AX Challenge",
            (now - timedelta(days=1)).isoformat(timespec="milliseconds"),
            (now + timedelta(days=14)).isoformat(timespec="milliseconds"),
            "draft" if draft else "open",
            int(not draft),
            "AX Challenge 운영팀",
        ),
    )
    db.execute(
        "INSERT INTO admins(username,password_hash) VALUES (?,?)",
        ("admin", hash_password(credentials["admin_password"])),
    )
    for index, (category, name) in enumerate(
        (("A", "업무 개선 사례"), ("B", "업무 혁신 아이디어"))
    ):
        db.execute(
            "INSERT INTO categories VALUES (?,?,?,?,?)", (category, name, index, 5, 1)
        )
        for rank, item in enumerate(RUBRICS[index]):
            db.execute(
                "INSERT INTO criteria(category_id,position,name,short_name,description,maximum) VALUES (?,?,?,?,?,?)",
                (category, rank, *item),
            )
        for position, title in enumerate(NAMES[index], 1):
            db.execute(
                "INSERT INTO projects(category_id,code,name,position) VALUES (?,?,?,?)",
                (category, f"{category}-{position:03}", title, position),
            )
    for judge, code in enumerate(credentials["judge_codes"], 1):
        db.execute(
            "INSERT INTO judges(id,name,code_digest) VALUES (?,?,?)",
            (judge, f"심사위원 {chr(64 + judge)}", hash_code(code)),
        )
    if draft:
        return
    projects = db.execute("SELECT id,category_id FROM projects ORDER BY id").fetchall()
    for judge, count in ((1, 30), (2, 30), (3, 14), (5, 30)):
        for project in projects[:count]:
            pid, category = project
            note = (
                "제안의 활용 범위와 운영 요건을 추가 검토하면 좋겠습니다."
                if pid % 6 == 0
                else ""
            )
            db.execute(
                "INSERT INTO evaluations VALUES (?,?,?,?,?,?)",
                (judge, pid, category, note, 1, stamp),
            )
            for criterion in db.execute(
                "SELECT id,maximum FROM criteria WHERE category_id=?", (category,)
            ):
                cid, maximum = criterion
                offset = (max(2, pid) + judge * 2 + cid) % 7
                value = 0 if (judge, pid, cid) == (3, 3, 1) else maximum - offset
                db.execute(
                    "INSERT INTO scores VALUES (?,?,?,?,?)",
                    (judge, pid, category, cid, value),
                )
    versions = json.dumps({"A": 1, "B": 1})
    db.execute(
        "INSERT INTO submissions VALUES (?,?,?,?,?,?,?)",
        (1, "submitted", stamp, versions, None, None, None),
    )
    db.execute(
        "INSERT INTO submissions VALUES (?,?,?,?,?,?,?)",
        (5, "reopened", stamp, versions, stamp, 1, "가상 재평가 사례"),
    )
