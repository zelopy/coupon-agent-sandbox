import argparse
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

from pydantic import BaseModel, ValidationError
from schemas import CodingReport, FileRationale, InspectResult


def extract_json_str(text: str) -> str:
    """모델 응답 문자열에서 순수 JSON 객체 본문만 추출합니다."""
    cleaned = text.strip()
    match = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", cleaned, re.DOTALL)
    if match:
        return match.group(1)

    start = cleaned.find("{")
    end = cleaned.rfind("}")
    if start != -1 and end != -1 and end >= start:
        return cleaned[start : end + 1]
    return cleaned


def _invoke_gemini(
    full_prompt: str,
    model: str | None,
    allow_write: bool,
) -> subprocess.CompletedProcess[str]:
    cmd = [
        "gemini",
        "-p",
        full_prompt,
        "--output-format",
        "json",
        "--skip-trust",
    ]
    if model:
        cmd.extend(["-m", model])
    if allow_write:
        cmd.append("--yolo")

    return subprocess.run(cmd, capture_output=True, text=True, timeout=1200)


def _extract_retry_wait_seconds(error_text: str, default_wait: int = 65) -> int:
    """429 응답에서 권장 대기 시간(초)을 파싱하고 여유 버퍼(5초)를 더합니다."""
    match = re.search(r"Please retry in (\d+(?:\.\d+)?)s", error_text)
    if match:
        return int(float(match.group(1))) + 5
    return default_wait


class AgentRunError(Exception):
    """재시도 후에도 Gemini CLI 실행이 실패했을 때 발생합니다."""

    def __init__(self, returncode: int, detail: str, rate_limited: bool, retry_wait: int) -> None:
        super().__init__(f"Gemini CLI 실행 실패 (exit={returncode})")
        self.returncode = returncode
        self.detail = detail
        self.rate_limited = rate_limited
        self.retry_wait = retry_wait


def run_cli_agent(
    prompt: str,
    schema_model: type[BaseModel],
    max_turns: int = 10,
    allow_write: bool = False,
    primary_model: str | None = None,
    fallback_model: str = "gemini-3.5-flash-lite",
    max_rate_limit_retries: int = 3,
) -> str:
    """Headless Gemini CLI를 실행하고 503 과부하 및 429 TPM 한도 초과 시 자동 재시도합니다.

    503(모델 전환)과 429(대기 후 재시도)는 서로 다른 예산을 사용합니다. 503 폴백이 429 재시도
    기회를 소모하지 않도록 하기 위함입니다. 최종 실패 시 AgentRunError를 발생시킵니다.
    """
    schema_json = json.dumps(schema_model.model_json_schema(), ensure_ascii=False, indent=2)
    full_prompt = (
        f"{prompt.strip()}\n\n"
        f"[실행 제약 및 출력 형식]\n"
        f"- 최대 {max_turns}단계 이내의 도구 호출로 작업을 완료하라.\n"
        f"- 모든 작업이 끝나면 다른 부연 설명 없이 아래 JSON Schema를 "
        f"정확히 만족하는 단일 JSON 객체만 출력하라.\n"
        f"```json\n{schema_json}\n```"
    )

    current_model = primary_model
    rate_limit_retries = 0

    while True:
        res = _invoke_gemini(full_prompt, model=current_model, allow_write=allow_write)
        if res.returncode == 0:
            break

        combined_err = f"{res.stderr}\n{res.stdout}"
        is_503 = any(k in combined_err for k in ("503", "UNAVAILABLE", "high demand"))
        is_429 = any(k in combined_err for k in ("429", "Quota exceeded", "rate-limits"))
        wait_sec = _extract_retry_wait_seconds(combined_err)

        if is_503 and current_model != fallback_model:
            print(
                f"[경고] 모델 트래픽 과부하(503) -> '{fallback_model}'로 전환 재시도",
                file=sys.stderr,
            )
            current_model = fallback_model
            continue

        if is_429 and rate_limit_retries < max_rate_limit_retries:
            rate_limit_retries += 1
            print(
                f"[경고] 분당 토큰 한도(429) 도달 -> {wait_sec}초 대기 후 재시도 "
                f"({rate_limit_retries}/{max_rate_limit_retries})",
                file=sys.stderr,
            )
            time.sleep(wait_sec)
            continue

        print(f"[에이전트 실행 오류]\nSTDERR: {res.stderr}\nSTDOUT: {res.stdout}", file=sys.stderr)
        raise AgentRunError(res.returncode, combined_err, rate_limited=is_429, retry_wait=wait_sec)

    try:
        payload = json.loads(res.stdout)
        raw_response = (
            payload.get("response", res.stdout) if isinstance(payload, dict) else res.stdout
        )
    except json.JSONDecodeError:
        raw_response = res.stdout

    if not isinstance(raw_response, str):
        raw_response = json.dumps(raw_response, ensure_ascii=False)

    return extract_json_str(raw_response)


