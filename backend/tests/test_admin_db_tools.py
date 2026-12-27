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


def test_check_import_dataframe_rejects_missing_no_column():
    df = read_dat(BASE_FILE).drop(columns=["NO"])

    result = check_import_dataframe(df)

    assert not result.ok
    assert any("NO" in e for e in result.errors)


def test_check_import_dataframe_accepts_partial_columns():
    # "투자 계획 리스트" 외 컬럼을 아직 안 채운 붙여넣기를 흉내낸다(2026-12-27,
    # NO 외 컬럼은 더 이상 필수가 아니다).
    df = read_dat(BASE_FILE).drop(columns=["투자명", "담당자", "계약금액_입력"])

    result = check_import_dataframe(df)

    assert result.ok
    assert not result.errors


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


def test_sql_query_rejects_tables_outside_allow_list():
    seed_if_empty()

    with TestClient(app) as client:
        token = _login(client)
        headers = {"Authorization": f"Bearer {token}"}

        allowed_users_denied = client.post(
            "/api/v1/admin/sql/query",
            json={"sql": "SELECT sso_id FROM allowed_users"},
            headers=headers,
        )
        assert allowed_users_denied.status_code == 400

        # authorizer는 컬럼을 안 읽는 조회(count(*))는 못 잡으므로, EXPLAIN 기반
        # 테이블 검사가 실제로 작동하는지 이 케이스로 확인한다.
        backup_snapshot_denied = client.post(
            "/api/v1/admin/sql/query",
            json={"sql": "SELECT count(*) FROM backup_snapshot"},
            headers=headers,
        )
        assert backup_snapshot_denied.status_code == 400


def test_sql_query_rejects_overly_long_sql():
    seed_if_empty()

    long_sql = "SELECT " + "1," * 6000 + "1"

    with TestClient(app) as client:
        token = _login(client)
        headers = {"Authorization": f"Bearer {token}"}

        r = client.post("/api/v1/admin/sql/query", json={"sql": long_sql}, headers=headers)

    assert r.status_code == 400


def test_list_tables_returns_sql_allow_list():
    with TestClient(app) as client:
        token = _login(client)
        headers = {"Authorization": f"Bearer {token}"}

        r = client.get("/api/v1/admin/tables", headers=headers)

    assert r.status_code == 200
    tables = r.json()["tables"]
    assert "investment_rows" in tables
    assert "allowed_users" not in tables
    assert "backup_snapshot" not in tables


def test_get_table_page_paginates_investment_rows():
    seed_if_empty()

    with TestClient(app) as client:
        token = _login(client)
        headers = {"Authorization": f"Bearer {token}"}

        r = client.get("/api/v1/admin/tables/investment_rows?page=1&page_size=2", headers=headers)

    assert r.status_code == 200
    body = r.json()
    assert body["table_name"] == "investment_rows"
    assert len(body["rows"]) == 2
    assert body["page"] == 1
    assert body["page_size"] == 2
    assert body["total"] >= 2


def test_get_table_page_rejects_table_outside_allow_list():
    with TestClient(app) as client:
        token = _login(client)
        headers = {"Authorization": f"Bearer {token}"}

        r = client.get("/api/v1/admin/tables/allowed_users", headers=headers)

    assert r.status_code == 404


def _merge_text_with(update_owner: str, new_no: str, new_owner: str, extra_header: str | None = None) -> str:
    """기존 1행(담당자만 교체)+신규 1행으로 이뤄진 병합용 텍스트를 만든다."""
    lines = _base_dat_text().splitlines()
    header = lines[0].split("\t")
    owner_idx = header.index("담당자")
    no_idx = header.index("NO")

    row0 = lines[1].split("\t")
    row0[owner_idx] = update_owner

    new_row = [""] * len(header)
    new_row[no_idx] = new_no
    new_row[owner_idx] = new_owner

    out_header = header
    out_rows = [row0, new_row]
    if extra_header is not None:
        out_header = header + [extra_header]
        out_rows = [r + ["값"] for r in out_rows]

    text_lines = ["\t".join(out_header)] + ["\t".join(r) for r in out_rows]
    return "\n".join(text_lines)


