"""입력값 -> 계산값 -> 화면 관계를 보여주는 관리자 "데이터 흐름" 탭의 데이터 소스.

이 모듈은 DB/연도와 무관한 순수 정적 문서다 — 코드가 COL을 실제로 어떻게 쓰는지와
별개로, "그 값이 어느 화면에 보이는지"는 사람이 직접 적어 둔 설명이다.

유지보수 컨벤션(2026-12-28 재설계): **손으로 유지하는 건 COMPUTED_FIELDS(계산식)와
SCREEN_USAGE(어느 화면이 어느 필드를 쓰는지) 둘뿐이다.** 입력->계산 체인(어떤 입력이
어떤 계산을 거쳐 최종적으로 화면에 닿는지)은 COMPUTED_FIELDS의 source_fields를
재귀적으로 따라가 build_field_lineage()가 자동으로 조립한다 — 예전처럼 입력 필드 쪽에
"계산: 담당자변경" 같은 텍스트를 화면 목록과 섞어 손으로 따로 적어두지 않는다(그 둘이
어긋나면, 예컨대 COL["plan_out"]이 실제로는 어디서도 읽히지 않는데도 화면 텍스트가 남아
있던 사고처럼, 틀린 채로 방치되기 쉽다 — 2026-12-27 재검토 중 grep으로 COL["plan_out"]
참조 0건을 확인하고서 발견).

**앞으로 COL(app/data/columns.py)이나 계산 컬럼(app/data/normalize.py, app/calc/*)을
바꿀 때마다 COMPUTED_FIELDS/SCREEN_USAGE를 함께 갱신한다** — 입력 양식 정리를 계속해
나가면서 입력->계산->화면 연결 관계가 항상 최신으로 문서화되도록 세운 컨벤션이다.
"""
from __future__ import annotations

from app.data.columns import COL

# 계산(파생)값 — COL에 없는, normalize_data()/app/calc/* 단계에서 만들어지는 값.
# source_fields는 COL 키 또는 다른 COMPUTED_FIELDS 키를 가리킨다(어느 쪽인지는
# build_field_lineage()가 COL/COMPUTED_FIELDS 소속 여부로 직접 판별하므로, 과거처럼
# "...(계산값)" 같은 괄호 표시를 따로 달아둘 필요가 없다).
COMPUTED_FIELDS: dict[str, dict] = {
    "담당자변경": {
        "label": "담당자변경",
        "source_fields": ["owner_before", "owner"],
        "formula": "담당자(변경전) != 담당자 -> \"변경\", 같으면 \"변경없음\"",
    },
    "투자명변경": {
        "label": "투자명변경",
        "source_fields": ["title_before", "title"],
        "formula": "투자명(변경전) != 투자명 -> \"변경\", 같으면 \"변경없음\"",
    },
    "기성단계": {
        "label": "기성단계",
        "source_fields": ["progress_month"],
        "formula": "기성_월 슬래시 리스트 개수 -> \"N차\" (기록 없으면 빈 문자열)",
    },
    "기성처리금액_합계": {
        "label": "기성처리금액_합계",
        "source_fields": ["progress_amount"],
        "formula": "기성_금액 슬래시 리스트 합계",
    },
    "집행률": {
        "label": "집행률",
        "source_fields": ["기성처리금액_합계", "contract_amount_input"],
        "formula": "기성처리금액_합계 / 계약금액_입력 * 100",
    },
    "계약완료구분": {
        "label": "계약완료구분",
        "source_fields": ["it_pms_type"],
        "formula": "Y -> \"IT-PMS\", N -> \"IT-PMS외\", 공란 -> 공란",
    },
    "심의예정월_숫자": {
        "label": "심의예정월_숫자",
        "source_fields": ["leader_plan_month"],
        "formula": "팀장심의예정 텍스트에서 월 숫자 추출(extract_month)",
    },
    "심의진행월_숫자": {
        "label": "심의진행월_숫자",
        "source_fields": ["review_month"],
        "formula": "심의진행_월 텍스트에서 월 숫자 추출(extract_month)",
    },
}

