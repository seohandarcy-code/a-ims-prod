"""legacy show_dashboard_tab(투자 종합현황 탭) 이식."""
from __future__ import annotations

from fastapi import APIRouter, Depends, Query

from app.api.deps import CommonFilters, require_viewer
from app.calc.detail import DETAIL_COLUMNS, DETAIL_SEARCH_KEYS, build_detail_rows
from app.calc.helpers import (
    extract_month,
    is_contract_completed,
    is_known_plan_type,
    is_progress_plan_type,
    is_review_completed,
    safe_divide,
    unique_sorted,
)
from app.calc.org import filter_by_selected_org
from app.calc.stage import flow_stage_mask, funnel_key_mask, make_progress_funnel
from app.calc.monthly import monthly_compare_records
from app.data.columns import COL, PJT_TOTAL_LABEL
from app.data.store import DataStore, get_store
from app.schemas.models import DashboardResponse

router = APIRouter(prefix="/api/v1", tags=["dashboard"])


@router.get("/dashboard", response_model=DashboardResponse)
def get_dashboard(
    filters: CommonFilters = Depends(),
    selected_org: str = Query(default=PJT_TOTAL_LABEL),
    funnel_key: str | None = Query(default=None),
    month_key: int | None = Query(default=None),
    store: DataStore = Depends(get_store),
    _viewer: str | None = Depends(require_viewer),
) -> DashboardResponse:
    all_df = store.get_df()
    current_month = store.get_current_month()

    sidebar_filtered_df = filters.apply(all_df)

    org_options = [PJT_TOTAL_LABEL] + unique_sorted(all_df[COL["org"]])

    org_filtered_df = filter_by_selected_org(sidebar_filtered_df, selected_org)
    # 상세리스트도 사이드바 공통 필터(조직/팀장심의 의견/센터장 심의필요)를 반영해야 하므로
    # all_df가 아니라 sidebar_filtered_df를 기준으로 스코핑한다(2026-08-19 오너 피드백 —
    # 사이드바 필터가 상세리스트까지 연동되지 않던 버그 수정).
    detail_filtered_df = filter_by_selected_org(sidebar_filtered_df, selected_org)

    # 종합진행 퍼널 막대를 클릭하면(funnel_key) 상세 리스트만 그 항목 기준으로 한 번 더 좁힌다.
    # KPI 카드는 계속 원래 detail_filtered_df(조직 스코프) 기준으로 계산해야 하므로 별도 변수로 둔다.
    detail_rows_df = detail_filtered_df[funnel_key_mask(detail_filtered_df, funnel_key)] if funnel_key else detail_filtered_df

    # 사이드바 "투자 진행 흐름 구분" 다중선택(flow_stage)도 상세 리스트만 좁힌다 — funnel_key(막대
    # 클릭 단일선택)와 같은 기준을 공유하는 다중선택 버전이다. 퍼널 자신의 집계(org_filtered_df)에는
    # 걸지 않는다 — 걸면 "Drop만 체크"처럼 퍼널이 자기 자신을 필터링하는 순환 논리가 되어 퍼널/KPI
    # 수치가 서로 어긋나는 문제가 있었다(2026-08-11 오너 피드백).
    if filters.flow_stage:
        detail_rows_df = detail_rows_df[flow_stage_mask(detail_rows_df, filters.flow_stage)]

    # 월별 진행 흐름 그래프를 클릭하면(month_key) 상세 리스트에 보이는 월 관련 컬럼(계약월_입력/팀장심의예정)
    # 중 하나라도 그 달과 일치하는 행만 남긴다. extract_month()로 정확히 해석해 비교하므로
    # "11월"/"12월"이 "1월"에 부분 문자열로 오탐되는 문제가 없다.
    if month_key:
        # 빈 df(0행)에서는 .map() 결과가 bool이 아니라 원본 dtype(여기선 문자열)인 빈
        # Series로 나온다 — df[mask] 인덱싱 시 pandas가 "행 마스크"가 아니라 "컬럼
        # 목록"으로 잘못 해석해 0컬럼짜리 df가 되어버리고(실사용 중 실제로 겪은
        # KeyError의 원인 — 2026-12-28), 그 전에 두 결과를 "|"로 합치는 시점에서도
        # 빈 문자열(StringArray) dtype끼리는 "|" 연산 자체가 TypeError를 낸다. 그래서
        # "|"로 합치기 전에 각각 .astype(bool)로 먼저 고정해야 한다(합친 뒤 한 번만
        # 캐스팅하면 "|" 단계에서 이미 터진다).
        detail_rows_df = detail_rows_df[
            detail_rows_df[COL["contract_month_input"]].map(lambda v: extract_month(v) == month_key).astype(bool)
            | detail_rows_df[COL["leader_plan_month"]].map(lambda v: extract_month(v) == month_key).astype(bool)
        ]

    # "전체 투자계획"(계획구분 입력값 전부)과 "진행 투자계획"(타팀이관/Drop 제외) KPI
    # 카드용 스코프. 2026-12-27부터 계획/계획외를 하드코딩하지 않고 "탈락 2종(타팀이관/
    # Drop) 제외 전부"로 일반화했다 — "26년이월" 같은 새 계획구분 값이 추가돼도 코드
    # 수정 없이 이 두 KPI에 자동 반영된다(app/calc/helpers.py의 is_known_plan_type/
    # is_progress_plan_type, app/calc/stage.py의 퍼널 집계와 동일 기준 공유).
    # .astype(bool) 필요성은 위 month_key 분기 주석 참고 — detail_filtered_df가 0행이면
    # .map() 결과가 bool이 아닌 빈 Series가 되어 df[mask]가 0컬럼 df를 만들어버린다.
    plan_total_df = detail_filtered_df[detail_filtered_df[COL["plan_type"]].map(is_known_plan_type).astype(bool)]
    plan_progress_df = detail_filtered_df[
        detail_filtered_df[COL["plan_type"]].map(is_progress_plan_type).astype(bool)
    ]

    # "심의 완료"(센터장_심의필요='필요'면 센터장 심의, 아니면 팀장 심의 승인 기준) KPI 카드용 스코프.
    if org_filtered_df.empty:
        review_count = 0
        review_sum = 0.0
    else:
        review_mask = org_filtered_df.apply(is_review_completed, axis=1)
        review_count = int(review_mask.sum())
        review_sum = float(org_filtered_df.loc[review_mask, COL["invest_cost"]].sum())

    # "계약 완료"(ERP등록 또는 IRB심의·IT-PMS 완료+계약월_입력 존재 기준) KPI 카드용 스코프.
    if org_filtered_df.empty:
        contract_done_count = 0
        contract_done_sum = 0.0
    else:
        contract_done_mask = org_filtered_df.apply(is_contract_completed, axis=1)
        contract_done_count = int(contract_done_mask.sum())
        contract_done_sum = float(org_filtered_df.loc[contract_done_mask, COL["contract_amount_input"]].sum())

    # "투자 완료"(투자완료='완료' 기준, 정산액=기성처리금액_합계) KPI 카드용 스코프.
    if org_filtered_df.empty:
        investment_done_count = 0
        investment_done_sum = 0.0
    else:
        investment_done_mask = org_filtered_df[COL["investment_complete"]].astype(str).str.strip() == "완료"
        investment_done_count = int(investment_done_mask.sum())
        investment_done_sum = float(org_filtered_df.loc[investment_done_mask, "기성처리금액_합계"].sum())

    # "계약 집행율"(기성처리금액_합계 / 계약금액_입력 기준 — 계약완료 건에 한정된 정산 진행률) KPI 카드용 스코프.
    # 2026-12-27부터 분모는 실행품의금액 대신 계약금액_입력을 쓴다(화면은 이미 이 금액을
    # "계약금액"으로 표시하고 있었다 — 이름과 의미를 일치시키는 변경).
    executed_amount_total = float(org_filtered_df["기성처리금액_합계"].sum())
    contract_amount_total = float(org_filtered_df[COL["contract_amount_input"]].sum())
    amount_execution_rate = safe_divide(executed_amount_total, contract_amount_total) * 100

    executive_kpi = {
        "total_count": int(len(plan_total_df)),
        "invest_sum": float(plan_total_df[COL["invest_cost"]].sum()),
        "progress_count": int(len(plan_progress_df)),
        "progress_sum": float(plan_progress_df[COL["invest_cost"]].sum()),
        "review_count": review_count,
        "review_sum": review_sum,
        "contract_done_count": contract_done_count,
        "contract_done_sum": contract_done_sum,
        "investment_done_count": investment_done_count,
        "investment_done_sum": investment_done_sum,
        "amount_execution_rate": amount_execution_rate,
        "execution_settled_sum": executed_amount_total,
    }

    progress_funnel = make_progress_funnel(org_filtered_df)

    monthly_flow = monthly_compare_records(org_filtered_df, current_month) if not org_filtered_df.empty else []

    return DashboardResponse(
        year=store.year,
        selected_org=selected_org,
        org_options=org_options,
        executive_kpi=executive_kpi,
        progress_funnel=progress_funnel,
        monthly_flow=monthly_flow,
        detail_columns=DETAIL_COLUMNS,
        detail_search_keys=DETAIL_SEARCH_KEYS,
        detail_rows=build_detail_rows(detail_rows_df),
    )
