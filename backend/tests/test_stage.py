"""app/calc/stage.py의 종합진행 퍼널이 계획구분을 "탈락 2종(타팀이관/Drop) vs 그 외
전부(진행)"으로 동적 인식하는지 검증한다.

2026-12-27 변경 전에는 "계획"/"계획외"만 하드코딩된 "진행" 값이었다 — 이 테스트는
(1) 기존 4종(계획/계획외/타팀이관/Drop)만 있을 때 수치가 그대로인지(회귀 방지),
(2) 새 계획구분 값("26년이월")이 섞이면 코드 수정 없이 막대/카운트에 자동 반영되는지,
(3) 심의중/계약중(구 심의 미완료/계약 미완료)이 막대가 아니라 kind="badge"로 나오는지
확인한다.
"""
from __future__ import annotations

import pandas as pd

from app.calc.stage import funnel_filter_options, make_progress_funnel
from app.data.columns import COL


def _make_funnel_df(rows: list[dict]) -> pd.DataFrame:
    defaults = {
        COL["plan_type"]: "계획",
        COL["center_need"]: "불필요",
        COL["center_opinion"]: "",
        COL["leader_opinion"]: "승인",
        COL["it_pms_type"]: "",
        COL["investment_complete"]: "",
    }
    return pd.DataFrame([{**defaults, **row} for row in rows])


def _items_by_key(items: list[dict]) -> dict[str, dict]:
    return {item["key"]: item for item in items}


def test_funnel_unaffected_when_only_known_plan_types_present():
    df = _make_funnel_df(
        [
            {COL["plan_type"]: "계획"},
            {COL["plan_type"]: "계획외"},
            {COL["plan_type"]: "타팀이관"},
            {COL["plan_type"]: "Drop"},
        ]
    )
    items = _items_by_key(make_progress_funnel(df))

    assert items["total"]["count"] == 4
    assert items["plan"]["count"] == 1
    assert items["plan_out"]["count"] == 1
    assert items["team_transfer"]["count"] == 1
    assert items["drop"]["count"] == 1
    assert items["progress"]["count"] == 2
    # 계획/계획외/타팀이관/Drop 4종 외에 다른 계획구분 값이 없으면 동적 추가 항목이
    # 전혀 생기지 않는다(= plan 그룹의 component 키가 정확히 이 4개뿐).
    plan_component_keys = {
        key for key, item in items.items() if item["kind"] == "component" and item["group"] == "plan"
    }
    assert plan_component_keys == {"plan", "plan_out", "team_transfer", "drop"}


def test_funnel_auto_detects_new_progress_plan_type():
    df = _make_funnel_df(
        [
            {COL["plan_type"]: "계획"},
            {COL["plan_type"]: "계획외"},
            {COL["plan_type"]: "26년이월"},
            {COL["plan_type"]: "26년이월"},
            {COL["plan_type"]: "타팀이관"},
            {COL["plan_type"]: "Drop"},
        ]
    )
    items = _items_by_key(make_progress_funnel(df))

    assert "26년이월" in items
    assert items["26년이월"] == {
        "key": "26년이월",
        "label": "26년이월",
        "count": 2,
        "kind": "component",
        "group": "plan",
    }
    # "진행 투자계획"(계획+계획외+26년이월)과 "전체 투자계획"(전부) 양쪽에 자동 반영.
    assert items["progress"]["count"] == 4
    assert items["total"]["count"] == 6


def test_funnel_filter_options_includes_new_plan_type_dynamically():
    df = _make_funnel_df([{COL["plan_type"]: "계획"}, {COL["plan_type"]: "26년이월"}])
    options = {opt["key"]: opt["label"] for opt in funnel_filter_options(df)}
    assert options["26년이월"] == "26년이월"

    df_without_new_type = _make_funnel_df([{COL["plan_type"]: "계획"}])
    options_without = {opt["key"] for opt in funnel_filter_options(df_without_new_type)}
    assert "26년이월" not in options_without


def test_review_incomplete_and_contract_pending_are_badges_not_bars():
    df = _make_funnel_df(
        [
            # 진행 상태지만 아직 심의 승인 안 됨 -> 심의중(badge).
            {COL["plan_type"]: "계획", COL["leader_opinion"]: "검토중"},
            # 심의 완료됐지만 IT-PMS구분 미입력 -> 계약중(badge).
            {COL["plan_type"]: "계획", COL["leader_opinion"]: "승인", COL["it_pms_type"]: ""},
        ]
    )
    items = _items_by_key(make_progress_funnel(df))

    assert items["review_incomplete"]["kind"] == "badge"
    assert items["review_incomplete"]["label"] == "심의중"
    assert items["review_incomplete"]["count"] == 1

    assert items["contract_pending"]["kind"] == "badge"
    assert items["contract_pending"]["label"] == "계약중"
    assert items["contract_pending"]["count"] == 1

    # 더 이상 막대 항목 정의에는 없어야 한다(= kind가 "component"로 섞여 나오면 안 됨).
    bar_keys = {key for key, item in items.items() if item["kind"] == "component"}
    assert "review_incomplete" not in bar_keys
    assert "contract_pending" not in bar_keys
