"""legacy make_stage_summary 데이터 부분 이식.

품의/계약/집행 판정은 종합현황 KPI와 동일한 is_review_completed/is_contract_completed 기준으로
재정의되었다. 상세현황이 "단계별 상세 모니터링"만 남기면서 함께 쓰이던 전환 흐름/병목 진단/건별
진단 테이블 데이터 함수(stage_flow_data/make_bottleneck_table/make_stage_detail_table)는
소비처가 사라져 제거했다. 종합현황 "투자 진행 흐름 구분" 퍼널(FUNNEL_MASK_KEYS 이하)은 이 변경과
무관하며 그대로 유지한다.
"""
from __future__ import annotations

import pandas as pd

from app.calc.helpers import (
    EXIT_PLAN_TYPES,
    is_contract_completed,
    is_progress_plan_type,
    is_review_completed,
    safe_divide,
)
from app.data.columns import COL


def make_stage_summary(df: pd.DataFrame) -> dict[str, float]:
    """3단계(심의/계약/집행) 요약 — 종합현황 KPI와 동일한 판정 함수/분모를 사용한다.

    total_count는 "진행 투자계획"(Drop 제외) 기준이다 — 종합현황 executive_kpi의
    progress_count(dashboard.py의 plan_progress_df)와 동일한 정의.
    """
    if df.empty:
        total_count = 0
        review_done_count = 0
        contract_count = 0
        contract_amount_sum = 0.0
        executed_sum = 0.0
        contract_backlog_count = 0
        investment_done_count = 0
    else:
        total_count = int(df[COL["plan_type"]].map(is_progress_plan_type).sum())
        review_mask = df.apply(is_review_completed, axis=1)
        contract_mask = df.apply(is_contract_completed, axis=1)
        review_done_count = int(review_mask.sum())
        contract_count = int(contract_mask.sum())
        # 2026-12-27부터 실행품의금액 대신 계약금액_입력을 분모로 쓴다(화면은 이미 이
        # 금액을 "계약금액"으로 표시하고 있었다 — 이름과 의미를 일치시키는 변경).
        contract_amount_sum = float(df[COL["contract_amount_input"]].sum())
        executed_sum = float(df["기성처리금액_합계"].sum())
        contract_backlog_count = int((review_mask & ~contract_mask).sum())
        investment_done_count = int((df[COL["investment_complete"]].astype(str).str.strip() == "완료").sum())

    return {
        "total_count": total_count,
        "review_done_count": review_done_count,
        "review_completion_rate": safe_divide(review_done_count, total_count) * 100,
        "review_pending_count": max(total_count - review_done_count, 0),
        "investment_done_count": investment_done_count,
        "contract_count": contract_count,
        "review_to_contract_rate": safe_divide(contract_count, review_done_count) * 100,
        "contract_amount_sum": contract_amount_sum,
        "executed_sum": executed_sum,
        "amount_execution_rate": safe_divide(executed_sum, contract_amount_sum) * 100,
        "contract_backlog_count": contract_backlog_count,
    }


FUNNEL_MASK_KEYS = (
    "plan", "plan_out", "team_transfer", "drop", "progress",
    "leader_review", "center_review", "review_incomplete", "review_done",
    "erp", "irb_path", "contract_pending", "contract_done",
    "settled", "unsettled",
)


