"""app/data/field_lineage.py의 "입력->계산->화면" 체인 자동 조립을 검증한다.

2026-12-27 재설계 전에는 입력 필드 쪽에 "화면" 텍스트를 손으로 따로 적어뒀는데,
COL["plan_out"]이 실제로는 어디서도 읽히지 않는데도 화면 텍스트가 남아있던 사고가
있었다(퍼널의 "plan_out" 막대는 전혀 다른 필드 plan_type을 가리키는 내부 변수명일
뿐). 이 테스트는 (1) plan_out이 더 이상 "사용"으로 잘못 표시되지 않는지,
(2) source_fields 체인이 재귀적으로 트리로 조립되는지, (3) 계산값에만 쓰이고 화면에는
안 닿는 입력(owner_before)이 정확히 "미사용"으로 판정되는지 확인한다.
"""
from __future__ import annotations

from app.data.field_lineage import build_field_lineage


def _by_key(items: list[dict]) -> dict[str, dict]:
    return {item["key"]: item for item in items}


def test_plan_out_is_not_falsely_marked_used() -> None:
    result = build_field_lineage()
    inputs = _by_key(result["inputs"])

    assert inputs["plan_out"]["used"] is False


def test_owner_before_unused_but_owner_used() -> None:
    result = build_field_lineage()
    inputs = _by_key(result["inputs"])

    # owner_before는 "담당자변경"이라는, 화면에 전혀 안 쓰이는 계산값에만 들어간다.
    assert inputs["owner_before"]["used"] is False
    # owner는 상세 리스트에 직접 쓰인다.
    assert inputs["owner"]["used"] is True


def test_execution_rate_chain_resolves_as_nested_tree() -> None:
    result = build_field_lineage()
    screens = {s["screen"]: s["flows"] for s in result["screens"]}

    exec_kpi_flows = screens["KPI 투자 집행율"]
    assert len(exec_kpi_flows) == 1

    rate_node = exec_kpi_flows[0]
    assert rate_node["key"] == "집행률"
    assert rate_node["type"] == "computed"

    source_keys = {src["key"] for src in rate_node["sources"]}
    assert source_keys == {"기성처리금액_합계", "contract_amount_input"}

    executed_sum_node = next(
        src for src in rate_node["sources"] if src["key"] == "기성처리금액_합계"
    )
    assert executed_sum_node["type"] == "computed"
    assert [src["key"] for src in executed_sum_node["sources"]] == ["progress_amount"]
    assert executed_sum_node["sources"][0]["type"] == "input"


def test_admin_raw_data_screen_lists_every_col_key() -> None:
    result = build_field_lineage()
    screens = {s["screen"]: s["flows"] for s in result["screens"]}

    raw_keys = {flow["key"] for flow in screens["관리자 원본 데이터"]}
    input_keys = {item["key"] for item in result["inputs"]}

    assert raw_keys == input_keys


def test_computed_field_used_flag_reflects_screen_reachability() -> None:
    result = build_field_lineage()
    computed = _by_key(result["computed"])

    # 집행률은 KPI 등 여러 화면에 직접 쓰인다.
    assert computed["집행률"]["used"] is True
    # 담당자변경/심의진행월_숫자는 어느 화면에도 닿지 않는 죽은 계산값이다.
    assert computed["담당자변경"]["used"] is False
    assert computed["심의진행월_숫자"]["used"] is False
