# 데이터 계층 DB 전환 로드맵

`docs/투자관리시스템_고도화_개발계획서_v4.md` §1.3(f)/§2.4는 No-DB(파일 스냅샷) 구조를
확정하면서도 "데이터 규모가 커지거나 다중 인스턴스가 필요해지면 SQLite → PostgreSQL
순서로 전환을 검토"한다고 옵션을 남겨두었다. 2026-09-16, 그 전환을 시작하기로
결정했다. 이 문서는 전체 4단계 계획과 현재 진행 상태를 추적한다.

| 단계 | 내용 | 상태 | 상세 |
|---|---|---|---|
| 1 | SQLite 전환 | **완료 (2026-09-16)** | 아래 "1단계: SQLite" 참고 |
| 2 | PostgreSQL 전환 | **로컬 검증 완료 (2026-09-17)**, PDEP 실연동은 예정 | 아래 "2단계: PostgreSQL" 참고 |
| 3 | DevOps 환경변수/Secret 관리 문서화 | **완료 (2026-09-16)** | `docs/ENV_AND_SECRETS.md` |
| 4 | SSO 연동(로그인 게이트 + user/admin 2단계 권한) | **로컬 Keycloak 검증 완료 (2026-09-18)**, PDEP 실연동은 예정 | 아래 "4단계: SSO 연동" 참고 |

## 1단계: SQLite (완료)

- `.dat` 파일(`backend/data/base/*.dat`, 필요 시 `backend/data/data_rev/*_rev.dat`)은
  이제 **최초 시딩 소스로만** 쓰인다. DB(`backend/data/app.db`)가 비어있을 때만
  자동으로 1회 시딩되고, 이후로는 이 파일들을 다시 읽지 않는다(`backend/app/db/seed.py`).
- 이후 모든 읽기/쓰기는 `DATABASE_URL`(기본값 `sqlite:///backend/data/app.db`)을 통한다.
- 관리자 편집 UI/API는 변경 없음 — `backend/app/data/store.py`의 공개 인터페이스가
  그대로 유지되고, 내부 구현만 파일 I/O에서 DB 트랜잭션으로 바뀌었다.
- **운영 백업 ↔ 로컬 개발 재시딩**: `GET /api/v1/admin/export/dat`(+`/export/column-types`)로
  운영 DB의 현재 상태를 `.dat`로 내려받아, 로컬에서
  `backend/scripts/reseed_from_dat.py --file <다운로드파일> --reset`을 실행하면
  로컬 SQLite DB가 그 스냅샷 상태로 재구성된다. 두 방향(시딩/재시딩) 모두
  `app/db/seed.py`의 `replace_all_from_dataframe()` 하나를 공유해 동작이 항상 일관된다.
- 스키마: `backend/app/db/models.py` — `investment_rows`(39개 core 컬럼, 전부 TEXT),
  `custom_column_defs`/`custom_column_values`(관리자가 런타임에 추가하는 컬럼용 EAV),
  `backup_snapshot`(단일 슬롯 되돌리기용 JSON 스냅샷). Alembic 초기 마이그레이션:
  `backend/alembic/versions/0001_initial.py`.
- ORM 대신 SQLAlchemy **Core**(Table 객체)를 썼다 — 이 앱은 처음부터 끝까지 pandas
  DataFrame을 주고받는 구조라(계산 로직이 전부 `app/calc/*`에 pandas로 있음), Core의
  select()/insert() 결과를 DataFrame으로 바로 옮기는 편이 ORM 객체 매핑보다 잘 맞는다.

## 2단계: PostgreSQL

1단계에서 이미 SQLAlchemy Core + Alembic으로 만들어 둔 덕분에, 전환은 정말로
`DATABASE_URL`만 바꾸면 됐다 — 2026-09-17 로컬 PostgreSQL 14로 실제 검증 완료.

### 로컬 검증 (완료)

- Windows에 PostgreSQL 14 네이티브 설치(winget `PostgreSQL.PostgreSQL.14`), 이 프로젝트
  전용 role/database(`ims_dev`/`ims_dev`, 테스트용 `ims_dev_test`)를 별도로 생성 —
  `postgres` 슈퍼유저를 앱 접속에 그대로 쓰지 않는다.
- `backend/requirements.txt`에 `psycopg[binary]` 드라이버 추가.
- `alembic upgrade head`를 PostgreSQL 대상으로 실행 → 코드 변경 없이 4개 테이블 정상
  생성 확인(`app/db/models.py`가 전부 `Text`/`Integer`라 방언 문제 없음).
- `backend/tests/conftest.py`가 `DATABASE_URL`이 이미 설정돼 있으면 그 값을 존중하도록
  수정 — `DATABASE_URL=postgresql+psycopg://ims_dev:ims_dev_local_pw@127.0.0.1:5432/ims_dev_test pytest tests/`
  로 기존 테스트 스위트 49개를 그대로 PostgreSQL 대상으로 실행해 전부 통과 확인(평소
  `pytest tests/`는 여전히 SQLite 임시 파일을 자동으로 씀 — 기본 경험 변화 없음).
- 앱을 `backend/.env`의 `DATABASE_URL`로 PostgreSQL을 가리키게 기동 → 최초 시딩, 관리자
  로그인/행 편집/되돌리기/`export/dat` 다운로드까지 SQLite 때와 동일하게 동작 확인.
- 로컬에서 PostgreSQL로 전환해 개발하는 절차는 `README.md`의 "PostgreSQL로 전환해서
  개발하기" 절 참고.
- **환경변수/Secret 확장(2026-09-17)**: 다른 컴퓨터/서버로 옮겨갈 때를 대비해
  `backend/app/config.py`의 `_build_database_url()`이 `DATABASE_URL` 하나뿐 아니라
  `DB_HOST`/`DB_PORT`/`DB_NAME`/`DB_USER`/`DB_PASSWORD` 조합도 지원하도록 확장했다
  (둘 다 없으면 SQLite로 폴백). 또한 관리자 초기 비밀번호가 코드에 `"0000"`으로
  고정돼 있던 것을 `ADMIN_BOOTSTRAP_PASSWORD` 환경변수로 오버라이드 가능하게
  바꿨다 — 여러 서버가 전부 같은 잘 알려진 기본 비밀번호를 공유하지 않도록.
  상세는 `docs/ENV_AND_SECRETS.md`와 `README.md` "환경변수와 Secret" 절 참고.

### 관리자 화면 DB 관리 도구 3종 — 붙여넣기 재시딩 / SQL 조회 / 전체 SQL 덤프 (완료, 2026-11-11)

사내망에 운영 버전을 이식한 뒤 "목업 데이터를 실제 데이터로 교체"하거나 "운영 중
데이터가 틀어졌을 때 로컬에서 고친 뒤 다시 반영"하려는데, 기존에 있던 유일한
재시딩 경로(`backend/scripts/reseed_from_dat.py`)는 운영 서버에 셸/파일시스템
접근이 있어야만 쓸 수 있어 사내망 배포에서는 막혀 있었다. 관리자 화면에서 바로
쓸 수 있는 웹 기반 경로를 추가했다 — 파일 업로드가 아니라 **텍스트 붙여넣기**
방식을 택했다(오너 선호).

- **붙여넣기 기반 DB 전체 재시딩**(`POST /api/v1/admin/import/validate`,
  `POST /api/v1/admin/import/commit`) — "dat 백업 다운로드"로 받은 것과 같은
  형식의 텍스트를 그대로 붙여넣으면, 기존 `app/data/normalize.py.normalize_data()`
  (필수 39개 컬럼 검증)와 NO 중복 체크로 먼저 미리보기/검증하고, 통과해야만
  저장(DB 전체 교체)이 가능하다. 저장 직전 상태는 `backend/data/backups/`에
  타임스탬프 `.dat`(+타입 json)로 자동 백업된다(새 교체 경로를 만들지 않고
  `app/db/seed.py.replace_all_from_dataframe()`을 그대로 재사용 — 최초
  시딩/CLI 재시딩/되돌리기가 이미 공유하던 그 함수).
- **읽기 전용 SQL 조회**(`POST /api/v1/admin/sql/query`, `/sql/query/csv`) —
  `SELECT`/`WITH` 단일 문장만 허용(세미콜론 2문장·DML/DDL 키워드는 거부).
  결과는 화면에서 최대 1000행까지 보이고, 전체는 CSV로 내려받는다.
- **전체 DB SQL 덤프**(`GET /api/v1/admin/export/sql`) — 다른 DB 인스턴스로
  복제하기 위한 `CREATE TABLE`+`INSERT` 텍스트. `pg_dump` 등 외부 바이너리에
  의존하지 않고 SQLAlchemy Core(`literal_binds` 컴파일)로 만들어 SQLite/
  PostgreSQL 어느 쪽 engine이든 동일 코드로 동작한다(`app/db/sql_dump.py`).
- 셸 접근이 있는 로컬 개발 환경에서는 기존 `reseed_from_dat.py` CLI를 계속
  써도 된다 — 이번 추가는 병행 운영이고 기존 경로를 대체하지 않는다.
- 감사 로그(누가 교체/조회했는지)는 세션에 사용자 식별자가 안 묶여 있어
  (`AdminAuthStore`가 token→만료시각만 저장) "교체가 일어났다"는 로그는 남기지만
  "누가"까지는 이번 범위에 포함하지 않았다 — 필요해지면 SSO 세션에 sso_id를
  함께 저장하는 별도 작업으로 확장.

### SQL 콘솔 DB 레벨 하드닝 + 덤프 dialect 고정 + 테이블 브라우저 + 증분 병합 가져오기 (완료, 2026-12-06)

같은 저자의 후속 프로젝트 `eflms-prod`(FastAPI+Vue, 동일한 관리자 DB 관리 패턴)가
위 3종 도구를 운영하며 개선한 내용을 비교·반영했다 — 실제로 `eflms-prod` 쪽
주석이 "a-ims-prod가 실제 ADFS 연동 중 겪은 문제를 보고 추가한 패턴"이라고
언급하는, A-IMS_prod를 먼저 만들고 운영하면서 발견한 문제를 후속 프로젝트에서
개선한 관계다.

