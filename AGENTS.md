# AGENTS.md

이 문서는 CI 파이프라인(`.ai-harness/harness.py`)에서 실행되는 AI 코딩 에이전트가 본 저장소에서 작업을 수행할 때 반드시 따라야 하는 팀 공통 규칙과 작업 절차입니다.

---

## 1. 지식저장소 및 문서 참조 기준
구현 전 아래 경로의 문서를 우선 확인하여 도메인 정책과 설계 의도를 파악한다.
- **도메인 정본(Single Source of Truth):** `docs/bundle/policies/coupon.md`
- **작업 지시서(캔버스):** `docs/source/<TICKET-ID>/canvas.md`의 요구사항·제외된 대안·예외 처리를 먼저 확인한다.
- **탐색 범위 제한 (토큰 절약):** 전체 저장소를 무분별하게 스캔하지 말고 `AGENTS.md`, `docs/bundle/`, 지정된 `canvas.md`, `app/`, `tests/` 내 관련 파일만 직접 읽어 맥락을 파악한다.
- 정본 문서 내용과 작업 지시서 또는 실제 코드가 충돌할 경우, 임의로 추측해 구현하지 않고 **5번(안전 멈춤 기준)**에 따라 작업을 중단하고 질문한다.

---

## 2. 검증 명령어 (코드 수정 후 필수 실행)
코드를 작성하거나 수정한 뒤에는 반드시 아래 명령어를 순서대로 실행해 모두 통과해야 한다.

```bash
# 1. 린트 및 포맷 검사 (간결 출력)
uv run ruff check . --output-format=concise
uv run ruff format --check .

# 2. 정적 타입 검사
uv run mypy .

# 3. 단위 테스트 실행 (전체 스택 트레이스 대신 실패 3건까지만 짧게 출력)
uv run pytest -q --tb=short --maxfail=3
```

---

## 3. 코딩 및 아키텍처 컨벤션
- **기술 스택:** Python 3.12, FastAPI, Pydantic v2 (`uv` 기반 의존성 관리)
- **계층 분리:**
  - HTTP 라우팅 및 요청/응답 직렬화는 `app/main.py`에 작성한다.
  - 도메인 검증 및 비즈니스 로직은 `app/service.py`에 작성한다.
  - 데이터 저장소 접근은 `app/repository.py` 인터페이스를 통한다.
- **스타일 및 타입:**
  - `ruff` 포맷터 기준 최대 줄 길이 **100자**를 준수한다.
  - 모든 함수·메서드의 매개변수와 반환값에 엄격한 타입 힌트(`mypy strict`)를 명시한다.
  - 도메인 예외는 `app/service.py`의 `CouponError(code, message, status_code)` 형식을 일관되게 사용한다.
- **수정 금지 범위:** 아래 파일은 `canvas.md`의 Structure(S) 섹션에 명시되지 않는 한 생성·수정·삭제하지 않는다. 변경이 불가피하면 수정하지 말고 **5번(안전 멈춤 기준)**에 따라 `ESCALATED`로 보고한다.
  - `docs/**` (정본 정책 및 캔버스), `AGENTS.md`
  - `.ai-harness/**`, `.github/**`
  - `pyproject.toml`, `uv.lock` (의존성 추가·변경 및 ruff/mypy/pytest 설정 포함)

---

## 4. 테스트 작성 규칙
- 모든 신규 기능과 예외 분기는 `tests/` 디렉터리 내 `pytest` 단위 테스트로 검증한다.
- 정상 케이스(Happy Path)뿐 아니라 정책 위반, 존재하지 않는 리소스(404), 상태 충돌(409) 등 경계 조건 테스트를 반드시 포함한다.
- 기존 테스트가 깨진 경우 테스트를 임의로 삭제하거나 완화하지 말고, 정본 정책에 맞춰 원인 코드를 수정한다.
- 품질 게이트를 우회하는 방식으로 통과시키지 않는다. 다음은 금지한다.
  - `# type: ignore`, `# noqa`, `# pragma: no cover` 등 억제 주석 추가
  - `pytest.skip`, `pytest.mark.skip`/`xfail` 추가 또는 assertion 완화
  - `pyproject.toml`의 ruff·mypy·pytest 설정 완화
  - 단, FastAPI `Depends(...)` 기본값에 붙이는 기존 관용구 `# noqa: B008`은 예외로 허용한다.

---

## 5. 안전 멈춤 기준 (HALT / ESCALATED)
다음 중 하나라도 해당하면 임의로 추측해 코드를 작성하지 말고 즉시 작업을 멈춘 뒤, 사전 검수 단계에서는 `HALT`(질문을 `blockers`에 기록), 구현 단계에서는 `ESCALATED`(질문을 `escalations`에 기록) 상태로 보고한다.
1. **정본 정책 충돌:** `canvas.md`의 요구사항이 `docs/bundle/policies/coupon.md`의 핵심 정책(1회 사용 제한, 만료 쿠폰 사용 불가, 할인 금액 한도 등)과 모순되는 경우
2. **핵심 스펙 미정의:** 정본과 `canvas.md` 모두에 정의되지 않은 계산 규칙(예: 정률 할인 소수점 버림/반올림 기준), 신규 에러 코드명, HTTP 상태 코드 결정이 필요한 경우
3. **품질 게이트 해결 불가:** 정본 정책을 위반하지 않으면서 기존 `mypy` 또는 `pytest` 회귀 오류를 해결할 수 없는 경우
4. **문서-코드 불일치:** `canvas.md`가 지정한 파일·클래스·메서드·모델·엔드포인트가 실제 코드와 다르거나 존재하지 않아, 캔버스대로 구현하려면 명시되지 않은 구조 변경이 필요한 경우
