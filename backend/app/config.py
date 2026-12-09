from __future__ import annotations

import logging
import os
import secrets
import urllib.parse
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

logger = logging.getLogger(__name__)


def _getenv(name: str, default: str = "") -> str:
    """os.getenv(name, default)와 동일하되, 그 이름의 환경변수가 process에
    이미 존재하면서(빈 문자열이어도 "존재"로 침) 공백/빈 문자열이면 경고
    로그를 남긴다.

    load_dotenv()는 override=False라 OS 프로세스 환경에 같은 이름의 변수가
    이미 있으면(설사 빈 문자열이어도) .env 파일 값을 조용히 무시한다 —
    2026-10-13에 SSO_FLOW_MODE에서 실제로 겪은 문제(.env를 며칠간 고쳐도
    반영된 것처럼 안 보임, 원인은 PowerShell 세션에 같은 이름의 빈 환경변수가
    이미 떠 있었던 것으로 추정). 이 경고가 보이면 PowerShell에서
    `Test-Path Env:<이름>`으로 먼저 확인하고 `Remove-Item Env:<이름>`으로
    지운 뒤 재기동해볼 것. docs/db-migration-roadmap.md 4단계의 2026-10-13
    항목 참고.

    **일부러 모든 os.getenv() 호출에 다 쓰지 않는다** — DATABASE_URL/DB_HOST/
    DATA_DIR/CORS_ORIGINS처럼 "비어있음(미설정)"이 설치 대부분에서 정상적인
    기본 상태인 변수에 적용하면, 평범한 최초 구동에서도 매번 경고가 떠서
    오히려 신호 대비 잡음이 된다. 대신 AUTH_MODE/SSO_FLOW_MODE/
    SSO_USER_ID_CLAIM/ADMIN_BOOTSTRAP_PASSWORD처럼 "모드·자격 선택값이라
    명시적으로 다른 값을 기대하는 게 흔한" 변수에만 선택적으로 쓴다.
    """
    raw = os.environ.get(name)
    if raw is not None and raw.strip() == "":
        logger.warning(
            "%s 환경변수가 process에 존재하지만 빈 문자열입니다 — .env 파일 값이 "
            "override=False 때문에 무시되고 있을 수 있습니다. PowerShell에서 "
            "Test-Path Env:%s 로 확인, Remove-Item Env:%s 로 제거 후 재기동하세요.",
            name,
            name,
            name,
        )
    return os.getenv(name, default)


BACKEND_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BACKEND_DIR / os.getenv("DATA_DIR", "data")

BASE_DIR = DATA_DIR / "base"
DATA_REV_DIR = DATA_DIR / "data_rev"

# 2026-08-04: 팀/PJT/파트 3단계 조직 계층을 도입하며 raw_2026_07.dat(29컬럼, "조직" 단일
# 레벨)에서 raw_dt_new.dat(38컬럼, 팀/PJT/파트+9개 신규 컬럼)로 전환.
# 2026-08-05: 기성(집행) 데이터 정합성 수정 + 투자완료 컬럼이 추가된 raw_dt_new2.dat(39컬럼)로
# 재전환. 이전 파일들은 롤백용으로 base/ 아래 그대로 보존한다.
# 2026-08-06: 기준월(9월)보다 미래 시점이 "이미 실적"으로 잘못 기록된 3건(NO 12/18/31)을 바로잡은
# raw_dt_new2_rev.dat(컬럼 구조 동일, 39컬럼)로 교체. 상세 내역은 data/base/DATA_CHANGES2_rev.md 참고.
# 2026-09-17: 팀명 변경("A-Infra기술팀" → "인프라AX/PI기술팀")에 따라 `팀` 컬럼 값만 치환한
# raw_dt_new3.dat로 교체(그 외 컬럼 구조/값 동일). 상세는 data/base/DATA_CHANGES3.md 참고.
BASE_FILE = BASE_DIR / "raw_dt_new3.dat"
REV_FILE = DATA_REV_DIR / f"{BASE_FILE.stem}_rev.dat"

# 2026-12-09: 다년도 운영 착수(26년/27년 탭 분리) — 27년은 아직 실제 데이터가 없어
# 목업 시딩 소스를 둔다(app/db/seed.py.SEED_SOURCES). 관리자가 붙여넣기로 실제
# 27년 데이터를 올리면 이 파일은 더 이상 읽히지 않는다(26년이 .dat를 최초 1회만
# 쓰는 것과 동일한 원칙).
BASE_FILE_2027 = BASE_DIR / "raw_2027_mock.dat"