- **SQL 콘솔을 키워드 블랙리스트에서 DB 레벨 강제로 교체**(`app/db/sql_query.py`) —
  기존에는 `SELECT`/`WITH`로 시작하는지, 금지 키워드가 섞여 있는지만 문자열로
  검사해(테이블 허용 목록 없음, 실행 시간 제한 없음) `allowed_users`(SSO
  접근권한)·`backup_snapshot`(과거 전체 데이터 JSON)까지 그대로 조회할 수
  있었다. 이제 허용 테이블 목록(`investment_rows`/`custom_column_defs`/
  `custom_column_values`, 위 두 테이블 제외)을 SQLite는 별도 읽기전용 연결 +
  `set_authorizer` + `EXPLAIN` opcode 검사로, PostgreSQL은
  `SET TRANSACTION READ ONLY` + `EXPLAIN (FORMAT JSON)` 실행계획의 Relation
  Name 검사로 양쪽 DB에서 동일하게 강제한다. SQL 길이 제한(1만자)과 5초
  실행 타임아웃도 추가. **로컬 PostgreSQL(`ims_dev`/`ims_dev_test`)에 실제로
  연결해 `SELECT * FROM allowed_users`가 거부되는지 직접 확인함** — 처음 구현
  시 PostgreSQL 경로에 허용 목록 검사를 빠뜨려 통과되는 버그가 있었고, 로컬
  PostgreSQL 대상 수동 검증으로 바로 발견·수정했다(SQLite 전용 테스트만으로는
  못 잡는 종류의 버그).
- **SQL 덤프가 항상 PostgreSQL dialect로 컴파일**(`app/db/sql_dump.py`) — 기존엔
  연결된 엔진(로컬 SQLite)의 dialect로 컴파일해, 로컬에서 뽑은 덤프가 SQLite
  문법이 되어 "다른 DB 인스턴스로 복제"라는 원래 목적대로 PostgreSQL에 못
  쓰는 버그가 있었다. `sqlalchemy.dialects.postgresql.dialect()`로 고정해
  수정. 로컬 PostgreSQL(`ims_dev_test`)에 실제로 덤프를 복원해 행 수·타입
  (`allowed_users.is_admin` Boolean 포함)이 원본과 일치하는지 확인함.
- **테이블 브라우저**(`GET /api/v1/admin/tables`, `/admin/tables/{name}`, 관리자
  전용) — SQL을 몰라도 허용 테이블을 페이지 단위로 조회하는 화면. SQL 콘솔과
  같은 허용 목록을 공유하는 단일 소스(`SQL_ALLOWED_TABLES`).
- **증분 병합(upsert) 가져오기 모드**(`POST /api/v1/admin/import/merge/validate`,
  `/import/merge/commit`) — 기존 "전체 교체"(삭제 후 전부 재삽입)와 공존하는
  선택적 모드. 붙여넣은 행의 NO가 DB에 있으면 갱신, 없으면 추가하고,
  붙여넣지 않은 기존 행은 삭제하지 않는다(순수 upsert) — 일부 행만 고쳐서
  다시 반영하는 일상적 편집에 전체 교체보다 적합하다. 신규 컬럼은 전체교체의
  `extra_headers` 처리와 동일하게 기본 `text` 타입으로 자동 등록된다. 검증
  단계에서 행별로 추가/갱신을 미리 보여준다.
- 테이블 브라우저 조회 권한은 관리자 전용으로 한정했다 — `eflms-prod`는 일반
  사용자(비관리자)에게도 테이블 조회를 열어주지만, A-IMS_prod의 "관리자
  화면=관리자 전용"이라는 현재 권한 경계는 바꾸지 않기로 결정(오너 확인).
- PostgreSQL 전용 읽기 전용 DB 계정 분리는 `eflms-prod` 자신도 아직 미해결로
  남겨둔 상태라(`DEPLOY_PDEP.md`) 이번 범위에는 포함하지 않았다 — 위 SQL 콘솔
  하드닝은 애플리케이션 레벨 강제이고, DB 계정 자체의 읽기 전용 분리는 별도
  방어선으로 남아있다.

### "연도" 차원 추가 — 26년/27년 다년도 운영 착수 (완료, 2026-12-09)

27년 투자과제 관리를 시작하기로 하면서, 처음부터 "올해(2026년) 한 세트"만
전제했던 데이터 모델에 연도를 1급 차원으로 추가했다. 화면은 "26년 투자
종합현황"/"27년 투자 종합현황" 탭 2개로 분리되고, 관리자 붙여넣기 입력(전체
교체/병합)도 연도를 선택해서 그 연도만 갈아 끼울 수 있다.

- **스키마**(`app/db/models.py`): `investment_rows`/`custom_column_values`/
  `custom_column_defs`의 PK에 `연도`를 추가한 복합키로 바꾸고(surrogate
  자동증가 PK는 쓰지 않음 — 전체교체/병합이 항상 "그 연도 범위" 트랜잭션
  단위라 FK 안정성을 위한 surrogate가 필요 없었다), `backup_snapshot`(단일슬롯
  되돌리기)의 PK도 `id=1` 고정값에서 `연도`로 바꿔 연도별로 독립 동작하게 했다.
  마이그레이션(`alembic/versions/0003_add_year.py`)은 SQLite가 복합 PK 변경을
  직접 ALTER할 수 없어 테이블을 통째로 새 스키마로 만들고 데이터를 복사하는
  방식을 썼다 — **로컬 PostgreSQL(`ims_dev`)에 실제로 적용해보다가, 자식 테이블
  (FK로 참조하는 custom_column_values_old)을 지우기 전에 부모 테이블부터
  DROP하면 `DependentObjectsStillExist`로 실패하는 걸 발견**했다(SQLite는 이
  순서에 관대해서 로컬 SQLite 테스트만으로는 안 잡혔던 종류의 버그) — 자식부터
  지우는 순서로 고치고 실제 34행이 전부 `연도=2026`으로 안전하게 보존되는 것까지
  확인했다.
- **`DataStore`를 연도별 레지스트리로**(`app/data/store.py`) — 기존 전역
  싱글턴(`data_store`) 하나를 `get_store(year)`가 연도별로 지연 생성·캐시하는
  `dict[int, DataStore]`로 교체했다. `get_store`가 FastAPI 의존성이라
  `year: int = Query(default=2026)`를 그 함수 하나에만 선언해도
  `Depends(get_store)`를 쓰는 `/meta`·`/dashboard`·`/status-detail`·관리자
  엔드포인트 전체에 `?year=` 쿼리 파라미터가 자동으로 생긴다(라우트마다 따로
  선언할 필요 없음). 과정에서 `_current_label`이 `f"2026년 {month}월"`로
  연도를 하드코딩하고 있던 것도 발견해 고쳤다(안 고쳤으면 27년 탭에도 "2026년"이
  뜰 뻔했다).
- **27년 목업 시딩**(`backend/data/base/raw_2027_mock.dat`, 12행) — 26년과
  동일한 39컬럼 포맷. `app/db/seed.py`의 `SEED_SOURCES: dict[int, Path]`가
  연도별 시딩 소스를 매핑하고, "그 연도가 비어있을 때만" 시딩하는 원칙은
  26년과 동일하게 유지된다 — 관리자가 실제 27년 데이터를 붙여넣으면 이후로는
  목업 파일이 다시 읽히지 않는다.
- **테이블 브라우저/SQL 콘솔은 의도적으로 연도 스코프를 안 걸었다** —
  `investment_rows` 하나에 모든 연도가 `연도` 컬럼으로 구분되어 섞여 있고,
  관리자가 필요하면 SQL 콘솔에서 직접 `WHERE 연도=2027`로 좁히면 된다(허용
  테이블 목록은 테이블명 기준이라 변경 자체가 불필요).
- **검증**: pytest 135개 통과(연도 격리 전용 신규 테스트 2개 포함 —
  `test_admin_db_tools.py`의 `?year=` 파라미터로 전체교체/병합해도 다른 연도가
  전혀 안 바뀌는지 확인). 로컬 PostgreSQL 대상으로 실제 `alembic upgrade head`
  실행 + 재기동 후 `/meta`·`/dashboard`를 `?year=2026`/`?year=2027`로 호출해
  각각 다른 연도 레이블·행 수가 나오는지, 관리자 병합 커밋을 `?year=2027`로
  보내도 2026년 원본(34행)이 전혀 안 바뀌는지(`raw_data` 응답 전체가 바이트
  단위로 동일)까지 실제 HTTP로 확인했다.

### WBS 집행 현황 붙여넣기 → Step별 집계표 (완료, 2026-12-09)

위 연도 작업과 무관한 독립 기능 — 엑셀에서 복사한 'WBS Element/WBS Desc./
Step/Block Type/Setted Block/Fiscal Year/Month/Balance E.Curr/대표투자명/
센터/팀/담당자' 12컬럼 텍스트를 붙여넣으면, `(WBS Element, WBS Desc.)`별로
Step(10/20/30/40/50/80) 금액 합계 + 총합계 표를 만들어 미리보기/CSV 다운로드로
제공한다(`app/calc/wbs_summary.py`, `POST /api/v1/admin/wbs-summary`(+`/csv`)).
기존 붙여넣기 파서(`app/data/loader.py.parse_dat_text`)를 그대로 재사용했고,
`investment_rows`/DB를 전혀 건드리지 않는 순수 변환 도구라 연도 개념도 없다.
Step이 허용된 6개 값 밖이면 집계에서 제외하고 제외 건수를 응답에 같이 보여준다.

### 입력 양식 정리 1단계 — 기본품의완료/계약등록/계약_월/기본품의금액 삭제 (완료, 2026-12-11)

26년/27년 다년도 운영을 시작하며 입력 양식을 다시 점검하던 중, 아래 4개 컬럼이
종합현황/상세현황(숨김 처리된 탭 포함) 어디에도 쓰이지 않는 "유령" 입력 필드로
확인됐다 — 오너가 이후로도 입력 양식을 계속 정리해 나가기로 하면서 그 첫 삭제
대상으로 확정했다.

