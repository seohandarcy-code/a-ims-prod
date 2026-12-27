"""drop 기성단계/기성처리금액_합계/실행품의금액 — 계산값/폐지로 전환

입력 양식 정리 3단계 — 기성단계(progress_stage)/기성처리금액_합계(executed_amount)는
더 이상 원본 입력이 아니라 기성_월(progress_month)/기성_금액(progress_amount)에서
읽기 시점에 계산되는 값이 된다(app/data/normalize.py, "기성단계"/"기성처리금액_합계"
파생 컬럼 — DB에는 저장하지 않는다. 집행률과 동일한 패턴). 실행품의금액
(execution_po_amount)은 더 이상 쓰지 않으며, 이 값을 분모로 쓰던 곳(집행률, "계약
완료"/"투자 집행율" KPI 등)은 전부 계약금액_입력(contract_amount_input)으로
교체되었다 — docs/db-migration-roadmap.md 참고.

0004/0005와 동일하게, investment_rows의 실제 DB 컬럼명은 COL의 "키"(영문)다.
새 입력 컬럼을 추가하는 게 아니라 기존 progress_month/progress_amount/
contract_amount_input으로 계산하므로 백필이 필요 없다 — 단순 3개 컬럼 drop.

Revision ID: 0006_drop_progress_exec_fields
Revises: 0005_add_it_pms_type
Create Date: 2026-12-27
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op

# alembic_version.version_num이 varchar(32)라 리비전 ID 길이를 32자 이내로 유지해야
# 한다(원래 쓰려던 "0006_drop_progress_execution_fields"는 35자라 PostgreSQL에서
# StringDataRightTruncation으로 실패 — 로컬 PostgreSQL에 실제 적용해보고 발견했다.
# 트랜잭션 DDL이라 실패 시 컬럼 drop까지 전부 롤백되어 데이터 손실은 없었다).
revision = "0006_drop_progress_exec_fields"
down_revision = "0005_add_it_pms_type"
branch_labels = None
depends_on = None

_DROPPED_COLUMNS = ["progress_stage", "executed_amount", "execution_po_amount"]


def upgrade() -> None:
    with op.batch_alter_table("investment_rows") as batch_op:
        for column in _DROPPED_COLUMNS:
            batch_op.drop_column(column)


def downgrade() -> None:
    # 스키마만 되돌린다 — 지워진 원본 데이터(기성단계/기성처리금액_합계/실행품의금액)
    # 자체는 복구되지 않는다.
    with op.batch_alter_table("investment_rows") as batch_op:
        for column in _DROPPED_COLUMNS:
            batch_op.add_column(sa.Column(column, sa.Text(), nullable=False, server_default=""))
