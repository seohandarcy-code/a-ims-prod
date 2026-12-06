"""붙여넣은 데이터셋을 DB 전체 교체가 아니라 증분 병합(upsert)으로 반영해도
안전한지 사전 검증하고, 행별로 추가/갱신을 분류한다.

구조 검증(필수 컬럼 존재 등)은 app/db/import_check.py의 check_import_dataframe과
동일하게 normalize_data()를 재사용한다. 다만 NO 중복 검사는 "붙여넣은 내용
안에서"만 수행한다 — 병합은 DB 전체가 아니라 일부 행만 붙여넣을 수 있어야
하므로, "현재 DB 전체 기준 중복"이 아니라 "이번에 붙여넣은 내용 자체의 중복"만
문제로 본다.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal

import pandas as pd

from app.data.columns import COL
from app.data.normalize import MissingColumnsError, normalize_data


@dataclass
class RowAction:
    row_number: int  # 1-based, 붙여넣은 텍스트 내 순서
    no: str
    action: Literal["추가", "갱신"]


@dataclass
class MergeCheckResult:
    ok: bool
    errors: list[str] = field(default_factory=list)
    row_count: int = 0
    column_count: int = 0
    custom_columns: list[str] = field(default_factory=list)
    preview_rows: list[dict[str, str]] = field(default_factory=list)
    row_actions: list[RowAction] = field(default_factory=list)
    insert_count: int = 0
    update_count: int = 0


def _to_no_int(value: object) -> int | None:
    try:
        return int(float(str(value).strip()))
    except (TypeError, ValueError):
        return None


def check_import_merge(df: pd.DataFrame, current_raw_df: pd.DataFrame) -> MergeCheckResult:
    errors: list[str] = []

    if df.empty:
        errors.append("붙여넣은 데이터에 행이 없습니다.")

    no_col = COL["no"]
    if no_col in df.columns:
        counts = df[no_col].astype(str).str.strip().value_counts()
        duplicates = sorted(counts[counts > 1].index.tolist())
        if duplicates:
            errors.append(f"붙여넣은 내용 안에서 NO 값이 중복되었습니다: {', '.join(duplicates)}")

    try:
        normalize_data(df)
    except MissingColumnsError as exc:
        errors.append(str(exc))
    except Exception as exc:  # noqa: BLE001 - 원인을 그대로 화면에 보여주기 위함
        errors.append(f"데이터 형식 오류: {exc}")

    known_headers = set(COL.values())
    custom_columns = [c for c in df.columns if c not in known_headers]

    preview_rows = [
        {str(k): "" if pd.isna(v) else str(v) for k, v in row.items()} for _, row in df.head(5).iterrows()
    ]

    row_actions: list[RowAction] = []
    insert_count = 0
    update_count = 0

    if not errors and no_col in df.columns:
        existing_nos = (
            set(pd.to_numeric(current_raw_df[no_col], errors="coerce").dropna().astype(int).tolist())
            if no_col in current_raw_df.columns
            else set()
        )

        for idx, raw_no in enumerate(df[no_col], start=1):
            no_str = str(raw_no).strip()
            no_num = _to_no_int(raw_no)

            action: Literal["추가", "갱신"] = "갱신" if no_num in existing_nos else "추가"
            row_actions.append(RowAction(row_number=idx, no=no_str, action=action))
            if action == "추가":
                insert_count += 1
            else:
                update_count += 1

    return MergeCheckResult(
        ok=not errors,
        errors=errors,
        row_count=len(df),
        column_count=len(df.columns),
        custom_columns=custom_columns,
        preview_rows=preview_rows,
        row_actions=row_actions,
        insert_count=insert_count,
        update_count=update_count,
    )