def cmd_inspect(args: argparse.Namespace) -> None:
    """1단계: AGENTS.md, docs/bundle, 실제 코드와 캔버스를 대조 검수합니다."""
    prompt = f"""
    루트의 `AGENTS.md`, `/docs/bundle` 정본 문서, 그리고 실제 Python 코드베이스를 기준으로
    `{args.canvas}` 설계 문서를 검수하라. 코드를 수정하지 말고 읽기 전용으로만 분석하라.
    - 정본 정책과 충돌하는 조건이 있는가?
    - 누락된 예외 처리, 기본값/공란 처리, 수정해야 할 기존 pytest 파일이 있는가?
    하나라도 불명확하거나 충돌하면 status를 "HALT"로 설정하고 blockers에 구체적인 질문을 작성하라.
    """
    inspect_model = os.environ.get("GEMINI_INSPECT_MODEL", "gemini-3.5-flash")
    raw = run_cli_agent(
        prompt,
        InspectResult,
        max_turns=8,
        allow_write=False,
        primary_model=inspect_model,
    )
    result = InspectResult.model_validate_json(raw)

    body = f"### AI 캔버스 사전 검수 결과: `{result.status}`\n\n"
    if result.blockers:
        body += (
            "**확인이 필요한 항목 (Blocker):**\n"
            + "\n".join(f"- {b}" for b in result.blockers)
            + "\n\n"
        )
    if result.warnings:
        body += "**구현 시 주의사항:**\n" + "\n".join(f"- {w}" for w in result.warnings) + "\n"

    if args.dry_run:
        print("\n" + "=" * 60)
        print("[DRY-RUN] PR에 등록될 사전 검수 코멘트 미리보기")
        print("=" * 60)
        print(body)
    else:
        if not args.pr_number:
            print("오류: --dry-run이 아닐 때는 --pr-number가 필수입니다.", file=sys.stderr)
            sys.exit(1)
        subprocess.run(["gh", "pr", "comment", str(args.pr_number), "--body", body], check=True)
        if result.status == "HALT":
            subprocess.run(
                ["gh", "pr", "edit", str(args.pr_number), "--add-label", "ai:needs-clarification"],
                check=True,
            )

    if result.status == "HALT":
        print("사전 검수 결과 HALT: 캔버스 보완이 필요합니다.", file=sys.stderr)
        sys.exit(1)


