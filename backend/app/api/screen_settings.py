"""관리자 "화면 관리" 탭 — 26년/27년 종합현황 탭 사용여부·순서 토글.

공개 GET(/screen-settings)과 관리자 전용 GET/PATCH/PUT(/admin/screen-settings)를 한
파일에 둔다 — App.vue가 로그인 전에도(local 모드에서는 대시보드 자체가 공개라)
어느 탭을 어떤 순서로 보여줄지 알아야 하므로 조회는 /meta와 같은 공개 엔드포인트
성격이고, 변경만 require_admin으로 막는다.
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status

from app.api.deps import require_admin
from app.data import screen_settings_store
from app.data.screen_settings_store import InvalidScreenOrderError, ScreenSettingNotFoundError
from app.schemas.screen_settings import (
    ScreenOrderUpdateRequest,
    ScreenSettingResponse,
    ScreenSettingUpdateRequest,
)

router_public = APIRouter(prefix="/api/v1", tags=["screen-settings"])
router_admin = APIRouter(
    prefix="/api/v1/admin/screen-settings",
    tags=["screen-settings"],
    dependencies=[Depends(require_admin)],
)


def _to_response(setting: screen_settings_store.ScreenSetting) -> ScreenSettingResponse:
    return ScreenSettingResponse(
        key=setting.key, label=setting.label, enabled=setting.enabled, order=setting.order
    )


@router_public.get("/screen-settings", response_model=list[ScreenSettingResponse])
def list_screen_settings_public() -> list[ScreenSettingResponse]:
    return [_to_response(s) for s in screen_settings_store.list_all()]


@router_admin.get("", response_model=list[ScreenSettingResponse])
def list_screen_settings_admin() -> list[ScreenSettingResponse]:
    return [_to_response(s) for s in screen_settings_store.list_all()]


@router_admin.put("/order", response_model=list[ScreenSettingResponse])
def update_screen_order(payload: ScreenOrderUpdateRequest) -> list[ScreenSettingResponse]:
    try:
        settings = screen_settings_store.set_order(payload.order)
    except InvalidScreenOrderError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    return [_to_response(s) for s in settings]


@router_admin.patch("/{key}", response_model=ScreenSettingResponse)
def update_screen_setting(key: str, payload: ScreenSettingUpdateRequest) -> ScreenSettingResponse:
    try:
        setting = screen_settings_store.set_enabled(key, payload.enabled)
    except ScreenSettingNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    return _to_response(setting)
