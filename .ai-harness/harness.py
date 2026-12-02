import json
import subprocess
import sys
from pathlib import Path
import typer
from schemas import CodingReport, InspectResult

app = typer.Typer()


def run_cli_agent(prompt: str, schema_model: type, max_turns: int = 10) -> str:
    """Headless CLI 에이전트를 실행하고 JSON Schema에 맞춘 결과를 반환합니다."""
    cmd = [
        "claude",
        "-p",
        prompt,
        "--output-format",
        "json",
        "--json-schema",
        json.dumps(schema_model.model_json_schema()),
        "--max-turns",
        str(max_turns),
    ]
    res = subprocess.run(cmd, capture_output=True, text=True, check=True)
    payload = json.loads(res.stdout)
    # CLI 래퍼 응답 구조에서 structured_output 추출
    return json.dumps(payload.get("structured_output", payload))


@app.command()
def inspect(canvas: Path, pr_number: int) -> None:
    """1단계: AGENTS.md, docs/bundle, 실제 코드와 캔버스를 대조 검수합니다."""
    prompt = f"""
    루트의 `AGENTS.md`와 `/docs/bundle` 정본 문서, 그리고 실제 Python 코드베이스를 기준으로
    `{canvas}` 설계 문서를 검수하라. 코드를 수정하지 말고 읽기 전용으로만 분석하라.
    - 기획/정본 정책과 충돌하는 조건이 있는가?
    - 누락된 예외 처리, 기본값/공란 처리, 수정해야 할 기존 pytest 파일이 있는가?
    하나라도 불명확하면 status를 "HALT"로 설정하고 blockers에 구체적인 질문을 작성하라.
    """
    raw = run_cli_agent(prompt, InspectResult, max_turns=8)
    result = InspectResult.model_validate_json(raw)

    body = f"### AI 캔버스 사전 검수 결과: `{result.status}`\n\n"
    if result.blockers:
        body += "**확인이 필요한 항목 (Blocker):**\n" + "\n".join(f"- {b}" for b in result.blockers) + "\n\n"
    if result.warnings:
        body += "**구현 시 주의사항:**\n" + "\n".join(f"- {w}" for w in result.warnings)

    subprocess.run(["gh", "pr", "comment", str(pr_number), "--body", body], check=True)

    if result.status == "HALT":
        subprocess.run(["gh", "pr", "edit", str(pr_number), "--add-label", "ai:needs-clarification"], check=True)
        sys.exit(1)


@app.command()
def code(canvas: Path, max_turns: int = 35, report_out: Path = Path("coding-report.json")) -> None:
    """2단계: 캔버스와 AGENTS.md 규칙에 따라 코드 및 단위 테스트를 구현합니다."""
    prompt = f"""
    루트의 `AGENTS.md` 규칙과 `/docs/bundle` 정본을 준수하여 `{canvas}`의 요구사항을 구현하라.
    1. 기존 코드 패턴을 먼저 파악한 뒤 구현과 pytest 단위 테스트를 작성하라.
    2. 작업 완료 전 `ruff check .`, `ruff format --check .`, `mypy .`, `pytest -q`를 직접 실행해 모두 통과시켜라.
    3. AGENTS.md의 안전 멈춤 조건에 해당하면 무리하게 진행하지 말고 status를 "ESCALATED"로 보고하라.
    4. 최종 결과는 지정된 JSON 스키마(file_rationales 포함)로 출력하라.
    """
    raw = run_cli_agent(prompt, CodingReport, max_turns=max_turns)
    report_out.write_text(raw, encoding="utf-8")


@app.command()
def publish_pr(ticket: str, branch: str, report: Path, checks_passed: bool) -> None:
    """3단계: Draft PR 생성 및 변경 파일별 수정 근거(Rationale) 리뷰 코멘트를 등록합니다."""
    data = CodingReport.model_validate_json(report.read_text(encoding="utf-8"))
    badge = "PASS" if checks_passed else "FAIL (확인 필요)"

    pr_body = f"""## 변경 요약 ({ticket})
{data.summary}

## CI 품질 게이트 (`ruff` / `mypy` / `pytest`)
- 결과: **{badge}**
- 에이전트 상태: `{data.status}`

## AI 자체 판단 사항
{chr(10).join(f"- {d}" for d in data.decisions_made) or "- 없음"}

## 리뷰어 확인 요청 (Escalations)
{chr(10).join(f"- {e}" for e in data.escalations) or "- 없음"}
"""
    res = subprocess.run(
        [
            "gh", "pr", "create", "--draft",
            "--base", "main", "--head", branch,
            "--title", f"[AI Draft] {ticket}: {data.summary.splitlines()[0][:50]}",
            "--body", pr_body,
        ],
        capture_output=True, text=True, check=True,
    )
    pr_url = res.stdout.strip()
    pr_number = pr_url.rstrip("/").split("/")[-1]

    # 파일별 수정 근거를 PR 리뷰 코멘트로 부착
    for item in data.file_rationales:
        subprocess.run(
            [
                "gh", "api", f"repos/{{owner}}/{{repo}}/pulls/{pr_number}/comments",
                "-f", f"body=**[AI 구현 근거]** {item.reason}",
                "-f", f"path={item.path}",
                "-F", f"line={item.line}",
                "-f", "side=RIGHT",
            ],
            check=False,  # 라인 번호 오차로 일부 코멘트가 실패해도 전체 PR 생성은 유지
        )


if __name__ == "__main__":
    app()