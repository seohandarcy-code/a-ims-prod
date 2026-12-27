"""add screen_settings (admin screen-visibility toggle)

Revision ID: 0007_add_screen_settings
Revises: 0006_drop_progress_exec_fields
Create Date: 2026-12-27
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0007_add_screen_settings"
down_revision = "0006_drop_progress_exec_fields"
branch_labels = None
depends_on = None

_KNOWN_SCREENS = [
    ("dashboard-2026", "26년 투자 종합현황"),
    ("dashboard-2027", "27년 투자 종합현황"),
]


def upgrade() -> None:
    screen_settings = op.create_table(
        "screen_settings",
        sa.Column("screen_key", sa.Text(), primary_key=True),
        sa.Column("label", sa.Text(), nullable=False),
        sa.Column("enabled", sa.Boolean(), nullable=False, server_default="1"),
    )

    # 현재 두 탭 모두 표시 중인 상태를 그대로 유지한 채 시딩한다 — 끄는 건
    # 관리자가 "화면 관리" 탭에서 직접 한다.
    op.bulk_insert(
        screen_settings,
        [{"screen_key": key, "label": label, "enabled": True} for key, label in _KNOWN_SCREENS],
    )


def downgrade() -> None:
    op.drop_table("screen_settings")
