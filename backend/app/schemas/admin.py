"""관리자 원본 데이터 조회/편집 API 요청·응답 모델."""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel


class RowColumn(BaseModel):
    key: str
    label: str
    type: Literal["text", "money", "month", "date", "month_list", "money_list", "status"] = "text"
    placeholder: str | None = None
    deletable: bool = False


class RawDataResponse(BaseModel):
    columns: list[RowColumn]
    rows: list[dict[str, str]]
    has_backup: bool


class RowEditRequest(BaseModel):
    fields: dict[str, str]


class RowResponse(BaseModel):
    row: dict[str, str]


class AddColumnRequest(BaseModel):
    name: str
    type: Literal["text", "money", "date"] = "text"


class ImportTextRequest(BaseModel):
    text: str


class ImportCheckResponse(BaseModel):
    ok: bool
    errors: list[str]
    row_count: int
    column_count: int
    current_row_count: int
    custom_columns: list[str]
    preview_rows: list[dict[str, str]]


class ImportCommitResponse(BaseModel):
    status: str
    row_count: int
    backup_file: str


class RowActionResponse(BaseModel):
    row_number: int
    no: str
    action: Literal["추가", "갱신"]


class MergeCheckResponse(BaseModel):
    ok: bool
    errors: list[str]
    row_count: int
    column_count: int
    custom_columns: list[str]
    preview_rows: list[dict[str, str]]
    row_actions: list[RowActionResponse]
    insert_count: int
    update_count: int


class MergeCommitResponse(BaseModel):
    status: str
    inserted: int
    updated: int
    new_columns: list[str]
    backup_file: str


class SqlQueryRequest(BaseModel):
    sql: str


class SqlQueryResponse(BaseModel):
    columns: list[str]
    rows: list[dict[str, str]]
    row_count: int
    truncated: bool


class TableListResponse(BaseModel):
    tables: list[str]


class TablePageResponse(BaseModel):
    table_name: str
    columns: list[str]
    rows: list[dict[str, str]]
    total: int
    page: int
    page_size: int


class FieldLineageInput(BaseModel):
    key: str
    label: str
    used: bool


class FieldLineageComputed(BaseModel):
    key: str
    label: str
    source_fields: list[str]
    formula: str
    used: bool


class FlowNode(BaseModel):
    key: str
    label: str
    type: Literal["input", "computed"]
    sources: list["FlowNode"] = []


FlowNode.model_rebuild()


class ScreenFlow(BaseModel):
    screen: str
    flows: list[FlowNode]


class FieldLineageResponse(BaseModel):
    inputs: list[FieldLineageInput]
    computed: list[FieldLineageComputed]
    screens: list[ScreenFlow]


class WbsSummaryRequest(BaseModel):
    text: str


class WbsSummaryResponse(BaseModel):
    columns: list[str]
    rows: list[dict[str, object]]
    row_count: int
    ignored_row_count: int
