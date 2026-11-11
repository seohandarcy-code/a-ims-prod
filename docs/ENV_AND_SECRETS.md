# 환경변수 / Secret 관리

실제 DevOps 플랫폼(PDEP, Docker/Kubernetes)에서 이 시스템을 운영한다는 전제로,
현재 사용 중인 환경변수와 향후 단계(`docs/db-migration-roadmap.md`)에서 추가될
변수를 한곳에 정리한다. 배포 시 출처 구분은
`docs/vue_fastapi_nginx_github_pdep_guide.md` §5.10/§15.5의 관례를 따른다 —
**일반 설정은 ConfigMap, 민감정보는 Secret(또는 사내 Vault/Secret Manager)**.

## Backend (`backend/.env.example`)

| 변수명 | 용도 | 기본값/예시 | Secret? | 배포 출처 | 비고 |
|---|---|---|---|---|---|
| `APP_ENV` | 실행 환경 구분(참고용) | `development` | 아니오 | ConfigMap | **코드에서 실제로 읽지 않음** — 표기만 해둔 값 |
| `HOST` | 바인드 호스트 | `127.0.0.1` | 아니오 | ConfigMap | **코드에서 실제로 읽지 않음, 의도적** — 바인드 주소(예: `0.0.0.0`으로 사내망 노출)는 보안에 영향을 주므로 env var 하나로 조용히 안 바뀌게 분리해뒀다. 바꾸려면 `scripts/start-dev.ps1`을 직접 고치거나 uvicorn을 수동으로 `--host` 지정해 실행 |
| `PORT` | 바인드 포트 | `8000` | 아니오 | ConfigMap | `scripts/start-dev.ps1`/`stop-dev.ps1`이 이 값을 읽어 uvicorn `--port`로 그대로 넘긴다(다른 프로그램이 8000을 쓰고 있을 때만 바꾸면 됨). `HOST`와 달리 포트 자체는 보안 영향이 없어 자동 연결해뒀다 |
| `DATA_DIR` | 데이터 디렉터리(PVC 마운트 경로) | `data` | 아니오 | ConfigMap | `.dat` 시딩 소스, SQLite 파일이 이 아래에 위치 |
| `CURRENT_YEAR` | 기준 연도 | `2026` | 아니오 | ConfigMap | |
| `CURRENT_MONTH_OVERRIDE` | 기준월 수동 지정(비우면 자동 추정) | (빈 값) | 아니오 | ConfigMap | 운영에서는 보통 비움 |
| `LOG_LEVEL` | 로깅 레벨 | `INFO` | 아니오 | ConfigMap | |
| `CORS_ORIGINS` | 허용 Origin(콤마 구분) | (빈 값 → 로컬 dev 기본값) | 아니오 | ConfigMap | Nginx 동일 origin 프록시 확정 시 불필요해질 수 있음 |
| `DATABASE_URL` | 데이터 계층 접속 문자열(완성된 DSN) | `sqlite:///./data/app.db` | **예** | **Secret** | 아래 "데이터 계층 접속 정보" 절 참고. 설정돼 있으면 `DB_*`보다 우선 |
| `DB_HOST` | DB 호스트 (`DATABASE_URL` 없을 때 조합용) | (빈 값) | 아니오 | ConfigMap | 값이 있어야 `DB_*` 조합 경로가 활성화됨 |
| `DB_PORT` | DB 포트 | `5432` | 아니오 | ConfigMap | 비우면 5432 |
| `DB_NAME` | DB 이름 | `ims` | 아니오 | ConfigMap | 비우면 `ims` |
| `DB_USER` | DB 사용자명 | (빈 값) | **예** | **Secret** | |
| `DB_PASSWORD` | DB 비밀번호 | (빈 값) | **예** | **Secret** | |
| `ADMIN_BOOTSTRAP_PASSWORD` | 관리자 초기 비밀번호(재기동마다 이 값으로 리셋) | (빈 값 → 기존 `"0000"`) | **예** | **Secret** | `backend/app/auth/state.py` 참고 |
| `AUTH_MODE` | 로그인 게이트 스위치(A — 필수) | `local` | 아니오 | ConfigMap | `local`(대시보드 공개, 관리자 편집만 아이디/비밀번호 게이트) 또는 `sso`(대시보드 전체가 로그인 게이트, user/admin 2단계 role). 아래 "SSO 로그인" 절 참고 |
| `SSO_FLOW_MODE` | SSO 연동 방식(A — 필수, `AUTH_MODE=sso`일 때만 의미 있음) | `auth_code` | 아니오 | ConfigMap | **기본값**은 discovery 기반(authlib) 방식 — 로컬 Keycloak 검증**뿐 아니라 브로커 없이 ADFS에 직접 연결할 때도** 쓴다(ADFS가 표준 OIDC discovery를 지원하는 걸 실제 확인함, 2026-10-06). `implicit_form_post`는 사내 브로커 경유(discovery 없이 `/oidc/form-authorize`+`/oidc/jwks`) — 이게 필요하면 **반드시 명시적으로 설정**해야 한다(2026-10-13부터 기본값 아님, env var 전달 실패 시 안전한 쪽인 `auth_code`로 떨어지도록 기본값을 뒤집었다). 즉 둘 다 "실제 운영 대상"이고, 브로커 경유 여부로 고른다 — 아래 "SSO 로그인" 절 참고 |
| `SSO_ISSUER_URL` | SSO 발급자 기준 URL(B — 필수) | (빈 값) | 아니오 | ConfigMap | `implicit_form_post`면 **서비스 경로 없는 브로커 도메인만**(`{값}/oidc/form-authorize`, `{값}/oidc/jwks`로 쓰임). `auth_code`면 `{값}/.well-known/openid-configuration`을 자동 조회(이 값 하나만 있어도 `SSO_BROKER_CONFIGURED`가 켜짐) — 로컬 Keycloak은 `{값}/realms/<realm>`, ADFS 직접 연결은 `{값}/adfs` 형태 — 아래 "SSO 로그인" 절 참고 |
| `SSO_REDIRECT_URI` | IdP가 인증 결과를 돌려줄 콜백 URL(B — 필수) | (빈 값) | 아니오 | ConfigMap | IdP/브로커 등록 정보의 Redirect URI와 정확히 일치해야 함 |
| `SSO_CLIENT_ID` | 서비스 식별자(B — 브로커에 따라 선택) | (빈 값) | 아니오 | ConfigMap | `implicit_form_post`면 브로커가 발급한 서비스 ID(`/oidc/form-authorize?client_id=...` 쿼리 파라미터로 쓰임, 필수인 경우가 많음). `auth_code`면 **비워도 된다** — 서비스 URL 등록형 브로커는 `SSO_ISSUER_URL`만으로 연동되도록 코드가 지원(`backend/app/auth/oidc.py`), 범용 멀티테넌트 IdP(로컬 Keycloak)는 채워야 함 |
| `SSO_CLIENT_SECRET` | OIDC 클라이언트 시크릿(B — 브로커에 따라 선택) | (빈 값) | **예** | **Secret** | `implicit_form_post`에서는 **아예 쓰이지 않는다**(토큰 교환 단계 자체가 없음). `auth_code`에서는 비워도 되고(authlib이 토큰 엔드포인트 인증 방식을 자동으로 "none"으로 처리), 범용 멀티테넌트 IdP는 채워야 함 |
| `SSO_ADMIN_ALLOWLIST` | 브레이크글래스 admin 계정 목록(콤마 구분)(C — 필수) | (빈 값) | **예**(계정 식별자이므로) | **Secret** | 실제 로그인 허용 여부는 DB `allowed_users`가 결정 — 이 목록은 그게 비어도 항상 admin으로 복구되는 안전망. 최초 배포 시 반드시 채울 것. 아래 "SSO 로그인" 절 참고 |
| `SSO_USER_ID_CLAIM` | `allowed_users.sso_id` 및 브레이크글래스 목록과 대조할 OIDC 클레임 이름(C — 필수) | `email` | 아니오 | ConfigMap | 표준 OIDC 클레임 아님 — IdP마다 다르므로 IT팀 확인 필요(사번/UPN 등 권장) |
| `SESSION_SECRET_KEY` | OAuth state/nonce 세션 쿠키 서명 키(`SessionMiddleware`)(D — 배포 환경별) | (빈 값 → 기동마다 무작위 생성) | **예** | **Secret** | `AUTH_MODE`와 무관하게 항상 로드되지만 실제로 쓰이는 건 SSO 로그인 흐름뿐. 아래 "SSO 로그인" 절 참고 |
| `SESSION_COOKIE_SECURE` | 세션 쿠키 Secure 플래그(D — 배포 환경별) | `false` | 아니오 | ConfigMap | 실제 HTTPS 배포에서는 `true`로 설정(안 그러면 쿠키가 평문 HTTP로도 전송 가능한 상태로 남음). `true`인데 배포가 HTTP면 브라우저가 쿠키 저장을 거부해 로그인이 깨짐 |
| `FRONTEND_BASE_URL` | SSO 콜백이 리다이렉트할 프론트 도메인(D — 배포 환경별) | (빈 값 → 상대경로 `/#...`) | 아니오 | ConfigMap | 프론트/백엔드가 같은 origin이면 비움. 도메인이 분리되면 프론트의 실제 도메인(`https://ims.company.com` 등)을 채워야 콜백이 백엔드 자기 자신이 아니라 프론트로 정확히 돌아감. 요청 scheme에서 추론하지 않고 고정값을 그대로 쓰므로 프록시 헤더 설정이 따로 필요 없음 |
| `SSO_CA_BUNDLE_PATH` | 내부 CA 인증서(PEM) 파일 경로(E — 문제 생기면) — discovery/token/userinfo 요청에 적용 | (빈 값 → certifi 기본 번들만 신뢰) | 아니오(값은 경로 문자열) | ConfigMap(단, 가리키는 파일 자체는 Secret 기반 Volume mount) | 사내 CA가 발급한 인증서를 쓰는 SSO 브로커(ADFS 등)에서 `SSL: CERTIFICATE_VERIFY_FAILED`가 날 때 설정. **dev 전용 아님** — 아래 "SSO 로그인" 절의 "내부 CA 인증서 신뢰" 하위 절 참고 |
| `SSO_ALLOW_LOCAL_LOGIN` | `AUTH_MODE=sso`에서도 기존 로컬 비밀번호 로그인(`/login`)을 같이 열어둘지(F — 특수 상황) | `false` | 아니오 | ConfigMap | 브로커 `client_id` 발급 전 부트스트랩용. **공유 서버에서 켤 거면 `ADMIN_BOOTSTRAP_PASSWORD`를 기본값에서 반드시 변경할 것** — 아래 "SSO 로그인" 절 참고 |
| `SSO_SILENT_LOGIN_ENABLED` | 페이지 로드 시 자동으로 조용한 재인증(`prompt=none`)을 시도할지(F — 특수 상황) | `true` | 아니오 | ConfigMap | 사내 웹 격리 솔루션(Menlo Security 등)이 이 자동 리다이렉트 자체를 가로채는 환경에서 `false`로 끈다 — 그러면 항상 로그인 게이트부터 뜨고, 사용자가 "회사 계정으로 로그인" 버튼을 직접 눌러야만 OIDC 흐름이 시작된다(모든 로그인 시도가 `/sso/login`을 거치므로 state가 정상적으로 세션에 저장된 채 출발함) — 아래 "SSO 로그인" 절 참고 |
| `SSO_GUEST_MODE_ON_LOGIN_FAILURE` | 실제 로그인 시도가 IdP 거부/미등록으로 실패해도 차단 대신 조회 전용 게스트 세션을 내줄지(F — 특수 상황) | `false` | 아니오 | ConfigMap | **SSO 안정화 기간 임시 조치** — silent(자동 재인증) 실패는 절대 포함 안 함, IdP 거부와 미등록 계정 둘 다 포함(접근 제어가 그만큼 약해짐을 감수하는 것). SSO가 안정적으로 검증되면 반드시 다시 끌 것 — 아래 "SSO 로그인" 절 참고 |
| `SSO_DENY_UNREGISTERED_USERS` | `allowed_users`에 등록되지 않은 계정도 IdP 인증만 성공하면 조회를 허용할지(F — 특수 상황) | `false` | 아니오 | ConfigMap | **2026-11-11부터 기본값**: 미등록 계정도 role="general"(조회만, 관리자 버튼 없음, 배지 "일반 사용자")로 로그인 허용. `true`면 예전 동작(미등록 계정 access_denied, 위 `SSO_GUEST_MODE_ON_LOGIN_FAILURE` 폴백은 그대로 적용)으로 되돌아감 — 아래 "SSO 로그인" 절 참고 |
| `SSO_ADMIN_CONTACT_EMAIL` | 로그인 게이트/접근거부 화면에 표시할 관리자 연락 메일 | (빈 값) | 아니오 | ConfigMap | 자격증명이 아니므로 Secret 아님. 비워두면 화면에 문의 메일 줄 자체가 안 보임 |