# 지금 화면에 탭으로 보여줄 연도 목록 — 새 연도가 생기면 이 목록 + seed.py의
# SEED_SOURCES만 늘리면 된다(스키마/DataStore/API는 전부 연도에 무관하게 동작).
AVAILABLE_YEARS: list[int] = [2026, 2027]

# 커스텀 컬럼(관리자가 추가한 컬럼)의 타입을 기억하는 sidecar 메타 파일 — DB 전환 이전
# 클론에서 최초 시딩할 때만 참고한다(app/db/seed.py.seed_if_empty). 시딩 이후로는
# custom_column_defs 테이블이 이 정보를 대신한다.
CUSTOM_COLUMN_TYPES_FILE = DATA_REV_DIR / "custom_column_types.json"

# 2026-09-16: No-DB 파일 스냅샷 방식에서 SQLite(1단계)로 전환. 위 BASE_FILE/REV_FILE은
# 이제 "최초 시딩" 소스로만 쓰이고, 이후 런타임 읽기/쓰기는 전부 DATABASE_URL을 거친다.
# 2026-09-17: PostgreSQL(2단계)을 로컬에서 검증. 접속 정보는 두 가지 방식을 모두
# 지원한다 — 우선순위 순서:
#   1) DATABASE_URL이 설정돼 있으면 그 값을 그대로 쓴다(로컬 개발처럼 값 하나로
#      충분한 경우 — 사람이 완성된 DSN 문자열을 직접 관리).
#   2) DATABASE_URL이 없고 DB_HOST가 설정돼 있으면 DB_HOST/DB_PORT/DB_NAME/DB_USER/
#      DB_PASSWORD를 조합해 DSN을 만든다(실제 배포 환경처럼 ConfigMap=host/port/name,
#      Secret=user/password로 나눠 관리하고 싶은 경우 — 사람이 DSN 문자열을 직접
#      조립하지 않아도 되고, user/password는 이 코드가 URL-safe하게 인코딩한다).
#   3) 둘 다 없으면 SQLite(fresh clone 기본값)로 폴백한다.
# docs/db-migration-roadmap.md, docs/ENV_AND_SECRETS.md, README.md "환경변수/Secret" 절 참고.
def _build_database_url() -> str:
    # DATABASE_URL/DB_HOST가 비어있는 건 SQLite 폴백(fresh clone 기본값)으로
    # 완전히 정상적인 상태라 _getenv()의 "존재하지만 빈 문자열" 경고 대상에서
    # 뺀다(아래 AUTH_MODE/SSO_FLOW_MODE 등과 달리, 여기는 "비어있음 자체가
    # 널리 쓰이는 정상 상태").
    database_url = os.getenv("DATABASE_URL", "").strip()
    if database_url:
        return database_url

    db_host = os.getenv("DB_HOST", "").strip()
    if db_host:
        db_port = os.getenv("DB_PORT", "5432").strip()
        db_name = os.getenv("DB_NAME", "ims").strip()
        db_user = urllib.parse.quote_plus(os.getenv("DB_USER", "").strip())
        db_password = urllib.parse.quote_plus(os.getenv("DB_PASSWORD", "").strip())
        return f"postgresql+psycopg://{db_user}:{db_password}@{db_host}:{db_port}/{db_name}"

    return f"sqlite:///{(DATA_DIR / 'app.db').as_posix()}"


DATABASE_URL = _build_database_url()

# 관리자 초기 비밀번호(서버 재기동 시 항상 이 값으로 리셋됨 — app/auth/state.py 참고).
# 비워두면 로컬 개발 편의를 위해 기존 기본값("0000")을 그대로 쓴다. 여러 서버에 배포할
# 때 전부 같은 잘 알려진 기본 비밀번호를 공유하지 않도록, 환경마다 Secret으로 다르게
# 주입할 수 있게 했다.
ADMIN_BOOTSTRAP_PASSWORD = _getenv("ADMIN_BOOTSTRAP_PASSWORD").strip() or "0000"

# 2026-09-18: SSO 연동(4단계) — 로그인 "수단"만 local(비밀번호) <-> sso(OIDC)로
# 바꾼다. 세션 발급/검증(app/auth/state.py의 AdminAuthStore._sessions)은 두 모드가
# 그대로 공유하므로, require_admin이나 admin.py 편집 엔드포인트는 이 스위치와
# 무관하게 전혀 손대지 않는다. 범위를 "로그인 수단 교체"로 좁혔기 때문에
# users/sso_identity 같은 개인별 계정 테이블은 만들지 않는다 — 지금처럼 인증에
# 성공하면 여전히 "admin" 역할 하나만 존재한다.
# docs/db-migration-roadmap.md 4단계, docs/ENV_AND_SECRETS.md, README.md
# "SSO로 전환해서 로그인 검증하기" 절 참고.
AUTH_MODE = _getenv("AUTH_MODE", "local").strip().lower() or "local"

