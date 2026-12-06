"""legacy read_dat / detect_delimiter 이식."""
from __future__ import annotations

import io
from pathlib import Path

import pandas as pd


def detect_delimiter(path: str | Path, encoding: str) -> str:
    with open(path, "r", encoding=encoding, errors="ignore") as f:
        first_line = f.readline()

    candidates = ["\t", "|", ";"]
    counts = {sep: first_line.count(sep) for sep in candidates}
    best_sep = max(counts, key=counts.get)

    return best_sep if counts[best_sep] > 0 else "\t"


def read_dat(path: str | Path) -> pd.DataFrame:
    encodings = ["utf-8-sig", "utf-8", "cp949", "euc-kr"]
    last_error: Exception | None = None

    for encoding in encodings:
        try:
            sep = detect_delimiter(path, encoding)

            df = pd.read_csv(
                path,
                sep=sep,
                dtype=str,
                encoding=encoding,
                keep_default_na=False,
                na_values=[],
            )

            df.columns = [str(c).strip() for c in df.columns]
            df = df.loc[:, [c for c in df.columns if c and not c.startswith("Unnamed")]]

            return df

        except Exception as exc:  # noqa: BLE001
            last_error = exc
            continue

    raise RuntimeError(f"DAT 파일을 읽지 못했습니다: {path}\n{last_error}")


def parse_dat_text(text: str) -> pd.DataFrame:
    """관리자가 .dat 형식 그대로 붙여넣은 텍스트를 read_dat()과 동일한 규칙으로 파싱한다.

    파일이 아니라 이미 디코딩된 문자열이 입력이므로 인코딩 감지는 필요 없고,
    구분자 감지(탭/`|`/`;`)와 컬럼 정리 규칙만 read_dat()과 동일하게 맞춘다.
    """
    first_line = text.splitlines()[0] if text.strip() else ""
    candidates = ["\t", "|", ";"]
    counts = {sep: first_line.count(sep) for sep in candidates}
    best_sep = max(counts, key=counts.get)
    sep = best_sep if counts[best_sep] > 0 else "\t"

    df = pd.read_csv(
        io.StringIO(text),
        sep=sep,
        dtype=str,
        keep_default_na=False,
        na_values=[],
    )

    df.columns = [str(c).strip() for c in df.columns]
    df = df.loc[:, [c for c in df.columns if c and not c.startswith("Unnamed")]]

    return df