### 데이터 계층 접속 정보 (`DATABASE_URL` / `DB_*`)

`backend/app/config.py`의 `_build_database_url()`이 아래 우선순위로 실제 `DATABASE_URL`
값을 결정한다(코드가 실제로 이렇게 동작함 — 2026-09-17 로컬 PostgreSQL 검증 시 확인):

1. **`DATABASE_URL`이 설정돼 있으면 그 값을 그대로 쓴다** — 나머지 `DB_*` 값은 전부
   무시된다. 로컬 개발처럼 값 하나로 충분한 경우에 쓴다. 예)
   `postgresql+psycopg://ims_dev:ims_dev_local_pw@127.0.0.1:5432/ims_dev`
2. **`DATABASE_URL`이 없고 `DB_HOST`가 설정돼 있으면**, `DB_HOST`/`DB_PORT`/`DB_NAME`/
   `DB_USER`/`DB_PASSWORD`를 조합해 DSN을 자동으로 만든다(`urllib.parse.quote_plus`로
   `DB_USER`/`DB_PASSWORD`를 URL-safe하게 인코딩하므로, 비밀번호에 특수문자가 있어도
   안전하다). 배포 환경에서 host/port/name은 ConfigMap, user/password는 Secret으로
   나눠 관리하고 싶을 때 이 방식을 쓴다 — K8s Secret은 보통 개별 키-값으로 관리하고
   비밀번호만 로테이션하는 경우가 많아, 이 방식이 실제 운영에는 더 잘 맞을 수 있다.
