"""add screen_settings.sort_order (admin tab reordering)

Revision ID: 0008_add_screen_settings_order
Revises: 0007_add_screen_settings
Create Date: 2026-12-27
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0008_add_screen_settings_order"
down_revision = "0007_add_screen_settings"
branch_labels = None
depends_on = None

_KNOWN_SCREENS = [
    ("dashboard-2026", 0),
    ("dashboard-2027", 1),
]


def upgrade() -> None:
    op.add_column(
        "screen_settings", sa.Column("sort_order", sa.Integer(), nullable=False, server_default="0")
    )

    # 지금 순서(26년 -> 27년)를 그대로 백필한다 — 끄는 것과 마찬가지로 순서도
    # 바뀌는 건 관리자가 "화면 관리" 탭에서 직접 한다.
    for key, order in _KNOWN_SCREENS:
        op.execute(
            sa.text("UPDATE screen_settings SET sort_order = :order WHERE screen_key = :key").bindparams(
                order=order, key=key
            )
        )


def downgrade() -> None:
    op.drop_column("screen_settings", "sort_order")
