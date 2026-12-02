\# \[TICKET-ID] 태스크 제목



\- \*\*작성자:\*\* @담당자

\- \*\*관련 기획/이슈:\*\* `docs/source/{TICKET-ID}/spec.md` (또는 Jira/GitHub Issue 링크)

\- \*\*참조 정본(Bundle):\*\* `docs/bundle/policies/...`, `docs/bundle/schema/...`

\- \*\*상태:\*\* `Draft` | `In Review` | `Ready for Coding`



\---



\## R — Requirements (요구사항 및 업무 규칙)

> 무엇을 왜 만드는지, AI가 임의로 판단하지 않도록 입출력과 경계 조건을 명확히 적습니다.



\- \*\*목적:\*\* (이 변경이 해결하려는 비즈니스 문제를 1\~2문장으로 요약)

\- \*\*핵심 업무 규칙:\*\*

&#x20; 1. (예: 쿠폰 만료 24시간 전 알림은 `ACTIVE` 상태이며 `notified\_at`이 `None`인 건만 대상으로 한다.)

&#x20; 2. (예: 이미 사용 완료되었거나 취소된 쿠폰은 발송 대상에서 제외한다.)

\- \*\*인터페이스 명세 (API / CLI / 배치):\*\*

&#x20; - \*\*Endpoint / Entrypoint:\*\* (예: `POST /api/v1/coupons/expiration-alerts`)

&#x20; - \*\*Request / Input:\*\* (필수/선택 필드, 타입, 제약 조건)

&#x20; - \*\*Response / Output:\*\* (성공 응답 코드 및 페이로드 구조)

&#x20; - \*\*주요 에러 응답:\*\* (예: `404 COUPON\_NOT\_FOUND`, `409 ALREADY\_NOTIFIED`)



\---



\## E — Entities (데이터 모델 및 스키마)

> 변경되거나 참조하는 DB 모델, Pydantic/DRF 스키마, 상태 값을 정의합니다.



\- \*\*대상 테이블 / ORM 모델:\*\*

&#x20; - `Coupon` (`app/domains/coupon/models.py`)

&#x20;   - 추가/변경 컬럼: `notified\_at: datetime | None` (nullable, UTC 기준)

&#x20;   - 인덱스 필요 여부: `(status, expired\_at, notified\_at)` 복합 인덱스 (마이그레이션 포함/제외 명시)

\- \*\*DTO / Schema (Pydantic 또는 Serializer):\*\*

&#x20; - `CouponAlertResponse`: `target\_count: int`, `sent\_count: int`, `failed\_ids: list\[int]`

\- \*\*상태 값 / Enum 정의:\*\*

&#x20; - `CouponStatus`: `ACTIVE` -> `EXPIRED` (본 태스크에서는 상태 전이 없음, 알림 시각만 기록)



\---



\## A — Approach (구현 방향 및 제외한 대안)

> AI가 과거 방식이나 다른 라이브러리로 구현하지 않도록 \*\*선택한 이유\*\*와 \*\*버린 대안\*\*을 함께 적습니다.



\- \*\*선택한 구현 방식:\*\*

&#x20; - (예: 단일 트랜잭션으로 전체 발송을 묶지 않고, 대상 조회 후 건별 외부 알림 호출 -> 성공 건만 `notified\_at` 벌크 업데이트)

\- \*\*검토했지만 제외한 대안 (중요):\*\*

&#x20; - ❌ \*\*Celery 비동기 태스크 분리:\*\* 현재 일평균 발송량이 5,000건 미만으로 동기 배치 API로 충분하므로 인프라 복잡도를 늘리지 않음.

&#x20; - ❌ \*\*DB `FOR UPDATE` 전체 락:\*\* 배치 실행 중 일반 쿠폰 조회 API 지연을 유발할 수 있어 제외함.



\---



\## S — Structure (구현 파일 위치 및 계층 구조)

> 수정하거나 새로 생성할 파일 경로와 각 모듈의 책임을 지정합니다.



\- \*\*신규 생성 파일:\*\*

&#x20; - `app/domains/coupon/schemas.py`: 요청/응답 Pydantic 모델 정의

&#x20; - `app/domains/coupon/services/expiration\_alert\_service.py`: 대상 필터링 및 알림 발송 오케스트레이션

