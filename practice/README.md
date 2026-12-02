# 에이전틱 코딩 파이프라인 실습 결과 (2026-12-02)

`명세(canvas) → AI 사전 검수 → AI 자율 코딩 → 품질 게이트 → Draft PR` 파이프라인을 실제 GitHub Actions에서 세 가지 시나리오로 실행하고 결과를 기록했습니다.

| # | 시나리오 | 티켓 | 기대 결과 | 실제 결과 | 문서 |
|---|---|---|---|---|---|
| 1 | AI가 정상적으로 기능 개발 | COUP-102 쿠폰 단건 조회 | PASS → 구현 → Draft PR | ✅ PASS → `COMPLETED` → 품질 게이트 PASS → Draft PR #8 | [case-1-normal-development.md](case-1-normal-development.md) |
| 2 | 지침(정본 정책) 위반으로 개발 실패 | COUP-103 만료 쿠폰 유예 기간 | HALT (정책 충돌) | ✅ HALT, 정책 충돌 Blocker 1건, 코딩 미실행 | [case-2-policy-violation-halt.md](case-2-policy-violation-halt.md) |
| 3 | 지침 정보 부족으로 개발자 검토 요청 | COUP-104 정률 할인 쿠폰 | HALT (스펙 미정의 질문) | ✅ HALT, 질문 Blocker 2건 + 라벨 `ai:needs-clarification` | [case-3-missing-spec-clarification.md](case-3-missing-spec-clarification.md) |

## 실습 환경

- 저장소: `zelopy/coupon-agent-sandbox`, 워크플로우 `Agentic Coding Pipeline` (`.github/workflows/agentic-coding.yml`)
- 에이전트: Gemini CLI. `harness.py` 기본 모델은 `gemini-3.5-flash`, 503일 때 `gemini-3.5-flash-lite`로 폴백
- 판정 기준 문서: `AGENTS.md`(5항 안전 멈춤 기준), `docs/bundle/policies/coupon.md`(정본)

### 사전 준비 (PR #4)

실습 전 원격 `main`의 `AGENTS.md`에는 **안전 멈춤 기준(5항)과 수정 금지 범위(3항)가 없었습니다.** 로컬의 커밋되지 않은 변경에만 있었습니다. CI 에이전트는 원격 저장소의 `AGENTS.md`를 읽으므로, 이 상태로 실습하면 케이스 2·3의 판정 근거가 없습니다. 그래서 아래 준비를 먼저 했습니다.

1. PR #4(`docs: add agent safety-stop rules, CLAUDE.md and README`)로 `AGENTS.md`·`CLAUDE.md`·`README.md`를 `main`에 반영
2. 하네스가 HALT일 때 붙이는 라벨 `ai:needs-clarification` 생성. 라벨이 없으면 `gh pr edit --add-label`이 실패합니다.

## 실행 타임라인 (UTC)

| 시각 | 이벤트 | Run ID |
|---|---|---|
| 04:42 | PR #4 머지 (AGENTS.md 등 반영) | – |
| 04:44:05 → 04:44:46 | 케이스 1 `canvas-preflight` → **PASS** | 46811971978 |
| 04:45 | PR #5 머지 → `agentic-coding` 트리거 | – |
| 04:45:13 → 04:47:03 | 케이스 1 `agentic-coding` → **COMPLETED**, Draft PR #8 | 46812108471 |
| 04:45:27 → 04:46:22 | 케이스 2 `canvas-preflight` → **HALT** | 46812138548 |
| 04:45:31 → 04:46:23 | 케이스 3 `canvas-preflight` → **HALT** | 46812147053 |

## 실습 중 발견한 사항

