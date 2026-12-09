"""WBS 집행 현황 붙여넣기 -> Step별 집계표 기능 테스트."""
from __future__ import annotations

import csv
import io

from fastapi.testclient import TestClient

from app.calc.wbs_summary import WbsSummaryError, build_wbs_summary
from app.data.loader import parse_dat_text
from app.main import app

_HEADER = (
    "WBS Element\tWBS Desc.\tStep\tBlock Type\tSetted Block\tFiscal Year\tMonth\t"
    "Balance E.Curr\t대표투자명\t센터\t팀\t담당자"
)


def _sample_text() -> str:
    rows = [
        "WBS-001\t투자과제 A\t10\tB1\tS1\t2027\t1\t100,000\t투자과제 A\t센터1\t팀1\t김철수",
        "WBS-001\t투자과제 A\t20\tB1\tS1\t2027\t2\t200000\t투자과제 A\t센터1\t팀1\t김철수",
        # 같은 WBS+Step이 두 달에 걸쳐 나뉘어 있으면 합산되어야 한다.
        "WBS-001\t투자과제 A\t20\tB1\tS1\t2027\t3\t50000\t투자과제 A\t센터1\t팀1\t김철수",
        "WBS-002\t투자과제 B\t80\tB2\tS2\t2027\t4\t-30000\t투자과제 B\t센터2\t팀2\t이영희",
        # Step이 60(허용 목록 밖)이면 집계에서 제외되어야 한다.
        "WBS-002\t투자과제 B\t60\tB2\tS2\t2027\t5\t999999\t투자과제 B\t센터2\t팀2\t이영희",
    ]
    return _HEADER + "\n" + "\n".join(rows)


def _login(client: TestClient) -> str:
    r = client.post("/api/v1/auth/login", json={"username": "admin", "password": "0000"})
    return r.json()["token"]


def test_build_wbs_summary_pivots_and_sums_by_step():
    df = parse_dat_text(_sample_text())
    result = build_wbs_summary(df)

    assert result.ignored_row_count == 1  # Step=60 행
    assert result.row_count == 2

    by_wbs = {row["WBS Element"]: row for row in result.rows}
    assert by_wbs["WBS-001"]["step(10)"] == 100_000
    assert by_wbs["WBS-001"]["step(20)"] == 250_000  # 200000 + 50000
    assert by_wbs["WBS-001"]["총합계"] == 350_000

    assert by_wbs["WBS-002"]["step(80)"] == -30_000
    assert "step(60)" not in result.columns  # 허용 목록 밖 Step은 집계 컬럼 자체가 생기지 않는다
    assert by_wbs["WBS-002"]["총합계"] == -30_000


def test_build_wbs_summary_rejects_missing_required_columns():
    df = parse_dat_text(_sample_text()).drop(columns=["Step"])

    try:
        build_wbs_summary(df)
        assert False, "WbsSummaryError가 발생해야 한다"
    except WbsSummaryError as exc:
        assert "Step" in str(exc)


def test_wbs_summary_preview_endpoint():
    with TestClient(app) as client:
        token = _login(client)
        headers = {"Authorization": f"Bearer {token}"}

        r = client.post("/api/v1/admin/wbs-summary", json={"text": _sample_text()}, headers=headers)

    assert r.status_code == 200
    body = r.json()
    assert body["row_count"] == 2
    assert body["ignored_row_count"] == 1
    assert body["columns"] == ["WBS Element", "WBS Desc.", "step(10)", "step(20)", "step(30)", "step(40)", "step(50)", "step(80)", "총합계"]


def test_wbs_summary_csv_endpoint_downloads_matching_csv():
    with TestClient(app) as client:
        token = _login(client)
        headers = {"Authorization": f"Bearer {token}"}

        r = client.post("/api/v1/admin/wbs-summary/csv", json={"text": _sample_text()}, headers=headers)

    assert r.status_code == 200
    assert r.headers["content-type"].startswith("text/csv")

    reader = csv.reader(io.StringIO(r.content.decode("utf-8-sig")))
    csv_rows = list(reader)
    assert csv_rows[0] == ["WBS Element", "WBS Desc.", "step(10)", "step(20)", "step(30)", "step(40)", "step(50)", "step(80)", "총합계"]
    assert len(csv_rows) == 3  # 헤더 + 2행


def test_wbs_summary_requires_admin_session():
    with TestClient(app) as client:
        r = client.post("/api/v1/admin/wbs-summary", json={"text": _sample_text()})

    assert r.status_code == 401
