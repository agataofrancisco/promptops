"""Modelos de pedido da API. Validacao de tipo na fronteira; regras de dominio no servico."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class PromptCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=120)
    task: str = Field(min_length=1, max_length=64)


class VersionCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    template: str = Field(min_length=1)
    variables: list[dict[str, Any]] = Field(default_factory=list)
    model: str = Field(min_length=1, max_length=120)
    settings: dict[str, Any] = Field(default_factory=dict)
    pii_override_reason: str | None = Field(default=None, max_length=500)


class AliasMove(BaseModel):
    model_config = ConfigDict(extra="forbid")

    version_number: int = Field(ge=1)
    expected_lock_version: int = Field(ge=0)


class RollbackRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    alias: str = Field(min_length=1, max_length=64)
    version_number: int = Field(ge=1)
    expected_lock_version: int = Field(ge=0)


class PromotionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    dataset_id: int = Field(ge=1)
    version_number: int = Field(ge=1)
    expected_lock_version: int = Field(ge=0)


class RenderRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    alias: str | None = Field(default=None, max_length=64)
    version_number: int | None = Field(default=None, ge=1)
    variables: dict[str, Any] = Field(default_factory=dict)


class DatasetCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=120)
    version: str = Field(min_length=1, max_length=32)
    task: str = Field(min_length=1, max_length=64)
    content: str = Field(min_length=1)


class ExperimentCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    kind: Literal["offline", "online"]
    prompt_id: int = Field(ge=1)
    name: str = Field(default="", max_length=120)
    # offline
    dataset_id: int | None = Field(default=None, ge=1)
    version_numbers: list[int] = Field(default_factory=list)
    allow_settings_diff: bool = False
    # online (controlo = version_control; tratamento = version_treatment)
    version_control: int | None = Field(default=None, ge=1)
    version_treatment: int | None = Field(default=None, ge=1)
    treatment_percent: float = Field(default=10.0, gt=0, lt=100)
    baseline_rate: float = Field(default=0.5, gt=0, lt=1)
    mde_abs: float = Field(default=0.05, gt=0, lt=1)


class AssignRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    user_id: str = Field(min_length=1, max_length=128)


class ExposureRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    user_id: str = Field(min_length=1, max_length=128)
    request_id: str | None = Field(default=None, max_length=128)
    idempotency_key: str | None = Field(default=None, max_length=128)
    error: bool = False
    latency_ms: float = Field(ge=0)
    cost_usd: float = Field(ge=0)
    feedback: Literal["positive", "negative"] | None = None


class ConsentRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    user_id: str = Field(min_length=1, max_length=128)
    granted: bool
