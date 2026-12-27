"""legacy web_new5_transfer_minus_detail.py의 공통 함수 이식."""
from __future__ import annotations

import re

import numpy as np
import pandas as pd

from app.config import CURRENT_YEAR
from app.data.columns import COL


def money_eok(value: float | int | None) -> float:
    if value is None or pd.isna(value):
        return 0.0
    return float(value) / 100_000_000


def fmt_eok(value: float | int | None, digit: int = 1) -> str:
    return f"{money_eok(value):,.{digit}f} 억"


def fmt_pct(value: float | int | None, digit: int = 1) -> str:
    if value is None or pd.isna(value):
        return "0.0 %"
    return f"{float(value):,.{digit}f} %"


def safe_divide(numerator: float, denominator: float) -> float:
    if denominator is None or denominator == 0 or pd.isna(denominator):
        return 0.0
    return float(numerator) / float(denominator)


def clean_money_series(series: pd.Series) -> pd.Series:
    cleaned = (
        series.astype(str)
        .str.replace("원", "", regex=False)
        .str.replace(",", "", regex=False)
        .str.replace(" ", "", regex=False)
        .str.strip()
    )
    cleaned = cleaned.replace({"": "0", "nan": "0", "None": "0", "-": "0"})
    return pd.to_numeric(cleaned, errors="coerce").fillna(0)


def extract_month(value, year: int = CURRENT_YEAR) -> int | None:
    """날짜/월 표기 텍스트에서 월을 추출한다.

    `year`는 "YYYY-MM" 형식 엄격 매칭에만 쓰인다(기본값은 전역 CURRENT_YEAR=2026) —
    다년도 데이터(2027년 등)를 다루는 호출부는 그 연도를 넘겨야 "2027-03" 같은
    표기가 정확히 매칭된다. 안 넘겨도 그다음 느슨한 fallback 정규식이 대부분의
    "YYYY-MM" 표기에서 월을 그대로 뽑아내므로 기존 호출부는 고칠 필요 없다.
    """
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return None

    if isinstance(value, (int, float)) and not pd.isna(value):
        month = int(value)
        return month if 1 <= month <= 12 else None

    text = str(value).strip()

    if not text:
        return None

    match = re.search(r"(1[0-2]|[1-9])\s*월", text)
    if match:
        return int(match.group(1))

    match = re.search(rf"{year}[-./](1[0-2]|0?[1-9])", text)
    if match:
        return int(match.group(1))

    match = re.search(r"(?:^|[-./])(1[0-2]|0?[1-9])(?:$|[-./])", text)
    if match:
        return int(match.group(1))

    if text.isdigit():
        month = int(text)
        return month if 1 <= month <= 12 else None

    return None


def parse_month_list(value) -> list[int]:
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return []

    text = str(value).strip()

    if not text:
        return []

    month_matches = re.findall(r"(1[0-2]|[1-9])\s*월", text)

    if month_matches:
        return [int(m) for m in month_matches]

    months = []

    for token in re.split(r"[,/|;]+", text):
        month = extract_month(token)

        if month is not None:
            months.append(month)

    return months


def parse_money_list(value) -> list[float]:
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return []

    text = str(value).strip()

    if not text:
        return []

    text = text.replace("원", "").replace(" ", "")

    if any(sep in text for sep in ["/", "|", ";"]):
        tokens = re.split(r"[/|;]+", text)
        amounts = []

        for token in tokens:
            token = token.replace(",", "").strip()

            if not token:
                continue

            try:
                amounts.append(float(token))
            except ValueError:
                continue

        return amounts

    money_patterns = re.findall(r"\d{1,3}(?:,\d{3})+|\d+", text)

    amounts = []

    for token in money_patterns:
        token = token.replace(",", "").strip()

        if not token:
            continue

        try:
            amounts.append(float(token))
        except ValueError:
            continue

    return amounts


def unique_sorted(series: pd.Series) -> list[str]:
    values = [
        str(v).strip()
        for v in series.dropna().unique().tolist()
        if str(v).strip()
    ]

    return sorted(values)


def is_contract_completed(row: pd.Series) -> bool:
    """계약완료 판정: IT-PMS구분(Y/N)이 입력되어 있으면 완료(값이 없으면 미완료)."""
    return bool(str(row.get(COL["it_pms_type"], "")).strip())


def format_contract_type(value) -> str:
    """IT-PMS구분(Y/N) -> 상세 리스트 "계약완료구분" 표시값. 미완료 건은 빈 문자열."""
    text = str(value).strip().upper()

    if text == "Y":
        return "IT-PMS"
    if text == "N":
        return "IT-PMS외"

    return ""


def progress_stage_label(value) -> str:
    """기성_월(progress_month) 리스트 개수 -> 기성단계 계산값("N차"). 기록 없으면 빈 문자열."""
    count = len(parse_month_list(value))
    return f"{count}차" if count > 0 else ""


def progress_total_amount(value) -> float:
    """기성_금액(progress_amount) 리스트 합계 -> 기성처리금액_합계 계산값."""
    return float(sum(parse_money_list(value)))


def is_review_completed(row: pd.Series) -> bool:
    """심의완료 판정: 센터장_심의필요='필요'면 센터장 심의 승인, 아니면 팀장 심의 승인 기준."""
    if str(row.get(COL["center_need"], "")).strip() == "필요":
        return str(row.get(COL["center_opinion"], "")).strip() == "승인"
    return str(row.get(COL["leader_opinion"], "")).strip() == "승인"


# 계획구분(plan_type) "탈락" 2종 — 이 둘만 고정 목록이고, 그 외 비공백 값은 전부
# "진행" 카테고리로 자동 인식한다(2026-12-27, "26년이월" 같은 새 계획구분 값이
# 추가돼도 코드 수정 없이 막대/KPI에 반영되도록 하는 설계 — app/calc/stage.py 참고).
EXIT_PLAN_TYPES = ("타팀이관", "Drop")


def is_known_plan_type(value) -> bool:
    """계획구분에 값이 입력되어 있는지(공백 제외) — "전체 투자계획" 스코프 판정."""
    return bool(str(value).strip())


def is_progress_plan_type(value) -> bool:
    """계획구분이 탈락 2종(타팀이관/Drop)이 아닌 "진행" 값인지 — "진행 투자계획" 스코프 판정."""
    text = str(value).strip()
    return bool(text) and text not in EXIT_PLAN_TYPES
