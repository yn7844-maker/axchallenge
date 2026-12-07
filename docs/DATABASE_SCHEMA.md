# 데이터베이스

```mermaid
erDiagram
    CONTEST ||--o{ CATEGORIES : "단일 콘테스트 범위"
    CATEGORIES ||--o{ CRITERIA : "평가 항목"
    CATEGORIES ||--o{ PROJECTS : "출품작"
    PROJECTS ||--o{ EVALUATIONS : "대상"
    JUDGES ||--o{ EVALUATIONS : "소유"
    EVALUATIONS ||--o{ SCORES : "항목별 점수"
    CRITERIA ||--o{ SCORES : "채점 기준"
    JUDGES ||--o| SUBMISSIONS : "최종 제출"
    JUDGES ||--o{ SESSIONS : "심사위원 세션"
    ADMINS ||--o{ SESSIONS : "관리자 세션"
    ADMINS ||--o{ AUDIT : "변경 이력"
```

단일 콘테스트를 DB 파일 하나에 배치한다. `contest`는 기간·운영 상태·구성 잠금, `categories`는 이름·순서·후보 수·확정 버전을 관리한다. `criteria`는 항목명·약칭·기준·배점, `projects`는 고유 과제번호·분야·제목·링크·참가자·비고·정렬·시간을 보유한다. `judges`는 이름·접속코드 HMAC·활성 여부·마지막 접속, `admins`는 사용자명·scrypt 해시를 보유한다.

`evaluations`의 키는 심사위원과 과제이며 의견, 마지막 저장 시각, 리비전을 보유한다. `scores`의 키에는 항목이 추가된다. 분야를 포함한 복합 외래 키와 트리거가 기준 연결, 점수 상한 및 제출 잠금을 보장한다. 점수 행이 없으면 미입력이다. `submissions`는 심사위원별 단일 행으로 제출 시각, 평가표 버전과 재평가 정보를 보유한다.

`sessions`는 토큰 해시와 역할별 소유자 및 만료 시각, `login_limits`는 실패 제한, `audit`는 관리자의 주요 변경을 기록한다. 관리자 점수 조회와 Excel은 제출·활성 조건을 적용한 뷰를 사용한다. 정확한 컬럼 타입, 기본값, 제한은 `migrations/001_initial.sql`을 참조한다.
