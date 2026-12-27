from __future__ import annotations

from pydantic import BaseModel


class ScreenSettingResponse(BaseModel):
    key: str
    label: str
    enabled: bool
    order: int


class ScreenSettingUpdateRequest(BaseModel):
    enabled: bool


class ScreenOrderUpdateRequest(BaseModel):
    order: list[str]