# 2026-10-02: 실제 사내 브로커 연동 결과, 로컬 Keycloak 검증 때 설계한
# discovery 기반(authlib, authorization code flow)과 "브로커 경유" 연동 방식이
# 근본적으로 다르다는 게 확인됐다 — 브로커는 discovery 자체를 지원하지 않고,
# `{SSO_ISSUER_URL}/oidc/form-authorize`로 인가 요청을 보내면 `/sso/callback`에
# id_token을 POST(form_post)로 바로 돌려준다(교환용 token 엔드포인트 없음),
# `{SSO_ISSUER_URL}/oidc/jwks`로 서명을 검증한다. app/auth/oidc.py의
# build_broker_authorize_url()/verify_broker_id_token() 참고. (당시엔 이게
# 실제 운영 대상이라 기본값으로 뒀었다 — 2026-10-13에 뒤집힘, 아래 참고.)
#
# 2026-10-06: `auth_code`를 "로컬 Keycloak 전용"으로만 격하했던 건 정정한다 —
# 실제 ADFS에 **브로커를 거치지 않고 직접** 연결할 때도 `auth_code`를 그대로
# 쓴다. ADFS는 Microsoft의 표준 OIDC 구현이라 `{ADFS}/adfs/.well-known/openid-configuration`
# discovery를 지원하는 게 실제로 확인됐다(authorization_endpoint/token_endpoint/
# jwks_uri 전부 응답) — 그래서 직접 ADFS 연결은 새 코드 없이 기존
# discovery 기반 authlib 경로(`SSO_ISSUER_URL={ADFS}/adfs` + ADFS에 등록된
# client_id/secret)만으로 동작한다. 즉 지금은 두 가지 "실제 운영" 경로가
# 공존한다: `implicit_form_post`(브로커 경유) / `auth_code`(로컬
# Keycloak **또는** 브로커 없이 ADFS 직접 연결).
#
# 2026-10-13: 기본값을 `implicit_form_post` → `auth_code`로 뒤집는다. PDEP
# ConfigMap에 `SSO_FLOW_MODE=auth_code`를 넣어도 실제 파드에서 반영이
# 안 되는 원인 불명 문제를 조사하다가, 같은 증상이 로컬에서도 재현됨을
# 확인했다(env var가 어떤 경로로든 "안 읽히면" 전부 이 기본값으로 떨어짐).
# 지금 당장의 운영 목표가 브로커 경유가 아니라 ADFS 직접 연결이므로, env var
# 전달이 또 실패하더라도 최소한 올바른 경로(auth_code)로 떨어지게 해둔다.
# **주의**: 브로커 경유(`implicit_form_post`) 배포가 필요한 환경에서는 이제
# `SSO_FLOW_MODE=implicit_form_post`를 반드시 명시적으로 설정해야 한다 —
# 더 이상 "아무것도 안 하면 브로커 모드"가 아니다. 경위는
# docs/db-migration-roadmap.md 4단계의 해당 날짜 항목 참고.
SSO_FLOW_MODE = _getenv("SSO_FLOW_MODE", "auth_code").strip().lower() or "auth_code"

SSO_ISSUER_URL = os.getenv("SSO_ISSUER_URL", "").strip()
SSO_CLIENT_ID = os.getenv("SSO_CLIENT_ID", "").strip()
SSO_CLIENT_SECRET = os.getenv("SSO_CLIENT_SECRET", "").strip()
SSO_REDIRECT_URI = os.getenv("SSO_REDIRECT_URI", "").strip()

# 사내 CA가 발급한 인증서를 쓰는 SSO 브로커(ADFS 등)에 연결할 때, Python이
# certifi 기본 번들만 신뢰해 SSL: CERTIFICATE_VERIFY_FAILED로 실패하는 문제를
# 해결하기 위한 내부 CA 번들 경로. DATA_DIR과 동일한 패턴으로 BACKEND_DIR
# 기준 상대경로/절대경로 모두 지원한다(pathlib이 절대경로는 그대로 반환).
# 로컬 개발은 backend/certs/ 아래에 파일을 직접 두고, PDEP 등 실 배포에서는
# K8s Secret을 Volume으로 마운트한 경로를 가리키면 된다(docs/ENV_AND_SECRETS.md
# 참고) — 코드는 어느 쪽이든 동일하게 동작한다. 비워두면 None(기존 동작 그대로).
_ca_bundle_path = os.getenv("SSO_CA_BUNDLE_PATH", "").strip()
SSO_CA_BUNDLE_PATH = (BACKEND_DIR / _ca_bundle_path) if _ca_bundle_path else None

