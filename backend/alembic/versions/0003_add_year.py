"""add 연도(year) dimension for multi-year dashboards (26년/27년 탭 분리)

Investment_rows/custom_column_defs/custom_column_values/backup_snapshot 전부
PK에 "연도"를 추가한다(app/db/models.py 참고). SQLite는 복합 PK로의 변경을
ALTER로 직접 할 수 없어, 테이블을 통째로 새 이름으로 바꾸고(metadata.create_all로
새 스키마를 만든 뒤) 데이터를 옮기는 방식으로 양쪍 dialect에 동일하게 적용한다.
기존 데이터는 전부 2026년으로 백필한다.

Revision ID: 0003_add_year
Revises: 0002_add_allowed_users
Create Date: 2026-12-09
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op

from app.data.columns import COL
from app.db.models import backup_snapshot, custom_column_defs, custom_column_values, investment_rows

revision = "0003_add_year"
down_revision = "0002_add_allowed_users"
branch_labels = None
depends_on = None

_DEFAULT_YEAR = 2026
# investment_rows의 "no"를 제외한 나머지 38개 컬럼(app/data/columns.py의 COL이
# 유일한 정답) — 기존 스키마와 새 스키마가 이 부분은 완전히 동일하다.
_CORE_COLS = [key for key in COL if key != "no"]


def _quoted(cols: list[str]) -> str:
    return ", ".join(f'"{c}"' for c in cols)


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)

    if "연도" in {c["name"] for c in inspector.get_columns("investment_rows")}:
        # 이미 연도 컬럼이 있는 DB(테스트 등 metadata.create_all로 최신 스키마를
        # 바로 만든 경우) — 할 일이 없다.
        return

    op.rename_table("investment_rows", "investment_rows_old")
    op.rename_table("custom_column_defs", "custom_column_defs_old")
    op.rename_table("custom_column_values", "custom_column_values_old")
    op.rename_table("backup_snapshot", "backup_snapshot_old")

    investment_rows.metadata.create_all(
        bind=bind, tables=[investment_rows, custom_column_defs, custom_column_values, backup_snapshot]
    )

    core_cols = _quoted(_CORE_COLS)
    op.execute(
        f'INSERT INTO investment_rows ("연도", "no", {core_cols}) '
        f'SELECT {_DEFAULT_YEAR}, "no", {core_cols} FROM investment_rows_old'
    )
    op.execute(
        'INSERT INTO custom_column_defs ("연도", "key", "col_type") '
        f'SELECT {_DEFAULT_YEAR}, "key", "col_type" FROM custom_column_defs_old'
    )
    op.execute(
        'INSERT INTO custom_column_values ("연도", "row_no", "column_key", "value") '
        f'SELECT {_DEFAULT_YEAR}, "row_no", "column_key", "value" FROM custom_column_values_old'
    )
    # backup_snapshot(단일슬롯 되돌리기 버퍼)은 옮기지 않고 비워둔다 — 다음 편집부터
    # 연도별로 새로 쌓인다(잃어도 되는 임시 버퍼일 뿐, 투자 데이터가 아니다).

    # custom_column_values_old가 investment_rows_old/custom_column_defs_old를 FK로
    # 참조하므로(자식) 먼저 지운다 — Postgres는 SQLite와 달리 DROP TABLE 시 FK
    # 참조가 남아있으면 바로 에러를 낸다(로컬 PostgreSQL 검증에서 실제로 확인).
    op.drop_table("custom_column_values_old")
    op.drop_table("custom_column_defs_old")
    op.drop_table("investment_rows_old")
    op.drop_table("backup_snapshot_old")


def downgrade() -> None:
    # 다년도 지원 이전(단일 연도) 스키마로 되돌린다 — 2026년만 남기고 다른 연도
    # 데이터는 버린다(단일 연도 스키마는 애초에 여러 연도를 못 담으므로 불가피하다).
    op.rename_table("investment_rows", "investment_rows_new")
    op.rename_table("custom_column_defs", "custom_column_defs_new")
    op.rename_table("custom_column_values", "custom_column_values_new")
    op.rename_table("backup_snapshot", "backup_snapshot_new")

    op.create_table(
        "investment_rows",
        sa.Column("no", sa.Integer(), primary_key=True, autoincrement=False),
        *[sa.Column(key, sa.Text(), nullable=False, server_default="") for key in _CORE_COLS],
    )
    op.create_table(
        "custom_column_defs",
        sa.Column("key", sa.Text(), primary_key=True),
        sa.Column("col_type", sa.Text(), nullable=False),
    )
    op.create_table(
        "custom_column_values",
        sa.Column("row_no", sa.Integer(), sa.ForeignKey("investment_rows.no", ondelete="CASCADE"), primary_key=True),
        sa.Column(
            "column_key", sa.Text(), sa.ForeignKey("custom_column_defs.key", ondelete="CASCADE"), primary_key=True
        ),
        sa.Column("value", sa.Text(), nullable=False, server_default=""),
    )
    op.create_table(
        "backup_snapshot",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=False),
        sa.Column("data_json", sa.Text(), nullable=False),
        sa.Column("custom_types_json", sa.Text(), nullable=False),
        sa.Column("created_at", sa.Text(), nullable=False),
    )

    core_cols = _quoted(_CORE_COLS)
    op.execute(
        f'INSERT INTO investment_rows ("no", {core_cols}) '
        f'SELECT "no", {core_cols} FROM investment_rows_new WHERE "연도" = {_DEFAULT_YEAR}'
    )
    op.execute(
        'INSERT INTO custom_column_defs ("key", "col_type") '
        f'SELECT "key", "col_type" FROM custom_column_defs_new WHERE "연도" = {_DEFAULT_YEAR}'
    )
    op.execute(
        'INSERT INTO custom_column_values ("row_no", "column_key", "value") '
        f'SELECT "row_no", "column_key", "value" FROM custom_column_values_new WHERE "연도" = {_DEFAULT_YEAR}'
    )

    op.drop_table("custom_column_values_new")
    op.drop_table("custom_column_defs_new")
    op.drop_table("investment_rows_new")
    op.drop_table("backup_snapshot_new")
