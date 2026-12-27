"""app/data/screen_settings_store.py의 사용여부/순서 토글을 검증한다."""
from __future__ import annotations

import pytest

from app.data.screen_settings_store import (
    InvalidScreenOrderError,
    ScreenSettingNotFoundError,
    list_all,
    set_enabled,
    set_order,
)


def test_list_all_defaults_to_known_order_and_enabled() -> None:
    settings = list_all()

    assert [s.key for s in settings] == ["dashboard-2026", "dashboard-2027"]
    assert all(s.enabled for s in settings)


def test_set_enabled_toggles_without_changing_order() -> None:
    set_enabled("dashboard-2027", False)

    settings = list_all()
    by_key = {s.key: s for s in settings}

    assert by_key["dashboard-2027"].enabled is False
    assert [s.key for s in settings] == ["dashboard-2026", "dashboard-2027"]

    set_enabled("dashboard-2027", True)  # 원복


def test_set_enabled_rejects_unknown_key() -> None:
    with pytest.raises(ScreenSettingNotFoundError):
        set_enabled("nope", False)


def test_set_order_reverses_tab_order() -> None:
    set_order(["dashboard-2027", "dashboard-2026"])

    settings = list_all()
    assert [s.key for s in settings] == ["dashboard-2027", "dashboard-2026"]

    set_order(["dashboard-2026", "dashboard-2027"])  # 원복


def test_set_order_rejects_missing_key() -> None:
    with pytest.raises(InvalidScreenOrderError):
        set_order(["dashboard-2026"])


def test_set_order_rejects_duplicate_key() -> None:
    with pytest.raises(InvalidScreenOrderError):
        set_order(["dashboard-2026", "dashboard-2026"])


def test_set_order_rejects_unknown_key() -> None:
    with pytest.raises(InvalidScreenOrderError):
        set_order(["dashboard-2026", "nope"])
