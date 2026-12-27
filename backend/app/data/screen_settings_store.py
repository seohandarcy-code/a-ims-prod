"""관리자 "화면 관리" 탭의 화면/탭 사용여부·순서(screen_settings) CRUD.

app/auth/access_store.py와 같은 성격 — 투자 데이터가 아니라 "어느 탭을 보여줄지/어떤
순서로 보여줄지"만 관리하는 얇은 flat 메타데이터라 DataStore(pandas 캐시)에 얹지 않고
engine을 직접 쓴다. 알려진 screen_key 목록(KNOWN_SCREENS)이 유일한 정답이고, DB 행이
없거나 지워졌어도 거기 있는 키는 항상 enabled=True + KNOWN_SCREENS 선언 순서로 자동
복구된다(upsert_bootstrap_admin과 같은 방어적 패턴 — 테스트 DB처럼 마이그레이션 데이터
시딩을 거치지 않고 metadata.create_all()만 돈 환경에서도 동일하게 동작해야 하므로 필수).
"""
from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy import select

from app.db.engine import engine
from app.db.models import screen_settings

KNOWN_SCREENS: list[tuple[str, str]] = [
    ("dashboard-2026", "26년 투자 종합현황"),
    ("dashboard-2027", "27년 투자 종합현황"),
]
_KNOWN_KEYS = [key for key, _ in KNOWN_SCREENS]


@dataclass
class ScreenSetting:
    key: str
    label: str
    enabled: bool
    order: int


class ScreenSettingNotFoundError(RuntimeError):
    pass


class InvalidScreenOrderError(RuntimeError):
    pass


def list_all() -> list[ScreenSetting]:
    with engine.begin() as conn:
        rows = {row.screen_key: row for row in conn.execute(select(screen_settings)).fetchall()}

    settings = [
        ScreenSetting(
            key=key,
            label=label,
            enabled=bool(rows[key].enabled) if key in rows else True,
            order=rows[key].sort_order if key in rows else idx,
        )
        for idx, (key, label) in enumerate(KNOWN_SCREENS)
    ]
    return sorted(settings, key=lambda s: s.order)


def set_enabled(key: str, enabled: bool) -> ScreenSetting:
    known_labels = dict(KNOWN_SCREENS)
    if key not in known_labels:
        raise ScreenSettingNotFoundError(f"알 수 없는 화면입니다: {key}")

    with engine.begin() as conn:
        existing = conn.execute(
            select(screen_settings).where(screen_settings.c.screen_key == key)
        ).first()

        if existing is None:
            conn.execute(
                screen_settings.insert().values(
                    screen_key=key,
                    label=known_labels[key],
                    enabled=enabled,
                    sort_order=len(KNOWN_SCREENS),
                )
            )
        else:
            conn.execute(
                screen_settings.update()
                .where(screen_settings.c.screen_key == key)
                .values(enabled=enabled)
            )

    return next(s for s in list_all() if s.key == key)


def set_order(order: list[str]) -> list[ScreenSetting]:
    if sorted(order) != sorted(_KNOWN_KEYS):
        raise InvalidScreenOrderError(
            f"전체 화면 키를 정확히 한 번씩 포함해야 합니다: {', '.join(_KNOWN_KEYS)}"
        )

    known_labels = dict(KNOWN_SCREENS)

    with engine.begin() as conn:
        for idx, key in enumerate(order):
            existing = conn.execute(
                select(screen_settings).where(screen_settings.c.screen_key == key)
            ).first()

            if existing is None:
                conn.execute(
                    screen_settings.insert().values(
                        screen_key=key, label=known_labels[key], enabled=True, sort_order=idx
                    )
                )
            else:
                conn.execute(
                    screen_settings.update()
                    .where(screen_settings.c.screen_key == key)
                    .values(sort_order=idx)
                )

    return list_all()