def _funnel_masks(df: pd.DataFrame) -> dict[str, pd.Series]:
    """종합진행 퍼널 각 항목의 row-level boolean mask.

    make_progress_funnel의 카운트 산출과, 막대 클릭 시 상세 리스트 필터링(funnel_key_mask)이
    이 함수를 공유한다 — 계약완료⊆심의완료, 정산완료⊆계약완료가 실데이터에서 성립함이
    이미 검증되어 있어(0건 위반), 기존의 카운트 차감 방식과 결과가 동일하다.

    "plan"/"plan_out"(계획/계획외)은 고정 키로 유지하고(사이드바 flow_stage 필터/퍼널
    클릭 필터가 이 키 문자열을 그대로 참조하므로), 그 외 계획구분 값(탈락 2종
    EXIT_PLAN_TYPES 제외) 전부를 동적으로 찾아 반환 dict에 원본 값 그대로 키로 병합한다
    (2026-12-27 — "26년이월" 같은 새 계획구분 값이 코드 수정 없이 막대/카운트에 자동
    반영되도록 하는 설계. funnel_key_mask가 .get(key, ...)로 범용 조회하므로 이 병합만으로
    클릭 필터/flow_stage 다중선택도 자동 지원된다).
    """

    def s(col_key: str) -> pd.Series:
        return df[COL[col_key]].astype(str).str.strip()

    plan_type = s("plan_type")
    plan_mask = plan_type == "계획"
    plan_out_mask = plan_type == "계획외"
    team_transfer_mask = plan_type == "타팀이관"
    drop_mask = plan_type == "Drop"

    extra_plan_values = sorted(
        value for value in plan_type.unique() if value and value not in ("계획", "계획외", *EXIT_PLAN_TYPES)
    )
    extra_masks = {value: (plan_type == value) for value in extra_plan_values}

    progress_mask = plan_mask | plan_out_mask
    for mask in extra_masks.values():
        progress_mask = progress_mask | mask

    center_path = s("center_need") == "필요"
    center_review_mask = center_path & (s("center_opinion") == "승인")
    leader_review_mask = ~center_path & (s("leader_opinion") == "승인")
    review_done_mask = leader_review_mask | center_review_mask
    review_incomplete_mask = progress_mask & ~review_done_mask

    it_pms_type = s("it_pms_type").str.upper()
    erp_mask = it_pms_type == "N"
    irb_path_mask = it_pms_type == "Y"
    contract_done_mask = erp_mask | irb_path_mask
    contract_pending_mask = review_done_mask & ~contract_done_mask

    settled_mask = s("investment_complete") == "완료"
    unsettled_mask = contract_done_mask & ~settled_mask

    return {
        "plan": plan_mask,
        "plan_out": plan_out_mask,
        **extra_masks,
        "team_transfer": team_transfer_mask,
        "drop": drop_mask,
        "progress": progress_mask,
        "leader_review": leader_review_mask,
        "center_review": center_review_mask,
        "review_incomplete": review_incomplete_mask,
        "review_done": review_done_mask,
        "erp": erp_mask,
        "irb_path": irb_path_mask,
        "contract_pending": contract_pending_mask,
        "contract_done": contract_done_mask,
        "settled": settled_mask,
        "unsettled": unsettled_mask,
    }


def funnel_key_mask(df: pd.DataFrame, key: str) -> pd.Series:
    """종합진행 퍼널 막대 클릭 → 상세 리스트 필터링용 row mask.

    "total"은 전체 True, "investment_done"은 "settled"와 동일한 항목(체크포인트 표시용 별칭)이다.
    """
    if df.empty:
        return pd.Series(False, index=df.index)
    if key == "total":
        return pd.Series(True, index=df.index)
    if key == "investment_done":
        key = "settled"
    return _funnel_masks(df).get(key, pd.Series(False, index=df.index))


def flow_stage_mask(df: pd.DataFrame, keys: list[str]) -> pd.Series:
    """사이드바 "투자 진행 흐름 구분" 다중선택(flow_stage) 키들을 OR로 합친 row mask.

    funnel_key_mask(막대 클릭 단일선택)와 같은 기준을 공유하는 다중선택 버전이다. 2026-08-11
    오너 피드백 이전에는 이 필터를 퍼널 자신의 집계 대상(org_filtered_df)에도 걸었는데, 그러면
    "Drop만 체크"처럼 퍼널이 자기 자신을 필터링하는 순환 논리가 되어 퍼널 막대 수치가 왜곡됐다.
    그래서 이제 이 마스크는 상세 리스트(detail_rows_df)에만 적용한다 — 퍼널/이 필터의 영향을
    받는 KPI 항목들의 집계 스코프에는 쓰지 않는다.
    """
    if df.empty:
        return pd.Series(False, index=df.index)
    mask = pd.Series(False, index=df.index)
    for key in keys:
        mask = mask | funnel_key_mask(df, key)
    return mask


# "종합진행 퍼널" 막대의 고정 선두/후미 정의 — (key, label, kind, group). 계획/계획외 사이에는
# 실제 데이터에 존재하는 그 외 계획구분 값(탈락 2종 제외)이 동적으로 끼워진다(_funnel_items 참고,
# 2026-12-27 — "26년이월" 같은 새 값이 코드 수정 없이 막대로 추가되도록 하는 설계).
_FUNNEL_ITEMS_HEAD: list[tuple[str, str, str, str]] = [
    ("total", "전체 투자계획", "checkpoint", "plan"),
    ("plan", "계획", "component", "plan"),
    ("plan_out", "계획외", "component", "plan"),
]

