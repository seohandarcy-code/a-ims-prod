"""SQLAlchemy Core 테이블 정의.

ORM 클래스 대신 Core Table을 쓰는 이유: 이 앱은 처음부터 끝까지 pandas
DataFrame(한글 헤더)을 주고받는 구조라(app/data/store.py, app/calc/*),
행을 객체로 매핑하는 ORM보다 select()/insert() 결과를 바로 DataFrame으로
바꾸기 쉬운 Core 스타일이 더 잘 맞는다.

investment_rows의 컬럼 목록은 app/data/columns.py의 COL 딕셔너리에서
그대로 가져온다 — COL이 유일한 정답(single source of truth)이고, 여기서
필드를 다시 하드코딩하면 두 곳이 어긋날 위험이 생긴다.
"""
from __future__ import annotations

from sqlalchemy import Boolean, Column, ForeignKeyConstraint, Integer, MetaData, Table, Text

from app.data.columns import COL

metadata = MetaData()

# 2026-12-09: 다년도 운영(26년/27년 탭 분리) 착수 — "연도"를 투자 데이터의 1급 차원으로
# 추가한다. NO는 연도별로 다시 1부터 시작해도 되므로 PK를 (연도, NO) 복합키로 바꾼다.
# surrogate 자동증가 PK는 쓰지 않는다 — 전체교체/병합이 항상 "그 연도 범위"로 트랜잭션
# 단위로 이루어져(app/data/store.py), FK 안정성을 위한 surrogate PK가 꼭 필요하지 않다.
investment_rows = Table(
    "investment_rows",
    metadata,
    Column("연도", Integer, primary_key=True, autoincrement=False),
    Column("no", Integer, primary_key=True, autoincrement=False),
    *[
        Column(key, Text, nullable=False, server_default="")
        for key in COL
        if key != "no"
    ],
)

# 커스텀 컬럼(관리자가 런타임에 추가하는 컬럼)도 연도별로 독립 관리한다 — 26년에만
# 있는 임시 컬럼이 27년 쪽에는 아예 안 보이는 게 맞다는 판단.
custom_column_defs = Table(
    "custom_column_defs",
    metadata,
    Column("연도", Integer, primary_key=True, autoincrement=False),
    Column("key", Text, primary_key=True),
    Column("col_type", Text, nullable=False),
)

custom_column_values = Table(
    "custom_column_values",
    metadata,
    Column("연도", Integer, primary_key=True, autoincrement=False),
    Column("row_no", Integer, primary_key=True),
    Column("column_key", Text, primary_key=True),
    Column("value", Text, nullable=False, server_default=""),
    ForeignKeyConstraint(["연도", "row_no"], ["investment_rows.연도", "investment_rows.no"], ondelete="CASCADE"),
    ForeignKeyConstraint(["연도", "column_key"], ["custom_column_defs.연도", "custom_column_defs.key"], ondelete="CASCADE"),
)

# SSO 로그인 접근 제어 목록 — sso_id(SSO_USER_ID_CLAIM 클레임 값)가 여기 등록돼
# 있어야 로그인(세션 발급)이 허용된다(app/api/auth.py의 /sso/callback 참고).
# 투자 데이터를 사람별로 다르게 보여주는 행 단위 권한이 아니라, 누가 볼 수 있는지/
# 누가 admin인지만 관리하는 접근 제어 테이블이다.
allowed_users = Table(
    "allowed_users",
    metadata,
    Column("sso_id", Text, primary_key=True),
    Column("name", Text, nullable=False),
    Column("team", Text, nullable=False, server_default=""),
    Column("is_admin", Boolean, nullable=False, server_default="0"),
    Column("created_at", Text, nullable=False),
)

# 관리자 "화면 관리" 탭에서 켜고 끄는/순서를 바꾸는 화면·탭(2026-12-27, 26년/27년
# 종합현황 탭 토글 신설 + 순서 변경 추가) — allowed_users와 같은 성격의 단순 flat
# 메타데이터 테이블이다. 알려진 screen_key 목록은
# app/data/screen_settings_store.py의 KNOWN_SCREENS가 유일한 정답.
screen_settings = Table(
    "screen_settings",
    metadata,
    Column("screen_key", Text, primary_key=True),
    Column("label", Text, nullable=False),
    Column("enabled", Boolean, nullable=False, server_default="1"),
    Column("sort_order", Integer, nullable=False, server_default="0"),
)

# 연도별 단일 슬롯 백업 — 편집 직전 전체 상태를 JSON으로 통째로 저장해 "바로 이전
# 상태 1개"만 되돌릴 수 있게 한다(기존 REV_BACKUP_FILE과 동일한 의미). PK를 고정값
# id=1 대신 연도로 둬서, 연도별로 되돌리기가 서로 독립적으로 동작한다.
backup_snapshot = Table(
    "backup_snapshot",
    metadata,
    Column("연도", Integer, primary_key=True, autoincrement=False),
    Column("data_json", Text, nullable=False),
    Column("custom_types_json", Text, nullable=False),
    Column("created_at", Text, nullable=False),
)
