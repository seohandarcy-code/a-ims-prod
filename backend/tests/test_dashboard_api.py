"""GET /api/v1/dashboard 회귀 테스트.

2026-12-28: 사내망/로컬 양쪽에서 26년↔27년 종합현황 탭을 전환할 때 간헐적으로
500이 나는 문제를 조사한 결과, pandas의 "빈 Series에 .map()을 쓰면 dtype이 bool로
캐스팅되지 않는다"는 함정이 원인으로 확인됐다 — 필터링 결과가 0행이 되는 조합
(이전 연도에서 선택해둔 조직/파트가 새 연도 데이터에 없는 경우 등)에서
`df[detail_filtered_df[...].map(...)]`가 0컬럼짜리 df를 만들어, 그 다음 줄의
컬럼 접근에서 KeyError → 500으로 이어졌다(app/api/dashboard.py).

이 파일 이전에는 /dashboard 엔드포인트를 직접 호출하는 테스트가 전혀 없었다 —
그래서 이 회귀가 지금까지 테스트로 잡히지 않았다.
"""
from __future__ import annotations

from fastapi.testclient import TestClient

from app.main import app


def test_dashboard_default_returns_200_with_kpis():
    with TestClient(app) as client:
        r = client.get("/api/v1/dashboard", params={"year": 2026})

    assert r.status_code == 200
    body = r.json()
    assert body["year"] == 2026
    assert body["executive_kpi"]["total_count"] >= 0


def test_dashboard_selected_org_with_zero_matching_rows_does_not_500():
    """존재하지 않는 "PJT::파트" selected_org -> org_filtered_df가 0행이 되는 상황.

    수정 전에는 plan_total_df/plan_progress_df 계산에서 KeyError('투자비')로 500이
    났다. 0행이어도 200과 함께 KPI가 전부 0으로 채워져야 한다.
    """
    with TestClient(app) as client:
        r = client.get(
            "/api/v1/dashboard",
            params={"year": 2027, "selected_org": "존재하지않는PJT::존재하지않는파트"},
        )

    assert r.status_code == 200
    kpi = r.json()["executive_kpi"]
    assert kpi["total_count"] == 0
    assert kpi["progress_count"] == 0
    assert kpi["invest_sum"] == 0
    assert kpi["progress_sum"] == 0


def test_dashboard_month_key_filter_on_zero_row_scope_does_not_500():
    """selected_org로 이미 0행인 상태에서 month_key까지 걸리는 조합(동일한 pandas
    함정이 dashboard.py의 month_key 분기에도 있었다)."""
    with TestClient(app) as client:
        r = client.get(
            "/api/v1/dashboard",
            params={
                "year": 2027,
                "selected_org": "존재하지않는PJT::존재하지않는파트",
                "month_key": 7,
            },
        )

    assert r.status_code == 200
    assert r.json()["detail_rows"] == []


def test_dashboard_stale_cross_year_org_filter_does_not_500():
    """실제 버그 재현 시나리오 — 26년에서 드릴다운해둔 "PJT::파트" 값을 27년 요청에
    그대로 보내는 경우(탭 전환 레이스 상황과 동일한 파라미터 조합)."""
    with TestClient(app) as client:
        meta = client.get("/api/v1/meta", params={"year": 2026}).json()
        stale_part = meta["filter_options"]["part"][0]

        r = client.get("/api/v1/dashboard", params={"year": 2027, "selected_org": stale_part})

    assert r.status_code == 200
