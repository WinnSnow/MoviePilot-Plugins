"""V3 Vue endpoints return typed payloads directly, without a second data envelope."""

from typing import Any

from pydantic import BaseModel


class ActionResult(BaseModel):
    success: bool
    message: str
    id: int | None = None


class SourceResult(BaseModel):
    host: str
    ip: str
    ip_masked: str
    error: str


class DiagnosticResult(BaseModel):
    success: bool
    message: str
    ip: str | None = None
    ip_masked: str | None = None
    results: list[SourceResult] | None = None


class VerificationStatus(BaseModel):
    nonce: str
    remaining: int
    expires: int


class LoginStatus(BaseModel):
    state: str
    label: str
    valid: bool
    active: bool
    message: str
    batch: int | None = None
    created: int | None = None
    expires: int | None = None
    image: str | None = None
    verification: VerificationStatus | None = None


class StatusResult(BaseModel):
    # A stopped instance returns only enabled, events and error.
    enabled: bool
    events: dict[str, str]
    error: str | None = None
    login: LoginStatus | None = None
    corp_id: str | None = None
    corp_name: str | None = None
    cookie_source: str | None = None
    catalog: list[dict[str, Any]] | None = None
    apps: dict[str, dict[str, Any]] | None = None
    ip: str | None = None
    ip_masked: str | None = None
    previous_ip: str | None = None
    ip_progress: str | None = None
    ip_result: dict[str, Any] | None = None
    agent_ids: list[str] | None = None
    pending: list[str] | None = None
    history: list[dict[str, Any]] | None = None
    times: dict[str, int] | None = None
    health: dict[str, str] | None = None
    paused: bool | None = None
    server_time: float | None = None
    scheduler: dict[str, Any] | None = None
    cloud_configured: bool | None = None
    cloud_enabled: bool | None = None
    push_enabled: bool | None = None
    wechat_configured: bool | None = None
    wechat_issue: str | None = None
    poll_seconds: int | None = None
    last_action: dict[str, Any] | None = None
