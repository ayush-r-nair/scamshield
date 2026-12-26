from typing import Literal
from uuid import UUID
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator
from backend.app.engines.evidence import link
from backend.app.engines.scan import Report

class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

class Message(Input):
    text: str = Field(min_length=1, max_length=10000, examples=["Never share your OTP."])

    @field_validator("text")
    @classmethod
    def nonempty(cls, value: str):
        if not value.strip():
            raise ValueError("Empty message")
        return value

class Email(Input):
    subject: str = Field(default="", max_length=1000, examples=["Meeting"])
    body: str = Field(default="", max_length=100000, examples=["The meeting starts at noon."])
    sender: str | None = Field(default=None, max_length=320, examples=["team@example.org"])

    @model_validator(mode="after")
    def check_content(self):
        if not (self.subject.strip() or self.body.strip()) or len(self.subject) + len(self.body) > 100000:
            raise ValueError("Invalid email content")
        return self

class URL(Input):
    url: str = Field(min_length=1, max_length=8192, examples=["https://example.org/products"])

    @field_validator("url")
    @classmethod
    def offline_check(cls, value: str):
        if link(value).error:
            raise ValueError("Invalid web address")
        return value

class ScanResponse(BaseModel):
    request_id: UUID
    input_type: Literal["message", "email", "url", "screenshot"]
    status: Literal["complete", "partial", "insufficient"]
    processing_ms: float
    report: Report
    limitations: list[str]

class Error(BaseModel):
    request_id: UUID
    error: str
