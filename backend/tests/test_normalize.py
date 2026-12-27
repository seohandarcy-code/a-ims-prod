"""app/data/normalize.py의 normalize_data() 필수 컬럼 완화를 검증한다.

2026-12-27 전에는 COL의 29개 헤더가 전부 있어야만 통과했다 — 27년 실데이터를
"투자 계획 리스트"만 채운 채 붙여넣다 보니 나머지 컬럼이 전부 "누락"으로 잡혀
거부되는 문제가 있었다. 이제 NO만 필수고, 그 외 컬럼은 없으면 빈 문자열로
채워 진행한다.
"""
from __future__ import annotations

import pandas as pd
import pytest

from app.data.columns import COL
from app.data.normalize import MissingColumnsError, normalize_data


def _minimal_df(**overrides: str) -> pd.DataFrame:
    row = {COL["no"]: "1", COL["org"]: "A팀", COL["title"]: "테스트 투자"}
    row.update(overrides)
    return pd.DataFrame([row])


def test_missing_no_column_raises() -> None:
    df = _minimal_df().drop(columns=[COL["no"]])

    with pytest.raises(MissingColumnsError):
        normalize_data(df)


def test_missing_other_columns_are_filled_blank() -> None:
    df = _minimal_df()
    assert COL["owner"] not in df.columns
    assert COL["contract_amount_input"] not in df.columns

    result = normalize_data(df)

    assert result.loc[0, COL["owner"]] == ""
    assert result.loc[0, COL["contract_amount_input"]] == 0
    assert result.loc[0, COL["org"]] == "A팀"
    assert result.loc[0, COL["title"]] == "테스트 투자"
