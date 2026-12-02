# Coupon Agent Sandbox — Agentic Coding CI/CD Pipeline

이 저장소는 AI를 로컬 에디터의 보조 도구로 사용하는 수준을 넘어, **팀의 정본 정책과 코딩 규칙을 준수하며 설계 사전 검수부터 코드 구현·품질 검증·Draft PR 생성까지 자율적으로 수행하는 에이전틱 CI/CD 파이프라인**을 구축하고 검증하기 위한 샌드박스 프로젝트입니다.

> **동기**: 우아한형제들 기술블로그의 [「AI에게 일머리 가르치기 ① 지식저장소: AI는 왜 자꾸 그럴듯하게 틀릴까?」](https://techblog.woowahan.com/28663/), [「AI에게 일머리 가르치기 ② 에이전틱 코딩: AI는 왜 자꾸 개발자를 찾을까?」](https://techblog.woowahan.com/28696/)(2026-11-30)
>
> **이 저장소가 증명하려는 것**
>
> 쿠폰 앱은 검증용 대상이라 일부러 작게 두었습니다. 평가 대상은 앱 기능이 아니라 **AI에게 개발을 맡기는 작업 방식**입니다.
>
> 1. **AI가 정본을 지키게 만들 수 있다**: 정책·규칙 문서를 단일 정본으로 두고, 충돌하거나 정의되지 않은 결정 앞에서 AI가 추측하지 않고 멈추게(`HALT`/`ESCALATED`) 합니다.
> 2. **AI의 결과물을 사람 리뷰 전에 결정론적으로 거를 수 있다**: `ruff`·`mypy --strict`·`pytest` 품질 게이트를 통과한 코드만 Draft PR로 올라옵니다.
> 3. **실패해도 작업이 사라지지 않는다**: 모델 장애(503·429)나 에이전트 중단 시에도 폴백·재시도·리포트 복구로 결과를 사람에게 인계합니다.
>
> **근거**: [`practice/`](practice/README.md)에 실제 GitHub Actions 실행 3건(정상 구현 → Draft PR, 정책 충돌 → `HALT`, 스펙 미정의 → `HALT`)과, 실습 중 발견한 결함·한계(사전 검수가 놓친 공백 포함) 및 후속 수정 PR을 기록했습니다.
>
> **역할 분담**: 사람은 정본 정책·캔버스(명세)·하네스·CI 워크플로우를 설계하고 리뷰합니다. 기능 코드와 테스트(예: COUP-101 쿠폰 사용 취소)는 파이프라인의 AI 에이전트가 작성했습니다.

---

## 1. 프로젝트 핵심 목적

사람이 모든 코드를 직접 타이핑하는 대신 **무엇을 왜 만들지(명세) 정의하고 최종 결과물을 리뷰하는 역할**에 집중할 수 있도록, 다음 네 가지 안전장치를 결합한 구조를 검증합니다.

1. **지식 정본 기반의 환각 통제 (`docs/bundle/` & `AGENTS.md`)**
   도메인 핵심 정책(`coupon.md`)과 기술 스택·타입·테스트 규칙(`AGENTS.md`)을 저장소 내 단일 정본(Single Source of Truth)으로 고정해, AI가 임의로 정책을 추측해 구현하는 현상을 방지합니다.
2. **명세 중심 개발 (`docs/source/**/canvas.md`)**
   REASONS 프레임워크 기반의 작업 지시서(`canvas.md`)만 작성하면, 구현 세부 사항과 단위 테스트 작성을 원격 에이전트에게 위임합니다.
3. **결정론적 품질 게이트 (`ruff` · `mypy` · `pytest`)**
   AI가 작성한 코드를 사람이 리뷰하기 전에 정적 린트, 엄격한 타입 검사(`strict = true`), 단위 테스트를 강제로 통과시켜 기본 품질을 보장합니다.
4. **장애 격리 및 실패 안전장치 (`.ai-harness/harness.py`)**
   트래픽 과부하(`503`) 시 경량 모델(`gemini-3.5-flash-lite`)로 자동 전환하고, 분당 토큰 한도(`429`) 도달 시 대기 후 재시도하며, 작업 도중 중단되더라도 미완성 코드를 버리지 않고 에스컬레이션 리포트와 함께 Draft PR로 인계합니다.

### REASONS 캔버스란?

캔버스(`docs/source/<TICKET>/canvas.md`)는 사람이 AI에게 넘기는 **티켓별 작업 지시서**입니다. 캔버스의 구성은 **REASONS** 틀을 따릅니다. REASONS는 구현에 앞서 정리해야 할 일곱 가지 항목(Requirements, Entities, Approach, Structure, Operations, Norms, Safeguards)의 머리글자를 딴 이름으로, Thoughtworks가 공개한 [SPDD(Structured-Prompt-Driven Development)](https://martinfowler.com/articles/structured-prompt-driven/)에서 나왔습니다. 이 저장소는 「동기」의 1편(지식저장소)이 소개한 방식대로 REASONS 캔버스를 쓰며, 2편(에이전틱 코딩)처럼 이 캔버스를 CI의 AI 에이전트에게 넘깁니다.

AI가 빈칸을 추측으로 채우지 않도록, 결정할 것은 모두 사람이 캔버스에 미리 적어 둔다는 것이 핵심입니다. 양식은 [`docs/_templates/canvas-template.md`](docs/_templates/canvas-template.md), 실제 예시는 [`docs/source/COUP-101/canvas.md`](docs/source/COUP-101/canvas.md)입니다.

| 글자 | 섹션 | 무엇을 적는가 | 파이프라인에서 하는 역할 |
|---|---|---|---|
| **R** | Requirements (요구사항) | 목적, 업무 규칙, 엔드포인트·입출력·에러 코드 | 사전 검수(`inspect`)가 정본 정책과 대조하는 대상입니다. 충돌하거나 빠진 결정이 있으면 `HALT`합니다. |
| **E** | Entities (엔티티) | 추가·변경되는 모델, 스키마, 상태 값 | AI가 임의로 필드나 상태를 만들지 않게 합니다. |
| **A** | Approach (접근) | 선택한 방식과 **검토했지만 제외한 대안**, 그 이유 | 제외한 대안으로는 구현하지 않습니다. 예: COUP-101에서 `RESTORED` 상태 추가 금지 |
| **S** | Structure (구조) | 생성·수정할 파일과 각 파일의 책임 | [`AGENTS.md`](AGENTS.md)의 수정 금지 범위와 맞물립니다. 여기에 없는 보호 파일을 고쳐야 하면 `ESCALATED`로 보고합니다. |
| **O** | Operations (작업) | 구현 순서와 필수 테스트 시나리오 체크리스트 | 테스트 시나리오가 완료 기준이 되고, 품질 게이트(`ruff`·`mypy`·`pytest`) 통과로 확인합니다. |
| **N** | Norms (규칙) | `AGENTS.md` 외에 이 작업에만 적용되는 코딩 제약 | 공통 규칙은 `AGENTS.md`에 두고, 캔버스에는 차이만 적습니다. |
| **S** | Safeguards (안전장치) | 예외 처리, 한도, AI가 멈춰야 하는 조건 | 이 조건에 걸리면 추측하지 않고 `HALT`/`ESCALATED`로 사람에게 되묻습니다. |

---

## 2. 파이프라인 동작 흐름

```text
[개발자] 캔버스(canvas.md) 작성 후 PR 생성
   │
   ▼
[Job 1: canvas-preflight] ── 정본 정책·기존 코드와 대조 검수 (읽기 전용)
   ├─ 정책 충돌/모호함 발견 ──▶ status: HALT (PR 코멘트 질문 등록 + job 실패 표시)
   └─ 정합성 통과 ────────────▶ status: PASS (PR 코멘트 등록)
   │
   ▼
[개발자] 캔버스 PR을 main 브랜치에 Merge
   │
   ▼
[Job 2: agentic-coding]
   ├─ 1. 피처 브랜치(ai/<TICKET>-impl) 생성
   ├─ 2. Gemini CLI 자율 코딩 및 단위 테스트 작성 (503 폴백 / 429 재시도 내장)
   │     ├─ 구현 완료 ──────────▶ status: COMPLETED
   │     └─ 구현 중 문제 발견 ──▶ status: ESCALATED (escalations에 질문 기록)
   ├─ 3. 결정론적 품질 게이트 실행 (ruff check / ruff format / mypy / pytest)
   └─ 4. Draft PR 자동 생성 + 파일별 수정 근거(Rationale) 라인 코멘트 등록
```

### 안전 멈춤: `HALT`와 `ESCALATED`

두 상태는 모두 **AI가 모르는 것을 추측해서 구현하지 않고, 멈춘 뒤 사람에게 묻게 하는 안전장치**입니다. 멈추는 기준(`AGENTS.md` 5항)은 같고, **어느 단계에서 멈추느냐**가 다릅니다.

| 구분 | `HALT` | `ESCALATED` |
|---|---|---|
| 단계 | Job 1 사전 검수 (`canvas-preflight`) | Job 2 구현 (`agentic-coding`) |
| 의미 | "이 캔버스로는 구현을 시작하면 안 된다" | "구현하다 보니 사람의 결정이 필요한 문제가 드러났다" |
| 코드 변경 | 없음 (읽기 전용 검수) | 그때까지 작성한 코드가 남음 |
| 질문 위치 | PR 코멘트의 Blocker (`InspectResult.blockers`) | Draft PR 본문의 "리뷰어 확인 요청" (`CodingReport.escalations`) |
| 표시 | `ai:needs-clarification` 라벨 + job 실패 | Draft PR + job 실패 (품질 게이트 결과와 함께) |
| 사람이 할 일 | 캔버스(또는 정본)를 보완해 같은 PR에 push → 재검수 | Draft PR을 검토해 이어서 구현하거나, 캔버스를 보완해 재실행 |

**멈추는 기준 (`AGENTS.md` 5항):**

1. **정본 정책 충돌:** 캔버스가 `docs/bundle/policies/coupon.md`와 모순됩니다.
2. **핵심 스펙 미정의:** 계산 규칙, 신규 에러 코드, HTTP 상태 코드처럼 꼭 필요한 결정이 정본과 캔버스 어디에도 없습니다.
3. **품질 게이트 해결 불가:** 정책을 어기지 않고는 기존 `mypy`·`pytest` 오류를 고칠 수 없습니다.
4. **문서-코드 불일치:** 캔버스가 가리키는 파일·메서드·모델이 실제 코드와 다릅니다.

대부분의 문제는 사전 검수에서 `HALT`로 걸러집니다. `ESCALATED`는 코드를 실제로 작성하거나 테스트를 돌려 봐야 드러나는 문제(주로 3·4번)를 위한 두 번째 방어선입니다.

> **참고:**
> - 에이전트가 오류나 토큰 한도 때문에 완료 리포트 없이 중단된 경우에도 `ESCALATED`로 보고됩니다. 이때 하네스는 작업 트리 diff로 리포트를 사후 작성하고, summary 앞에 `[리포트 복구]`를 붙입니다. 즉 `ESCALATED`가 항상 "스펙 문제"를 뜻하지는 않으므로, Draft PR 본문의 escalations를 확인해야 합니다.
> - `HALT`가 나도 PR 머지가 기술적으로 막히지는 않습니다. HALT 판정을 받은 캔버스는 머지하지 마세요.

실제 사례는 [`practice/`](practice/README.md)의 케이스 2(정책 충돌 → `HALT`)와 케이스 3(스펙 미정의 → `HALT`)을 참고하세요.

---

## 3. 프로젝트 구조 및 주요 파일 설명

```text
coupon-agent-sandbox/
├── .ai-harness/
│   ├── harness.py                 # Gemini CLI 실행, 재시도/폴백, 스키마 검증, PR 생성 컨트롤러
│   └── schemas.py                 # 사전 검수(InspectResult) 및 코딩 결과(CodingReport) Pydantic 스키마
├── .github/
│   └── workflows/
│       └── agentic-coding.yml     # PR 사전 검수 및 머지 후 원격 코딩을 오케스트레이션하는 GitHub Actions
├── app/
│   ├── __init__.py                # app 패키지 선언
│   ├── main.py                    # FastAPI 애플리케이션 엔트리포인트 및 쿠폰 API 라우터
│   ├── models.py                  # 쿠폰 도메인 모델, 상태(Enum), 요청/응답 Pydantic 스키마
│   ├── repository.py              # 인메모리 쿠폰 저장소 및 조회/저장 인터페이스
│   └── service.py                 # 쿠폰 검증·사용·취소 등 핵심 비즈니스 로직 및 예외 처리
├── docs/
│   ├── _templates/
│   │   └── canvas-template.md     # 새 캔버스 작성 양식 (REASONS 섹션 구성)
│   ├── bundle/                    # [정본 계층] AI가 반드시 준수해야 하는 확정된 도메인 정책 문서
│   │   └── policies/
│   │       └── coupon.md          # 쿠폰 발급, 사용 조건, 만료 및 취소 불가 원칙 등 핵심 정책 정본
│   └── source/                    # [작업 명세 계층] 티켓별 설계 문서(Canvas) 작업 공간
│       └── <TICKET>/              # 티켓 ID별 디렉터리 (예: COUP-101, COUP-102)
│           └── canvas.md          # 티켓별 REASONS 작업 지시서 (요구사항·제외한 대안·예외·완료 기준)
├── practice/                      # 파이프라인 실습 결과 기록 (정상 구현 / 정책 충돌 HALT / 스펙 미정의 HALT)
│   ├── README.md                  # 실습 개요, 케이스별 결과 요약, 실행 타임라인
│   └── case-*.md                  # 케이스별 상세 기록 (케이스 1~3)
├── tests/
│   └── test_coupon_service.py     # 쿠폰 서비스 및 API 엔드포인트 단위·통합 pytest 스위트
├── .gitignore                     # 캐시·가상환경·하네스 로컬 출력(coding-report.json) 제외 규칙
├── AGENTS.md                      # AI 에이전트 전용 프로젝트 코딩 규칙, 보안 수칙, 안전 멈춤 조건 정의서
├── CLAUDE.md                      # Claude Code용 작업 지침 (AGENTS.md를 정본으로 따르며 작업 맥락 보완)
├── LICENSE                        # MIT 라이선스
├── pyproject.toml                 # Python 의존성(FastAPI, Pydantic) 및 ruff·mypy·pytest 설정
└── uv.lock                        # uv 패키지 매니저 의존성 잠금 파일
```

### 핵심 구성 요소 상세

| 경로 | 역할 및 책임 |
|---|---|
| **`AGENTS.md`** | 에이전트가 코드를 읽고 수정할 때 최우선으로 따르는 헌법 문서입니다. 금지된 파일 수정 범위, 타입 힌트 강제, 테스트 작성 기준, 안전 멈춤(`HALT`/`ESCALATED`) 조건을 정의합니다. |
| **`.ai-harness/harness.py`** | Headless Gemini CLI를 감싸는 제어 계층입니다. `inspect`(사전 검수), `code`(자율 코딩), `publish-pr`(Draft PR 및 근거 코멘트 등록) 3가지 서브커맨드를 제공하며, `503` 모델 폴백과 `429` TPM 한도 대기 재시도를 처리합니다. |
| **`.ai-harness/schemas.py`** | 에이전트 응답을 구조화된 JSON으로 강제하기 위한 Pydantic 모델입니다. 특히 `FileRationale`을 통해 AI가 수정한 파일의 특정 라인에 설계 근거를 남기도록 강제합니다. |
| **`.github/workflows/agentic-coding.yml`** | CI/CD 자동화 워크플로우입니다. PR 오픈/수정 시 `canvas-preflight`를 실행하고, `main` 머지 또는 수동 실행(`workflow_dispatch`) 시 `agentic-coding` 잡을 구동합니다. 실패 시에도 작업물을 유실하지 않도록 `always()` 조건으로 Draft PR을 생성합니다. |
| **`docs/bundle/policies/coupon.md`** | 도메인 정책의 단일 정본입니다. 에이전트는 캔버스 요구사항이 이 문서와 충돌할 경우 구현을 거부(`HALT`)해야 합니다. |
| **`docs/source/<TICKET>/canvas.md`** | 개별 티켓의 배경, 요구사항, 예외 처리, 완료 기준을 담는 입력 명세서입니다. 티켓 ID는 경로의 디렉터리 이름에서 추출되므로 `docs/source/<TICKET>/canvas.md` 경로 규칙을 지켜야 합니다. |
| **`docs/_templates/canvas-template.md`** | 새 캔버스를 작성할 때 복사해 쓰는 양식입니다. 템플릿 안의 경로(`app/domains/...` 등)는 예시이며 실제 코드 구조와 다릅니다. |
| **`CLAUDE.md`** | Claude Code로 작업할 때 참고하는 지침입니다. 팀 공통 규칙은 `AGENTS.md`가 정본이며, 이 문서는 코드 패턴·검증 명령·알려진 이슈 같은 작업 맥락을 덧붙입니다. |

---

## 4. 사전 준비 및 환경 설정

### 로컬 개발 환경
* Python 3.12+
* [`uv`](https://docs.astral.sh/uv/) 패키지 매니저
* Node.js 및 Gemini CLI (`npm install -g @google/gemini-cli`)

```powershell
# 의존성 설치 및 가상환경 동기화
uv sync

# 로컬 품질 게이트 수동 실행
uv run ruff check . --output-format=concise
uv run ruff format --check .
uv run mypy .
uv run pytest -v
```

### GitHub 저장소 필수 설정
1. **Repository Secret 등록:** `Settings → Secrets and variables → Actions`에 `GEMINI_API_KEY` 등록
2. **Actions PR 생성 권한 허용:** `Settings → Actions → General → Workflow permissions`에서 **Read and write permissions** 선택 및 **Allow GitHub Actions to create and approve pull requests** 활성화

---

## 5. 파이프라인 테스트 방법

### A. 정상 자율 구현 테스트 (End-to-End 전체 사이클)

새로운 기능(예: 쿠폰 단건 조회 API `COUP-102`)을 추가하며 사전 검수부터 원격 코딩까지 전체 흐름을 검증합니다.

1. **새 작업 브랜치 및 캔버스 작성**
   `main`에서 새 브랜치(예: `docs/coup-102`)를 생성하고 `docs/source/COUP-102/canvas.md`를 작성해 푸시한 뒤 **Pull Request**를 생성합니다.
2. **1단계: 사전 검수(`canvas-preflight`) 확인**
   PR 생성 직후 실행되는 워크플로우가 완료되면 PR 본문 아래에 **`AI 캔버스 사전 검수 결과: PASS`** 코멘트가 자동으로 등록되는지 확인합니다.
3. **캔버스 PR 머지 → 2단계: 원격 코딩(`agentic-coding`) 실행**
   사전 검수가 통과된 PR의 **Merge pull request** 버튼을 눌러 `main`에 병합하면 원격 코딩 파이프라인이 자동 시작됩니다.
4. **자동 생성된 Draft PR 및 수정 근거 검수**
   워크플로우 완료 후 **Pull requests** 탭에 생성된 `[AI Draft] COUP-102: ...` PR을 확인합니다.
   * **본문:** 변경 요약, `ruff`·`mypy`·`pytest` 통과 결과, AI 자체 판단 사항 확인
   * **Files changed 탭:** 수정된 코드 라인 옆에 달린 `**[AI 구현 근거]**` 리뷰 코멘트 확인
5. **로컬 환경 교차 검증**
   ```powershell
   git fetch origin
   git checkout ai/COUP-102-impl
   uv run pytest -v
   ```

### B. 안전 멈춤(`HALT`) 테스트 (정책 충돌 차단 검증)

AI가 정본 정책을 어기는 요구사항을 감지했을 때 임의로 코드를 작성하지 않고 작업을 차단하는지 검증합니다.

1. 새 브랜치에서 `docs/source/COUP-103/canvas.md`를 작성하되, `docs/bundle/policies/coupon.md`의 정책과 충돌하는 조건(예: *"사용 완료된 쿠폰의 상태 복구 허용"*)을 의도적으로 포함합니다.
2. PR을 생성하면 `canvas-preflight` 잡이 실패로 종료되면서 PR 코멘트에 **`status: HALT`**와 함께 정책 충돌 사유(`Blocker`)를 남기는지 확인합니다.

### C. 단축 및 로컬 테스트 (빠른 디버깅용)

| 테스트 목적 | 실행 방법 | 확인 사항 |
|---|---|---|
| **원격 코딩 단계만 즉시 재실행** | GitHub **Actions → Agentic Coding Pipeline → Run workflow** 클릭 후 `docs/source/COUP-101/canvas.md` 입력 | PR 생성·머지 과정 없이 2단계 코딩·검증·Draft PR 생성 로직만 단독 실행 |
| **로컬 사전 검수 미리보기** | `uv run python .ai-harness/harness.py inspect --canvas docs/source/COUP-101/canvas.md --dry-run` | GitHub API 호출 없이 로컬에서 캔버스 검수 결과(`PASS`/`HALT`) 즉시 출력 |
| **로컬 자율 코딩 실행** | `uv run python .ai-harness/harness.py code --canvas docs/source/COUP-101/canvas.md --report-out coding-report.json` | 로컬 작업 디렉터리에서 파일 수정 및 `pytest` 루프 동작 직접 관찰 |