_FUNNEL_ITEMS_TAIL: list[tuple[str, str, str, str]] = [
    ("team_transfer", "타팀이관", "component", "plan"),
    ("drop", "Drop", "component", "plan"),
    ("progress", "진행 투자계획", "checkpoint", "plan"),
    ("leader_review", "팀장 심의완료", "component", "review"),
    ("center_review", "센터장 심의완료", "component", "review"),
    ("review_done", "심의 완료", "checkpoint", "review"),
    ("erp", "IT-PMS외", "component", "contract"),
    ("irb_path", "IT-PMS", "component", "contract"),
    ("contract_done", "계약 완료", "checkpoint", "contract"),
    ("settled", "정산 완료", "component", "settle"),
    ("unsettled", "정산 미완료", "component", "settle"),
    ("investment_done", "투자 완료", "checkpoint", "settle"),
]

# 막대로는 그리지 않지만 카운트는 필요한 항목 — 화살표 위 오벌 배지 전용(2026-12-27,
# "심의 미완료"/"계약 미완료" 막대를 없애고 "심의중"/"계약중" 배지로 대체). kind="badge"로
# 구분해 프론트가 막대 클러스터 렌더링에서 자동으로 제외하도록 한다.
_FUNNEL_BADGE_ITEMS: list[tuple[str, str, str, str]] = [
    ("review_incomplete", "심의중", "badge", "review"),
    ("contract_pending", "계약중", "badge", "contract"),
]

_FUNNEL_COUNT_KEY_ALIAS = {"investment_done": "settled"}


def _funnel_items(extra_plan_values: list[str]) -> list[tuple[str, str, str, str]]:
    """실제 데이터에 존재하는 계획구분에 맞춰 동적으로 조립한 퍼널 항목 정의 전체."""
    extra_items = [(value, value, "component", "plan") for value in extra_plan_values]
    return [*_FUNNEL_ITEMS_HEAD, *extra_items, *_FUNNEL_ITEMS_TAIL, *_FUNNEL_BADGE_ITEMS]


def _extra_plan_values_from_masks(masks: dict[str, pd.Series]) -> list[str]:
    return sorted(set(masks) - set(FUNNEL_MASK_KEYS))


def make_progress_funnel(df: pd.DataFrame) -> list[dict]:
    """"종합진행 퍼널"(체크포인트 5 + 구성 클러스터 4 + 화살표 배지 2) 데이터.

    체크포인트: 전체 투자계획 → 진행 투자계획 → 심의 완료 → 계약 완료 → 투자 완료.
    각 체크포인트 사이에는 그 전환을 구성하는 항목들이 별도 막대로 낀다(계획/계획외 등).
    심의중/계약중은 막대가 아니라 kind="badge"로 표시되어 프론트가 화살표 위 오벌 배지로
    그린다(2026-12-27).
    """
    if df.empty:
        items_def = _funnel_items([])
        counts = dict.fromkeys(["total", *FUNNEL_MASK_KEYS], 0)
    else:
        masks = _funnel_masks(df)
        extra_plan_values = _extra_plan_values_from_masks(masks)
        items_def = _funnel_items(extra_plan_values)
        # "total"(전체 투자계획)은 len(df)가 아니라 진행 카테고리 전부 + 타팀이관/Drop
        # 마스크의 합으로 센다 — 종합현황 KPI "전체 투자계획" 카드(is_known_plan_type)와
        # 동일 기준이어야, 계획구분이 이 값들이 아닌 행(공백 등)이 있어도 두 수치가 항상
        # 일치한다(2026-08-11 오너 피드백 — 퍼널의 total과 KPI 카드 숫자가 서로 달라 보이는
        # 문제. 2026-12-27 "진행" 카테고리 동적 인식에 맞춰 일반화 — extra가 없으면 기존과
        # 수치가 100% 동일하다).
        plan_total_mask = masks["plan"] | masks["plan_out"] | masks["team_transfer"] | masks["drop"]
        for value in extra_plan_values:
            plan_total_mask = plan_total_mask | masks[value]
        counts = {"total": int(plan_total_mask.sum()), **{key: int(mask.sum()) for key, mask in masks.items()}}

    return [
        {
            "key": key,
            "label": label,
            "count": counts[_FUNNEL_COUNT_KEY_ALIAS.get(key, key)],
            "kind": kind,
            "group": group,
        }
        for key, label, kind, group in items_def
    ]


def funnel_filter_options(df: pd.DataFrame) -> list[dict[str, str]]:
    """사이드바 "투자 진행 흐름 구분" 필터 옵션 — make_progress_funnel과 동일한 key/label(count 제외)."""
    if df.empty:
        items_def = _funnel_items([])
    else:
        masks = _funnel_masks(df)
        items_def = _funnel_items(_extra_plan_values_from_masks(masks))
    return [{"key": key, "label": label} for key, label, _, _ in items_def]
