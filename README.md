# AX Challenge 통합 심사·평가 시스템

AX Challenge 서류 심사를 준비하고, 여러 심사위원의 독립적인 평가를 하나의 데이터베이스에 저장하고, 최종 제출된 결과를 분야별로 집계하는 웹 애플리케이션입니다. 관리자는 진행률과 제출 상태를 확인하고 Excel 양식과 결과 파일을 다운로드할 수 있습니다.

## 1. 가상 데이터 데모 실행

Python 3.11 이상과 SQLite 3.37 이상이 필요합니다. 프로젝트 폴더에서 실행합니다.

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
AX_DEMO=1 python app.py
```

[심사위원 로그인](http://127.0.0.1:8000/)과 [관리자 로그인](http://127.0.0.1:8000/admin/login)을 각각 다른 브라우저 프로필이나 시크릿 창에서 열면 두 역할을 함께 체험할 수 있습니다. 한 브라우저 프로필의 같은 사이트에는 하나의 세션을 유지합니다.

첫 실행 때 관리자 비밀번호와 심사위원별 접속코드가 무작위로 생성됩니다. 프로젝트의 `data/demo.demo-login.json`에서 관리자 정보와 A부터 E 순서의 심사위원 코드를 확인할 수 있습니다. 이 파일은 해당 기기에만 보관합니다.

| 가상 사용자 | 초기 상태 |
|---|---|
| 관리자 | 운영 대시보드 |
| 심사위원 A | 최종 제출 |
| 심사위원 B | 전 과제 평가 완료, 제출 전 |
| 심사위원 C | 일부 평가 |
| 심사위원 D | 미시작 |
| 심사위원 E | 재평가 |

초기 가상 데이터는 2개 분야, 30개 출품작, 5명이며 104/150건이 평가 완료 상태입니다. 가상 심사 기간은 DB를 처음 만들 때 열립니다. 제출은 심사위원 B로 바로 체험할 수 있습니다. 출품작 수정, XLSX 등록, 평가표 변경, 오픈 설정을 체험하려면 기존 서버를 종료하고 `AX_DEMO=1 AX_DEMO_DRAFT=1 python app.py`로 실행하세요. 별도의 준비 단계 DB와 `data/demo-draft.demo-login.json`을 사용합니다. 기본 DB는 `data/demo.sqlite3`, 준비 단계 DB는 `data/demo-draft.sqlite3`입니다.

## 2. 검증 실행

```sh
python -m unittest discover -s tests -v
python -m py_compile app.py storage.py domain.py excel.py seed.py tests/*.py
node --check static/app.js
```

Chromium 검증은 별도로 실행할 수 있습니다.

```sh
python -m pip install playwright==1.59.0
python -m playwright install chromium
python -m tests.browser_flow
```

## 3. 기술과 문서

| 기술 | 이 프로젝트에서 맡는 일 |
|---|---|
| HTML·CSS·JavaScript | 로그인, 관리자 콘솔, 키보드 기반 평가표, 상태 표시 |
| Python WSGI + JSON REST API | 인증·인가, 검증, 심사 상태 관리 |
| SQLite WAL | 공유 데이터, 복합 키, 원자적 평가 저장·제출 |
| openpyxl + defusedxml | .xlsx 검증, 미리보기, 양식과 결과 생성 |

- [제품 요구사항](docs/PRD.md), [디자인 시스템](docs/DESIGN_SYSTEM.md), [아키텍처](docs/ARCHITECTURE.md)
- [데이터베이스·ERD](docs/DATABASE_SCHEMA.md), [REST API 명세](docs/API_SPEC.md)
- [운영 및 사용자 가이드](docs/OPERATIONS.md), [개발 기록 및 검증 범위](docs/TASKS.md), [학습 로그](docs/LEARNING_LOG.md)

## 4. 운영 환경 설정

기본 실행 명령은 루프백에서 사용하는 개발 서버입니다. 사내 검증 시 승인된 단일 호스트의 영구 디스크에 SQLite를 두고, HTTPS 프록시와 운영용 WSGI 서버를 구성합니다. 운영 모드는 별도 DB 파일, 강한 코드 검증 키, HTTPS 원본과 Secure 쿠키를 요구합니다. 환경변수와 운영 절차는 [운영 가이드](docs/OPERATIONS.md)를 참고하세요.
