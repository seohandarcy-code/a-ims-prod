"""DB 전체를 다른 DB 인스턴스로 복제 가능한 SQL 텍스트(CREATE TABLE + INSERT)로 직렬화한다.

pg_dump 같은 외부 바이너리에 의존하지 않고 SQLAlchemy Core(테이블 메타데이터 +
literal_binds 컴파일)만으로 만든다 — 이 앱의 데이터 규모가 작아 성능 문제가
없고, SQLite/PostgreSQL 어느 쪽이 engine이든 동일한 코드로 동작한다.
"""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.dialects import postgresql
from sqlalchemy.schema import CreateTable

from app.db.engine import engine
from app.db.models import allowed_users, custom_column_defs, custom_column_values, investment_rows

# FK 의존성 순서(투자행 -> 커스텀컬럼정의 -> 커스텀컬럼값). allowed_users는 독립적이지만
# 같은 "운영 데이터 전체"로 취급해 함께 포함한다. backup_snapshot(단일 슬롯 되돌리기
# 버퍼)은 세션성 데이터일 뿐 복제 대상이 아니므로 제외한다.
_DUMP_TABLES = [investment_rows, custom_column_defs, custom_column_values, allowed_users]

# "다른 DB 인스턴스로 복제"가 목적이므로 항상 PostgreSQL 문법으로 컴파일한다 —
# 연결 중인 엔진이 SQLite(로컬 개발)여도 덤프 자체는 PostgreSQL에 그대로 복원
# 가능해야 한다(engine.dialect를 쓰면 로컬에서 뽑은 덤프가 SQLite 문법이 되어
# PostgreSQL에 못 쓰는 버그가 있었다).
_PG = postgresql.dialect()


def generate_full_sql_dump() -> str:
    lines: list[str] = []

    with engine.connect() as conn:
        for table in _DUMP_TABLES:
            create_sql = str(CreateTable(table).compile(dialect=_PG)).strip()
            lines.append(f"{create_sql};")

            rows = conn.execute(select(table)).mappings().all()
            for row in rows:
                insert_stmt = table.insert().values(**dict(row))
                compiled = insert_stmt.compile(
                    dialect=_PG,
                    compile_kwargs={"literal_binds": True},
                )
                lines.append(f"{compiled};")

            lines.append("")

    return "\n".join(lines)