def test_merge_validate_classifies_insert_and_update_rows():
    seed_if_empty()
    base_df = read_dat(BASE_FILE)
    next_no = str(int(base_df["NO"].astype(int).max()) + 1)

    merge_text = _merge_text_with("병합테스트담당자", next_no, "신규행담당자")

    with TestClient(app) as client:
        token = _login(client)
        headers = {"Authorization": f"Bearer {token}"}

        r = client.post("/api/v1/admin/import/merge/validate", json={"text": merge_text}, headers=headers)

    assert r.status_code == 200
    body = r.json()
    assert body["ok"] is True
    assert body["insert_count"] == 1
    assert body["update_count"] == 1
    actions = {a["no"]: a["action"] for a in body["row_actions"]}
    assert actions[next_no] == "추가"


def test_merge_commit_inserts_and_updates_without_deleting_other_rows():
    seed_if_empty()
    base_df = read_dat(BASE_FILE)
    original_row_count = len(base_df)
    next_no = str(int(base_df["NO"].astype(int).max()) + 1)

    merge_text = _merge_text_with("병합테스트담당자", next_no, "신규행담당자")

    with TestClient(app) as client:
        token = _login(client)
        headers = {"Authorization": f"Bearer {token}"}

        r = client.post("/api/v1/admin/import/merge/commit", json={"text": merge_text}, headers=headers)
        assert r.status_code == 200
        body = r.json()
        assert body["status"] == "ok"
        assert body["inserted"] == 1
        assert body["updated"] == 1

        backup_path = DATA_DIR / "backups" / body["backup_file"]
        assert backup_path.exists()

        raw = client.get("/api/v1/admin/raw-data", headers=headers).json()

    rows_by_no = {row["NO"]: row for row in raw["rows"]}
    assert len(raw["rows"]) == original_row_count + 1
    assert rows_by_no[str(int(base_df.loc[0, "NO"]))]["담당자"] == "병합테스트담당자"
    assert rows_by_no[next_no]["담당자"] == "신규행담당자"


def test_merge_commit_auto_registers_new_custom_column():
    seed_if_empty()
    base_df = read_dat(BASE_FILE)
    next_no = str(int(base_df["NO"].astype(int).max()) + 1)

    merge_text = _merge_text_with(
        "병합테스트담당자", next_no, "신규행담당자", extra_header="새컬럼"
    )

    with TestClient(app) as client:
        token = _login(client)
        headers = {"Authorization": f"Bearer {token}"}

        r = client.post("/api/v1/admin/import/merge/commit", json={"text": merge_text}, headers=headers)
        assert r.status_code == 200
        assert r.json()["new_columns"] == ["새컬럼"]

        raw = client.get("/api/v1/admin/raw-data", headers=headers).json()

    columns = {c["key"] for c in raw["columns"]}
    assert "새컬럼" in columns

    rows_by_no = {row["NO"]: row for row in raw["rows"]}
    # 병합에 포함되지 않은 기존 행은 새 컬럼이 빈 값으로 자동 채워져야 한다.
    untouched_no = str(int(base_df.loc[2, "NO"]))
    assert rows_by_no[untouched_no]["새컬럼"] == ""
    assert rows_by_no[next_no]["새컬럼"] == "값"