def cmd_code(args: argparse.Namespace) -> None:
    """2단계: 캔버스와 AGENTS.md 규칙에 따라 코드 및 단위 테스트를 구현합니다."""
    prompt = f"""
    루트의 `AGENTS.md` 규칙과 `/docs/bundle` 정본을 준수하여 `{args.canvas}`의 요구사항을 구현하라.
    1. 입력 토큰 절약을 위해 전체 저장소를 탐색하지 말고 `AGENTS.md`, `docs/bundle/policies/`,
       `app/`, `tests/`의 관련 파일만 직접 읽어 패턴을 파악하라.
    2. 구현과 pytest 단위 테스트를 작성한 뒤 아래 검증 명령어를 실행해 모두 통과시켜라:
       `uv run ruff check . --output-format=concise`
       `uv run ruff format --check .`
       `uv run mypy .`
       `uv run pytest -q --tb=short --maxfail=3`
    3. AGENTS.md의 안전 멈춤 조건에 해당하면 무리하게 진행하지 말고 status를 "ESCALATED"로 보고하라.
    4. 최종 결과는 지정된 JSON 스키마(file_rationales 포함)로 출력하라.
    """
    code_model = os.environ.get("GEMINI_CODE_MODEL", "gemini-3.5-flash")
    report_path = Path(args.report_out)

    try:
        raw = run_cli_agent(
            prompt,
            CodingReport,
            max_turns=args.max_turns,
            allow_write=True,
            primary_model=code_model,
        )
        report = CodingReport.model_validate_json(raw)
    except AgentRunError as err:
        _recover_report_or_exit(
            args.canvas,
            report_path,
            code_model,
            reason=f"Gemini CLI 실행 실패(exit={err.returncode})",
            exit_code=err.returncode,
            wait_sec=err.retry_wait if err.rate_limited else 0,
        )
        return
    except ValidationError as err:
        print(f"[에이전트 리포트 형식 오류]\n{err}", file=sys.stderr)
        _recover_report_or_exit(
            args.canvas,
            report_path,
            code_model,
            reason="완료 리포트 JSON 스키마 불일치",
            exit_code=EXIT_REPORT_RECOVERED,
            wait_sec=0,
        )
        return

    report_path.write_text(report.model_dump_json(indent=2), encoding="utf-8")

    print("\n" + "=" * 60)
    print(f"에이전트 코딩 완료 (status={report.status})")
    print(f"리포트 저장 위치: {report_path}")
    print("=" * 60)
    print(report.summary)


EXIT_REPORT_RECOVERED = 3
RECOVERY_MARK = "[리포트 복구]"
MAX_RECOVERY_DIFF_CHARS = 60_000
QUALITY_GATE_COMMANDS: list[list[str]] = [
    ["uv", "run", "ruff", "check", ".", "--output-format=concise"],
    ["uv", "run", "ruff", "format", "--check", "."],
    ["uv", "run", "mypy", "."],
    ["uv", "run", "pytest", "-q", "--tb=short", "--maxfail=3"],
]


def _run_text(cmd: list[str], check: bool = False) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", check=check
    )


def _collect_workspace_diff() -> str:
    """신규 파일을 포함한 작업 트리 변경분을 diff로 수집합니다 (.gitignore 대상 제외)."""
    _run_text(["git", "add", "--intent-to-add", "--all"], check=True)
    diff = _run_text(["git", "diff", "HEAD"], check=True).stdout
    if len(diff) > MAX_RECOVERY_DIFF_CHARS:
        diff = diff[:MAX_RECOVERY_DIFF_CHARS] + "\n... (diff가 길어 이후 생략됨)\n"
    return diff


def _summarize_quality_gate() -> str:
    lines = []
    for cmd in QUALITY_GATE_COMMANDS:
        res = _run_text(cmd)
        tail = (res.stdout + res.stderr).strip().splitlines()[-3:]
        verdict = "PASS" if res.returncode == 0 else "FAIL"
        lines.append(f"- `{' '.join(cmd)}` -> {verdict}: {' / '.join(tail)}")
    return "\n".join(lines)


