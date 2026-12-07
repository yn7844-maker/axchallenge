# REST API 명세

성공 시 JSON 객체를 반환한다. Excel 다운로드는 바이너리 XLSX와 파일명 헤더를 반환한다. 로그인 이후 쿠키로 인증하고, 변경 요청은 설정된 `AX_ORIGIN`과 정확히 일치하는 `Origin`을 검사한다. 점수 및 역할의 소유자는 검증된 세션으로 결정한다. 본문 객체에는 목록에 없는 속성이 포함되어도 역할 및 소유권에 영향을 주지 않는다.

| 메서드와 경로 | 권한 | 요청 및 검증 | 응답 |
|---|---|---|---|
| GET `/api/public` | 공개 | 없음 | `name, contact, demo` |
| POST `/api/auth/judge/login` | 공개 | `code` 문자열 최대 128자, 활성 코드와 비교, 시도 제한 | `role, redirect`와 세션 쿠키 |
| POST `/api/auth/admin/login` | 공개 | `username, password`, scrypt 해시 검증, 시도 제한 | `role, redirect`와 관리자 세션 쿠키 |
| POST `/api/auth/logout` | 동일 출처 | 본문 없음 | 빈 객체, 세션 및 쿠키 만료 |
| GET `/api/auth/me` | 로그인 | 없음 | `name, role, demo` |
| GET `/api/judge/workspace` | 심사위원 | 없음 | `contest, categories, projects, submission, evaluations`. 자신의 평가만 포함 |
| PUT `/api/judge/evaluations/{projectId}` | 심사위원 | `revision` 0부터 시작, `scores` 항목 ID별 0~배점 정수, `comment` 최대 2,000자. 미입력 항목은 키 생략. 활성·기간·미제출·분야·리비전 검사 | `project_id, revision, updated_at, comment, scores` |
| POST `/api/judge/submit` | 심사위원 | 모든 과제가 저장 완료되어야 하며 활성·기간을 검사. 이미 제출된 경우 같은 제출 내역 반환 | `status, submitted_at, reopened_at, reason` |
| GET `/api/admin/dashboard` | 관리자 | 없음 | `contest, categories, projects, judges`. 심사위원 평가 상태·완료 수만 포함 |
| POST `/api/admin/projects` | 관리자 | `category_id, code, name, link?, note?, participant?, position?`. 고유 번호, 분야 및 http/https 링크 검사. 오픈 시 잠금 | `id`, 201 |
| PATCH `/api/admin/projects/{id}` | 관리자 | 양식 전체 값으로 수정하며 추가와 같은 검증 적용 | `id` |
| DELETE `/api/admin/projects/{id}` | 관리자 | 오픈 전에만 가능 | 빈 객체 |
| GET `/api/admin/projects/template` | 관리자 | 없음 | 등록 양식 XLSX |
| POST `/api/admin/projects/preview` | 관리자 | 등록 양식 XLSX 바이너리. 2MB 이하, 압축 해제 12MB 이하, 최대 500행. 필수값, 중복, 분야, 텍스트·수식 검사 | `valid, invalid, rows[]`, 각 행의 `row, project, error` |
| POST `/api/admin/projects/import` | 관리자 | 동일 파일 바이너리 재전송. 미리보기 검증을 트랜잭션 내에서 반복하고 전체 행이 유효하면 등록 | `registered` |
| POST `/api/admin/judges` | 관리자 | `name` 최대 80자 | `id, code` 한 번 반환, 201 |
| PATCH `/api/admin/judges/{id}` | 관리자 | `name?, active?` 불리언. 비활성 시 세션 폐기 | `id` |
| POST `/api/admin/judges/{id}/reset-code` | 관리자 | 빈 JSON 객체. 기존 코드와 세션 폐기 | `id, code` 한 번 반환 |
| POST `/api/admin/judges/{id}/reopen` | 관리자 | 제출 상태만 허용, `reason` 필수 최대 500자 | 재평가 제출 상태 |
| PUT `/api/admin/criteria/{categoryId}` | 관리자 | 대문자·숫자·밑줄·하이픈 ID 최대 12자. `name, position, cutoff, criteria`. 각 항목의 `name, short_name, description, maximum`, 총 100점, 1–30개. 배열 순서가 표시 순서 | `id` |
| PATCH `/api/admin/settings` | 관리자 | `name?, contact?, starts_at?, ends_at?, state?, cutoffs?`. 날짜는 시차 포함 ISO 8601, 시작 < 종료. 오픈 시 구성 검증과 잠금 | 운영 설정 및 유효 단계 `phase` |
| GET `/api/admin/results` | 관리자 | 없음 | `contest, judges, categories, submitted, final, total_projects`. 분야 및 과제별 제출 결과, 점수, 의견, 순위 |
| GET `/api/admin/export` | 관리자 | 동일 결과 집계를 사용 | 잠정 또는 최종 XLSX |

읽기 자료는 평가 작업공간, 관리자 대시보드, 관리자 결과의 세 응답으로 묶었다. 과제별 상세 화면은 결과 응답에서 해당 과제를 찾아 표시한다. 실패는 `{"error":"사용자에게 보여줄 한국어 안내"}`를 반환한다. 상태 코드는 400 입력 검증, 401 인증 실패, 403 역할·출처 검증, 404 대상 없음, 409 상태·중복·버전 충돌, 413 크기 초과, 415 요청 형식 오류, 429 로그인 제한, 500 내부 오류다.
