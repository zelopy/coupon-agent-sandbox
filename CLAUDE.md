# CLAUDE.md

이 파일은 Claude Code가 이 저장소에서 작업할 때 참고하는 지침입니다.
**팀 공통 규칙은 [AGENTS.md](AGENTS.md)가 정본**이며, 이 파일은 그 위에 Claude 전용 작업 맥락을 덧붙입니다. 두 문서가 충돌하면 AGENTS.md를 따르고 사용자에게 알립니다.

## 프로젝트 개요

쿠폰 도메인(FastAPI)을 대상으로 **명세(canvas) → AI 사전 검수 → AI 자율 코딩 → 품질 게이트 → Draft PR** 파이프라인을 검증하는 샌드박스입니다. 앱 코드 자체는 작고, 핵심은 "정본 문서를 지키는 에이전트 작업 방식"입니다. 전체 흐름은 [README.md](README.md) 참고.

## 문서 계층 (작업 전 반드시 확인)

| 경로 | 성격 | 다루는 방법 |
|---|---|---|
| `docs/bundle/policies/*.md` | **도메인 정책 정본** (Single Source of Truth) | 코드·캔버스보다 우선. 임의 수정 금지 |
| `docs/source/<TICKET>/canvas.md` | 티켓별 작업 지시서 (REASONS: Requirements, Entities, Approach, Structure, Operations, Norms, Safeguards) | 요구사항·**제외한 대안**·예외 처리·테스트 시나리오를 구현 전에 읽음 |
| `docs/_templates/canvas-template.md` | 새 캔버스 작성 양식 | 템플릿 내 경로(`app/domains/...`)는 **예시**일 뿐 실제 구조 아님 |

- 정본 ↔ 캔버스 ↔ 코드가 충돌하거나, 할인 계산 방식·신규 에러 코드·HTTP 상태 코드처럼 문서에 없는 결정이 필요하면 **추측해서 구현하지 말고 멈춘 뒤 질문**합니다 (AGENTS.md 5항, CI에서는 `HALT` / `ESCALATED`).
- 캔버스의 "검토했지만 제외한 대안"으로 구현하지 않습니다 (예: COUP-101에서 `RESTORED` 상태 추가 금지).

## 코드 구조와 패턴 (`app/`)

- `models.py` — `CouponStatus`(StrEnum: `ACTIVE`/`USED`/`CANCELED`/`EXPIRED`), `Coupon`, 요청·응답 Pydantic 모델.
- `repository.py` — `InMemoryCouponRepository`. `save`/`get_by_code` 모두 **deep copy**를 주고받으므로, 조회한 객체를 수정한 뒤에는 반드시 `save()`해야 반영됩니다.
- `service.py` — `CouponService`에 비즈니스 로직 집중. 새 기능도 `redeem_coupon`과 같은 패턴을 따릅니다:
  - 시그니처에 `now: datetime | None = None`을 받고 `current_time = now or datetime.now(UTC)` (테스트에서 시간 주입용).
  - 검증 순서: 존재 여부(404) → 상태(409) → 시간/금액 조건(400) → 상태 변경 → `save`.
  - 실패는 `CouponError(code, message, status_code)`로 던지며 `code`는 `UPPER_SNAKE_CASE`, `message`는 한국어.
- `main.py` — 라우터는 얇게 유지(로직 금지). `Depends(get_coupon_service)`로 서비스 주입, `CouponError`는 전역 핸들러가 `{"error_code", "message"}` JSON으로 변환. `Depends(...)` 기본값에는 `# noqa: B008`을 붙입니다.
- 경로 규칙: `/api/v1/coupons/{code}/<action>`.

## 코딩 규칙 요약

- Python 3.12, `mypy --strict` — 모든 함수에 타입 힌트 (테스트 함수 포함, `-> None`).
- ruff: line-length 100, 규칙 `E,F,I,UP,B`. `datetime.UTC`, `X | None` 등 최신 문법 사용.
- 시간은 항상 **timezone-aware UTC**. naive datetime 금지. 만료 판정은 `expires_at <= current_time`.
- 테스트(`tests/`): `repo`/`service` 픽스처 재사용, 서비스 테스트는 고정 시각(`datetime(2026, 12, 1, 10, 0, tzinfo=UTC)`)을 `now=`로 주입. 엔드포인트 테스트는 `app.dependency_overrides[get_coupon_service]`로 교체하고 끝에서 `clear()`.
- 새 기능마다 정상/각 에러 코드/엔드포인트 테스트를 추가합니다 (캔버스의 O 섹션 체크리스트 기준).