- **기본품의완료**(`po_done`)/**계약등록**(`contract_done`): 과거 "투자 신호등"
  표시용이었으나 2026-08-11 신호등 자체가 제거되면서, 이 값을 읽던 함수
  (`count_po_completed`/`make_invest_signal`/`count_contract_registered`,
  `app/calc/helpers.py`)를 아무도 호출하지 않는 죽은 코드로 남아 있었다. 전부 삭제.
- **계약_월**(`contract_month`): 실제 계약월은 이미 `계약월_입력`(`contract_month_input`)
  으로 대체돼 있었고, 레거시 `계약_월` 자체는 코드 어디서도 참조되지 않았다.
- **기본품의금액**(`po_amount`): `app/calc/kpi.py`의 `calculate_kpi_values()`가 이
  값으로 KPI(`po_sum`/`po_done_count`/레거시 기준 `execution_rate`)를 계산하고
  있었는데, **`app/api/dashboard.py`가 이 함수를 import만 하고 호출하지 않는 죽은
  코드**였다(실제 KPI는 전부 `execution_po_amount` 기준으로 재정의돼 있었다). 이
  함수만 쓰던 `app/calc/kpi.py` 모듈 자체를 삭제. `normalize.py`의 `품의율`/
  `미집행금액` 파생컬럼(둘 다 `po_amount` 기반, 어디에도 노출 안 됨)도 같이 삭제.
- DB 레벨에서는 `app/db/models.py`의 `investment_rows`가 `COL`에서 컬럼을 직접
  생성하므로, `COL`에서 4개 키를 빼는 것만으로 **새 테이블 정의**에는 반영되지만
  **이미 만들어진 DB의 실제 컬럼은 안 사라진다** — 신규 Alembic 마이그레이션
  (`0004_drop_legacy_po_fields.py`)으로 `investment_rows`에서 4개 컬럼을
  `batch_alter_table`로 drop했다(PK/FK 변경이 없는 단순 컬럼 삭제라 SQLite/
  PostgreSQL 양쪽에 동일 코드로 적용 가능 — `0003`의 PK 변경 때와 달리 수동
  rename/recreate가 필요 없었다).
- **실수 하나 발견·수정**: 마이그레이션 초안에서 Korean 헤더 문자열
  (`"기본품의완료"` 등)을 컬럼명으로 쓰다가 PostgreSQL에서
  `UndefinedColumn`으로 실패했다 — `investment_rows`의 실제 DB 컬럼명은
  `COL`의 "값"(한글 헤더, `.dat` 파일/계산 계층 전용 이름)이 아니라 **"키"**다
  (`app/db/models.py`가 `for key in COL`로 Column을 생성). `po_done`/
  `contract_done`/`contract_month`/`po_amount`(영문 키)로 고쳐서 재실행해
  해결 — 로컬 PostgreSQL(`ims_dev`)에 실제로 적용해 컬럼 40개→36개, 기존
  2026년 34행/2027년 12행이 그대로 보존되는 것까지 확인했다.
- 시딩 소스 `.dat` 파일에도 같은 4개 컬럼이 남아있으면 `app/db/seed.py`의
  `extra_headers` 로직상 다음 재시딩 때 "커스텀 컬럼"으로 자동 등록돼버리므로,
  라이브 시딩 소스 2개(`backend/data/base/raw_dt_new3.dat`,
  `backend/data/base/raw_2027_mock.dat`, `app/config.py`의 `BASE_FILE`/
  `BASE_FILE_2027`)에서도 같이 제거했다(과거 스냅샷인 `raw_2026_07.dat`/
  `raw_dt_new.dat`/`raw_dt_new2*.dat`는 `DATA_CHANGES*.md`가 기록하는 역사적
  자료라 손대지 않음). 입력 양식 전체 헤더를 한눈에 보려고 새로 만든
  `backend/data/dat_ref/input_form_header.dat`도 35개 컬럼으로 재생성했다.
- 관리자 "원본 데이터" 편집 화면은 `raw_df.columns`(DB 조회 결과)로부터
  컬럼 목록을 완전히 동적으로 만들므로(`app/api/admin.py`의 `get_raw_data`),
  프론트엔드는 수정할 필요가 없었다 — 컬럼이 DB에서 사라지면 화면에서도
  자동으로 사라진다.

### 입력 양식 정리 2단계 — ERP등록/IRB심의/IT-PMS 삭제 + "IT-PMS구분"(Y/N) 신설 (완료, 2026-12-11)

1단계에 이어, "계약 완료" 판정에 쓰이던 **ERP등록/IRB심의/IT-PMS** 3개 입력을
지우고 그 대신 **IT-PMS구분**(`it_pms_type`, Y/N) 하나를 새로 입력받도록 바꿨다.
기존 `is_contract_completed()`(`app/calc/helpers.py`)는 `ERP등록=="등록"` 이거나
(`IRB심의=="완료"` AND `IT-PMS=="완료"` AND `계약월_입력` 값 존재)일 때로 판정했는데,
이제는 **`bool(IT-PMS구분)`**(Y나 N 중 하나라도 입력돼 있으면 완료)로 단순화됐다 —
대시보드 "계약 완료" KPI, `monthly.py`의 계약 월별 테이블, `status_detail.py`의
계약 상세 모니터링이 전부 이 함수 하나를 공유해 한 곳만 고치면 전부 반영된다.

- 오너 확인 결과를 반영한 최종 설계: 기존 `계약완료구분`(`contract_complete_flag`,
  COL에 있었지만 시딩 데이터가 전부 공란이고 코드 어디서도 안 읽히던 필드)을
  **더 이상 원본 입력이 아니라 IT-PMS구분으로부터 계산되는 표시값**으로 바꿨다
  (`집행률`과 동일한 성격 — COL/DB에서 제거하고 `app/calc/detail.py`에서
  `format_contract_type()`으로 계산). Y→"IT-PMS", N→"IT-PMS외", 공란→공란.
  상세 리스트의 "계약완료구분" 컬럼이 이 계산값을 그대로 보여준다(기존엔 "ERP등록
  (CPMS포함)"/"IT-PMS" 두 컬럼이 따로 있었는데 이번에 둘 다 없어지고 이 하나로
  합쳐짐).
- **놓칠 뻔한 연결 화면**: 종합현황 탭의 "투자 진행 흐름 구분" 퍼널
  (`app/calc/stage.py`의 `_funnel_masks()`)이 `is_contract_completed()`를 쓰지
  않고 ERP등록/IRB심의/IT-PMS를 직접 참조하는 **별도의 중복 구현**을 갖고 있었다
  (그래서 처음 grep에서 한 번 놓쳤다가 재검토 중 발견) — `erp`/`irb_path`
  두 퍼널 막대가 정확히 IT-PMS구분의 N/Y에 대응해 그대로 치환했고, 라벨도
  "ERP 등록"/"IRB-ITPMS 계약" → "IT-PMS외"/"IT-PMS"로 새 용어에 맞춰 바꿨다(프론트
  `StageExpandedWaterfallChart.vue`의 `irb_path` 전용 `wide-label`/`narrow` CSS
  특례도 긴 라벨 때문이었던 것이라 같이 제거). 대시보드 "계약 완료" KPI 카드 캡션
  (`DashboardView.vue`, "심의완료건 중, ERP등록 또는 계약" → "...IT-PMS구분
  입력건")도 함께 수정.
- **마이그레이션 실수 하나 발견·수정(이번에도)**: 처음 작성한
  `0005_add_it_pms_type.py`는 4개 컬럼을 drop하면서 `it_pms_type`을
  `server_default=""`로만 추가해, 기존 ERP등록/IRB심의/IT-PMS 값으로부터
  **아무 백필도 하지 않고 데이터를 그대로 날렸다** — 로컬 PostgreSQL에 실제
  적용해보고서야 "계약 완료" KPI가 9건/3건에서 0건으로 떨어지는 걸 보고 발견했다.
  SQLite는 add+drop을 같은 `batch_alter_table` 안에서 하면 테이블을 즉시
  재생성해버려 중간에 백필할 기회가 없다는 점까지 고려해, **(1) 컬럼 추가 →
  (2) 기존 컬럼이 아직 남아있는 상태에서 `UPDATE ... CASE WHEN ...`으로 백필 →
  (3) 그제서야 4개 컬럼 drop** 순서로 고쳤다. 로컬 dev DB는 이미 한 번 날아간
  값을 git 커밋 히스토리의 이전 `.dat` 파일에서 복원해 재검증했고, 수정된
  마이그레이션으로 재적용한 결과 "계약 완료" 9건/3건이 정확히 원래 값으로
  복원되는 것까지 확인했다.
- 시딩 소스 `.dat` 파일(`raw_dt_new3.dat`/`raw_2027_mock.dat`)도 같은 백필
  규칙(기존 완료 판정 결과를 그대로 보존 — IRB+PMS+월 경로였던 행은 Y, ERP="등록"
  경로였던 행은 N, 그 외는 공란)으로 IT-PMS구분 값을 역산출해 갱신했다 — 26년
  9건(Y×5/N×4), 27년 3건(Y×3) 전부 1단계 이전 수치와 정확히 일치.

### 입력 양식 정리 3단계 — 기성단계/기성처리금액_합계 계산값 전환 + 실행품의금액 폐지 + 관리자 "데이터 흐름" 탭 신설 (완료, 2026-12-27)

2단계에 이어, 두 가지를 더 정리했다.

- **기성단계(`progress_stage`)/기성처리금액_합계(`executed_amount`)를 원본 입력에서
  빼고, 이미 입력받는 기성_월(`progress_month`)/기성_금액(`progress_amount`,
  슬래시 구분 리스트)로부터 계산되는 값으로 바꿨다**(`app/data/normalize.py`,
  `집행률`과 동일한 패턴 — DB에는 저장하지 않는다). `기성단계`는 기성_월 리스트
  개수를 "N차"로 표시하는 값으로 새로 정의했다(이전까지는 코드 어디서도 읽히지
  않는 죽은 입력이었다 — 1단계에서 삭제했던 필드들과 같은 상태). `기성처리금액_합계`는
  기성_금액 리스트 합계다 — 실데이터 확인 결과 26년 34건은 기존 입력값과 완전히
  일치(diff=0)했지만, 27년 12건 중 3건은 최대 4.1억원 차이가 있어(27년 목업
  데이터가 기성_월/기성_금액을 갱신하지 않은 채 기성처리금액_합계만 따로 입력돼
  있었던 것으로 보임) 전환 후 이 3건의 값이 `sum(기성_금액)` 기준으로 바뀐다
  (계산값 전환이므로 의도된 결과).
- **실행품의금액(`execution_po_amount`)을 더 이상 쓰지 않는다** — 집행률
  (`normalize.py`), "계약 완료"/"투자 집행율" KPI(`dashboard.py`), 월별 누적집행률
  분모(`monthly.py`), 조직별/단계별 집행 요약(`org.py`/`stage.py`)에서 전부
  **계약금액_입력(`contract_amount_input`)으로 교체**했다. 둘이 완전히 같은 값은
  아니다(26년 34건 중 4건에서 최대 6억원 차이) — 하지만 프론트엔드
  (`StatusDetailView.vue`)는 이미 이 값을 전부 "계약금액"이라는 라벨로 표시하고
  있었다. 즉 기존 코드가 "실행품의금액"이라는 이름의 필드를 쓰면서 화면엔 늘
  "계약금액"이라고 보여주던 네이밍 불일치였고, 이번 전환으로 이름과 실제 의미가
  일치하게 됐다. 상세리스트 라벨도 "집행금액(실행품의금액)" → "집행금액"으로
  단순화(`app/calc/detail.py`). 프론트 타입/화면의 `execution_po_sum`/
  `execution_po_amount` 키도 각각 `contract_amount_sum`/`contract_amount`로
  이름을 맞췄다(`types/api.ts`, `StatusDetailView.vue` — 화면 라벨 "계약금액"
  자체는 그대로, 키 이름만 의미와 일치시킨 변경).
- 마이그레이션(`0006_drop_progress_execution_fields.py`)은 새 입력 컬럼을
  추가하는 게 아니라 기존 기성_월/기성_금액/계약금액_입력으로 읽기 시점에
  계산하는 전환이라 **백필이 필요 없다** — 0004와 동일하게 단순 3개 컬럼
  (`progress_stage`/`executed_amount`/`execution_po_amount`) drop.
- 시딩 소스 `.dat` 파일(`raw_dt_new3.dat`/`raw_2027_mock.dat`) 및
  `dat_ref/input_form_header.dat`에서도 같은 3개 컬럼을 제거했다(32→29컬럼).
- **비슷한 간소화 후보로 검토했으나 이번 라운드에 보류한 것**: `투자비(invest_cost)`를
  `투자비(계획)+증액-예산전용`으로 계산하는 전환(26년 34건 전부 일치, 27년 12건 중
  1건 9천만원 차이)과, `계획_외(plan_out)`를 `계획구분=="계획외"`로부터 계산하는
  전환(26/27년 각 1건 예외) — 둘 다 예외 데이터가 있어 오너 확인 결과 다음 라운드로
  미뤘다.
- **관리자 페이지에 "데이터 흐름" 탭 신설**(`app/data/field_lineage.py` +
  `GET /api/v1/admin/field-lineage` + 프론트 `AdminFieldLineagePanel.vue`) —
  전체 입력 필드(COL)와 각 필드의 사용 화면, 그리고 계산(파생)값의 원천 필드·계산식·
  사용 화면을 한 화면에서 볼 수 있다. DB/연도와 무관한 순수 정적 문서라 매 요청마다
  다시 만들 필요가 없다. **앞으로 입력 양식을 정리할 때마다(COL 변경이든 계산
  컬럼 변경이든) 이 파일도 함께 갱신하는 것이 이번 변경부터 세운 컨벤션이다** —
  입력→계산→화면 연결 관계가 항상 최신으로 문서화되도록 유지한다.

### PDEP 실연동 (예정, 착수 전 확인/검토할 것)

- **접속 정보**: 사내 PDEP이 제공하는 PostgreSQL 인스턴스 주소/자격증명/버전
  (로컬 검증은 PostgreSQL 14 기준 — PDEP 실제 버전은 미확인,
  `<CONFIRM_WITH_PDEP_ADMIN>`). `DATABASE_URL` 전체를 Secret 하나로 받을지,
  `DB_HOST`/`DB_PORT`/`DB_NAME`은 ConfigMap + `DB_USER`/`DB_PASSWORD`만 Secret으로
  나눠 받을지는 PDEP의 Secret 관리 정책에 맞춰 고르면 된다(둘 다 코드가 이미 지원).
- **금액 컬럼 타입 최적화(선택)**: 1단계는 기존 파일 시절과 동일하게 금액 컬럼도
  TEXT로 저장해 검증/정규화 로직(`app/data/normalize.py`)을 그대로 재사용했다.
  NUMERIC으로 바꾸는 것을 후보로 검토할 수 있다(필수 아님, 로컬 검증에서도 그대로 둠).
- **Replica 정책 재검토**: No-DB/SQLite 시절 Replica=1 제약은 "파일 동시쓰기 문제
  방지"가 근거였다. PostgreSQL은 진짜 동시쓰기를 지원하므로 백엔드를
  Replica>1로 늘릴 수 있는 선택지가 생기지만, `backend/app/auth/state.py`의
  관리자 인증 상태가 여전히 프로세스 메모리 전용이라 그 부분을 먼저 해결하지
  않으면 다중 인스턴스에서 로그인 세션이 파드마다 따로 논다 — 4단계(SSO)와
  함께 재검토.
- K8s 매니페스트(PVC, CronJob 백업 등)는 `docs/투자관리시스템_고도화_개발계획서_v5.md`
  기준 infra-devops 작업 범위이며, 이번 로컬 검증에서는 건드리지 않았다.

## 3단계: DevOps 환경변수/Secret 관리 (완료)

`docs/ENV_AND_SECRETS.md` 참고 — 현재 변수 목록 + 2/4단계에서 추가될 변수를 TBD로
미리 표기해 두었다.

## 4단계: SSO 연동

> 배경 개념(AD/SSO Broker/HTTPS/SSL 인증서의 역할 구분, TLS Termination vs
> Re-encryption)은 `docs/AD_SSO_Broker_HTTPS_개발환경_가이드.md` 참고 — 이
> 로드맵 문서는 "우리가 실제로 뭘 했는지"를, 그 문서는 "왜/어떤 구조로
> 동작하는지"를 다룬다.

`docs/투자관리시스템_고도화_개발계획서_v3.md` §2.2/`docs/투자관리시스템_고도화_개발계획서_v4.md`
§1.3(d)가 정의한 `AuthProvider`/`AUTH_MODE=local|sso` 이름을 그대로 가져다 썼다.
다만 **범위는 v3/v4 원안보다 좁다** — 개인별 계정 + `담당자` 매칭 + 행 단위 권한이라는
v3/v4 원안은 이번에도 부활시키지 않았고, `users`/`sso_identity` 같은 개인별 계정
테이블도 도입하지 않았다(1단계에서 만든 SQLite/PostgreSQL 인프라는 이 스코프에서는
딱히 추가로 쓸 일이 없다 — 인증 상태는 여전히 `backend/app/auth/state.py`의 프로세스
메모리 세션이다). **역할은 지금도 딱 2종류(`user`/`admin`)뿐**이다.

처음(2026-09-18 오전) 착수할 때는 "로그인 **수단**만 비밀번호 → OIDC로 교체하고
대시보드는 계속 공개, admin 역할만 유지"로 범위를 더 좁게 잡았었다. 같은 날
로컬 검증을 반복하면서 범위가 세 차례 더 넓어졌다 — 지금은 아래 네 가지가 모두
적용된다:

1. **대시보드 자체가 로그인 게이트 뒤에 있다**(`AUTH_MODE=sso`일 때) — 로그인하지
   않으면 화면 자체를 볼 수 없다. 이전엔 관리자 편집 화면만 게이트돼 있었다.
2. **로그인 자체가 관리자가 등록한 사람만 가능하다** — DB의 `allowed_users`
   테이블(관리자 화면 "접근 권한 관리" 탭, `backend/app/auth/access_store.py`)에
   등록돼 있어야 세션이 발급된다. IdP 인증에는 성공해도 등록이 안 돼 있으면
   거부된다(`#access_denied=1`). 등록 시 `user`(조회 전용)/`admin`(편집 가능)
   role도 함께 정해진다. (중간 단계에선 "IdP 인증 성공 = 로그인 성공, allowlist는
   role만 가름"이었는데, 사내 SSO를 직접 관리하지 않는 배포를 생각해보니 "인증
   성공 = 접근 허용"이 아니어야 한다는 쪽으로 다시 좁아졌다 — 아래 "DB 기반
   접근 제어" 참고.)
3. **사내 SSO 세션이 있으면 버튼 클릭 없이 자동으로 연계된다** — 다른 사내
   페이지 등에서 이미 로그인돼 있으면(IdP 세션이 살아있으면) 우리 앱도
   `prompt=none` 방식의 조용한 재인증으로 자동으로 로그인 상태가 된다.
4. **우측 상단에 접속자 정보(팀·이름·관리자 배지)가 표시된다** — SSO 콜백이
   `allowed_users`에서 가져온 이름/팀을 세션 발급과 함께 프론트로 넘겨준다.

`AUTH_MODE=local`(기본값)은 이 확장과 무관하게 100% 그대로다 — 대시보드 공개,
관리자 편집만 비밀번호로 게이트. local 모드는 사용자를 구분할 방법이 없어(공유
admin 비밀번호 1개) `user`/`admin` 구분 자체가 성립하지 않기 때문에, 이 기능
전체가 `AUTH_MODE=sso`일 때만 적용된다.

### DB 기반 접근 제어 (`allowed_users`, 완료, 2026-09-18)

- **스키마**: `backend/app/db/models.py`의 `allowed_users`(`sso_id` PK, `name`,
  `team`, `is_admin`, `created_at`) — `custom_column_defs`와 같은 단순 flat
  메타데이터 테이블 스타일. Alembic
  `backend/alembic/versions/0002_add_allowed_users.py`로 추가(`0001_initial.py`는
  수정 금지 관례를 따름).
- **저장소**: `backend/app/auth/access_store.py` — `DataStore`(pandas 캐시 +
  백업/버전 관리)와 성격이 달라 얽매이지 않고, `engine`을 직접 쓰는 얇은 CRUD
  함수로 분리(`get_by_sso_id`/`list_all`/`create`/`update`/`delete`/
  `upsert_bootstrap_admin`). 마지막 남은 admin을 삭제/강등하려 하면
  `LastAdminError`(409)로 막는다 — 전체 락아웃 방지.
- **브레이크글래스**: `SSO_ADMIN_ALLOWLIST`(env, Secret)에 매칭되는 계정은
  로그인할 때마다 `upsert_bootstrap_admin()`으로 admin이 보장된다 — 행이 없으면
  새로 만들고, 있으면 `is_admin=True`만 보장하고 이름/팀은 건드리지 않는다(관리자가
  화면에서 고친 값을 덮어쓰지 않기 위함). `ADMIN_BOOTSTRAP_PASSWORD`가 "재기동마다
  항상 이 값으로 리셋"되는 것과 같은 원칙 — env가 최종 안전망.
- **관리자 CRUD API**: `backend/app/api/access.py`
  (`/api/v1/admin/access-users`, `require_admin` 게이트) + 프론트
  "접근 권한 관리" 탭(`AdminAccessPanel.vue`, `AUTH_MODE=sso`일 때만 노출)에서
  등록·이름/팀/admin 여부 수정·삭제를 직접 한다.
- **클레임 매칭 키 이름 변경**: `SSO_ADMIN_CLAIM` → `SSO_USER_ID_CLAIM` — 이제
  "허용 목록과 대조하는 클레임"이 아니라 "`allowed_users.sso_id`와 대조하는
  매칭 키"라는 더 근본적인 역할이라 이름을 맞췄다(아직 배포 전이라 변경 비용 낮음).
- **왜 DB로 관리하나**: 사내 SSO는 직접 관리하지 않는 시스템이라 "IdP 인증
  성공 = 접근 허용"은 위험하다(회사 SSO 계정이 있는 누구나 조회 가능해짐).
  또한 조직/부서 정보는 표준 OIDC 클레임이 아니라 IdP마다 다르게 내려주거나
  아예 없을 수 있어(SAML/OIDC 클레임 스펙은 회사마다 다름), 이름/팀도 클레임을
  그대로 믿지 않고 관리자가 직접 입력해 DB로 관리하기로 했다. 이것도 여전히
  "누가 볼 수 있는지/누가 admin인지"만 관리하는 접근 제어이지, 투자 데이터를
  사람별로 다르게 보여주는 행 단위 권한(v3/v4 원안의 `담당자` 매칭)이 아니다.

### 로컬 검증 — SSO 로그인 게이트 전반 (완료, 2026-09-18)

- **세션 발급/검증은 로그인 수단과 무관하게 공유**: 기존 `AdminAuthStore`(세션
  발급 `issue_session(role)`/검증 `is_valid()`·`get_role()`/로그아웃)는 local이든
  sso든 그대로 재사용된다. local은 항상 `role="admin"`으로, sso는
  `allowed_users` 조회 결과로 `role`을 정해 세션을 발급한다.
- **role 기반 게이트 2종**(`backend/app/api/deps.py`): `require_admin`은 세션이
  유효하고 role이 `"admin"`이어야 통과(관리자 편집 API, 지금까지와 동일 위치).
  신규 `require_viewer`는 `AUTH_MODE=local`이면 no-op(대시보드 공개 유지),
  `sso`면 role 무관하게 유효한 세션만 요구(대시보드 조회 API 3종에 적용:
  `/meta`, `/dashboard`, `/status-detail`).
- **프로토콜**: OIDC(`authlib`). `backend/app/auth/oidc.py`가
  `SSO_ISSUER_URL`의 `.well-known/openid-configuration`을 자동 디스커버리한다.
- **로컬 테스트 IdP**: Docker 없이(이 PC엔 미설치, PostgreSQL 때와 같은 네이티브
  우선 원칙) JDK 17(winget `EclipseAdoptium.Temurin.17.JDK`) + Keycloak 26.7.4
  독립 서버 배포판(zip, GitHub 릴리스에서 직접 다운로드, `C:\tools\keycloak-26.7.4`)을
  설치해 `bin\kc.bat start-dev --http-port=8180`로 기동. Admin REST API로 realm(`ims`),
  confidential 클라이언트(`ims-backend`), 브레이크글래스 계정(`ims.admin`) +
  테스트 계정 5개(`ims.test1`~`ims.test5`)를 만들어 브라우저로 접근 제어
  생명주기 전체를 실제로 돌며 확인했다:
  1. `ims.admin` 로그인 → 브레이크글래스로 `allowed_users`에 자동 admin 등록,
     "관리자 설정" 버튼이 보이고 클릭하면 로그인 폼 없이 곧바로 "전체 데이터"
     편집 화면이 열림, 우측 상단 배지에 이름/관리자 표시 확인.
  2. 관리자 화면 "접근 권한 관리" 탭에서 `ims.test1`~`ims.test3`을 일반유저로
     등록.
  3. `ims.test1` 로그인 → 대시보드는 보이되 "관리자 설정" 버튼이 DOM에 아예
     없음, 우측 상단 배지에 팀/이름 표시(관리자 배지 없음) 확인.
  4. 미등록 계정 `ims.test4` 로그인 시도 → "등록되지 않은 계정입니다" 화면
     확인(IdP 인증에는 성공하지만 앱 세션은 발급 안 됨).
  5. 관리자가 "접근 권한 관리" 탭에서 `ims.test2`를 **삭제** → `ims.test2`로
     재로그인 시도 시 이번엔 access_denied로 바뀐 것을 확인(웹에서 삭제한 게
     실제로 로그인 차단까지 이어짐).
  6. 관리자가 `ims.test4`를 등록 → `ims.test4` 로그인 성공 확인(등록
     생명주기: 추가→로그인 가능→삭제→로그인 불가→재등록→로그인 가능, 전체
     한 바퀴 실제로 확인).
- **허용 목록은 브레이크글래스**: `SSO_ADMIN_ALLOWLIST`(콤마 구분)는 로그인 가능
  여부도, role도 직접 정하지 않는다 — 실제 로그인 허용/role은 `allowed_users`
  DB가 결정하고, 이 목록은 거기 매칭되는 계정을 로그인할 때마다 admin으로
  자동 등록/복구해주는 안전망이다(위 "DB 기반 접근 제어" 절 참고). **최초 배포
  시 반드시 한 명 이상 채워야 한다** — 안 그러면 `allowed_users`가 비어있는
  상태에서 아무도 로그인할 수 없어 관리자 화면 자체에 못 들어가는 락아웃이
  생긴다.
- **토큰 전달**: 콜백이 프론트로 리다이렉트할 때 세션 토큰(+role)을 쿼리스트링이
  아니라 URL 프래그먼트(`#token=...&role=...`)에 실어 보낸다(서버 로그/리퍼러에
  안 남음). 프론트는 "토큰은 메모리에만, 새로고침하면 로그아웃"이라는 기존
  원칙(`useAdminAuth.ts`)을 유지한 채로, 콜백 직후 1회만 그 값을 메모리에 채워
  넣고 URL에서 지운다.
- **사내 SSO 세션 자동 연계(조용한 재인증)**: 우리 세션을 쿠키 등으로 영속화하는
  대신, `prompt=none` 방식의 OIDC 재인증을 페이지 로드 시 1회 시도한다
  (`/api/v1/auth/sso/login?silent=1`, 최상위 리다이렉트 — iframe 아님, 3rd-party
  쿠키 차단의 영향을 안 받음). IdP(Keycloak) 세션이 살아있으면 로그인 폼 없이
  즉시 콜백으로 돌아와 세션을 발급받고, 없으면 `login_required`류 오류로 돌아와
  `#sso_required=1`로 리다이렉트된다 — 이때만 수동 "회사 계정으로 로그인" 게이트를
  보여주고, 자동으로 재시도하지 않는다(무한 리다이렉트 루프 방지). 로컬에서
  실제로 확인한 방법: `ims.admin`으로 한 번 로그인한 뒤 브라우저를 새로고침하면
  로그인 폼 없이 짧은 리다이렉트만 보이고 곧바로 다시 로그인 상태가 됨(Keycloak
  세션이 우리 앱 토큰과 별개로 살아있다는 뜻).
- **로그아웃 의미**: 우리 앱의 "로그아웃"은 우리 세션 토큰만 지운다. Keycloak/사내
  IdP 세션 자체는 그대로 살아있으므로, 로그아웃 직후 새로고침하면 조용한
  재인증이 곧바로 다시 로그인시킨다 — 의도된 동작으로 남겨둔다(사내 SSO
  게이트형 도구에서 흔한 동작). 완전한 로그아웃(OIDC RP-Initiated Logout,
  `end_session_endpoint` 호출)은 이번에 만들지 않았다 — 필요해지면 다음 확장
  후보.
- **중요한 부수 발견**: `backend/tests/conftest.py`가 `DATABASE_URL`은 존중하되
  (2단계 로컬 PostgreSQL 검증용) `AUTH_MODE`는 그러지 않았던 시절, 로컬
  `backend/.env`에 `AUTH_MODE=sso`를 남겨둔 채 `pytest`를 돌리면 python-dotenv가
  그 값을 그대로 읽어버려 local 모드를 전제하는 기존 테스트 38개가 한꺼번에
  깨지는 문제를 실제로 겪었다. `conftest.py`가 이제 `AUTH_MODE`를 항상 `local`로
  강제하도록 고쳐서, 로컬 `.env`에 어떤 값이 있든 테스트 스위트는 항상 결정적으로
  동작한다.
- 설치/설정 절차는 `README.md`의 "SSO로 전환해서 로그인 검증하기" 절 참고.

### 실제 SSO 브로커 연동 준비 (완료, 2026-09-23)

로컬 Keycloak 검증까지는 "직접 관리하는 IdP"였지만, 실제로는 관리하지 않는
회사 SSO 브로커에 붙게 된다는 걸 다시 점검하면서 세 가지를 보강했다:

- **`/sso/callback`에 로깅 추가**(`backend/app/api/auth.py`) — 지금까지는 로그가
  한 줄도 없어서, 낯선 브로커가 예상과 다른 클레임을 보내거나 OIDC 흐름이 실패해도
  원인을 알 방법이 없었다. 이제 (1) `SSO_USER_ID_CLAIM`에 해당하는 클레임을 못
  찾으면 **실제로 받은 클레임 키 목록**(값은 개인정보라 안 찍음), (2) 미등록
  계정의 로그인 시도 시 그 `sso_id` 값(관리자가 등록해줘야 하는 바로 그 값),
  (3) `OAuthError` 발생 시 예외 메시지, (4) 로그인 성공 시 `sso_id`/`role`을
  각각 로그로 남긴다. 실제 브로커에 처음 붙일 때는 한 번에 성공하지 않는 게
  정상이라 이 로그가 사실상 유일한 진단 수단이다.
- **`FRONTEND_BASE_URL`**(`app/config.py`, 기본값 빈 문자열) — 콜백의 프론트
  리다이렉트가 지금까지 상대경로 `/`로 고정돼 있었는데, `frontend/nginx.conf`에
  이미 "PDEP이 프론트/백엔드 도메인을 분리할 수 있다"는 전제가 남아있어서, 분리된
  순간 로그인이 깨지는 걸 막기 위해 추가했다. 비워두면 지금까지와 100% 동일.
- **`SESSION_COOKIE_SECURE`**(`app/config.py`, 기본값 `false`) — 세션 쿠키
  (OAuth state/nonce)에 Secure 플래그를 붙일지 여부. 실제 HTTPS 배포에서 켠다.

상세 절차(환경변수 체크리스트, 브로커 관리자에게 요청할 것, 실패를 전제로 한
연동 런북)는 `README.md`의 "다른 서버로 옮겨서 실제 SSO 브로커에 연동하기" 절 참고.

### `SSO_ALLOW_LOCAL_LOGIN` — client_id 발급 전 개발 부트스트랩 (완료, 2026-09-23)

실제 브로커 연동을 진행하다 보니, 브로커가 `client_id`를 아직 발급하지 않은
단계에서도(사내 정식 SSO 연동 서버에서 나중에 발급 예정) `AUTH_MODE=sso`의
나머지 부분(로그인 게이트, `allowed_users` 접근 제어, "접근 권한 관리" 화면)은
계속 개발/검증할 수 있어야 한다는 필요가 생겼다.

처음엔 "가짜 SSO 로그인" 전용 엔드포인트(비밀번호 없이 `sso_id`만 입력하면
세션을 내주는 방식)를 검토했으나, **이미 있고 검증된 로컬 비밀번호 로그인을
그대로 재사용**하는 쪽으로 바꿨다 — 새 인증 우회 경로를 만드는 것보다 실제
비밀번호 검증을 거치는 기존 경로를 여는 게 더 단순하고 더 안전하다.

- `SSO_ALLOW_LOCAL_LOGIN=true`면 `AUTH_MODE=sso`에서도 `/login`·`/change-password`가
  같이 열린다(`backend/app/api/auth.py`의 `_require_local_login_allowed()`).
  로그인 게이트 화면(`frontend/src/App.vue`)에 실제 "회사 계정으로 로그인"
  버튼과 함께 작은 관리자 비밀번호 폼이 같이 뜬다.
- 흐름: 관리자가 비밀번호로 먼저 로그인 → "접근 권한 관리"에서 SSO 계정들을
  등록 → `client_id`가 발급되면 실제 SSO 버튼으로 로그인해 그 등록이 실제로
  role을 제대로 부여하는지 검증.
- 이 경로로 발급된 세션은 기존 local 로그인과 동일하게 항상 `role="admin"`이고,
  `userName`/`userTeam`이 없다(실제 SSO 콜백만 이 값들을 채운다) — 프론트가 이
  차이로 "실제 SSO로 들어왔는지"를 구분해 접속자 배지/비밀번호 변경 탭 노출을
  결정한다(새 플래그 추가 없이 기존 신호 재사용).
- 기본값 `false`. **공유 서버에서 켤 거면 `ADMIN_BOOTSTRAP_PASSWORD`를 기본값
  ("0000")에서 반드시 바꿀 것** — 안 그러면 SSO 게이트를 잘 알려진 비밀번호로
  우회할 수 있게 된다.

### client_id/secret 없이 issuer URL만으로 연동되는 브로커 지원 (완료, 2026-09-23)

실제 사내 SSO Broker를 붙여보니, 지금까지 가정했던 "하나의 issuer에 여러
client_id가 등록되는" 범용 멀티테넌트 OIDC와 다른 모델이었다 — 사용자가 자기
AD 계정으로 브로커 포털에 로그인한 상태에서 "서비스 URL"을 등록하면, **그
서비스 전용의 고유한 issuer(entry) 주소가 개별로 발급**된다. 그 고유 URL
자체가 등록자만 볼 수 있는 값이라 사실상 클라이언트 식별자 역할을 하고,
`client_id`/`client_secret`은 발급되지 않는다.

기존 코드는 `SSO_ISSUER_URL`/`SSO_CLIENT_ID`/`SSO_CLIENT_SECRET` 세 가지가
모두 있어야 `SSO_BROKER_CONFIGURED`로 보고 브로커 연동을 시도했다 — 이런
브로커는 `SSO_ISSUER_URL`만 있어서 "미설정"으로 오판돼 `/sso/login`이 503을
반환했다.

- `backend/app/auth/oidc.py`의 `SSO_BROKER_CONFIGURED`를
  `bool(SSO_ISSUER_URL)`로 바꿔 issuer URL 하나만으로도 연동을 시도하도록
  했다. `SSO_CLIENT_ID`/`SSO_CLIENT_SECRET`은 그대로 `oauth.register()`에
  넘기되(기본값이 빈 문자열), authlib이 이를 실제로 지원한다는 걸 소스로
  확인했다: `client_secret`이 비면 `token_endpoint_auth_method`가 자동으로
  `"none"`이 되고(`authlib/oauth2/client.py`), `client_id`가 비면 ID 토큰의
  `aud` 클레임 검증 자체를 건너뛴다(`authlib/oidc/core/claims.py`의
  `validate_aud`, `if aud and client_id:` 조건) — 브로커가 내부적으로 어떤
  client_id를 `aud`에 넣든 authlib이 불일치로 크래시하지 않는다.
- 로컬 Keycloak은 하나의 realm에 여러 client_id가 등록되는 진짜 멀티테넌트
  IdP라 client_id 없는 요청을 거부하는 게 정상이다 — 이 경로(client_id 없이
  실제 로그인 성공)는 로컬로 재현/검증할 수 없고, 실제 그런 방식의 사내
  브로커에서만 검증 가능하다.
- `SSO_BROKER_CONFIGURED` 계산 자체(`bool(SSO_ISSUER_URL)`)에 대한 전용 단위
  테스트는 만들지 않았다 — `importlib.reload`로 `app.auth.oidc`를 다시
  로드해보려 했으나, `app.api.auth`가 이미 `from app.auth.oidc import oauth`로
  바인딩해둔 `oauth` 싱글턴과 어긋나는 새 객체가 생겨 기존 `test_roles.py`의
  SSO 콜백 테스트 6개를 깨뜨렸다(module reload가 cross-module 바인딩을 못
  따라감). 한 줄짜리 `bool()` 로직에 그 정도 위험을 감수할 가치가 없다고
  보고 제거했다 — `test_roles.py`가 `SSO_BROKER_CONFIGURED`를 True/False로
  직접 monkeypatch하는 기존 테스트들이 간접적으로 계속 검증해준다.

### SSO 로그인 시작/콜백의 브로커 통신 실패가 크래시로 새던 문제 (완료, 2026-09-23)

위 client_id 생략 지원 때문에 실사용에서 새로 드러난 문제 — 브로커
`client_id`/`secret`이 비어 있어도 `SSO_ISSUER_URL`만 있으면
`SSO_BROKER_CONFIGURED=True`가 되므로, `frontend/src/App.vue`의 `onMounted`가
더 이상 조용한 재인증 시도(`/sso/login?silent=1`)를 건너뛰지 않고 페이지
로드 시 자동으로 호출한다. 그런데 `authlib`은 리다이렉트 URL을 만들기 전에
`SSO_ISSUER_URL`의 `.well-known/openid-configuration`을 백엔드가 직접
실시간으로 fetch한다(`authlib/integrations/base_client/async_app.py`의
`load_server_metadata`) — 이 요청이 브로커 네트워크 문제 등으로 실패하면
예외가 그대로 위로 전파되고, `backend/app/api/auth.py`의 `/sso/login`은 이를
전혀 받아주지 않아 처리되지 않은 500이 됐다. 사내 환경에서 실제로 "페이지
로드하자마자 internal error"로 재현됨(이전엔 client_id가 비어 있으면
`SSO_BROKER_CONFIGURED=False`라 이 자동 시도 자체가 안 걸려 문제가 없었다).

- `/sso/login`: `authorize_redirect(...)` 호출을 try/except로 감싸서, 실패
  시 `silent=1`이면 크래시 대신 기존 "조용한 재인증 실패" 경로
  (`#sso_required=1`)로, 아니면 502로 응답하도록 수정.
- `/sso/callback`: 기존 `OAuthError`(IdP가 로그인을 실제로 거부한 경우, 401
  유지)와 별개로, 토큰/JWKS 엔드포인트 네트워크 실패 같은 `OAuthError`가
  아닌 예외도 같은 원칙(silent면 `#sso_required=1`, 아니면 502)으로 처리.
- 두 경우 모두 예외 타입/메시지를 로그로 남겨 진단 가능하게 함.

### broker_unreachable 배너에 예외 상세 노출 + 내부 CA 인증서 신뢰 (완료, 2026-10-01)

실제 사내 ADFS 연동을 시도하는 과정에서 두 가지가 더 드러났다.

**배너 진단 정보 부족**: `SSO_SILENT_LOGIN_ENABLED=false`로 Menlo Security
간섭은 해결됐지만, 로그인 버튼을 눌러도 여전히 `broker_unreachable` 배너만
뜨고 원인을 알 수 없었다 — 매번 서버 로그 파일을 열어 복사해 와야 했다.
`/sso/login`·`/sso/callback`의 `except Exception` 두 곳 모두, 리다이렉트
URL에 `sso_error_detail` 파라미터를 추가해 `f"{type(exc).__name__}: {exc}"`
(300자로 자름, URL 인코딩)를 같이 실어 보내도록 수정 — 프론트
(`useAdminAuth.ts`의 `ssoErrorDetail`, `App.vue`의 `.sso-error-detail`)가
게이트 화면 배너에 바로 표시한다. 이 정보는 토큰/자격증명이 아니라 순수
네트워크/TLS 진단 메시지라 노출해도 안전하다고 판단했다.

이 배너 덕분에 실제 원인이 `SSL: CERTIFICATE_VERIFY_FAILED`인 것을 바로
확인했다 — ADFS가 회사 내부 CA가 발급한 인증서를 쓰는데, Python(`httpx`/
`certifi`)이 그 CA를 몰라 생기는 문제(Windows/curl은 시스템 인증서 저장소를
써서 통과하지만 Python은 별도 번들).

**내부 CA 인증서 신뢰(`SSO_CA_BUNDLE_PATH`)**: 매번 `$env:SSL_CERT_FILE`을
수동으로 설정하는 임시방편 대신, 프로젝트의 기존 `.env`-파일 컨벤션에 맞춰
해결했다. `backend/app/auth/oidc.py`의 `oauth.register(..., client_kwargs=...)`를
조사해보니, `client_kwargs`가 discovery(`load_server_metadata`)·토큰
교환·userinfo 조회에 쓰이는 httpx 클라이언트 생성자에 그대로 전달되고
(`authlib/integrations/base_client/async_app.py`), `verify`는
`authlib/integrations/httpx_client/utils.py`의 `HTTPX_CLIENT_KWARGS`에 포함된
공식 지원 키라는 걸 확인 — `client_kwargs`에 `verify=<CA 번들 경로>`를
추가하는 것이 SSO 관련 네트워크 호출 3곳 전부에 한 번에 적용되는 가장
정확한 주입 지점이었다.

- `backend/app/config.py`: `DATA_DIR`과 동일한 패턴으로
  `SSO_CA_BUNDLE_PATH = (BACKEND_DIR / _ca_bundle_path) if _ca_bundle_path else None`
  — 상대경로/절대경로 모두 pathlib이 올바르게 처리(절대경로는 `BACKEND_DIR`을
  무시하고 그대로 반환).
- `backend/app/auth/oidc.py`: `SSO_CA_BUNDLE_PATH`가 설정돼 있고 실제로
  파일이 존재하면 `client_kwargs["verify"]`에 그 경로를 넣는다. 설정은
  됐는데 파일이 없으면 조용히 넘어가지 않고 경고 로그를 남긴다.
- **로컬 개발 vs PDEP 배포, 코드는 동일**: 로컬은 `backend/certs/`(gitignore
  대상, `backend/certs/README.md`만 커밋)에 인증서 파일을 직접 두고 상대경로로
  가리킨다. PDEP 등 실 배포에서는 인증서를 Docker 이미지에 구워 넣지 않고(레지스트리
  노출 안티패턴), 인증서 내용을 K8s **Secret**으로 만들어 백엔드 Pod에
  **Volume으로 마운트**한 뒤 그 절대경로를 `SSO_CA_BUNDLE_PATH`로 준다(Secret은
  인증서 내용에만, 경로 문자열 자체는 ConfigMap). 코드는 "그 경로에 파일이
  있으면 읽는다"만 알면 되므로 환경별 분기가 전혀 없다 — 자세한 내용은
  `docs/ENV_AND_SECRETS.md`의 `SSO_CA_BUNDLE_PATH` 설명 참고.
- `SSO_CA_BUNDLE_PATH`의 경로 조합/존재 확인 로직에 대한 전용 단위 테스트는
  만들지 않았다 — `oidc.py`가 모듈 레벨에서 `oauth.register()`를 실행하고
  `app.api.auth`가 그 `oauth` 싱글턴을 import-binding하는 구조라,
  `importlib.reload` 기반 테스트는 바로 위 "`SSO_BROKER_CONFIGURED` 계산
  자체" 항목에서 이미 겪은 것과 같은 cross-module 바인딩 문제를 일으킨다.
  실제 동작 확인은 인증서 파일을 넣고 ADFS 연동을 직접 재시도하는 수동
  검증으로 한다.

### 실제 사내 브로커는 discovery 없는 Implicit + form_post 흐름이었다 (완료, 2026-10-02)

SSL 인증서 문제(`SSO_CA_BUNDLE_PATH`)를 해결한 뒤에도 `.well-known/openid-configuration`이
어떤 경로 조합으로도 404가 났다. 브로커 담당 팀이 제공한 파이썬 레퍼런스
예시 코드(`docs/ref_router.py`에 원문 그대로 보존)를 분석한 결과, **이 브로커는
지금까지 설계했던 방식(authlib, discovery 기반 Authorization Code Flow)과
근본적으로 다른 OIDC 흐름**을 쓴다는 게 확인됐다:

- discovery(`.well-known/openid-configuration`) 자체를 지원하지 않는다
  (여러 경로 조합 전부 404 — `/oidc/jwks`, `/oidc/form-authorize`만 직접 존재).
- 콜백이 `GET /callback?code=...`가 아니라 **`POST /callback`**이고, body에
  `id_token`이 바로 온다(form_post 응답 모드) — 토큰 교환 엔드포인트 자체가 없다.
- 서명 검증은 `{브로커}/oidc/jwks`를 직접 조회해서 PyJWT 스타일로 한다.
- 인가 URL은 `{브로커}/oidc/form-authorize?client_id={서비스ID}&redirect_uri={redirect_uri}`
  뿐 — `response_type`/`response_mode`/`nonce`/`scope` 같은 "이론상 표준"
  파라미터를 추가로 붙이지 않는다(레퍼런스에서 실제로 검증된 유일한 조합이라
  추측으로 보강하지 않음).
- `SERVICE_ID`는 URL 경로가 아니라 `client_id` 쿼리 파라미터로 들어가고,
  브로커 도메인 자체는 서비스 경로를 포함하지 않는다 — 그래서 처음에
  `SSO_ISSUER_URL`에 `<브로커>/<서비스경로>`를 통째로 넣은 게 틀렸던 것이었다.

**대응**:
- `backend/app/config.py`에 `SSO_FLOW_MODE` 추가 — **기본값
  `implicit_form_post`**(이 브로커/실제 ADFS 공용, 진짜 운영 대상),
  `auth_code`는 기존 discovery 기반 방식(로컬 Keycloak 검증 전용으로 격하).
  로컬 Keycloak은 "진짜 운영 대상"이 아니라 로컬 개발 편의용 대체 수단이라는
  게 이번에 확정됐으므로, 그걸 기본값으로 둘 이유가 없다고 판단했다.
- `backend/app/auth/oidc.py`에 `build_broker_authorize_url()`/
  `verify_broker_id_token()` 추가 — 레퍼런스와 최대한 동일하게 맞추되,
  JWKS 조회 시 레퍼런스의 `verify=False`(TLS 검증 비활성화)는 따라하지 않고
  이미 만들어둔 `SSO_CA_BUNDLE_PATH` 기반 신뢰를 재사용했다. 키 선택도
  레퍼런스의 `keys[0]` 대신 토큰 헤더의 `kid`로 매칭해 더 안전하게 갔다
  (매칭 실패 시 첫 키로 폴백해 레퍼런스와 동일하게 동작).
- `backend/app/api/auth.py`의 `/sso/callback`을 `GET`에서 `GET+POST`로
  확장하고 `SSO_FLOW_MODE`로 분기 — **클레임을 얻은 이후의 로직
  (`allowed_users` 대조, role 판정, 게스트 모드, 세션 발급)은 완전히
  동일하게 공유**한다. `/sso/login`도 `implicit_form_post`면 discovery/
  silent 재인증 없이 바로 리다이렉트하도록 분기.
- 새 의존성: `PyJWT[crypto]`(레퍼런스와 동일한 라이브러리로 서명 검증,
  authlib.jose로 새로 구현하는 것보다 이 특정 브로커에서 위험이 낮음),
  `python-multipart`(FastAPI가 `request.form()`으로 form_post body를
  파싱하려면 필수).
- **왜 "직접 ADFS 연결"(레퍼런스의 `else` 분기)은 구현하지 않았나**: 지금
  배포는 브로커만 경유하고 직접 ADFS에 붙을 일이 없다(YAGNI). 다만
  `SSO_ISSUER_URL`/`SSO_CLIENT_ID`/`SSO_CLIENT_SECRET`만 바꾸면 원칙적으로
  같은 코드로 동작할 가능성이 높다는 관찰은 남겨둔다 — 레퍼런스에서도 콜백
  처리/서명 검증(`jwt.decode(...)`)은 두 분기가 완전히 같은 코드를 타고,
  차이는 인가 URL 파라미터 개수와 공개키 출처(JWKS vs 로컬 인증서 파일)뿐이기
  때문이다. 실제로 필요해지면 그때 파라미터를 보강한다.
- 기존 테스트 13개가 암묵적으로 `auth_code`(옛 기본값) 동작을 전제하고
  있어서, `SSO_FLOW_MODE=auth_code`를 명시적으로 monkeypatch하도록 전부
  수정했다(기본값이 바뀌어서 생긴 회귀, `backend/tests/test_roles.py`).
  신규 테스트는 `build_broker_authorize_url`/`verify_broker_id_token`
  단위 테스트(PyJWT로 테스트용 RSA 키쌍을 직접 만들어 서명 검증 로직만
  분리 테스트, kid 매칭/만료/서명불일치 케이스 포함)와 `/sso/callback`
  POST 흐름 통합 테스트를 `backend/tests/test_sso.py`/`test_roles.py`에
  추가했다 — 둘 다 모듈 레벨 등록 블록과 독립적인 순수 함수/분기라 기존에
  겪은 `importlib.reload` cross-module 바인딩 함정과 무관하다.

### redirect_uri HTTP/HTTPS 문제와 "브로커 없이 ADFS 직접 연결" 경로 확정 (완료, 2026-10-06)

`SSO_FLOW_MODE=implicit_form_post`(브로커 경유)로 실제 연동을 시도하면서
세 가지를 더 겪고 정리했다.

**1) redirect_uri가 HTTP면 브라우저가 콜백 자동 제출을 막는다.** 브로커
로그인 페이지는 HTTPS인데 `SSO_REDIRECT_URI`가 `http://<방화벽 IP>:<포트>`라서,
Chrome이 "제출하려는 정보가 안전하지 않음"(mixed content)으로 자동 제출을
막았다. "HTTP로 개발 중인 웹을 위한 브로커"라는 설명과 모순되지 않는다 —
앱 내부는 HTTP로 둬도 되지만, 브라우저가 최종 접속하는 콜백 주소는 (브로커든
그 뒤의 ADFS든) HTTPS를 요구하는 것으로 보인다.

- **시도 1(기각)**: 브로커가 HTTP URL 등록 시 발급해주는 HTTPS "entry
  URL"(`<브로커>/<서비스>`)을 콜백 주소로 써보려 했다 — 브로커 포털이
  명시적으로 "HTTP 주소를 입력하라"고 안내하는 것으로 확인돼 기각.
  (`redirect_uri_mismatch` 에러로 등록값과 다르다는 것까지만 확인, entry
  URL이 하위 경로를 실제로 중계해주는지는 검증 못 함.)
- **시도 2(구현 후 되돌림)**: 로컬 nginx에 자체 서명 인증서로 HTTPS를 붙이는
  `scripts/setup-local-https.ps1`을 만들어 커밋(`1ddf2d4`)했으나, 사용자가
  별도로 정식 HTTPS 콜백 주소를 이미 준비해둔 상태였음이 확인돼 바로 되돌림
  (`3f99fca`, `git revert`). 코드 자체(조건부 HTTPS nginx 블록, 인증서 없으면
  100% 기존 HTTP-only 동작)는 이 컴퓨터에서 생성/기동/HTTP-only 폴백 전부
  직접 검증까지 마쳤었다 — 나중에 비슷한 상황(공인 HTTPS 주소를 못 구하는
  환경)이 생기면 이 커밋 히스토리에서 그대로 복원해 쓸 수 있다.

**2) "브로커 엔트리 URL = 콜백 주소"라는 가설도 레퍼런스를 다시 보고 기각했다.**
레퍼런스의 `build_sso_url`을 보면 브로커 경유(`if BROKER_URL`) 분기와 직접
ADFS 연결(`else`) 분기가 **완전히 분리**돼 있고, 브로커 분기는 `SERVICE_ID`를
URL 경로가 아니라 `client_id` 쿼리 파라미터로만 쓴다 — "엔트리 URL이 곧 우리
앱의 외부 주소"라는 가설이 성립하려면 근거가 더 필요했는데, 브로커 포털
자체가 "HTTP 주소(우리 서버 주소 그대로)를 입력하라"고 안내하는 걸 보고
최종적으로 기각했다.

**3) 그래서 "브로커 없이 ADFS 직접 연결"을 실제로 확인했다 — 그리고 새 코드가
필요 없다는 걸 알아냈다.** 레퍼런스의 `else` 분기가 가리키는 실제 ADFS
주소(`https://<도메인>/adfs/oauth2/authorize/`)를 찾았고, 사용자가 이미
ADFS에 별도 등록된 `client_id`/`client_secret`과 준비해둔 HTTPS 콜백 주소를
갖고 있어서 바로 검증 가능했다:

```powershell
curl "https://<ADFS 도메인>/adfs/.well-known/openid-configuration"
```

**200 OK + `authorization_endpoint`/`token_endpoint`/`jwks_uri`가 전부 포함된
정상 discovery 문서로 확인됐다.** ADFS는 Microsoft의 표준 OIDC 구현이라
discovery를 지원하는 반면, 자체 브로커는 지원하지 않았던 것 — 이 차이가
핵심이었다. 그 결과:

- **새 코드가 전혀 필요 없다** — 이미 만들어둔 `SSO_FLOW_MODE=auth_code`
  (discovery 기반 authlib, 원래 로컬 Keycloak 검증용으로 설계)를 그대로
  재사용한다. `.env`만 다음과 같이 채우면 된다:
  ```
  SSO_FLOW_MODE=auth_code
  SSO_ISSUER_URL=https://<ADFS 도메인>/adfs
  SSO_CLIENT_ID=<ADFS 등록 client_id>
  SSO_CLIENT_SECRET=<ADFS 등록 client_secret>
  SSO_REDIRECT_URI=<준비해둔 https 콜백 주소>/api/v1/auth/sso/callback
  ```
- `auth_code`를 "로컬 Keycloak 전용, 실제 운영 대상 아님"으로 문서화했던
  이전 표현은 **정정**한다 — 지금은 "discovery 기반 IdP(로컬 Keycloak이든,
  브로커 없이 직접 연결하는 ADFS든)는 `auth_code`, discovery 미지원 자체
  브로커는 `implicit_form_post`"가 선택 기준이다. 둘 다 실제 운영에서
  쓰일 수 있는 경로다. `backend/app/config.py`의 `SSO_FLOW_MODE` 주석,
  `docs/ENV_AND_SECRETS.md`, `backend/.env.example`에 전부 반영.
- 아직 실제 로그인 성공까지(콜백 수신, 클레임 추출, `allowed_users` 대조)는
  검증 전이다 — 다음 단계에서 이어서 확인 필요.

### `SSO_FLOW_MODE` 기본값을 `auth_code`로 되돌림 — env var 전달 문제가 로컬에서도 재현됨 (완료, 2026-10-13)

PDEP ConfigMap에 `SSO_FLOW_MODE=auth_code`를 넣어도 실제 파드가 여전히
`implicit_form_post`(기본값)로 동작하는 원인 불명 문제(위 "PDEP 실연동" 절
참고 — ConfigMap 값 자체도, Deployment의 `envFrom`/리터럴 `env:`도 둘 다
정상임을 확인했지만 원인 미발견)를 조사하던 중, **같은 증상이 로컬 환경에서도
재현됨**을 확인했다 — 로컬에서 `auth_code` 모드로 실제 ADFS에 직접 붙는
테스트를 했는데, 브라우저 주소가 discovery 기반 authlib이 만드는 ADFS의 진짜
`authorization_endpoint`(`/adfs/oauth2/authorize`)가 아니라
`{SSO_ISSUER_URL}/oidc/form-authorize`(브로커 전용 분기
`build_broker_authorize_url()`이 하드코딩하는 경로, `backend/app/auth/oidc.py`)로
나갔다. 이 경로는 인증서버가 돌려준 에러 주소가 아니라 100% 우리 코드가
조립한 요청 URL이므로, "인증서버를 브로커처럼 설정해야 하나"가 아니라
**`SSO_FLOW_MODE`가 여전히 `auth_code`로 안 읽히고 있다는 뜻** — PDEP과 완전히
동일한 증상이 K8s와 무관한 환경에서도 나온 것이다. (유력 용의자로
`backend/app/config.py`의 `load_dotenv()`가 `override=True` 없이 호출돼
있다는 점을 지목했다 — OS 환경변수에 `SSO_FLOW_MODE`가 이미 설정돼 있으면
`.env`의 값을 조용히 무시하는 동작, PDEP 조사 때 이미 실험으로 검증해둔
동작과 동일하다. 다만 이번 세션에서 실제 원인으로 확정하지는 않았다.)

이 발견으로 "PDEP 플랫폼에만 특정된 문제"라는 전제가 깨졌고, env var 전달이
또 실패하더라도 더 안전한 경로로 떨어지도록 **기본값 자체를 뒤집기로
결정했다**: `SSO_FLOW_MODE`의 기본값을 `implicit_form_post` → `auth_code`로
변경(`backend/app/config.py`). 지금 당장의 운영 목표가 브로커 경유가 아니라
ADFS 직접 연결이기 때문 — env var가 어떤 이유로든 안 읽혀도 최소한 올바른
경로로 떨어지게 한다.

**영향**: `SSO_FLOW_MODE`를 명시적으로 설정하지 않는 모든 배포는 이제
`auth_code`로 동작한다. **브로커 경유(`implicit_form_post`) 배포가 필요한
환경에서는 반드시 `SSO_FLOW_MODE=implicit_form_post`를 명시적으로 설정해야
한다** — 더 이상 "아무것도 안 하면 브로커 모드"가 아니다. 테스트
(`backend/tests/test_roles.py`)는 전부 `monkeypatch`로 모드를 명시적으로
지정하고 있어 영향 없음(112개 전부 통과 확인). `backend/.env.example`,
`docs/ENV_AND_SECRETS.md`, `README.md`의 "기본값" 표기를 전부 갱신했다.

**아직 미해결**: `python-dotenv`의 `override=False` 가설을 포함해, 로컬에서
왜 env var가 실제로 반영 안 됐는지 근본 원인은 이번에 직접 재현/확정하지
못했다 — 다음에 이어서 로컬 PowerShell 세션의 `$env:SSO_FLOW_MODE` 잔존 여부부터
확인할 것. PDEP의 ConfigMap↔Deployment 배선 문제도 여전히 별개로 미해결이다
(기본값을 뒤집은 것은 "안전망"이지 원인 해결이 아니다).

### 미등록 SSO 인증 사용자에게 기본 조회 접근 허용으로 정책 완화 (완료, 2026-11-11)

사내 DevOps 플랫폼 환경에서 `AUTH_MODE=sso` 실제 로그인이 검증된 뒤, 운영 전환을
준비하면서 접근 제어 정책을 다음처럼 조정했다.

**배경**: 위 "DB 기반 접근 제어" 절이 확정했던 "IdP 인증 성공 = 접근 허용이
아니다"라는 원칙 때문에, `allowed_users`에 등록되지 않은 계정은 사내 SSO 인증에
성공해도 `#access_denied=1`로 완전히 막혀 있었다. 실제 운영을 시작해보니 "일단
사내 SSO 인증만 되면 대시보드는 볼 수 있어야 한다"는 요구가 확인됐다 — 다만
**편집 권한까지 풀겠다는 뜻은 아니다**.

**결정**: 조회 권한과 편집 권한을 분리해서 다룬다.
- **편집 권한**(`require_admin`)은 변경 없음 — 여전히 `allowed_users.is_admin`이
  유일하게 결정한다.
- **조회 권한**은 기본값을 뒤집었다 — `SSO_DENY_UNREGISTERED_USERS`(신규, 기본값
  `false`)가 `false`인 동안은 `allowed_users`에 없어도 IdP 인증에 성공하면
  `role="general"`(조회만, 관리자 버튼 없음)로 로그인이 허용된다
  (`backend/app/api/auth.py`의 `/sso/callback`). `true`로 설정하면 예전의
  엄격한 차단 동작(+`SSO_GUEST_MODE_ON_LOGIN_FAILURE` 폴백)으로 정확히 되돌아간다
  — `SSO_FLOW_MODE` 기본값을 뒤집었을 때와 동일한 패턴(새 기본 동작 + 되돌리는
  명시적 env var)이다.
- 배지 표시도 3단계로 구체화했다 — `admin`(등록 + `is_admin=True`) "관리자",
  `user`(등록 + `is_admin=False`) "투자담당자"(신규), `general`(미등록이지만
  인증 성공) "일반 사용자"(신규). 자동 조용한 재인증(prompt=none)에도 동일하게
  적용한다 — 인증 자체는 이미 성공한 상태라, 다른 분기들이 silent를 제외하는
  이유("로그인 시도조차 없는데 접근을 내주면 안 된다")가 여기엔 적용되지 않는다.
- 로그인이 막히는 화면(수동 로그인 게이트, `access_denied`)에 관리자 연락 메일을
  표시하는 `SSO_ADMIN_CONTACT_EMAIL`(신규, 기본값 빈 값)도 같이 추가했다.

**영향**: `backend/app/api/auth.py`, `backend/app/schemas/auth.py`,
`backend/app/config.py`, 프론트 `useAdminAuth.ts`/`App.vue`/`api/client.ts`.
기존 `test_sso_callback_rejects_unregistered_account`는
`SSO_DENY_UNREGISTERED_USERS=True`를 명시한
`test_sso_callback_rejects_unregistered_account_when_deny_flag_enabled`로
바뀌었고, 기본값(`False`)에서 `role=general`이 발급되는 신규 테스트
(`test_sso_callback_unregistered_account_defaults_to_general_role`)를 추가했다
— `backend/tests/test_roles.py`, 전체 113개 통과 확인. `docs/ENV_AND_SECRETS.md`도
갱신.

### PDEP 실연동 (예정, 착수 전 확인/검토할 것)

- 사내 SSO 연동이 실제로 필수/권장인지, 프로토콜이 정말 OIDC인지(SAML 등 다른
  프로토콜이면 `backend/app/auth/oidc.py`만 교체하면 되도록 이미 그 파일 하나에
  OIDC 관련 로직을 모아뒀다), 클레임 스펙(사번/이메일 등 어떤 필드를
  `allowed_users`/`SSO_ADMIN_ALLOWLIST` 대조에 쓸 수 있는지 — `SSO_USER_ID_CLAIM`으로 설정).
- 내부 CA 인증서 Secret 마운트 필요 여부 확인 — ADFS 등 사내 SSO 브로커가
  내부 CA 인증서를 쓰면 `SSO_CA_BUNDLE_PATH`를 K8s Secret(Volume mount)으로
  연결해야 한다(위 "내부 CA 인증서 신뢰" 절, `docs/ENV_AND_SECRETS.md` 참고).
  Secret 이름/마운트 경로의 정확한 명명 규칙은 `<CONFIRM_WITH_PDEP_ADMIN>`.
- 백엔드 컨테이너화/K8s 매니페스트는 아직 없다(프론트 Dockerfile만 존재) — 실제
  PDEP 배포 착수 시 별도로 준비해야 한다.
- 향후 "여러 사용자가 각자 로그인 + 개인별 권한"으로 범위를 넓히고 싶어지면, 그때
  `users`/`sso_identity` 테이블과 `담당자` 매칭을 v3/v4 원안대로 다시 설계한다(지금
  스키마가 이걸 막아두지는 않았다 — 그냥 아직 안 만들었을 뿐).
- 완전한 로그아웃(OIDC RP-Initiated Logout — `end_session_endpoint`에 `id_token_hint`를
  실어 호출)이 필요해지면 그때 추가한다. 지금은 우리 앱 로그아웃이 IdP 세션까지
  끊지 않는다(위 "로그아웃 의미" 참고).