# 브레이크글래스 admin 목록(콤마 구분, 아래 SSO_USER_ID_CLAIM 클레임 값과 대조).
# 실제 로그인 허용 여부는 이제 DB의 allowed_users 테이블(app/auth/access_store.py,
# 관리자 화면 "접근 권한 관리" 탭)이 결정한다 — 이 목록은 그 테이블을 관리자가 잘못
# 건드려도(예: 실수로 admin을 전부 지움) 로그인할 때마다 자동으로 admin 권한이
# 복구되는 최종 안전망이다. 비워두면 브레이크글래스가 없는 것이므로, 최초 배포
# 시 반드시 한 명 이상 채워야 한다(안 그러면 allowed_users가 비어있는 상태에서
# 아무도 로그인할 수 없어 관리자 화면 자체에 못 들어가는 락아웃이 생긴다).
SSO_ADMIN_ALLOWLIST = [
    item.strip() for item in os.getenv("SSO_ADMIN_ALLOWLIST", "").split(",") if item.strip()
]
# allowed_users.sso_id 및 위 브레이크글래스 목록과 대조할 클레임 이름. 표준 OIDC
# 클레임이 아니라 IdP(사내 SSO)마다 다르므로 실제 배포 전 IT팀에 확인 필요 —
# 사번/UPN 등 안정적인 고유 식별자를 쓰는 클레임으로 맞춘다.
SSO_USER_ID_CLAIM = _getenv("SSO_USER_ID_CLAIM").strip() or "email"

# AUTH_MODE=sso에서도 기존 로컬 비밀번호 로그인(/login)을 부트스트랩용으로 같이
# 열어둔다 — 브로커가 SSO_CLIENT_ID를 아직 발급하지 않아 실제 SSO 로그인이
# 불가능한 개발 단계에서, 관리자가 비밀번호로 먼저 들어가 "접근 권한 관리"
# 화면에 SSO 계정들을 등록해둘 수 있게 한다(client_id가 생기면 실제 SSO
# 버튼으로 그 등록이 제대로 작동하는지 검증). 새 인증 경로를 만드는 대신 이미
# 검증된 로컬 로그인을 그대로 재사용한다. 기본값 false — 공유 서버에서 켤
# 거면 ADMIN_BOOTSTRAP_PASSWORD를 반드시 기본값("0000")에서 바꿀 것(안 그러면
# SSO 게이트를 잘 알려진 비밀번호로 그냥 우회할 수 있게 된다).
SSO_ALLOW_LOCAL_LOGIN = os.getenv("SSO_ALLOW_LOCAL_LOGIN", "").strip().lower() == "true"

# SSO 안정화 기간 임시 조치 — 실제 로그인 시도(버튼 클릭)가 IdP 거부(OAuthError)
# 또는 미등록 계정(access_denied)으로 실패해도, 차단 화면 대신 조회 전용
# "게스트" 세션을 내준다(role="guest" — require_viewer는 통과, require_admin은
# 여전히 막음). 조용한 자동 재인증(silent) 실패는 절대 포함하지 않는다 — 안
# 그러면 로그인 시도조차 없는 모든 첫 방문자가 게스트가 되어 접근 제어가
# 무의미해진다. 미등록 계정 거부까지 포함하면 "막으려던 사람이 오히려 게스트로
# 들어오는" 역설이 있다는 걸 알고도 의도적으로 켠 것 — SSO가 안정적으로
# 검증되면 반드시 다시 끌 것. 기본값 false.
SSO_GUEST_MODE_ON_LOGIN_FAILURE = os.getenv("SSO_GUEST_MODE_ON_LOGIN_FAILURE", "").strip().lower() == "true"