## 검증 (코드 수정 후 필수, AGENTS.md 2항)

```bash
uv run ruff check . --output-format=concise
uv run ruff format --check .
uv run mypy .
uv run pytest -q --tb=short --maxfail=3
```

포맷 오류는 `uv run ruff format .`으로 고칩니다. CI(`agentic-coding` job)도 같은 4개 명령을 품질 게이트로 실행합니다.

## AI 하네스 / CI (`.ai-harness/`, `.github/workflows/`)

- `harness.py`는 Gemini CLI 래퍼로 `inspect`(읽기 전용 검수) · `code`(자율 구현) · `publish-pr`(Draft PR + 라인별 근거 코멘트) 서브커맨드를 제공합니다. 503 시 `gemini-3.5-flash-lite` 폴백(1회), 429 시 대기 후 재시도(최대 3회) — 두 예산은 독립입니다.
- `code`가 완료 리포트 없이 끝나면(실행 실패·JSON 형식 오류) 작업 트리 변경분이 있을 때 `git diff`+품질 게이트 결과로 리포트를 사후 작성합니다(쓰기 없는 단일 호출). 이 리포트는 summary가 `[리포트 복구]`로 시작하고, 종료 코드는 0이 아니어서 job은 실패로 남습니다. 복구도 실패하면 워크플로우 fallback JSON이 쓰입니다.
- 에이전트 출력 계약은 `schemas.py`의 `InspectResult`(`PASS`/`HALT`)와 `CodingReport`(`COMPLETED`/`ESCALATED`, `file_rationales`). 필드를 바꾸면 `harness.py`와 워크플로우의 fallback JSON(`agentic-coding.yml` publish 단계)도 함께 맞춥니다.
- `harness.py`는 `from schemas import ...`(스크립트 디렉터리 기준 임포트)를 쓰므로 패키지로 임포트하지 말고 `uv run python .ai-harness/harness.py <subcommand>` 형태로 실행합니다.
- 워크플로우는 `docs/source/**/canvas.md` 변경 PR에만 트리거되고, 티켓 ID는 경로의 3번째 세그먼트(`docs/source/<TICKET>/...`)에서 추출합니다. 캔버스 경로 규칙을 지켜야 합니다.
- 로컬에서 하네스를 돌리면 실제 Gemini API를 호출하고(`code`는 `--yolo`로 파일을 수정), `inspect`는 `--dry-run` 없이 PR 코멘트를 답니다. 사용자 요청 없이 실행하지 않습니다.

## 현재 상태 및 알려진 이슈 (2026-12-02 기준)

- COUP-101(쿠폰 사용 취소)은 AI 구현(PR #3)까지 머지됨 — `cancel_coupon`, `CancelResponse`, `POST /api/v1/coupons/{code}/cancel` 존재.
- COUP-102(쿠폰 단건 조회)는 캔버스만 머지되고 구현은 Draft PR #8(`ai/COUP-102-impl`)에 있음.
- `docs/_templates/canvas-template.md`는 마크다운이 백슬래시로 이스케이프되어 있고 `datetime.now(timezone.utc)`를 쓰지만, 코드 컨벤션은 `datetime.now(UTC)`입니다.
- `.ai-harness/`는 점(.) 디렉터리라 `uv run mypy .`에서 제외됩니다. 하네스를 수정했다면 `.ai-harness/`에서 `uv run mypy --strict harness.py schemas.py`를 따로 실행합니다.

## Git

- `main`에서 직접 커밋하지 않고 브랜치를 만듭니다. 캔버스 작업은 `docs/<ticket>`, AI 구현 브랜치는 CI가 `ai/<TICKET>-impl`로 생성합니다.
- 커밋 메시지는 Conventional Commits 형식(`feat(COUP-101): ...`, `fix(harness): ...`, `docs(...)`).
