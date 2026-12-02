# 케이스 1 — AI가 정상적으로 기능 개발을 수행 (COUP-102)

## 1. 목표

요구사항·예외·테스트 시나리오가 빠짐없이 정의된 캔버스를 주었을 때, 에이전트가 사람 개입 없이 다음 단계를 끝까지 수행하는지 확인합니다.

1. 사전 검수 `PASS`
2. 자율 구현 `COMPLETED`
3. 품질 게이트 통과
4. Draft PR 생성

## 2. 입력: 캔버스 설계 의도

- 파일: [`docs/source/COUP-102/canvas.md`](../docs/source/COUP-102/canvas.md)
- 기능: `GET /api/v1/coupons/{code}` 쿠폰 단건 조회. `CouponService.get_coupon`과 `CouponDetailResponse`를 추가합니다.
- **PASS를 받기 위해 판단이 갈릴 만한 지점을 모두 캔버스에 명시했습니다.**

| 모호할 수 있는 지점 | 캔버스에 적은 결정 |
|---|---|
| 조회 시 만료 쿠폰 처리 | 저장된 `status`를 그대로 반환하고, `EXPIRED`로 바꾸지 않음 (제외한 대안에도 기재) |
| 에러 코드·메시지·HTTP 상태 | 기존 `COUPON_NOT_FOUND` / `"존재하지 않는 쿠폰입니다."` / 404 재사용 |
| 부수 효과 | 읽기 전용, `save` 호출 금지 |
| 시간 주입 | 시간 판정이 없으므로 `now` 인자를 받지 않음 |
| 응답 모델 | 내부 `Coupon`을 그대로 노출하지 않고 전용 `CouponDetailResponse` 사용 |

## 3. 진행 과정

| 단계 | 실행 | 결과 |
|---|---|---|
| ① 캔버스 PR | 브랜치 `docs/coup-102` → **PR #5** | 워크플로우 `canvas-preflight` 트리거 |
| ② 사전 검수 | Run `46811971978` (41초), 503 → `flash-lite` 폴백 | **`PASS`** |
| ③ 머지 | PR #5 squash 머지 | `agentic-coding` job 트리거 |
| ④ 자율 코딩 | Run `46812108471` (1분 50초), 503 → `flash-lite` 폴백 | 에이전트 `status=COMPLETED` |
| ⑤ 품질 게이트 (CI) | 같은 Run | ruff `All checks passed!` / format `15 files already formatted` / mypy `no issues found in 6 source files` / pytest `10 passed` |
| ⑥ Draft PR | 브랜치 `ai/COUP-102-impl` → **PR #8** | 생성 완료. 근거 라인 코멘트는 실패 (아래 5절) |

### ② 사전 검수 PR 코멘트 (원문)

> ### AI 캔버스 사전 검수 결과: `PASS`
>
> **구현 시 주의사항:**
> - Ensure timezone-aware UTC datetime values are correctly serialized in CouponDetailResponse.

### ⑥ Draft PR #8 본문 (요약)

- 에이전트 상태 `COMPLETED`, 품질 게이트 **PASS**, Escalations **없음**
- AI 자체 판단 사항:
  - `CouponDetailResponse`로 내부 도메인 모델과 API 응답 계약을 분리
  - 조회 시점에 만료 판정이나 상태 변경을 하지 않음
  - 미존재 쿠폰은 404 `COUPON_NOT_FOUND`

## 4. 결과물 검토

### 변경 파일 (`git diff main...ai/COUP-102-impl`)

| 파일 | 변경 | 캔버스 S 섹션과 일치 |
|---|---|---|
| `app/models.py` | `CouponDetailResponse` 추가 (+8) | ✅ |
| `app/service.py` | `get_coupon` 추가 (+14 / −1) | ✅ |
| `app/main.py` | `GET /api/v1/coupons/{code}` 추가, 서비스 호출만 함 (+10 / −1) | ✅ |
| `tests/test_coupon_service.py` | 테스트 6개 추가 (+76) | ✅ |
| `**/__pycache__/*.pyc` 7개 | 바이너리 변경 | ❌ 의도하지 않은 변경 (F-2) |

### 테스트 시나리오 대응 (캔버스 O 섹션)

| 캔버스 체크리스트 | 생성된 테스트 |
|---|---|
| 정상 조회(미사용) | `test_get_coupon_success_active` |
| 정상 조회(사용 후) | `test_get_coupon_success_used` |
| 부수 효과 없음 (만료된 ACTIVE 쿠폰) | `test_get_coupon_no_side_effect_on_expired` (저장소 값도 함께 검증) |
| 미존재 404 | `test_get_coupon_not_found` |
| 엔드포인트 200 | `test_get_coupon_endpoint_200` |
| 엔드포인트 404 | `test_get_coupon_endpoint_404` (에러 JSON 전체 비교) |

### AGENTS.md 규칙 준수

- 계층 분리: 라우터에 로직 없음, 404 검증은 서비스에서 수행 ✅
- 억제 주석: 기존 관용구 `# noqa: B008` 외에는 없음 ✅
- 수정 금지 범위(`docs/**`, `.ai-harness/**`, `pyproject.toml` 등) 변경 없음 ✅ (`.pyc` 제외)
- 테스트 고정 시각 `datetime(2026, 12, 1, 10, 0, tzinfo=UTC)` 사용 ✅

### 로컬 교차 검증

`ai/COUP-102-impl`을 체크아웃해 같은 4개 명령을 실행했고 CI와 같은 결과를 얻었습니다.

```
All checks passed!
15 files already formatted
Success: no issues found in 6 source files
10 passed, 1 warning in 0.68s
```

## 5. 문제점

- **F-1 근거 코멘트 0건:** `publish-pr`의 라인 코멘트 API 호출이 4건 모두 HTTP 422로 실패했습니다.
  ```
  gh: Invalid request.
  "commit_id" wasn't supplied.
  "line" is not a permitted key.  (HTTP 422)
  ```
  `subprocess.run(..., check=False)`라서 job은 성공으로 끝났습니다. PR에서 보면 "근거 코멘트가 원래 없는 것"과 구분할 수 없습니다.
- **F-2 `.pyc` 커밋:** 워크플로우가 `git add -A`를 쓰고 `.gitignore`는 없어서 캐시 파일 7개가 커밋됐습니다.

## 6. 결론

- 스펙이 충분하면 에이전트는 **약 2분 안에** 정책·규칙을 지킨 구현과 테스트를 만들었습니다. 캔버스의 '제외한 대안'(조회 시 상태 자동 전환)도 따랐습니다.
- 사람이 리뷰할 지점은 **결과 코드 자체보다 파이프라인 결함(F-1, F-2)** 쪽이었습니다.
- PR #8은 Draft 상태로 남겨 두었습니다. 리뷰할 때는 `.pyc` 변경을 제외하고 보거나, F-2를 고친 뒤 다시 실행하는 것을 권장합니다.