3. **둘 다 없으면 SQLite로 폴백**(`DATA_DIR` 아래 `app.db`) — fresh clone 시 기본값.

1단계(SQLite)에서는 `DATABASE_URL`이 자격증명을 담지 않는 파일 경로라 비민감하지만,
처음부터 **Secret으로 취급**한다 — 2단계(PostgreSQL)에서 이 값(또는 `DB_PASSWORD`)이
자격증명을 포함하게 될 때, 배포 계약(어떤 env var를 Secret에서 읽는가)을 단계 간
동일하게 유지하기 위함이다. PDEP이 완성된 DSN 하나(`DATABASE_URL`)를 선호하는지,
개별 값(`DB_*`)을 선호하는지는 별도 확인 필요 — `<CONFIRM_WITH_PDEP_ADMIN>`.

로컬 PostgreSQL 설치·role 생성 절차는 `README.md`의 "PostgreSQL로 전환해서 개발하기"
절 참고.

### SSO 로그인 (`AUTH_MODE` / `SSO_*`)

`AUTH_MODE=local`(기본값)이면 지금까지와 100% 동일하다 — 대시보드는 공개, 관리자
편집만 아이디/비밀번호로 게이트한다. `AUTH_MODE=sso`면 **대시보드 자체가 로그인
게이트 뒤에 있다** — 로그인하지 않으면 화면을 볼 수 없고, **관리자가 DB
(`allowed_users`, 관리자 화면 "접근 권한 관리" 탭)에 직접 등록한 사람만** 로그인이
허용된다(IdP 인증에 성공해도 등록 안 돼 있으면 거부됨). 등록 시 `admin`(편집
가능)/`user`(조회 전용) 2단계 role도 함께 정해진다(개인별 계정을 도입한 게 아니라
역할이 2종류로 늘어난 것, `docs/db-migration-roadmap.md` 4단계 참고). 세션
발급/검증(`backend/app/auth/state.py`)은 두 모드가 공유하므로 이 스위치 하나로만
전환된다. `SSO_FLOW_MODE=auth_code`(로컬 Keycloak 검증용)일 때는 IdP에 이미
로그인돼 있으면(사내 다른 페이지 등) 버튼 클릭 없이 `prompt=none` 방식으로
자동 재인증된다 — 아래 README 절 참고.