def _recover_report_or_exit(
    canvas: str,
    report_path: Path,
    model: str,
    reason: str,
    exit_code: int,
    wait_sec: int,
) -> None:
    """에이전트가 완료 리포트 없이 끝났을 때 작업 트리 diff로 리포트를 사후 작성합니다.

    변경분이 없거나 복구에 실패하면 리포트 없이 종료해 워크플로우의 대체 리포트에 맡깁니다.
    복구에 성공해도 에이전트 자체 검증이 끝나지 않았으므로 0이 아닌 코드로 종료합니다.
    """
    exit_code = exit_code or EXIT_REPORT_RECOVERED
    diff = _collect_workspace_diff()
    if not diff.strip():
        print("[리포트 복구 생략] 작업 트리 변경분이 없습니다.", file=sys.stderr)
        sys.exit(exit_code)

    if wait_sec > 0:
        print(f"[리포트 복구] 토큰 한도 회복을 위해 {wait_sec}초 대기", file=sys.stderr)
        time.sleep(wait_sec)

    canvas_text = Path(canvas).read_text(encoding="utf-8")
    prompt = f"""
    코딩 에이전트가 `{canvas}` 구현 도중 완료 리포트를 출력하기 전에 중단되었다 (사유: {reason}).
    파일을 읽거나 수정하거나 명령을 실행하지 말고, 도구 호출 없이 아래 정보만으로 리포트를 작성하라.
    - 캔버스의 R(요구사항)·S(구조)·O(테스트 계획) 대비 구현된 것과 남은 것을 summary,
      decisions_made, escalations에 구체적으로 기록하라.
    - 캔버스 항목이 모두 구현되었고 품질 게이트가 모두 PASS인 경우에만 status를 "COMPLETED",
      그 외에는 "ESCALATED"로 설정하라.
    - file_rationales의 line은 diff hunk의 변경 후(+) 기준 라인 번호 중 핵심 라인으로 지정하라.

    [캔버스 원문]
    {canvas_text}

    [품질 게이트 결과 (하네스가 직접 실행)]
    {_summarize_quality_gate()}

    [작업 트리 diff (git diff HEAD)]
    ```diff
    {diff}
    ```
    """
    try:
        raw = run_cli_agent(
            prompt,
            CodingReport,
            max_turns=1,
            allow_write=False,
            primary_model=model,
            max_rate_limit_retries=1,
        )
        report = CodingReport.model_validate_json(raw)
    except (AgentRunError, ValidationError) as err:
        print(f"[리포트 복구 실패] {err}", file=sys.stderr)
        sys.exit(exit_code)

    report.summary = f"{RECOVERY_MARK} {report.summary}"
    report.escalations.insert(
        0,
        f"에이전트가 완료 리포트 전에 중단되어({reason}) 작업 트리 diff와 품질 게이트 결과로 "
        "리포트를 사후 작성했습니다. 에이전트의 자체 검증 루프가 끝까지 수행되지 않았으므로 "
        "구현 범위와 근거를 직접 확인해 주세요.",
    )
    report_path.write_text(report.model_dump_json(indent=2), encoding="utf-8")

    print("\n" + "=" * 60)
    print(f"{RECOVERY_MARK} 리포트 사후 작성 완료 (status={report.status})")
    print(f"리포트 저장 위치: {report_path}")
    print("=" * 60)
    print(report.summary)
    sys.exit(exit_code)


