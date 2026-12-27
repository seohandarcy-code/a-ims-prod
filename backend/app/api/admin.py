"""관리자 전용 원본 데이터 조회/편집/CSV 다운로드 API."""
from __future__ import annotations

import csv
import io
import logging
from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import Response
from sqlalchemy import func, select

from app.api.deps import require_admin
from app.config import DATA_DIR
from app.data.columns import COL, FIELD_PLACEHOLDERS, FIELD_TYPES
from app.data.field_lineage import build_field_lineage
from app.calc.wbs_summary import WbsSummaryError, build_wbs_summary
from app.data.loader import parse_dat_text
from app.data.store import DataStore, InvalidFieldError, RowNotFoundError, get_store
from app.db.engine import engine
from app.db.export import export_to_dat
from app.db.import_check import check_import_dataframe
from app.db.import_merge import check_import_merge
from app.db.models import metadata
from app.db.seed import replace_all_from_dataframe
from app.db.sql_dump import generate_full_sql_dump
from app.db.sql_query import SQL_ALLOWED_TABLES, SqlQueryError, run_select_sql
from app.schemas.admin import (
    AddColumnRequest,
    FieldLineageResponse,
    ImportCheckResponse,
    ImportCommitResponse,
    ImportTextRequest,
    MergeCheckResponse,
    MergeCommitResponse,
    RawDataResponse,
    RowActionResponse,
    RowColumn,
    RowEditRequest,
    RowResponse,
    SqlQueryRequest,
    SqlQueryResponse,
    TableListResponse,
    TablePageResponse,
    WbsSummaryRequest,
    WbsSummaryResponse,
)
from app.schemas.auth import StatusResponse

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/v1/admin", tags=["admin"], dependencies=[Depends(require_admin)])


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


@router.get("/field-lineage", response_model=FieldLineageResponse)
def get_field_lineage() -> FieldLineageResponse:
    """입력값 -> 계산값 -> 화면 관계 문서(관리자 "데이터 흐름" 탭). DB/연도와 무관한
    정적 문서라 store 의존성이 필요 없다 — app/data/field_lineage.py 참고."""
    return FieldLineageResponse(**build_field_lineage())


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
def export_dat(store: DataStore = Depends(get_store)) -> Response:
    """운영 DB 상태(선택된 연도)를 .dat 백업 스냅샷으로 내려받는다.

    로컬 개발 환경에서는 이 파일을 backend/scripts/reseed_from_dat.py로 재시딩해
    운영 DB의 최신 데이터를 그대로 이어받아 개발할 수 있다.
    """
    raw_df = store.get_raw_df()
    dat_bytes = raw_df.to_csv(sep="\t", index=False).encode("utf-8-sig")

    return Response(
        content=dat_bytes,
        media_type="text/tab-separated-values",
        headers={"Content-Disposition": 'attachment; filename="investment_backup.dat"'},
    )


@router.get("/export/column-types")
def export_column_types(store: DataStore = Depends(get_store)) -> dict[str, str]:
    """export/dat과 함께 내려받아 재시딩 시 커스텀 컬럼 타입(text/money/date)을 복원한다."""
    return store.get_column_types()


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
    export_to_dat(backup_path, types_path, year=store.year)

    replace_all_from_dataframe(df, {}, year=store.year)
    store.refresh()

    logger.info(
        "관리자 데이터 붙여넣기 재시딩 완료: rows=%d, 교체 전 상태 백업=%s", result.row_count, backup_path.name
    )

    return ImportCommitResponse(status="ok", row_count=result.row_count, backup_file=backup_path.name)


@router.post("/import/merge/validate", response_model=MergeCheckResponse)
def validate_merge_import(payload: ImportTextRequest, store: DataStore = Depends(get_store)) -> MergeCheckResponse:
    """붙여넣은 텍스트를 증분 병합(upsert)으로 반영해도 안전한지 미리 검증하고, 행별 추가/갱신을 미리 보여준다."""
    df = _parse_import_text(payload.text)
    result = check_import_merge(df, store.get_raw_df())

    return MergeCheckResponse(
        ok=result.ok,
        errors=result.errors,
        row_count=result.row_count,
        column_count=result.column_count,
        custom_columns=result.custom_columns,
        preview_rows=result.preview_rows,
        row_actions=[
            RowActionResponse(row_number=a.row_number, no=a.no, action=a.action) for a in result.row_actions
        ],
        insert_count=result.insert_count,
        update_count=result.update_count,
    )