**`SSO_FLOW_MODE`(SSO 연동 방식)**: **두 값 다 실제 운영 대상이다** — 브로커를
경유하는지 여부로 고른다.

- **`auth_code`(기본값, 2026-10-13부터)**: discovery 기반(authlib, authorization
  code flow). 로컬 Keycloak 검증용으로 처음 만들었지만, **브로커 없이 ADFS에
  직접 연결할 때도 그대로 쓴다** — ADFS는 Microsoft의 표준 OIDC 구현이라
  `{SSO_ISSUER_URL}/.well-known/openid-configuration`(예:
  `https://<ADFS 도메인>/adfs/.well-known/openid-configuration`) discovery를
  지원하는 걸 실제로 확인했다(2026-10-06, `authorization_endpoint`/
  `token_endpoint`/`jwks_uri` 전부 응답). 즉 "discovery를 지원하는 IdP면
  `auth_code`, 지원 안 하는 자체 브로커면 `implicit_form_post`"가 선택 기준이다.
  PDEP ConfigMap의 `SSO_FLOW_MODE` 값이 실제 파드에 반영되지 않는 원인 불명
  문제(`docs/db-migration-roadmap.md` 4단계 참고)가 로컬에서도 재현되어,
  env var 전달이 실패해도 지금 운영 목표(ADFS 직접 연결)에 맞는 쪽으로
  떨어지도록 기본값을 이걸로 뒤집었다.
