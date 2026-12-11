"""drop ERP등록/IRB심의/IT-PMS/계약완료구분, add IT-PMS구분(Y/N)

입력 양식 정리 2단계 — ERP등록/IRB심의/IT-PMS 3개 입력을 "IT-PMS구분"(Y/N) 하나로
대체한다(app/data/columns.py의 COL). "계약완료" 판정은 이제
`IT-PMS구분 값이 있는지`로 단순화되고(app/calc/helpers.py의 is_contract_completed),
기존 `계약완료구분`(contract_complete_flag)은 더 이상 원본 입력이 아니라
IT-PMS구분으로부터 계산되는 표시값(상세 리스트 "계약완료구분" 컬럼, "IT-PMS"/
"IT-PMS외")이 되어 DB 컬럼에서도 함께 제거한다 — docs/db-migration-roadmap.md 참고.

0004와 동일하게, investment_rows의 실제 DB 컬럼명은 COL의 "키"(영문)다
(COL의 "값"인 한글 헤더가 아님 — 0004에서 이 혼동으로 한 번 실패한 적이 있어
주의해서 영문 키로 작성한다).

Revision ID: 0005_add_it_pms_type
Revises: 0004_drop_legacy_po_fields
Create Date: 2026-12-11
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0005_add_it_pms_type"
down_revision = "0004_drop_legacy_po_fields"
branch_labels = None
depends_on = None

_DROPPED_COLUMNS = ["erp_registered", "irb_review", "it_pms", "contract_complete_flag"]
_ADDED_COLUMN = "it_pms_type"


def upgrade() -> None:
    # 기존 컬럼이 아직 남아있는 상태에서 먼저 컬럼을 추가하고(SQLite도 ADD COLUMN은
    # batch 없이 직접 지원) 값을 백필한 뒤에 drop해야, is_contract_completed()가
    # 기존에 "완료"로 판정하던 행들의 결과가 IT-PMS구분(Y/N)에도 그대로 보존된다 —
    # add+drop을 같은 batch_alter_table에서 한 번에 하면 SQLite는 테이블을 즉시
    # 재생성해버려서 중간에 백필할 기회가 없다.
    op.add_column("investment_rows", sa.Column(_ADDED_COLUMN, sa.Text(), nullable=False, server_default=""))

    op.execute(
        "UPDATE investment_rows SET it_pms_type = CASE "
        "WHEN TRIM(irb_review) = '완료' AND TRIM(it_pms) = '완료' AND TRIM(contract_month_input) <> '' THEN 'Y' "
        "WHEN TRIM(erp_registered) = '등록' THEN 'N' "
        "ELSE '' END"
    )

    with op.batch_alter_table("investment_rows") as batch_op:
        for column in _DROPPED_COLUMNS:
            batch_op.drop_column(column)


def downgrade() -> None:
    # 스키마만 되돌린다 — 지워진 원본 데이터(ERP등록/IRB심의/IT-PMS/계약완료구분) 자체는
    # 복구되지 않는다.
    with op.batch_alter_table("investment_rows") as batch_op:
        batch_op.drop_column(_ADDED_COLUMN)
        for column in _DROPPED_COLUMNS:
            batch_op.add_column(sa.Column(column, sa.Text(), nullable=False, server_default=""))