# 화면이 실제로 쓰는 필드 전부 — (화면 설명, COL 키 또는 COMPUTED_FIELDS 키) 쌍의
# 평면 리스트. "관리자 원본 데이터"(원본 데이터 편집 그리드)는 COL 전체에 공통이라
# build_field_lineage()가 COL을 순회해 자동으로 만들고, 여기에는 적지 않는다.
#
# 2026-12-27 재검토에서 발견: COL["plan_out"](계획_외, Y/N 입력)는 실제로는 코드
# 어디에서도 읽히지 않는다(퍼널의 "plan_out" 막대는 전혀 다른 필드인 plan_type이
# "계획외"일 때를 가리키는 내부 변수명일 뿐) — 예전 문서에 있던 거짓 항목이라 여기엔
# 넣지 않았다. 1단계(기본품의완료 등)에서 삭제한 유령 필드들과 같은 상태이므로 다음
# 입력 양식 정리 라운드의 삭제 후보다(이번 라운드 범위 밖, 삭제는 별도 확인 후 진행).
SCREEN_USAGE: list[tuple[str, str]] = [
    ("조직 트리(사이드바)", "team"),
    ("조직 트리(사이드바)", "org"),
    ("조직 트리(사이드바)", "part"),
    ("상세 리스트", "org"),
    ("상세 리스트", "part"),
    ("조직별 집계 차트", "org"),
    ("상세 리스트", "owner"),
    ("상세 리스트", "wbs"),
    ("상세 리스트", "title"),
    ("상세 리스트", "plan_type"),
    ("종합현황 퍼널", "plan_type"),
    ("KPI 전체/진행 투자계획", "plan_type"),
    ("상세 리스트(심의예정월)", "leader_plan_month"),
    ("기준월 자동 추정(infer_current_month)", "leader_date"),
    ("상세 리스트(심의월)", "review_month"),
    ("기준월 자동 추정(infer_current_month)", "review_month"),
    ("상세 리스트(팀장심의)", "leader_opinion"),
    ("종합현황 퍼널(심의완료 판정)", "leader_opinion"),
    ("종합현황 퍼널(심의완료 판정)", "center_need"),
    ("상세 리스트(센터장심의)", "center_opinion"),
    ("종합현황 퍼널(심의완료 판정)", "center_opinion"),
    ("상세 리스트(투자비 연초계획)", "planned_cost"),
    ("상세 리스트", "invest_cost"),
    ("KPI 전체 투자금액", "invest_cost"),
    ("조직별 집계 차트", "invest_cost"),
    ("상세 리스트", "increase"),
    ("상세 리스트(예산전용, 마이너스 표시)", "transfer"),
    ("월별 집행 차트", "progress_month"),
    ("기준월 자동 추정(infer_current_month)", "progress_month"),
    ("월별 집행 차트", "progress_amount"),
    ("월별 집행 차트(예측 누적선)", "progress_month_pred"),
    ("월별 집행 차트(예측 누적선)", "progress_amount_pred"),
    ("상세 리스트(계약월)", "contract_month_input"),
    ("월별 계약 차트", "contract_month_input"),
    ("상세 리스트(계약금액)", "contract_amount_input"),
    ("월별 계약 차트", "contract_amount_input"),
    ("종합현황 퍼널(IT-PMS외/IT-PMS)", "it_pms_type"),
    ("상세 리스트", "investment_complete"),
    ("KPI 투자 완료", "investment_complete"),
    ("종합현황 퍼널(정산 완료)", "investment_complete"),
    ("상세 리스트(집행금액)", "기성처리금액_합계"),
    ("KPI 투자완료 정산액", "기성처리금액_합계"),
    ("조직별/단계별 집행 요약(상세현황 숨김 탭)", "기성처리금액_합계"),
    ("상세 리스트(집행률)", "집행률"),
    ("KPI 투자 집행율", "집행률"),
    ("월별 누적집행률 차트", "집행률"),
    ("상세 리스트", "계약완료구분"),
    ("월별 진행 흐름 필터(month_key)", "심의예정월_숫자"),
]


def _resolve_node(field_key: str) -> dict:
    """field_key에서 시작하는 흐름 트리를 만든다.

    COMPUTED_FIELDS에 있으면 그 source_fields를 재귀적으로 따라가 "입력들이 모여
    계산값이 되는" 트리를 만들고, 아니면(COL 키) 더 이상 갈 곳 없는 입력 노드를
    반환한다.
    """
    computed = COMPUTED_FIELDS.get(field_key)
    if computed is None:
        return {
            "key": field_key,
            "label": COL.get(field_key, field_key),
            "type": "input",
            "sources": [],
        }
    return {
        "key": field_key,
        "label": computed["label"],
        "type": "computed",
        "sources": [_resolve_node(src) for src in computed["source_fields"]],
    }


def _build_forward_adjacency() -> dict[str, list[str]]:
    """source_field -> 그 source_field를 쓰는 계산 필드 키 목록."""
    adjacency: dict[str, list[str]] = {}
    for computed_key, computed in COMPUTED_FIELDS.items():
        for src in computed["source_fields"]:
            adjacency.setdefault(src, []).append(computed_key)
    return adjacency


def _reaches_any_screen(
    field_key: str,
    screen_fields: set[str],
    forward_adj: dict[str, list[str]],
    _seen: set[str] | None = None,
) -> bool:
    """field_key가 (직접이든 계산 체인을 몇 단계 거치든) 실제로 화면 어딘가에 닿는지."""
    if field_key in screen_fields:
        return True
    seen = _seen if _seen is not None else set()
    if field_key in seen:
        return False
    seen.add(field_key)
    return any(
        _reaches_any_screen(next_key, screen_fields, forward_adj, seen)
        for next_key in forward_adj.get(field_key, [])
    )


def build_field_lineage() -> dict:
    screen_fields = {field_key for _, field_key in SCREEN_USAGE}
    forward_adj = _build_forward_adjacency()

    inputs = [
        {
            "key": key,
            "label": label,
            "used": _reaches_any_screen(key, screen_fields, forward_adj),
        }
        for key, label in COL.items()
    ]
    computed = [
        {
            "key": key,
            "label": field["label"],
            "source_fields": field["source_fields"],
            "formula": field["formula"],
            "used": _reaches_any_screen(key, screen_fields, forward_adj),
        }
        for key, field in COMPUTED_FIELDS.items()
    ]

    screens: dict[str, list[dict]] = {}
    admin_raw_usage = [("관리자 원본 데이터", key) for key in COL]
    for screen, field_key in admin_raw_usage + SCREEN_USAGE:
        screens.setdefault(screen, []).append(_resolve_node(field_key))

    return {
        "inputs": inputs,
        "computed": computed,
        "screens": [{"screen": screen, "flows": flows} for screen, flows in screens.items()],
    }
