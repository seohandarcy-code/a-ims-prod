"""관리자 전용 원본 데이터 조회/편집/CSV 다운로드 API."""
from __future__ import annotations

import csv
import io
import logging
from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import Response
from sqlalchemy import text as sa_text
from sqlalchemy.exc import SQLAlchemyError

from app.api.deps import require_admin
from app.config import DATA_DIR
from app.data.columns import COL, FIELD_PLACEHOLDERS, FIELD_TYPES
from app.data.loader import parse_dat_text
from app.data.store import DataStore, InvalidFieldError, RowNotFoundError, get_store
from app.db.engine import engine
from app.db.export import export_to_dat, fetch_raw_dataframe
from app.db.import_check import check_import_dataframe
from app.db.seed import replace_all_from_dataframe
from app.db.sql_dump import generate_full_sql_dump
from app.schemas.admin import (
    AddColumnRequest,
    ImportCheckResponse,
    ImportCommitResponse,
    ImportTextRequest,
    RawDataResponse,
    RowColumn,
    RowEditRequest,
    RowResponse,
    SqlQueryRequest,
    SqlQueryResponse,
)
from app.schemas.auth import StatusResponse

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/v1/admin", tags=["admin"], dependencies=[Depends(require_admin)])

_SQL_ROW_LIMIT = 1000
_BLOCKED_SQL_KEYWORDS = (
    "insert", "update", "delete", "drop", "alter", "create",
    "attach", "detach", "pragma", "replace", "truncate", "grant", "revoke", "vacuum",
)


def _ensure_select_only(sql: str) -> str:
    """읽기 전용 조회 화면용 안전장치 — SELECT/WITH 단일 문장만 허용한다.

    관리자 전용 기능이라 DB 드라이버 레벨 read-only 트랜잭션까지는 두지 않고
    키워드 기반으로 막는다(이번 범위에서는 충분하다고 판단).
    """
    stripped = sql.strip().rstrip(";").strip()
    if not stripped:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="SQL을 입력하세요.")
    if ";" in stripped:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="한 번에 하나의 SELECT 문만 실행할 수 있습니다."
        )

    first_word = stripped.split(None, 1)[0].lower()
    if first_word not in ("select", "with"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="SELECT(또는 WITH) 조회만 허용됩니다."
        )

    lowered = f" {stripped.lower()} "
    for keyword in _BLOCKED_SQL_KEYWORDS:
        if f" {keyword} " in lowered or f" {keyword}(" in lowered:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"허용되지 않는 키워드가 포함되어 있습니다: {keyword}",
            )

    return stripped


def _parse_import_text(text_value: str) -> Any:
    try:
        return parse_dat_text(text_value)
    except Exception as exc:  # noqa: BLE001 - 원인을 그대로 보여주기 위함
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail=f"텍스트를 표 형식으로 해석하지 못했습니다: {exc}"
        ) from exc

_CUSTOM_TYPE_PLACEHOLDERS = {
    "money": "숫자만 입력",
    "date": "예: 2026-01-15",
}


def _row_to_dict(row: Any) -> dict[str, str]:
    return {str(k): "" if v is None else str(v) for k, v in row.items()}


@router.get("/raw-data", response_model=RawDataResponse)
def get_raw_data(store: DataStore = Depends(get_store)) -> RawDataResponse:
    raw_df = store.get_raw_df()
    custom_types = store.get_column_types()
    fixed_columns = set(COL.values())

    columns = []
    for col in raw_df.columns:
        col_type = FIELD_TYPES.get(col) or custom_types.get(col, "text")
        placeholder = FIELD_PLACEHOLDERS.get(col) or _CUSTOM_TYPE_PLACEHOLDERS.get(col_type)
        columns.append(
            RowColumn(
                key=col,
                label=col,
                type=col_type,
                placeholder=placeholder,
                deletable=col not in fixed_columns,
            )
        )

    rows = [_row_to_dict(row) for _, row in raw_df.iterrows()]
    return RawDataResponse(columns=columns, rows=rows, has_backup=store.has_backup())


@router.patch("/rows/{no}", response_model=RowResponse)
def edit_row(no: int, payload: RowEditRequest, store: DataStore = Depends(get_store)) -> RowResponse:
    try:
        row = store.edit_row(no, payload.fields)
    except RowNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except InvalidFieldError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    return RowResponse(row=_row_to_dict(row))


@router.post("/rows", response_model=RowResponse, status_code=status.HTTP_201_CREATED)
def add_row(payload: RowEditRequest, store: DataStore = Depends(get_store)) -> RowResponse:
    try:
        row = store.add_row(payload.fields)
    except InvalidFieldError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    return RowResponse(row=_row_to_dict(row))


@router.delete("/rows/{no}", response_model=StatusResponse)
def delete_row(no: int, store: DataStore = Depends(get_store)) -> StatusResponse:
    try:
        store.delete_row(no)
    except RowNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc

    return StatusResponse(status="ok")


@router.post("/rows/restore", response_model=StatusResponse)
def restore_backup(store: DataStore = Depends(get_store)) -> StatusResponse:
    try:
        store.restore_backup()
    except RowNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc

    return StatusResponse(status="ok")


@router.post("/columns", response_model=StatusResponse, status_code=status.HTTP_201_CREATED)
def add_column(payload: AddColumnRequest, store: DataStore = Depends(get_store)) -> StatusResponse:
    try:
        store.add_column(payload.name, payload.type)
    except InvalidFieldError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    return StatusResponse(status="ok")