&#x20; - `tests/domains/coupon/test\_expiration\_alert\_service.py`: 서비스 단위 테스트

\- \*\*수정 대상 파일:\*\*

&#x20; - `app/domains/coupon/models.py`: `notified\_at` 필드 추가

&#x20; - `app/domains/coupon/repository.py`: 만료 임박 미발송 쿠폰 조회 쿼리 메서드 추가

&#x20; - `app/api/v1/endpoints/coupons.py`: 배치 실행 엔드포인트 연결 (비즈니스 로직 작성 금지)



\---



\## O — Operations (작업 순서 및 테스트 계획)

> AI가 단계별로 구현하고 `pytest`로 검증할 시나리오를 나열합니다.



\### 구현 순서

1\. `models.py`에 필드 추가 (필요 시 Alembic/Django 마이그레이션 파일 생성 여부 명시)

2\. `repository.py`에 만료 임박 대상 조회 및 `notified\_at` 갱신 메서드 구현

3\. `expiration\_alert\_service.py`에 핵심 로직 및 외부 알림 클라이언트 연동 구현

4\. `endpoints/coupons.py` 라우터 연결 및 에러 핸들러 매핑

5\. 단위/통합 테스트 작성 후 `ruff`, `mypy`, `pytest` 통과 확인



\### 필수 테스트 시나리오 (`pytest`)

\- \[ ] \*\*정상 케이스:\*\* 만료 24시간 이내 + `ACTIVE` + `notified\_at is None`인 쿠폰만 알림 발송 후 `notified\_at`이 기록된다.

\- \[ ] \*\*중복 방지:\*\* 이미 `notified\_at`이 기록된 쿠폰은 재실행 시 다시 발송되지 않는다.

\- \[ ] \*\*상태 제외:\*\* 만료 임박이더라도 `USED` 또는 `CANCELED` 상태면 대상에서 제외된다.

\- \[ ] \*\*부분 실패:\*\* 3건 중 1건의 외부 알림 발송이 실패해도 나머지 2건은 정상 처리되고 실패 ID가 응답에 포함된다.

\- \[ ] \*\*기존 테스트 영향:\*\* `tests/domains/coupon/test\_coupon\_use.py`의 픽스처에 `notified\_at=None` 기본값 반영 필요.



\---



\## N — Norms (코딩 규칙 및 제약 사항)

> `AGENTS.md`의 기본 규칙 외에 본 태스크에서 특별히 지켜야 할 제약입니다.



\- 루트의 `AGENTS.md` 규칙(`ruff`, `mypy`, 타입 힌트, 단위 테스트 필수)을 따른다.

\- 모든 시간 비교는 `datetime.now(timezone.utc)`(UTC aware datetime)를 사용하며 naive datetime을 쓰지 않는다.

\- 외부 알림 클라이언트(`NotificationClient`)는 프로토콜/인터페이스로 주입받아 테스트에서 Mock/Fake로 대체 가능하게 작성한다.



\---



\## S — Safeguards (예외 처리 및 안전장치)

> 운영 장애를 막기 위한 방어 로직과 AI 안전 멈춤 조건입니다.



\- \*\*외부 API 타임아웃:\*\* 알림 서버 호출 시 `timeout=3.0`초를 명시하고, `TimeoutException` 발생 시 해당 건만 실패로 기록 후 다음 건을 계속 처리한다.

\- \*\*최대 처리 건수 제한:\*\* 한 번의 호출당 최대 `1,000`건(`LIMIT 1000`)까지만 조회해 메모리 급증과 장시간 트랜잭션을 방지한다.

\- \*\*안전 멈춤(Fail-Safe):\*\* 기존 DB 마이그레이션 히스토리와 충돌하거나 `NotificationClient` 인터페이스가 `docs/bundle/` 문서와 다를 경우 임의 수정하지 않고 멈춘 뒤 질문한다.



\---



\## 배포 후 정본(Bundle) 반영 계획

> 이 PR이 머지된 뒤 최신 기준을 유지하기 위해 갱신할 `/docs/bundle` 문서 목록입니다.



\- \[ ] `docs/bundle/policies/coupon.md`: "만료 24시간 전 1회 알림 발송" 정책 추가

\- \[ ] `docs/bundle/schema/coupon\_table.md`: `coupon.notified\_at` 컬럼 명세 추가