조치 결과는 아래 [후속 조치 및 검증](#후속-조치-및-검증) 절에 정리했습니다.

| # | 구분 | 내용 | 영향 | 제안 |
|---|---|---|---|---|
| F-1 | 하네스 버그 | `publish-pr`가 파일별 근거 코멘트를 등록할 때 `gh api .../pulls/{n}/comments`에 `commit_id`를 넘기지 않아 **HTTP 422**로 모두 실패합니다. `check=False`라서 job은 성공으로 끝납니다. | Draft PR #8에 `[AI 구현 근거]` 라인 코멘트가 0건 (README가 소개하는 핵심 기능이 동작하지 않음) | `gh pr view --json headRefOid`로 head SHA를 구해 `-f commit_id=<sha>` 추가, 실패 시 경고 로그 출력 |
| F-2 | 저장소 위생 | `.gitignore`가 없고 워크플로우가 `git add -A`를 실행해서, AI 커밋에 `__pycache__/*.pyc` 7개가 섞였습니다. | 리뷰 diff 오염, 바이너리 충돌 가능성 | `.gitignore` 추가 + 기존 `.pyc` 추적 해제 (`git rm -r --cached`) |
| F-3 | 모델 가용성 | 4번의 Gemini 호출 **모두** 503으로 `gemini-3.5-flash-lite`로 폴백했습니다. | 이번 판정은 모두 경량 모델 결과입니다. 기본 모델에서는 결과가 다를 수 있습니다. | 재현성이 중요하면 한가한 시간대에 다시 실행하거나, 폴백 여부를 PR 코멘트에 표시 |
| F-4 | 검출 누락 | 케이스 3에서 의도적으로 빠뜨린 4개 공백 중 **'정률 쿠폰의 최소 주문 금액 조건'** 은 질문하지 않았습니다. | 사전 검수만으로 모든 공백을 잡을 수 있다고 기대하면 안 됩니다. | 캔버스 템플릿에 "정본 각 조항이 이 기능에 어떻게 적용되는가" 체크리스트 추가 |

## 후속 조치 및 검증

### 진행 경과 (UTC)

| 시각 | 이벤트 |
|---|---|
| 04:58 | PR #10 생성: F-1(근거 코멘트 `commit_id`)·F-2(`.gitignore`) 수정 |
| 05:15 | 실습용 HALT 캔버스 #6·#7 Close |
| 05:16 | PR #3(COUP-101 AI 구현) 머지. #8은 같은 파일에 코드를 추가해서 충돌 → 05:20 Close |
| 05:19 | PR #10 머지 (`main` 위로 리베이스, #3이 추가한 하네스 `.pyc`까지 제거) |
| 05:20 → 05:23 | COUP-102 재실행 (run #15). 에이전트 실패, 대체 리포트로 Draft PR #11 생성 |
| 06:28 → 06:34 | PR #12 생성·머지: 재시도 예산 분리 + 완료 리포트 사후 복구 (F-5). #11 Close |
| 06:35 → 06:38 | COUP-102 재실행 (run `46825782087`). **job 전체 성공**, Draft PR #13 |

### 추가 발견: F-5 재시도 예산 공유로 인한 실패

run #15는 "429 → 503(→ `flash-lite`) → 429" 순서로 재시도 3회를 모두 쓰고 종료했습니다. 원인은 Gemini 무료 등급의 분당 입력 토큰 한도(250,000)입니다. 그런데 **코드는 완성되어 있었고**(품질 게이트 통과, pytest 16 passed) 완료 리포트 JSON만 출력하지 못한 상태였습니다. 리뷰어가 받은 PR #11에는 "에이전트 실행 중단"이라는 고정 문구만 있었습니다. 이전 실패 사례인 PR #2(01:45)도 같은 패턴이었습니다. 코딩 실행 4회 중 2회가 이렇게 끝났습니다.

### 조치 결과

| # | 조치 | 검증 (run `46825782087`, Draft PR #13) |
|---|---|---|
| F-1 | PR #10: `commit_id` 전달. diff 밖 라인이면 파일 단위 코멘트로 대체하고, 실패하면 경고 후 계속 진행 | ✅ `근거 코멘트 등록: 4/4건` (라인 3건, 파일 단위 대체 1건) |
| F-2 | PR #10: `.gitignore` 추가, 추적 중인 `.pyc` 7개 제거 | ✅ AI 커밋이 코드 파일 4개만 포함 (`.pyc` 없음) |
| F-3 | 미조치. 하네스로 해결할 수 없음 (요금제·서비스 상태 문제) | 이번 실행에서도 503 → `flash-lite` 폴백 발생 |
| F-4 | 미조치. 캔버스 템플릿 개선 과제로 남김 | – |
| F-5 | PR #12: 503 폴백(1회)과 429 재시도(최대 3회) 예산 분리. 리포트 없이 종료하면 `git diff` + 품질 게이트 결과로 리포트 사후 작성 | ✅ 503 → `flash-lite` → 429(13초 대기) → 429(49초 대기) → **4번째 호출에서 `COMPLETED`**. 이전 하네스라면 3번째에서 종료했을 순서. 리포트 복구 경로는 이번에 사용되지 않음 (시뮬레이션 13/13으로만 검증) |

### Draft PR #13 리뷰 메모

- 구현 범위는 캔버스 S·O 섹션과 일치합니다. 로컬 교차 검증 결과 ruff·format·mypy 통과, pytest 16 passed입니다.
- 지적 사항: `test_get_coupon_endpoint_404`가 `dependency_overrides`로 서비스를 교체하지 않고 `main.py`의 전역 `_repo`를 그대로 씁니다. 지금은 통과하지만 테스트 간 격리가 안 되고, 프로젝트 컨벤션과도 다릅니다.

### 남은 과제

- Gemini 유료 요금제 전환 (F-3, F-5의 근본 원인)
- 캔버스 템플릿에 "정본 조항 적용 체크리스트" 추가 (F-4)
- 구현 단계 `ESCALATED` 경로 실습 (아직 미실행)