@router.delete("/columns/{key}", response_model=StatusResponse)
def delete_column(key: str, store: DataStore = Depends(get_store)) -> StatusResponse:
    try:
        store.delete_column(key)
    except RowNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except InvalidFieldError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    return StatusResponse(status="ok")


@router.get("/export/csv")
def export_csv(store: DataStore = Depends(get_store)) -> Response:
    raw_df = store.get_raw_df()
    csv_bytes = raw_df.to_csv(index=False).encode("utf-8-sig")

    return Response(
        content=csv_bytes,
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="investment_raw_data.csv"'},
    )


@router.get("/export/dat")
def export_dat() -> Response:
    """운영 DB 상태를 .dat 백업 스냅샷으로 내려받는다.

    로컬 개발 환경에서는 이 파일을 backend/scripts/reseed_from_dat.py로 재시딩해
    운영 DB의 최신 데이터를 그대로 이어받아 개발할 수 있다.
    """
    raw_df, _custom_types = fetch_raw_dataframe()
    dat_bytes = raw_df.to_csv(sep="\t", index=False).encode("utf-8-sig")

    return Response(
        content=dat_bytes,
        media_type="text/tab-separated-values",
        headers={"Content-Disposition": 'attachment; filename="investment_backup.dat"'},
    )


@router.get("/export/column-types")
def export_column_types() -> dict[str, str]:
    """export/dat과 함께 내려받아 재시딩 시 커스텀 컬럼 타입(text/money/date)을 복원한다."""
    _raw_df, custom_types = fetch_raw_dataframe()
    return custom_types


@router.get("/export/sql")
def export_sql() -> Response:
    """DB 전체(투자 데이터+접근권한)를 다른 DB 인스턴스로 복제 가능한 SQL 덤프로 내려받는다."""
    dump_sql = generate_full_sql_dump()

    return Response(
        content=dump_sql.encode("utf-8"),
        media_type="application/sql",
        headers={"Content-Disposition": 'attachment; filename="investment_db_dump.sql"'},
    )


@router.post("/import/validate", response_model=ImportCheckResponse)
def validate_import(payload: ImportTextRequest, store: DataStore = Depends(get_store)) -> ImportCheckResponse:
    """붙여넣은 .dat 형식 텍스트가 DB 전체 교체에 안전한지 미리 검증한다(DB는 건드리지 않음)."""
    df = _parse_import_text(payload.text)
    result = check_import_dataframe(df)

    return ImportCheckResponse(
        ok=result.ok,
        errors=result.errors,
        row_count=result.row_count,
        column_count=result.column_count,
        current_row_count=len(store.get_raw_df()),
        custom_columns=result.custom_columns,
        preview_rows=result.preview_rows,
    )


@router.post("/import/commit", response_model=ImportCommitResponse)
def commit_import(payload: ImportTextRequest, store: DataStore = Depends(get_store)) -> ImportCommitResponse:
    """검증을 통과한 붙여넣기 텍스트로 DB 전체를 교체한다 — 교체 직전 상태는 자동으로 백업한다."""
    df = _parse_import_text(payload.text)
    result = check_import_dataframe(df)

    if not result.ok:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="; ".join(result.errors))

    backups_dir = DATA_DIR / "backups"
    backups_dir.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    backup_path = backups_dir / f"{timestamp}.dat"
    types_path = backups_dir / f"{timestamp}.types.json"
    export_to_dat(backup_path, types_path)

    replace_all_from_dataframe(df, {})
    store.refresh()

    logger.info(
        "관리자 데이터 붙여넣기 재시딩 완료: rows=%d, 교체 전 상태 백업=%s", result.row_count, backup_path.name
    )

    return ImportCommitResponse(status="ok", row_count=result.row_count, backup_file=backup_path.name)


def _stringify_row(row: dict[str, Any]) -> dict[str, str]:
    return {str(k): "" if v is None else str(v) for k, v in row.items()}


@router.post("/sql/query", response_model=SqlQueryResponse)
def run_sql_query(payload: SqlQueryRequest) -> SqlQueryResponse:
    """읽기 전용 SQL 조회 — SELECT/WITH 단일 문장만 허용, 결과는 최대 1000행까지 반환한다."""
    sql = _ensure_select_only(payload.sql)

    try:
        with engine.connect() as conn:
            result = conn.execute(sa_text(sql))
            columns = list(result.keys())
            fetched = result.mappings().fetchmany(_SQL_ROW_LIMIT + 1)
    except SQLAlchemyError as exc:
        raise HTTPException(status_code=400, detail=f"SQL 실행 오류: {exc}") from exc

    truncated = len(fetched) > _SQL_ROW_LIMIT
    rows = [_stringify_row(dict(row)) for row in fetched[:_SQL_ROW_LIMIT]]

    return SqlQueryResponse(columns=columns, rows=rows, row_count=len(rows), truncated=truncated)


@router.post("/sql/query/csv")
def run_sql_query_csv(payload: SqlQueryRequest) -> Response:
    """SQL 조회 결과를 행 수 제한 없이 재실행해 CSV로 다운로드한다."""
    sql = _ensure_select_only(payload.sql)

    try:
        with engine.connect() as conn:
            result = conn.execute(sa_text(sql))
            columns = list(result.keys())
            rows = result.mappings().fetchall()
    except SQLAlchemyError as exc:
        raise HTTPException(status_code=400, detail=f"SQL 실행 오류: {exc}") from exc

    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(columns)
    for row in rows:
        writer.writerow(["" if v is None else v for v in row.values()])

    return Response(
        content=buffer.getvalue().encode("utf-8-sig"),
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="sql_query_result.csv"'},
    )
