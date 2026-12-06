"""붙여넣기로 받은 데이터셋이 DB 전체 교체에 안전한지 사전 검증한다.

구조 검증(필수 컬럼 존재 등)은 새로 만들지 않고 app/data/normalize.py의
normalize_data()를 그대로 재사용한다 — DataStore가 매 로드마다 통과시키는
검증과 동일한 기준이어야, "검증은 통과했는데 실제로 반영하니 화면이 깨지는"
불일치가 생기지 않는다. normalize_data()가 잡지 않는 유일한 구멍인 NO 중복만
여기서 별도로 확인한다(DB 쪽에서는 PK 충돌로 늦게, 불친절하게 터짐).
"""
from __future__ import annotations

from dataclasses import dataclass, field

import pandas as pd

from app.data.columns import COL
from app.data.normalize import MissingColumnsError, normalize_data


@dataclass
class ImportCheckResult:
    ok: bool
    errors: list[str] = field(default_factory=list)
    row_count: int = 0
    column_count: int = 0
    custom_columns: list[str] = field(default_factory=list)
    preview_rows: list[dict[str, str]] = field(default_factory=list)


def check_import_dataframe(df: pd.DataFrame) -> ImportCheckResult:
    errors: list[str] = []

    if df.empty:
        errors.append("붙여넣은 데이터에 행이 없습니다.")

    no_col = COL["no"]
    if no_col in df.columns:
        counts = df[no_col].astype(str).str.strip().value_counts()
        duplicates = sorted(counts[counts > 1].index.tolist())
        if duplicates:
            errors.append(f"NO 값이 중복되었습니다: {', '.join(duplicates)}")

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

    return ImportCheckResult(
        ok=not errors,
        errors=errors,
        row_count=len(df),
        column_count=len(df.columns),
        custom_columns=custom_columns,
        preview_rows=preview_rows,
    )
