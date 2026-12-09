"""WBS 집행 현황 붙여넣기 -> Step별(10/20/30/40/50/80) 집계표.

관리자가 엑셀에서 복사해 붙여넣는 원본은 investment_rows와 전혀 무관한 별도
포맷(WBS Element/WBS Desc./Step/... 12개 컬럼)이라, 이 모듈은 DB를 전혀
건드리지 않는 순수 파싱/집계 함수만 제공한다(app/api/admin.py의 두 엔드포인트가
이 함수를 호출해 미리보기 JSON과 CSV를 각각 만든다).
"""
from __future__ import annotations

from dataclasses import dataclass, field

import pandas as pd

from app.calc.helpers import clean_money_series

REQUIRED_COLUMNS = [
    "WBS Element",
    "WBS Desc.",
    "Step",
    "Block Type",
    "Setted Block",
    "Fiscal Year",
    "Month",
    "Balance E.Curr",
    "대표투자명",
    "센터",
    "팀",
    "담당자",
]

STEP_VALUES: list[int] = [10, 20, 30, 40, 50, 80]
STEP_COLUMNS: list[str] = [f"step({v})" for v in STEP_VALUES]
TOTAL_COLUMN = "총합계"
SUMMARY_COLUMNS: list[str] = ["WBS Element", "WBS Desc.", *STEP_COLUMNS, TOTAL_COLUMN]


class WbsSummaryError(ValueError):
    """사용자에게 그대로 보여줄 입력 오류(필수 컬럼 누락 등)."""


@dataclass
class WbsSummaryResult:
    columns: list[str] = field(default_factory=lambda: list(SUMMARY_COLUMNS))
    rows: list[dict[str, object]] = field(default_factory=list)
    row_count: int = 0
    ignored_row_count: int = 0


def build_wbs_summary(df: pd.DataFrame) -> WbsSummaryResult:
    missing = [c for c in REQUIRED_COLUMNS if c not in df.columns]
    if missing:
        raise WbsSummaryError(f"필수 컬럼이 누락되었습니다: {', '.join(missing)}")

    work = df.copy()
    work["__step"] = pd.to_numeric(work["Step"], errors="coerce")
    work["__amount"] = clean_money_series(work["Balance E.Curr"])

    in_scope = work["__step"].isin(STEP_VALUES)
    ignored_row_count = int((~in_scope).sum())
    scoped = work.loc[in_scope].copy()

    if scoped.empty:
        return WbsSummaryResult(rows=[], row_count=0, ignored_row_count=ignored_row_count)

    scoped["__step_col"] = scoped["__step"].astype(int).map(lambda v: f"step({v})")

    pivot = (
        scoped.pivot_table(
            index=["WBS Element", "WBS Desc."],
            columns="__step_col",
            values="__amount",
            aggfunc="sum",
            fill_value=0,
        )
        .reindex(columns=STEP_COLUMNS, fill_value=0)
        .reset_index()
    )
    pivot[TOTAL_COLUMN] = pivot[STEP_COLUMNS].sum(axis=1)
    pivot = pivot.sort_values(["WBS Element", "WBS Desc."]).reset_index(drop=True)

    rows = [
        {
            "WBS Element": r["WBS Element"],
            "WBS Desc.": r["WBS Desc."],
            **{col: float(r[col]) for col in STEP_COLUMNS},
            TOTAL_COLUMN: float(r[TOTAL_COLUMN]),
        }
        for _, r in pivot.iterrows()
    ]

    return WbsSummaryResult(rows=rows, row_count=len(rows), ignored_row_count=ignored_row_count)
