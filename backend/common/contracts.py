from datetime import datetime, timezone
from typing import Literal
from uuid import UUID, uuid4

from pydantic import BaseModel, ConfigDict, Field, PrivateAttr, field_validator, model_validator


class WatermarkSettings(BaseModel):
    model_config = ConfigDict(extra="forbid")
    kind: Literal['text', 'image', 'image_text'] = 'text'
    image_document_id: str | None = Field(default=None, pattern=r'^[0-9a-fA-F-]{36}$')
    image_width: int = Field(default=160, ge=24, le=400)
    image_aspect_ratio: float = Field(default=1, ge=.01, le=100, allow_inf_nan=False)
    _asset_bytes: bytes | None = PrivateAttr(default=None)
    text: str = Field(default="DRAFT", min_length=1, max_length=60)
    color: str = Field(default="#64746c", pattern=r"^#[0-9a-fA-F]{6}$")
    opacity: float = Field(default=0.2, ge=0, le=1)
    font_size: int = Field(default=60, ge=12, le=120)
    rotation: int = Field(default=45, ge=-90, le=90)
    position: Literal["center", "top", "bottom", "left", "right", "custom"] = "center"
    position_x: float = Field(default=50, ge=0, le=100, allow_inf_nan=False)
    position_y: float = Field(default=50, ge=0, le=100, allow_inf_nan=False)
    layer: Literal["front", "behind", "protect_text", "protect_image", "protect_background", "under_content", "under_image"] = "front"
    page_scope: Literal["all", "current", "selected"] = "all"
    pages: list[int] = Field(default_factory=list, max_length=50)
    template_id: Literal["draft", "confidential", "sample", "copyright", "personalized", "custom"] = "draft"
    schema_version: Literal[1, 2] = 1

    @model_validator(mode="after")
    def valid_pages(self):
        if self.kind != 'text' and not self.image_document_id:
            raise ValueError('Upload a logo or image for this template.')
        if self.kind != 'text' and self.layer not in ('front', 'behind', 'under_content', 'under_image'):
            raise ValueError('Image templates require a supported content layer.')
        if any(page < 1 or page > 50 for page in self.pages) or len(set(self.pages)) != len(self.pages):
            raise ValueError("Page numbers must be unique and between 1 and 50.")
        if self.page_scope == "all" and self.pages:
            raise ValueError("All pages must not include an explicit page selection.")
        if self.page_scope == "current" and len(self.pages) != 1:
            raise ValueError("Choose exactly one page for current-page mode.")
        if self.page_scope == "selected" and not self.pages:
            raise ValueError("Select at least one page.")
        return self

    @field_validator("text")
    @classmethod
    def supported_text(cls, value: str) -> str:
        value = value.strip()
        if not value or any(ord(character) < 32 or ord(character) > 126 for character in value):
            raise ValueError("Use printable English letters, numbers, and symbols in this first release.")
        return value


class RemovalSettings(BaseModel):
    model_config = ConfigDict(extra="forbid")
    candidate_ids: list[str] = Field(min_length=1, max_length=500)

    @field_validator("candidate_ids")
    @classmethod
    def valid_ids(cls, values):
        import re
        if len(set(values)) != len(values) or any(not re.fullmatch(r"[a-f0-9]{64}", value) for value in values):
            raise ValueError("Select distinct supported watermark candidates.")
        return values


class AnalysisSettings(BaseModel):
    model_config = ConfigDict(extra="forbid")


class BackgroundSettings(BaseModel):
    model_config = ConfigDict(extra="forbid")
    page: int = Field(default=1, ge=1, le=50)


class JobRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    document_id: UUID
    request_id: UUID
    operation: Literal["add", "analyze", "remove", "prepare_image", "prepare_background", "prepare_layers", "prepare_image_layers"] = "add"
    settings: WatermarkSettings | RemovalSettings | AnalysisSettings | BackgroundSettings

    @model_validator(mode="before")
    @classmethod
    def parse_settings(cls, values):
        if isinstance(values, dict) and "settings" in values:
            expected = {"add": WatermarkSettings, "remove": RemovalSettings, "analyze": AnalysisSettings, "prepare_image": AnalysisSettings, "prepare_background": BackgroundSettings, "prepare_layers": BackgroundSettings, "prepare_image_layers": AnalysisSettings}
            kind = expected.get(values.get("operation", "add"))
            if kind:
                values = {**values, "settings": kind.model_validate(values["settings"])}
        return values

    @model_validator(mode="after")
    def matching_settings(self):
        expected = {"add": WatermarkSettings, "remove": RemovalSettings, "analyze": AnalysisSettings, "prepare_image": AnalysisSettings, "prepare_background": BackgroundSettings, "prepare_layers": BackgroundSettings, "prepare_image_layers": AnalysisSettings}
        if not isinstance(self.settings, expected[self.operation]):
            raise ValueError("Settings do not match the selected operation.")
        return self


class Event(BaseModel):
    model_config = ConfigDict(extra="forbid")
    event_id: UUID
    job_id: UUID
    correlation_id: UUID
    schema_version: Literal[1]
    type: Literal["ProcessingRequested", "ProcessingStarted", "ProcessingCompleted", "ProcessingFailed", "PreviewRequested", "PreviewReady", "PreviewFailed"]
    timestamp: datetime
    data: dict


def event(kind: str, job_id: str, data: dict) -> dict:
    return Event(
        event_id=uuid4(), job_id=job_id, correlation_id=job_id,
        schema_version=1, type=kind, timestamp=datetime.now(timezone.utc), data=data,
    ).model_dump(mode="json")