- **`implicit_form_post`(2026-10-13부터 기본값 아님 — 명시적으로 설정해야 함)**:
  사내 브로커 경유. 브로커는 discovery(`.well-known/openid-configuration`)를
  지원하지 않아서, `{SSO_ISSUER_URL}/oidc/form-authorize`로 인가 요청을 보내면
  `/sso/callback`에 `id_token`이 POST(form_post)로 바로 오고(토큰 교환 단계
  없음), `{SSO_ISSUER_URL}/oidc/jwks`로 서명을 직접 검증한다
  (`backend/app/auth/oidc.py`의 `build_broker_authorize_url()`/
  `verify_broker_id_token()`). 이 모드는 `prompt=none` 자동 재인증을 지원하지
  않는다(확인된 바 없어 시도하지 않음) — `SSO_SILENT_LOGIN_ENABLED`는 영향이 없다.

두 모드 모두 `SSO_ISSUER_URL`/`SSO_CLIENT_ID`/`SSO_REDIRECT_URI`/
`SSO_CA_BUNDLE_PATH`/`SSO_ADMIN_ALLOWLIST`/`SSO_USER_ID_CLAIM`을 공유한다(값의
의미만 모드에 따라 달라짐, 위 표 참고) — 클레임을 얻은 이후(`allowed_users`
대조, role 판정, 게스트 모드, 세션 발급) 로직은 완전히 동일하게 공유된다.

**빠른 설정 체크리스트**(`backend/.env.example`의 A~F 그룹과 동일한 순서,
전체 설명은 각 그룹 참고): (A) `AUTH_MODE=sso`(+ `SSO_FLOW_MODE`는 로컬
Keycloak **또는** 브로커 없이 ADFS 직접 연결이면 기본값 `auth_code` 그대로,
브로커 경유가 필요하면 `implicit_form_post`로 명시 전환) → (B) `SSO_ISSUER_URL`/
`SSO_REDIRECT_URI`(필수) + `SSO_CLIENT_ID`(브로커가 요구하면, `SSO_CLIENT_SECRET`은
`implicit_form_post`에서는 안 씀) → (C) `SSO_ADMIN_ALLOWLIST`
(본인 식별자 최소 1개, 락아웃 방지) + `SSO_USER_ID_CLAIM` → 나머지 (D) 세션/
도메인, (E) 내부 CA 인증서, (F) 안정화 스위치는 배포 환경이 특수하거나 문제가
생길 때만 건드리면 된다.

**왜 DB로 관리하나**: 조직/부서 정보는 표준 OIDC 클레임이 아니라 IdP마다 다르게
내려주므로(또는 아예 안 내려줄 수도 있음), 이름/팀도 클레임을 그대로 믿지 않고
관리자가 직접 입력해 DB로 관리한다. **편집 권한**(`require_admin`)은 여전히
`allowed_users.is_admin`이 결정한다 — 회사 SSO 계정이 있다고 누구나 데이터를
고칠 수 있게 되지는 않는다. 다만 **조회 권한**은 2026-11-11부터 기본적으로
IdP 인증 성공만으로 허용된다(`SSO_DENY_UNREGISTERED_USERS` 기본값 `false`) —
실제 운영 전환 과정에서 "일단 사내 SSO 인증만 되면 대시보드는 볼 수 있어야
한다"는 요구가 확인됐기 때문. role은 3단계: `admin`(등록 + `is_admin=True`,
배지 "관리자"), `user`(등록 + `is_admin=False`, 배지 "투자담당자"),
`general`(미등록이지만 IdP 인증 성공, 배지 "일반 사용자" — 관리자 버튼 없음).
예전처럼 미등록 계정을 완전히 차단하고 싶으면 `SSO_DENY_UNREGISTERED_USERS=true`로
켠다(이때는 미등록 계정이 `access_denied`로 거부되고, 아래
`SSO_GUEST_MODE_ON_LOGIN_FAILURE` 폴백도 그대로 적용된다).

- `SSO_ADMIN_ALLOWLIST`는 **브레이크글래스**다 — `allowed_users`를 잘못 건드려도
  (예: 실수로 admin을 전부 지움) 이 목록에 있는 계정은 로그인할 때마다 자동으로
  admin으로 복구된다. **최초 배포 시 반드시 한 명 이상 채워야 한다** — 안 그러면
  `allowed_users`가 비어있는 상태에서 아무도 로그인할 수 없어 관리자 화면 자체에
  못 들어가는 락아웃이 생긴다.
- `SSO_USER_ID_CLAIM`(기본 `email`)으로 `allowed_users.sso_id`와 대조할 클레임을
  고른다 — IdP가 사번 클레임을 따로 내려준다면 그 이름으로 바꾼다. 실제 배포 전
  IT팀에 어떤 클레임에 무엇이 담기는지 반드시 확인한다.
