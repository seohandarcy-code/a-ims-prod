"""관리자 DB 관리 기능(붙여넣기 재시딩 / SQL 조회 / 전체 SQL 덤프) 테스트."""
from __future__ import annotations

import sqlite3
import tempfile
from pathlib import Path

from fastapi.testclient import TestClient

from app.config import BASE_FILE, DATA_DIR
from app.data.loader import parse_dat_text, read_dat
from app.db.import_check import check_import_dataframe
from app.db.seed import seed_if_empty
from app.db.sql_dump import generate_full_sql_dump
from app.main import app


def _login(client: TestClient) -> str:
    r = client.post("/api/v1/auth/login", json={"username": "admin", "password": "0000"})
    return r.json()["token"]


def _base_dat_text() -> str:
    return BASE_FILE.read_text(encoding="utf-8-sig")


def test_parse_dat_text_matches_read_dat():
    df_from_file = read_dat(BASE_FILE)
    df_from_text = parse_dat_text(_base_dat_text())

    assert df_from_text.equals(df_from_file)


def test_check_import_dataframe_valid_case():
    df = read_dat(BASE_FILE)

    result = check_import_dataframe(df)

    assert result.ok
    assert not result.errors
    assert result.row_count == len(df)


def test_check_import_dataframe_rejects_missing_columns():
    df = read_dat(BASE_FILE).drop(columns=["투자명"])

    result = check_import_dataframe(df)

    assert not result.ok
    assert any("투자명" in e for e in result.errors)


def test_check_import_dataframe_rejects_duplicate_no():
    df = read_dat(BASE_FILE).copy()
    df.loc[df.index[1], "NO"] = df.loc[df.index[0], "NO"]

    result = check_import_dataframe(df)

    assert not result.ok
    assert any("중복" in e for e in result.errors)


def test_import_validate_endpoint_reports_preview_without_writing_db():
    seed_if_empty()

    with TestClient(app) as client:
        token = _login(client)
        headers = {"Authorization": f"Bearer {token}"}

        r = client.post("/api/v1/admin/import/validate", json={"text": _base_dat_text()}, headers=headers)

    assert r.status_code == 200
    body = r.json()
    assert body["ok"] is True
    assert body["row_count"] == len(read_dat(BASE_FILE))
    assert body["current_row_count"] == body["row_count"]


def test_import_commit_replaces_db_and_creates_backup_file():
    seed_if_empty()

    base_df = read_dat(BASE_FILE)

    # 텍스트에서 첫 번째 행의 "담당자" 값을 바꿔, 교체가 실제로 반영됐는지 구분 가능하게 한다.
    lines = _base_dat_text().splitlines()
    header = lines[0].split("\t")
    owner_idx = header.index("담당자")
    row1 = lines[1].split("\t")
    row1[owner_idx] = "가져오기테스트담당자"
    lines[1] = "\t".join(row1)
    edited_text = "\n".join(lines)

    with TestClient(app) as client:
        token = _login(client)
        headers = {"Authorization": f"Bearer {token}"}

        r = client.post("/api/v1/admin/import/commit", json={"text": edited_text}, headers=headers)

    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "ok"
    assert body["row_count"] == len(base_df)

    backup_path = DATA_DIR / "backups" / body["backup_file"]
    assert backup_path.exists()

    with TestClient(app) as client:
        token = _login(client)
        headers = {"Authorization": f"Bearer {token}"}
        raw = client.get("/api/v1/admin/raw-data", headers=headers).json()

    assert raw["rows"][0]["담당자"] == "가져오기테스트담당자"


def test_sql_query_allows_select_and_rejects_mutations():
    seed_if_empty()

    with TestClient(app) as client:
        token = _login(client)
        headers = {"Authorization": f"Bearer {token}"}

        ok = client.post(
            "/api/v1/admin/sql/query",
            json={"sql": "SELECT no, org FROM investment_rows"},
            headers=headers,
        )
        assert ok.status_code == 200
        assert ok.json()["columns"] == ["no", "org"]

        update_rejected = client.post(
            "/api/v1/admin/sql/query",
            json={"sql": "UPDATE investment_rows SET org = 'x'"},
            headers=headers,
        )
        assert update_rejected.status_code == 400

        multi_statement_rejected = client.post(
            "/api/v1/admin/sql/query",
            json={"sql": "SELECT 1; SELECT 2"},
            headers=headers,
        )
        assert multi_statement_rejected.status_code == 400


def test_generate_full_sql_dump_round_trips_into_fresh_sqlite_db():
    seed_if_empty()

    dump_sql = generate_full_sql_dump()

    with tempfile.TemporaryDirectory() as tmp_dir:
        tmp_db_path = Path(tmp_dir) / "dump_round_trip.db"
        conn = sqlite3.connect(tmp_db_path)
        try:
            conn.executescript(dump_sql)
            conn.commit()
            row_count = conn.execute("SELECT COUNT(*) FROM investment_rows").fetchone()[0]
        finally:
            conn.close()

    from app.db.export import fetch_raw_dataframe

    raw_df, _ = fetch_raw_dataframe()
    assert row_count == len(raw_df)