def cmd_publish_pr(args: argparse.Namespace) -> None:
    """3단계: Draft PR 생성 및 변경 파일별 수정 근거(Rationale) 코멘트를 등록합니다."""
    data = CodingReport.model_validate_json(Path(args.report).read_text(encoding="utf-8"))
    badge = "PASS" if args.checks_passed == "true" else "FAIL (확인 필요)"

    pr_body = f"""## 변경 요약 ({args.ticket})
{data.summary}

## CI 품질 게이트 (`ruff` / `mypy` / `pytest`)
- 결과: **{badge}**
- 에이전트 상태: `{data.status}`

## AI 자체 판단 사항
{chr(10).join(f"- {d}" for d in data.decisions_made) or "- 없음"}

## 리뷰어 확인 요청 (Escalations)
{chr(10).join(f"- {e}" for e in data.escalations) or "- 없음"}
"""
    if args.dry_run:
        print("\n" + "=" * 60)
        print("[DRY-RUN] 생성될 Draft PR 미리보기")
        print("=" * 60)
        print(pr_body)
        print("\n[파일별 수정 근거 코멘트]")
        for item in data.file_rationales:
            print(f"- {item.path}:{item.line} -> {item.reason}")
        return

    res = subprocess.run(
        [
            "gh",
            "pr",
            "create",
            "--draft",
            "--base",
            "main",
            "--head",
            args.branch,
            "--title",
            f"[AI Draft] {args.ticket}: {data.summary.splitlines()[0][:50]}",
            "--body",
            pr_body,
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    pr_number = res.stdout.strip().rstrip("/").split("/")[-1]
    post_rationale_comments(pr_number, data.file_rationales)


def _get_pr_head_sha(pr_number: str) -> str:
    """리뷰 코멘트 API에 필요한 PR head 커밋 SHA를 조회합니다."""
    res = subprocess.run(
        ["gh", "pr", "view", pr_number, "--json", "headRefOid", "--jq", ".headRefOid"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=True,
    )
    return res.stdout.strip()


def post_rationale_comments(pr_number: str, rationales: list[FileRationale]) -> None:
    """파일별 수정 근거를 PR 리뷰 코멘트로 등록합니다.

    지정 라인이 diff 범위 밖이면 GitHub가 422를 반환하므로 파일 단위 코멘트로 대체하고,
    그래도 실패하면 job을 중단하지 않고 경고만 남깁니다.
    """
    if not rationales:
        return

    commit_id = _get_pr_head_sha(pr_number)
    endpoint = f"repos/{{owner}}/{{repo}}/pulls/{pr_number}/comments"
    posted = 0

    for item in rationales:
        base_fields = [
            "-f",
            f"body=**[AI 구현 근거]** {item.reason}",
            "-f",
            f"commit_id={commit_id}",
            "-f",
            f"path={item.path}",
        ]
        attempts = [
            ["-F", f"line={item.line}", "-f", "side=RIGHT"],
            ["-f", "subject_type=file"],
        ]
        last_err = ""
        for extra in attempts:
            res = subprocess.run(
                ["gh", "api", endpoint, *base_fields, *extra],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                check=False,
            )
            if res.returncode == 0:
                posted += 1
                break
            err_lines = (res.stderr or res.stdout).strip().splitlines()
            last_err = err_lines[-1] if err_lines else ""
        else:
            print(
                f"[경고] 근거 코멘트 등록 실패: {item.path}:{item.line} -> {last_err}",
                file=sys.stderr,
            )

    print(f"근거 코멘트 등록: {posted}/{len(rationales)}건")


def main() -> None:
    parser = argparse.ArgumentParser(description="Agentic Coding CI/Local Harness (Gemini CLI)")
    subparsers = parser.add_subparsers(dest="command", required=True)

    p_inspect = subparsers.add_parser("inspect")
    p_inspect.add_argument("--canvas", required=True)
    p_inspect.add_argument("--pr-number", type=int, default=None)
    p_inspect.add_argument("--dry-run", action="store_true")
    p_inspect.set_defaults(func=cmd_inspect)

    p_code = subparsers.add_parser("code")
    p_code.add_argument("--canvas", required=True)
    p_code.add_argument("--max-turns", type=int, default=35)
    p_code.add_argument("--report-out", default="/tmp/coding-report.json")
    p_code.set_defaults(func=cmd_code)

    p_pub = subparsers.add_parser("publish-pr")
    p_pub.add_argument("--ticket", required=True)
    p_pub.add_argument("--branch", required=True)
    p_pub.add_argument("--report", required=True)
    p_pub.add_argument("--checks-passed", default="true")
    p_pub.add_argument("--dry-run", action="store_true")
    p_pub.set_defaults(func=cmd_publish_pr)

    args = parser.parse_args()
    try:
        args.func(args)
    except AgentRunError as err:
        sys.exit(err.returncode or 1)


if __name__ == "__main__":
    main()