@router.post("/import/merge/commit", response_model=MergeCommitResponse)
def commit_merge_import(payload: ImportTextRequest, store: DataStore = Depends(get_store)) -> MergeCommitResponse:
    """검증을 통과한 붙여넣기 텍스트를 증분 병합(upsert)으로 반영한다 — 전체 교체(/import/commit)와 달리 삭제는 하지 않는다."""
    df = _parse_import_text(payload.text)
    result = check_import_merge(df, store.get_raw_df())

    if not result.ok:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="; ".join(result.errors))

    backups_dir = DATA_DIR / "backups"
    backups_dir.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    backup_path = backups_dir / f"{timestamp}.dat"
    types_path = backups_dir / f"{timestamp}.types.json"
    export_to_dat(backup_path, types_path, year=store.year)

    merge_result = store.merge_from_dataframe(df)

    logger.info(
        "관리자 데이터 병합 가져오기 완료: 추가=%d, 갱신=%d, 신규컬럼=%s, 반영 전 상태 백업=%s",
        merge_result.inserted,
        merge_result.updated,
        merge_result.new_columns,
        backup_path.name,
    )

    return MergeCommitResponse(
        status="ok",
        inserted=merge_result.inserted,
        updated=merge_result.updated,
        new_columns=merge_result.new_columns,
        backup_file=backup_path.name,
    )


def _stringify_row(row: dict[str, Any]) -> dict[str, str]:
    return {str(k): "" if v is None else str(v) for k, v in row.items()}


@router.post("/sql/query", response_model=SqlQueryResponse)
def run_sql_query(payload: SqlQueryRequest) -> SqlQueryResponse:
    """읽기 전용 SQL 조회 — 허용 테이블만, 최대 1000행, 5초 제한(app/db/sql_query.py)."""
    try:
        result = run_select_sql(engine, payload.sql)
    except SqlQueryError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    rows = [_stringify_row(dict(zip(result.columns, row))) for row in result.rows]

    return SqlQueryResponse(columns=result.columns, rows=rows, row_count=result.row_count, truncated=result.truncated)


@router.post("/sql/query/csv")
def run_sql_query_csv(payload: SqlQueryRequest) -> Response:
    """SQL 조회 결과를 행 수 제한 없이 재실행해 CSV로 다운로드한다."""
    try:
        result = run_select_sql(engine, payload.sql, max_rows=10_000_000)
    except SqlQueryError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(result.columns)
    for row in result.rows:
        writer.writerow(["" if v is None else v for v in row])

    return Response(
        content=buffer.getvalue().encode("utf-8-sig"),
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="sql_query_result.csv"'},
    )


@router.post("/wbs-summary", response_model=WbsSummaryResponse)
def preview_wbs_summary(payload: WbsSummaryRequest) -> WbsSummaryResponse:
    """WBS 집행 현황 붙여넣기를 Step(10/20/30/40/50/80)별 집계표로 미리보기한다.

    기존 데이터 테이블(investment_rows)과 전혀 무관한 독립 도구 — DB를
    건드리지 않는다.
    """
    df = _parse_import_text(payload.text)
    try:
        result = build_wbs_summary(df)
    except WbsSummaryError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    return WbsSummaryResponse(
        columns=result.columns, rows=result.rows, row_count=result.row_count, ignored_row_count=result.ignored_row_count
    )


@router.post("/wbs-summary/csv")
def download_wbs_summary_csv(payload: WbsSummaryRequest) -> Response:
    """같은 붙여넣기 텍스트를 다시 집계해 CSV로 내려준다."""
    df = _parse_import_text(payload.text)
    try:
        result = build_wbs_summary(df)
    except WbsSummaryError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(result.columns)
    for row in result.rows:
        writer.writerow([row.get(col, "") for col in result.columns])

    return Response(
        content=buffer.getvalue().encode("utf-8-sig"),
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="wbs_summary.csv"'},
    )


@router.get("/tables", response_model=TableListResponse)
def list_tables() -> TableListResponse:
    """SQL 콘솔과 동일한 허용 테이블 목록을 반환한다(app/db/sql_query.py의 단일 소스)."""
    return TableListResponse(tables=list(SQL_ALLOWED_TABLES))


@router.get("/tables/{table_name}", response_model=TablePageResponse)
def get_table_page(table_name: str, page: int = 1, page_size: int = 50) -> TablePageResponse:
    """허용 목록 테이블을 페이지 단위로 조회한다 — SQL을 몰라도 테이블을 들여다볼 수 있게 한다."""
    if table_name not in SQL_ALLOWED_TABLES:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"조회할 수 없는 테이블입니다: {table_name}")

    table = metadata.tables[table_name]
    page = max(1, page)
    page_size = max(1, min(page_size, 200))
    offset = (page - 1) * page_size

    with engine.connect() as conn:
        total = conn.execute(select(func.count()).select_from(table)).scalar_one()
        result = conn.execute(select(table).offset(offset).limit(page_size))
        columns = list(result.keys())
        rows = [_stringify_row(dict(row)) for row in result.mappings().all()]

    return TablePageResponse(
        table_name=table_name,
        columns=columns,
        rows=rows,
        total=total or 0,
        page=page,
        page_size=page_size,
    )