- `SSO_CLIENT_ID`/`SSO_CLIENT_SECRET`은 **브로커에 따라 없어도 된다** —
  `SSO_BROKER_CONFIGURED`(`backend/app/auth/oidc.py`)는 `SSO_ISSUER_URL` 하나만
  보고 결정된다. 서비스 URL을 등록하면 그 서비스 전용 고유 issuer 주소를 개별
  발급해주는 브로커(그 고유 URL 자체가 클라이언트 식별자 역할)는 client_id/secret
  없이도 이 issuer URL만으로 연동된다 — authlib이 client_id가 비면 ID 토큰의
  `aud` 검증을 건너뛰고, client_secret이 비면 토큰 엔드포인트 인증을 자동으로
  "none"으로 처리해 실제로 지원한다. 반대로 로컬 Keycloak처럼 하나의 realm에
  여러 client_id가 등록되는 범용 멀티테넌트 IdP는 client_id 없는 요청을 거부하므로
  여전히 채워야 한다 — 브로커 종류에 따라 다르다.
- `SESSION_SECRET_KEY`를 비워두면 프로세스가 뜰 때마다 무작위 값으로 새로 생성된다
  (로컬 개발은 이걸로 충분). 실 배포에서는 고정값을 Secret으로 반드시 넣는다 —
  안 그러면 재기동마다 진행 중이던 로그인 리다이렉트(state/nonce)가 깨지고,
  Replica가 여러 개면 파드마다 다른 키를 써서 요청이 다른 파드로 튈 때 같은 문제가
  생긴다.
- `SSO_ALLOW_LOCAL_LOGIN=true`면 `AUTH_MODE=sso`인 상태에서도 기존 로컬 비밀번호
  로그인(`/login`, `/change-password`)이 같이 열린다 — 브로커 `client_id`가 아직
  없어 실제 SSO 로그인이 불가능한 개발 단계에서, 관리자가 비밀번호로 먼저 들어가
  "접근 권한 관리" 화면에 SSO 계정들을 등록해두고, `client_id`가 나오면 실제 SSO
  버튼으로 그 등록이 제대로 작동하는지 검증하는 용도다. 새 인증 경로를 만드는
  대신 이미 검증된 로컬 로그인을 그대로 재사용한다(`role="admin"` 고정, local
  모드와 동일). **공유/사내 접근 가능한 서버에서 켤 거면 `ADMIN_BOOTSTRAP_PASSWORD`를
  반드시 기본값("0000")에서 바꿀 것** — 안 그러면 SSO 게이트를 잘 알려진
  비밀번호로 그냥 우회할 수 있다.
- `SSO_GUEST_MODE_ON_LOGIN_FAILURE=true`면, 실제 로그인 시도(버튼 클릭)가
  IdP 거부(`OAuthError`)나 미등록 계정(`access_denied`)으로 실패해도 차단 화면
  대신 `role="guest"` 세션을 내준다 — `require_viewer`(조회 API)는 role과
  무관하게 통과시키므로 대시보드는 보이고, `require_admin`(편집 API)은
  `role != "admin"`이면 그대로 막으므로 편집은 여전히 불가능하다. 새 인증
  경로를 만들지 않고 기존 `AdminAuthStore.issue_session()`을 그대로 재사용한다.
  우측 상단 배지에 "게스트 · SSO 로그인 실패"로 표시돼 일반 로그인과 구분된다.
  **silent(자동 조용한 재인증) 실패는 절대 포함하지 않는다** — 포함하면 로그인
  시도조차 없는 모든 첫 방문자가 게스트가 되어 접근 제어가 무의미해진다.
  미등록 계정 거부까지 포함하는 건 "`allowed_users`로 막으려던 사람이 오히려
  게스트로 들어오는" 역설을 감수하는 것 — SSO 로그인이 사내 환경에서 안정적으로
  검증되면 반드시 다시 꺼야 한다. **기본값(`SSO_DENY_UNREGISTERED_USERS=false`)에서는
  이 폴백의 미등록 계정 쪽이 아예 호출되지 않는다** — 미등록 계정은 이미
  `role="general"`로 통과되기 때문. `SSO_DENY_UNREGISTERED_USERS=true`로 예전
  차단 동작을 켠 배포에서만 이 폴백이 다시 의미를 가진다.
- `SSO_DENY_UNREGISTERED_USERS=true`면 2026-11-11 이전의 엄격한 동작으로
  되돌아간다 — `allowed_users`에 없는 계정은 IdP 인증에 성공해도 `#access_denied=1`로
  거부된다(+ 위 `SSO_GUEST_MODE_ON_LOGIN_FAILURE`가 켜져 있으면 그 게스트 폴백도
  적용). 기본값 `false`에서는 미등록 계정도 `role="general"`로 조회만 허용된다.
