from typing import Literal

from pydantic import BaseModel, Field


class InspectResult(BaseModel):
    status: Literal["PASS", "HALT"]
    blockers: list[str] = Field(
        default_factory=list,
        description="개발 전 반드시 해결해야 할 정책 충돌·설계 누락",
    )
    warnings: list[str] = Field(
        default_factory=list,
        description="구현 시 주의할 사항",
    )


class FileRationale(BaseModel):
    path: str = Field(description="수정 또는 생성된 파일 경로")
    line: int = Field(default=1, description="코멘트를 달 주요 라인 번호")
    reason: str = Field(description="이 파일을 이렇게 구현한 설계/정책 근거")


class CodingReport(BaseModel):
    status: Literal["COMPLETED", "ESCALATED"]
    summary: str = Field(description="무엇을 왜 변경했는지 3줄 이내 요약")
    decisions_made: list[str] = Field(
        default_factory=list,
        description="AI가 자체 판단한 세부 사항",
    )
    escalations: list[str] = Field(
        default_factory=list,
        description="사람의 확인이 필요한 항목",
    )
    file_rationales: list[FileRationale] = Field(default_factory=list)
