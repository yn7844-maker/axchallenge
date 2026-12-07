# 개발 학습 로그

| 개념 | 이 프로젝트의 사용 지점 |
|---|---|
| Frontend | `static/app.js`가 DOM을 렌더링하고 입력값, 검색어, 선택 분야를 관리한다. `static/styles.css`가 반응형 레이아웃을 담당한다. |
| Backend | `app.py`가 WSGI 요청을 처리한다. `domain.py`가 기간, 점수, 소유권, 제출 조건을 검사한다. |
| API와 REST | 브라우저가 HTTP로 `GET /api/judge/workspace`에서 데이터를 읽고 `PUT /api/judge/evaluations/{id}`로 평가 한 건을 저장한다. |
| Database, PostgreSQL, Supabase | SQLite는 WSGI 서버가 공용 디스크에서 여는 관계형 DB다. PostgreSQL은 별도 DB 서버이며 Supabase는 이를 인증·정책 등과 묶어 제공하는 운영 후보 서비스다. 로컬 버전은 SQLite로 검증했다. |
| Authentication, Authorization | 코드 또는 비밀번호로 신원을 확인한다. 인증 뒤 역할과 심사위원 ID를 확인해 API가 읽거나 쓸 수 있는 범위를 결정한다. |
| Session, Cookie | 브라우저 쿠키에는 임의 세션 토큰만 넣고, 서버 DB에는 토큰 해시·만료·소유자를 저장한다. HTTPS 운영에서는 Secure, HttpOnly, SameSite 및 __Host- 규칙을 적용한다. |
| Hashing | 관리자 비밀번호는 무작위 salt와 scrypt로 검증한다. 심사위원 코드는 난수로 만들고 서버 비밀 키를 적용한 HMAC으로 비교한다. |
| Row Level Security | PostgreSQL이 사용자별 접근 정책을 DB 자체에서 집행하는 기능이다. 현재 앱은 SQLite 비공개 파일, 세션으로 범위를 제한하는 서버 쿼리와 제출용 SQL 뷰를 적용한다. |
| CRUD와 Schema | 출품작 생성·조회·수정·삭제가 대표 CRUD다. 마이그레이션이 저장되는 열, 타입, 키, 검사 규칙을 정의한다. |
| Foreign Key와 Unique Constraint | 점수는 반드시 동일 분야의 출품작 평가와 평가 항목을 가리킨다. 심사위원과 출품작의 조합은 평가 행 하나를 가리킨다. |
| Transaction | 저장과 제출은 각자 `BEGIN IMMEDIATE` 트랜잭션에서 실행된다. 저장이 먼저 커밋되거나 제출 잠금이 먼저 적용된다. 도중 오류는 롤백된다. |
| Data Validation | UI는 오류 위치를 보여 주고, 서버와 DB는 정수 범위 및 필수 규칙을 검증한다. Excel은 파일, 행, 분야, 중복을 검사한다. |
| State Management, Debounce | 브라우저가 과제별 입력값과 저장 버전을 메모리에 유지하고, 저장 호출을 약 650ms 늦춰 연속 입력 요청을 묶는다. 서버 버전이 다르면 충돌을 표시한다. |
| Environment Variables | DB 경로, 원본 주소, 운영 비밀은 실행 환경이 주입한다. `.env.example`에 설정 예시만 둔다. |
| Git과 GitHub | 소스, 마이그레이션, 테스트와 문서를 버전 관리할 수 있다. `.gitignore`는 비밀, 설치 환경, DB 파일을 제외한다. GitHub 저장소에는 공유용 소스와 문서만 올린다. |
| Deployment | 승인된 호스트에서 HTTPS 프록시와 WSGI 서버를 구성하고, 앱은 영구 DB에 접근한다. 배치 절차는 운영 문서에 정리했다. |

공식 자료는 [Python sqlite3 문서](https://docs.python.org/3/library/sqlite3.html), [openpyxl 문서](https://openpyxl.readthedocs.io/en/stable/), [Supabase RLS 문서](https://supabase.com/docs/guides/database/postgres/row-level-security)를 참고한다. openpyxl 3.1.5는 PyPI 공식 배포 파일을, defusedxml은 XLSX 내부 XML 파싱을 보호하기 위해 사용한다. [openpyxl PyPI 배포](https://pypi.org/project/openpyxl/3.1.5/) · [defusedxml PyPI 배포](https://pypi.org/project/defusedxml/0.7.1/)