- `SSO_ADMIN_CONTACT_EMAIL`을 채우면, SSO 연동이 안 돼 수동 로그인 게이트가 뜨는
  화면과 `access_denied`로 막힌 화면 양쪽에 "문의: {메일}" 줄이 노출된다 —
  사용자가 누구에게 연락해야 하는지 바로 알 수 있게 한다. 비워두면 그 줄 자체가
  안 보인다(기존 동작과 동일).
- `SSO_SILENT_LOGIN_ENABLED=false`면, 페이지 로드 시 자동으로 걸던 조용한
  재인증(`prompt=none`, 사내 SSO 세션이 있으면 버튼 없이 바로 연계되는 기능)을
  아예 시도하지 않는다 — 항상 로그인 게이트부터 뜨고, 사용자가 "회사 계정으로
  로그인" 버튼을 직접 눌러야만 OIDC 흐름이 시작된다. 사내 웹 격리 솔루션(Menlo
  Security 등)이 이 자동 리다이렉트 자체를 IdP 도메인으로의 의심스러운 이동으로
  보고 가로채는 환경에서 실제로 필요했던 설정 — 버튼을 통해서만 시작하면 모든
  로그인 시도가 `/sso/login`을 거쳐 OAuth state가 정상적으로 세션에 저장된 채
  출발하므로, 브라우저 주소창에 IdP URL을 직접 입력해 들어갔을 때처럼 콜백에서
  state 불일치로 거부되는 일도 없다. 기본값 `true`(기존 동작 그대로)라 이
  문제를 겪지 않는 환경에는 영향이 없다.
- **내부 CA 인증서 신뢰(`SSO_CA_BUNDLE_PATH`)**: 사내 SSO 브로커(ADFS 등)가
  회사 내부 CA가 발급한 인증서를 쓰면, Python(`httpx`/`certifi`)이 그 CA를
  몰라 discovery/token/userinfo 요청이 `SSL: CERTIFICATE_VERIFY_FAILED`로
  실패한다(Windows/curl은 시스템 인증서 저장소를 써서 통과하지만 Python은
  별도 번들이라 실패 — 흔한 함정). 해결 방법은 환경마다 다르다:
  - **로컬 개발**: 내부 CA의 PEM 파일을 `backend/certs/`(gitignore 대상,
    `backend/certs/README.md` 참고) 아래에 두고, `backend/.env`에
    `SSO_CA_BUNDLE_PATH=certs/internal-ca.pem`처럼 `backend/` 기준 상대경로를
    적는다.
  - **PDEP 등 실 배포**: 인증서 파일을 Docker 이미지에 구워 넣지 않는다(레지스트리에
    그대로 노출되는 안티패턴). 대신 인증서 내용을 K8s **Secret**으로 만들고
    백엔드 Pod에 **Volume으로 마운트**(예: `/app/certs/internal-ca.pem`), 그
    절대경로를 `SSO_CA_BUNDLE_PATH`에 ConfigMap으로 주입한다. 코드
    (`app/config.py`/`app/auth/oidc.py`)는 로컬이든 PDEP이든 "그 경로에 파일이
    있으면 읽고, 없으면 경고만 남긴 채 기존 동작(certifi 기본 신뢰)으로
    넘어간다"만 알면 되므로 환경별 분기가 없다. Secret 이름/마운트 경로의
    정확한 명명 규칙은 `<CONFIRM_WITH_PDEP_ADMIN>`.
  - 내부적으로는 authlib의 `oauth.register(..., client_kwargs={"verify": ...})`로
    주입한다 — `client_kwargs`가 discovery/token/userinfo 전부에 쓰이는 httpx
    클라이언트 생성자에 그대로 전달되므로, SSO 네트워크 호출 3곳에 한 번에
    적용되는 가장 정확한 지점이다.
  - **"HTTP 개발 환경이라 필요한 임시방편"이 아니다**: 이건 우리 백엔드가
    OIDC 클라이언트로서 ADFS 자신의 HTTPS 엔드포인트에 아웃바운드 요청을 보낼
    때 그 서버 인증서를 검증하는 문제라, 우리 앱 자신이 HTTP로 떠 있는지
    HTTPS로 떠 있는지와 무관하다. 운영 ADFS가 같은 사내 내부 CA를 쓰는 한
    운영 배포에서도 똑같이 필요하다 — 기준은 "HTTP냐 HTTPS냐"가 아니라
    "ADFS 인증서를 발급한 CA가 Python 기본 신뢰 목록(certifi)에 있냐"다.
    이와 별개로, 사용자 브라우저가 Broker/PDEP Ingress와 맺는 HTTPS(그
    Broker가 내부 HTTP 개발 서버로 TLS를 종료해 전달하는 구조)는 **완전히
    다른 구간**이고 우리 코드가 관여하지 않는다 — 그 인바운드 TLS termination/
    re-encryption 개념 전반은 `docs/AD_SSO_Broker_HTTPS_개발환경_가이드.md`
    참고.
