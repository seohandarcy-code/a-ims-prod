"""legacy normalize_data / infer_current_month 이식."""
from __future__ import annotations

from datetime import datetime
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

from app.calc.helpers import (
    clean_money_series,
    extract_month,
    parse_month_list,
    progress_stage_label,
    progress_total_amount,
)
from app.config import CURRENT_MONTH_OVERRIDE, CURRENT_YEAR
from app.data.columns import COL, MONEY_COLS


class MissingColumnsError(RuntimeError):
    def __init__(self, missing_cols: list[str]):
        self.missing_cols = missing_cols
        super().__init__(f"필수 컬럼이 누락되었습니다: {', '.join(missing_cols)}")


def normalize_data(df: pd.DataFrame, year: int = CURRENT_YEAR) -> pd.DataFrame:
    df = df.copy()

    # NO만 진짜로 필수다 — 숫자 변환/중복 검사/병합 시 "추가·갱신" 판정의 유일한
    # 식별자라 컬럼 자체가 없으면 어느 행이 어느 행인지 맞춰볼 방법이 없다. 그 외
    # 컬럼은 붙여넣은 데이터에 없어도 빈 문자열로 채워 진행한다 — 쓰기 레이어
    # (app/db/seed.py.replace_all_from_dataframe, DataStore.add_row)는 이미
    # 이렇게 관대하게 짜여 있는데 이 검증 단계만 전체 컬럼을 요구해 "투자 계획
    # 리스트" 외 컬럼을 아직 안 채운 붙여넣기를 불필요하게 막고 있었다(2026-12-27).
    no_col = COL["no"]
    if no_col not in df.columns:
        raise MissingColumnsError([no_col])

    for header in COL.values():
        if header not in df.columns:
            df[header] = ""

    df[COL["no"]] = pd.to_numeric(df[COL["no"]], errors="coerce").fillna(0).astype(int)

    for c in MONEY_COLS:
        df[c] = clean_money_series(df[c])

    text_cols = [c for c in df.columns if c not in MONEY_COLS and c != COL["no"]]

    for c in text_cols:
        df[c] = df[c].where(df[c].notna(), "").astype(str).str.strip()

    df["담당자변경"] = np.where(
        df[COL["owner_before"]].astype(str).str.strip()
        == df[COL["owner"]].astype(str).str.strip(),
        "변경없음",
        "변경",
    )

    df["투자명변경"] = np.where(
        df[COL["title_before"]].astype(str).str.strip()
        == df[COL["title"]].astype(str).str.strip(),
        "변경없음",
        "변경",
    )

    # 기성단계/기성처리금액_합계는 더 이상 원본 입력이 아니라 기성_월/기성_금액에서
    # 계산한다(2026-12-27, 입력 양식 정리 3단계) — 기성_월 리스트 개수를 "N차"로,
    # 기성_금액 리스트 합계를 기성처리금액_합계로 삼는다.
    df["기성단계"] = df[COL["progress_month"]].map(progress_stage_label)
    df["기성처리금액_합계"] = df[COL["progress_amount"]].map(progress_total_amount)

    # 분모를 기본품의금액이 아니라 계약금액_입력으로 쓴다 — 종합현황 KPI "투자 집행율"과
    # 같은 기준으로 통일해, 상세리스트 집행률과 KPI 집행율이 같은 건에 대해 다르게 보이지
    # 않게 한다(2026-08-11 오너 요청). 분모는 2026-12-27부터 실행품의금액 대신
    # 계약금액_입력을 쓴다 — 화면은 이미 이 금액을 "계약금액"으로 표시하고 있었다.
    df["집행률"] = np.where(
        df[COL["contract_amount_input"]] > 0,
        df["기성처리금액_합계"] / df[COL["contract_amount_input"]] * 100,
        0,
    )

    df["심의예정월_숫자"] = df[COL["leader_plan_month"]].map(lambda v: extract_month(v, year))
    df["심의진행월_숫자"] = df[COL["review_month"]].map(lambda v: extract_month(v, year))

    return df


def infer_current_month(df: pd.DataFrame, year: int = CURRENT_YEAR) -> int:
    if CURRENT_MONTH_OVERRIDE is not None and 1 <= CURRENT_MONTH_OVERRIDE <= 12:
        return CURRENT_MONTH_OVERRIDE

    months: list[int] = []

    if COL["progress_month"] in df.columns:
        for value in df[COL["progress_month"]]:
            months.extend(parse_month_list(value))

    if COL["review_month"] in df.columns:
        for value in df[COL["review_month"]]:
            month = extract_month(value, year)

            if month is not None:
                months.append(month)

    if COL["leader_date"] in df.columns:
        for value in df[COL["leader_date"]]:
            month = extract_month(value, year)

            if month is not None:
                months.append(month)

    months = [m for m in months if 1 <= m <= 12]

    if months:
        return max(months)

    return datetime.now(ZoneInfo("Asia/Seoul")).month