# 2026-11-11부터 기본값 변경: IdP 인증에는 성공했지만 allowed_users에 등록되지
# 않은 계정을 더 이상 access_denied로 차단하지 않는다 — 대신 role="general"
# (조회만 가능, 관리자 버튼 없음, 배지 "일반 사용자")로 통과시킨다. 실제 운영
# 전환 과정에서 "일단 사내 SSO 인증만 되면 대시보드는 볼 수 있어야 한다"는
# 요구가 확인됐기 때문 — 편집 권한(require_admin)은 여전히 allowed_users의
# is_admin 플래그로만 결정되므로 이 변경은 조회 범위에만 영향을 준다. 과거의
# "IdP 인증 성공 = 접근 허용이면 안 된다"는 원칙(위 access_store.py 설계 근거)을
# 엄격하게 되돌리고 싶으면 true로 설정 — 이때는 미등록 계정이 다시
# access_denied로 거부되고(+ SSO_GUEST_MODE_ON_LOGIN_FAILURE가 켜져 있으면
# 그 폴백도 그대로 적용됨), app/api/auth.py의 /sso/callback 참고.
SSO_DENY_UNREGISTERED_USERS = os.getenv("SSO_DENY_UNREGISTERED_USERS", "").strip().lower() == "true"

# 로그인 게이트/접근거부 화면에 표시할 관리자 연락 메일 — SSO 연동이 안 되거나
# (브로커 미설정/통신 실패) 접근이 거부된 사용자가 누구에게 연락해야 하는지
# 알 수 있게 한다. 자격증명이 아니라 ConfigMap으로 관리(비-Secret).
SSO_ADMIN_CONTACT_EMAIL = os.getenv("SSO_ADMIN_CONTACT_EMAIL", "").strip()

# 페이지 로드 시 자동으로 조용한 재인증(prompt=none)을 시도할지. 기본값 true
# (기존 동작 그대로 — 사내 SSO 세션이 있으면 버튼 없이 바로 연계됨). 사내 웹
# 격리 솔루션(Menlo Security 등)이 이 자동 리다이렉트 자체를 가로채는
# 환경에서는 false로 꺼서, 사용자가 "회사 계정으로 로그인" 버튼을 직접
# 눌러야만 OIDC 흐름이 시작되게 한다 — 이러면 모든 로그인 시도가 /sso/login을
# 거쳐 state가 정상적으로 세션에 저장된 채 시작되고, 주소창에 IdP URL을 직접
# 입력해 들어가는 것과 달리 콜백에서 state 불일치로 거부되는 일도 없다.
SSO_SILENT_LOGIN_ENABLED = os.getenv("SSO_SILENT_LOGIN_ENABLED", "true").strip().lower() != "false"

# OAuth state/nonce를 담는 Starlette SessionMiddleware 서명 키. 이 세션은 로그인
# 리다이렉트가 왕복하는 짧은 시간에만 쓰이므로(로그인 자체의 세션이 아님 —
# 그건 AdminAuthStore가 별도 관리), 로컬 dev에서는 비워두면 프로세스 기동마다
# 임의 값을 생성해도 문제없다. 여러 레플리카로 운영하거나 기동 중 재시작이
# 잦다면(진행 중이던 로그인이 깨질 수 있음) 안정적인 값을 Secret으로 고정한다.
SESSION_SECRET_KEY = os.getenv("SESSION_SECRET_KEY", "").strip() or secrets.token_urlsafe(32)

# 실제 HTTPS 배포에서는 반드시 true로 설정 — 세션 쿠키(OAuth state/nonce)에
# Secure 플래그를 붙여 평문 HTTP로는 전송되지 않게 한다. 로컬 http 개발 환경은
# 기본값(false)을 그대로 둔다(Secure 쿠키는 https가 아니면 브라우저가 아예
# 저장을 거부해 로그인 자체가 깨진다).
SESSION_COOKIE_SECURE = os.getenv("SESSION_COOKIE_SECURE", "").strip().lower() == "true"

# 프론트/백엔드가 같은 origin이면(지금까지 전제) 비워둔다 — SSO 콜백이 상대경로
# "/#token=..."로 리다이렉트해도 문제없다. PDEP 등에서 프론트/백엔드 도메인이
# 분리되면(frontend/nginx.conf 주석 참고) 프론트의 실제 도메인을 채워야
# 콜백이 백엔드 자기 자신이 아니라 프론트로 정확히 돌아간다. 예:
# FRONTEND_BASE_URL=https://ims.company.com
FRONTEND_BASE_URL = os.getenv("FRONTEND_BASE_URL", "").strip()

CURRENT_YEAR = int(os.getenv("CURRENT_YEAR", "2026"))

_month_override = os.getenv("CURRENT_MONTH_OVERRIDE", "").strip()
CURRENT_MONTH_OVERRIDE: int | None = int(_month_override) if _month_override else None

_default_cors_origins = "http://127.0.0.1:5173,http://localhost:5173,http://127.0.0.1:8080"
CORS_ORIGINS = [
    origin.strip()
    for origin in os.getenv("CORS_ORIGINS", _default_cors_origins).split(",")
    if origin.strip()
]
