"""DB 스키마 준비 + 최초 시딩(.dat -> DB) + 전체 교체.

replace_all_from_dataframe()이 이 모듈의 핵심 공유 함수다 — 최초 시딩
(seed_if_empty), 로컬 개발 재시딩 CLI(backend/scripts/reseed_from_dat.py),
백업 복원(app/data/store.py.restore_backup)이 모두 이 함수 하나를 공유한다.
"동일 코드 경로로 처리"함으로써 세 시나리오가 서로 다르게 동작할 여지를 없앤다.
"""
from __future__ import annotations

import json
import logging

import pandas as pd
from sqlalchemy import delete, func, insert, select

from app.config import BASE_FILE, BASE_FILE_2027, CURRENT_YEAR, CUSTOM_COLUMN_TYPES_FILE, REV_FILE
from app.data.columns import COL
from app.data.loader import read_dat
from app.db.engine import engine
from app.db.models import custom_column_defs, custom_column_values, investment_rows, metadata

logger = logging.getLogger(__name__)

# 연도별 최초 시딩 소스. 2026년은 기존 운영 .dat(되돌리기 수정분이 있으면 그걸
# 우선), 2027년은 목업 데이터(backend/data/base/raw_2027_mock.dat) — 관리자가
# 실제 27년 데이터를 붙여넣기로 올리면 이후로는 다시 읽히지 않는다(26년과 동일한
# "최초 1회 시딩" 원칙). 새 연도를 추가하려면 여기에 한 줄만 추가하면 된다.
SEED_SOURCES: dict[int, object] = {
    CURRENT_YEAR: REV_FILE if REV_FILE.exists() else BASE_FILE,
    2027: BASE_FILE_2027,
}


def ensure_schema() -> None:
    metadata.create_all(engine)


def is_empty(year: int = CURRENT_YEAR) -> bool:
    with engine.connect() as conn:
        count = conn.execute(
            select(func.count()).select_from(investment_rows).where(investment_rows.c.연도 == year)
        ).scalar_one()
    return count == 0


def replace_all_from_dataframe(
    raw_df: pd.DataFrame, custom_column_types: dict[str, str] | None = None, year: int = CURRENT_YEAR
) -> None:
    """investment_rows/custom_column_*의 해당 연도 부분만 raw_df(한글 헤더 wide DataFrame) 내용으로 완전히 교체한다."""
    custom_column_types = custom_column_types or {}
    known_headers = set(COL.values())
    extra_headers = [c for c in raw_df.columns if c not in known_headers]

    core_records: list[dict[str, object]] = []
    custom_records: list[dict[str, object]] = []

    for _, row in raw_df.iterrows():
        no_value = int(pd.to_numeric(row.get(COL["no"], 0), errors="coerce") or 0)
        record: dict[str, object] = {"연도": year, "no": no_value}
        for key, header in COL.items():
            if key == "no":
                continue
            value = row.get(header, "")
            record[key] = "" if pd.isna(value) else str(value)
        core_records.append(record)

        for header in extra_headers:
            value = row.get(header, "")
            custom_records.append(
                {
                    "연도": year,
                    "row_no": no_value,
                    "column_key": header,
                    "value": "" if pd.isna(value) else str(value),
                }
            )

    custom_defs = [
        {"연도": year, "key": header, "col_type": custom_column_types.get(header, "text")}
        for header in extra_headers
    ]

    with engine.begin() as conn:
        conn.execute(delete(custom_column_values).where(custom_column_values.c.연도 == year))
        conn.execute(delete(custom_column_defs).where(custom_column_defs.c.연도 == year))
        conn.execute(delete(investment_rows).where(investment_rows.c.연도 == year))

        if core_records:
            conn.execute(insert(investment_rows), core_records)
        if custom_defs:
            conn.execute(insert(custom_column_defs), custom_defs)
        if custom_records:
            conn.execute(insert(custom_column_values), custom_records)


def seed_if_empty(year: int = CURRENT_YEAR) -> None:
    """그 연도가 비어있을 때만 연도별 시딩 소스(SEED_SOURCES)로부터 최초 1회 시딩한다.

    이미 그 연도에 데이터가 있으면 아무것도 하지 않는다 — 시딩 이후로는 DB가
    유일한 소스이고, 두 번 다시 .dat를 읽지 않는다. 연도마다 독립적으로 판단한다.
    """
    ensure_schema()

    if not is_empty(year):
        return

    source = SEED_SOURCES.get(year)
    if source is None:
        logger.info("%s년은 시딩 소스가 없어 빈 상태로 둡니다.", year)
        return

    logger.info("%s년 DB가 비어있어 %s 로부터 최초 시딩합니다.", year, source)
    raw_df = read_dat(source)

    custom_types: dict[str, str] = {}
    if year == CURRENT_YEAR and CUSTOM_COLUMN_TYPES_FILE.exists():
        with open(CUSTOM_COLUMN_TYPES_FILE, "r", encoding="utf-8-sig") as f:
            custom_types = json.load(f)

    replace_all_from_dataframe(raw_df, custom_types, year)
    logger.info("%s년 최초 시딩 완료: rows=%d", year, len(raw_df))