def test_merge_does_not_break_subsequent_full_replace_import():
    """병합 모드 사용 후에도 기존 전체교체 경로가 회귀 없이 정상 동작해야 한다."""
    seed_if_empty()
    base_df = read_dat(BASE_FILE)
    next_no = str(int(base_df["NO"].astype(int).max()) + 1)
    merge_text = _merge_text_with("병합테스트담당자", next_no, "신규행담당자")

    with TestClient(app) as client:
        token = _login(client)
        headers = {"Authorization": f"Bearer {token}"}

        merge_r = client.post("/api/v1/admin/import/merge/commit", json={"text": merge_text}, headers=headers)
        assert merge_r.status_code == 200

        replace_r = client.post(
            "/api/v1/admin/import/commit", json={"text": _base_dat_text()}, headers=headers
        )
        assert replace_r.status_code == 200
        assert replace_r.json()["row_count"] == len(base_df)

        raw = client.get("/api/v1/admin/raw-data", headers=headers).json()

    # 전체교체 후에는 병합으로 추가했던 신규 행이 다시 사라져 있어야 한다(전체교체=완전 대체).
    assert all(row["NO"] != next_no for row in raw["rows"])
    assert len(raw["rows"]) == len(base_df)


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


def test_import_commit_with_year_param_only_affects_that_year():
    """`?year=2027`로 전체교체를 반영해도 2026년 데이터는 전혀 영향받지 않는다."""
    seed_if_empty(2026)
    seed_if_empty(2027)

    base_2026_df = read_dat(BASE_FILE)

    # 2027년 텍스트에서 첫 행의 담당자 값을 바꿔, 반영 여부를 구분 가능하게 한다.
    lines = _base_dat_text().splitlines()
    header = lines[0].split("\t")
    owner_idx = header.index("담당자")
    row1 = lines[1].split("\t")
    row1[owner_idx] = "27년전용교체테스트"
    lines[1] = "\t".join(row1)
    edited_text_for_2027 = "\n".join(lines)

    with TestClient(app) as client:
        token = _login(client)
        headers = {"Authorization": f"Bearer {token}"}

        r = client.post(
            "/api/v1/admin/import/commit",
            params={"year": 2027},
            json={"text": edited_text_for_2027},
            headers=headers,
        )
        assert r.status_code == 200
        assert r.json()["row_count"] == len(read_dat(BASE_FILE))

        raw_2027 = client.get("/api/v1/admin/raw-data", params={"year": 2027}, headers=headers).json()
        raw_2026 = client.get("/api/v1/admin/raw-data", params={"year": 2026}, headers=headers).json()

    assert raw_2027["rows"][0]["담당자"] == "27년전용교체테스트"
    # 2026년은 여전히 원본 그대로 — 행 수와 첫 행 담당자가 bleed 없이 그대로다.
    assert len(raw_2026["rows"]) == len(base_2026_df)
    assert raw_2026["rows"][0]["담당자"] != "27년전용교체테스트"


def test_merge_commit_with_year_param_does_not_bleed_into_other_year():
    seed_if_empty(2026)
    seed_if_empty(2027)

    merge_text = _merge_text_with("27년병합테스트담당자", "9001", "27년신규행담당자")

    with TestClient(app) as client:
        token = _login(client)
        headers = {"Authorization": f"Bearer {token}"}

        before_2026 = client.get("/api/v1/admin/raw-data", params={"year": 2026}, headers=headers).json()

        r = client.post(
            "/api/v1/admin/import/merge/commit",
            params={"year": 2027},
            json={"text": merge_text},
            headers=headers,
        )
        assert r.status_code == 200
        assert r.json()["inserted"] == 1
        assert r.json()["updated"] == 1

        after_2026 = client.get("/api/v1/admin/raw-data", params={"year": 2026}, headers=headers).json()
        after_2027 = client.get("/api/v1/admin/raw-data", params={"year": 2027}, headers=headers).json()

    rows_2027_by_no = {row["NO"]: row for row in after_2027["rows"]}
    assert rows_2027_by_no["9001"]["담당자"] == "27년신규행담당자"
    # 2026년 쪽은 행 수·내용이 그대로 — 2027년 병합이 전혀 새지 않았다.
    assert after_2026 == before_2026
    assert all(row["NO"] != "9001" for row in after_2026["rows"])