- 로컬 테스트 IdP(Keycloak) 설치 절차는 `README.md`의 "SSO로 전환해서 로그인
  검증하기" 절 참고. **실제 회사 SSO 브로커에 처음 연결하는 절차**는 `README.md`의
  "다른 서버로 옮겨서 실제 SSO 브로커에 연동하기" 절 참고 — 브로커마다 클레임
  이름이 달라 처음엔 실패하는 게 정상이며, `/sso/callback`의 서버 로그(경고 시
  받은 클레임 키 목록, 거부된 `sso_id` 값)로 원인을 확인하고 `SSO_USER_ID_CLAIM`/
  `SSO_ADMIN_ALLOWLIST`를 맞춰가는 절차를 그 절에서 다룬다.

## Frontend (`frontend/.env.example`)

| 변수명 | 용도 | 기본값/예시 | Secret? | 배포 출처 | 비고 |
|---|---|---|---|---|---|
| `VITE_API_BASE_URL` | 백엔드 API 베이스 URL | (빈 값) | 아니오 | ConfigMap(빌드 타임) | PDEP Vue 템플릿은 `.env` 하나만 쓰고 배포 단계별로 CI가 값을 주입하는 것으로 추정(`pdep-vue-template-guide.md` §3, 미확정) |
| `FRONTEND_PORT` | vite 개발 서버 자체가 리슨할 포트 | `5173` | 아니오 | (로컬 dev 전용) | `scripts/start-dev.ps1`/`stop-dev.ps1`이 읽어 vite `--port`로 넘긴다. `VITE_` 접두사를 안 붙인 이유: 그 접두사는 브라우저 번들에 노출되는 값이라, 개발 서버 포트처럼 브라우저 코드가 몰라도 되는 값은 접두사 규칙 밖에 둠 |

## nginx (`nginx/.env.example`, 신규)

로컬 dev 리버스 프록시(`scripts/start-dev.ps1`)의 리슨 포트도 `.env` 파일로 관리한다 —
backend/frontend와 같은 관례를 nginx에도 맞춘 것. 실제 값은 `nginx/.env`(gitignore
대상)에, 커밋되는 건 `nginx/.env.example`뿐이다.

| 변수명 | 용도 | 기본값/예시 | Secret? | 배포 출처 | 비고 |
|---|---|---|---|---|---|
| `NGINX_PORT` | nginx가 로컬 dev에서 리슨할 포트 | `8080` | 아니오 | (로컬 dev 전용) | `scripts/start-dev.ps1`이 `nginx/nginx.conf.template`을 이 값으로 치환해 `nginx/nginx.generated.conf`를 만들고 그걸로 기동한다 |

## 향후 단계 예고 (TBD — 아직 코드에 없음)

`AUTH_MODE`/`SSO_*`는 위 표로 이동했다(4단계 로컬 검증 완료). 아래는 "여러
사용자가 각자 SSO로 로그인 + 개인별 권한"으로 범위를 넓히는 미래 확장 시나리오용
후보이며, 지금은 코드에 없다 — 착수하면 이 표로 옮긴다.

| 변수명(가안) | 용도 | Secret? | 비고 |
|---|---|---|---|
| (미정 — 개인별 계정 도입 시 `users`/`sso_identity` 테이블과 함께 설계) | | | `docs/db-migration-roadmap.md` 4단계 "PDEP 실연동" 절 참고 |

## 원칙

- 코드에 자격증명/토큰을 하드코딩하지 않는다 — 전부 `os.environ`(backend) 또는
  `import.meta.env`(frontend, `VITE_` 접두사)로만 읽는다.
- `.env.example`에는 항상 값이 없는 키 이름만 커밋한다(`backend/.env.example`,
  `frontend/.env.example`). 실제 `.env`는 `.gitignore` 대상.
- `latest` 같은 비고정 이미지 태그를 쓰지 않는다(`docs/vue_fastapi_nginx_github_pdep_guide.md` §5.11) —
  이 문서의 직접 대상은 아니지만 배포 파이프라인 전체의 재현성과 연결되어 있어 함께 적어둔다.
- 확실하지 않은 사내 규격(Registry 주소, Namespace, Secret Manager 정책 등)은
  추측하지 않고 `<CONFIRM_WITH_PDEP_ADMIN>` 형태로 남긴다(`docs/CLAUDE_DEV_FOCUS.md` 관례 준용).
