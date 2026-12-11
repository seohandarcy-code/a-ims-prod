"""drop unused legacy fields: 기본품의완료/계약등록/계약_월/기본품의금액

화면(종합현황/상세현황, 숨김 탭 포함) 어디에도 쓰이지 않는 "유령" 입력 필드로
확인되어 investment_rows에서 제거한다(app/data/columns.py의 COL이 더 이상
이 4개 키를 갖지 않음 — docs/db-migration-roadmap.md 참고).

PK((연도, no))나 FK 관계는 건드리지 않는 단순 컬럼 삭제라 batch_alter_table로
SQLite/PostgreSQL 양쪽에 동일하게 적용한다(SQLite는 batch 모드가 내부적으로
테이블을 재생성하고, PostgreSQL은 그대로 ALTER TABLE ... DROP COLUMN을 실행).

Revision ID: 0004_drop_legacy_po_fields
Revises: 0003_add_year
Create Date: 2026-12-11
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0004_drop_legacy_po_fields"
down_revision = "0003_add_year"
branch_labels = None
depends_on = None

#  investment_rows의 실제 DB 컬럼명은 COL의 "값"(한글 헤더, .dat 파일/계산 계층에서
#  쓰는 이름)이 아니라 "키"다(app/db/models.py가 `for key in COL`로 Column을 만듦) —
#  기본품의완료=po_done, 계약등록=contract_done, 계약_월=contract_month,
#  기본품의금액=po_amount.
_DROPPED_COLUMNS = ["po_done", "contract_done", "contract_month", "po_amount"]


def upgrade() -> None:
    with op.batch_alter_table("investment_rows") as batch_op:
        for column in _DROPPED_COLUMNS:
            batch_op.drop_column(column)


def downgrade() -> None:
    # 스키마만 되돌린다 — 지워진 데이터 자체는 복구되지 않는다.
    with op.batch_alter_table("investment_rows") as batch_op:
        for column in _DROPPED_COLUMNS:
            batch_op.add_column(sa.Column(column, sa.Text(), nullable=False, server_default=""))
