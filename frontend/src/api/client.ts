import type {
  AddColumnRequest,
  AllowedUser,
  AllowedUserCreateRequest,
  AllowedUserUpdateRequest,
  ChangePasswordRequest,
  CommonFilterParams,
  DashboardResponse,
  FieldLineageResponse,
  ImportCheckResponse,
  ImportCommitResponse,
  LoginRequest,
  LoginResponse,
  MergeCheckResponse,
  MergeCommitResponse,
  MetaResponse,
  RawDataResponse,
  RowEditRequest,
  RowResponse,
  ScreenSetting,
  SqlQueryRequest,
  SqlQueryResponse,
  StatusDetailResponse,
  StatusResponse,
  TableListResponse,
  TablePageResponse,
  WbsSummaryResponse,
} from '../types/api'

const API_BASE = `${import.meta.env.VITE_API_BASE_URL ?? ''}/api/v1`

export class ApiError extends Error {
  status: number

  constructor(status: number, message: string) {
    super(message)
    this.status = status
  }
}

function buildQuery(params: CommonFilterParams): string {
  const search = new URLSearchParams()

  const appendAll = (key: string, values?: string[]) => {
    if (values === undefined) return
    for (const v of values) search.append(key, v)
  }

  if (params.year !== undefined) search.set('year', String(params.year))

  appendAll('org', params.org)
  appendAll('leader_opinion', params.leader_opinion)
  appendAll('center_need', params.center_need)
  appendAll('team', params.team)
  appendAll('part', params.part)
  appendAll('flow_stage', params.flow_stage)

  if (params.selected_org) search.set('selected_org', params.selected_org)
  if (params.funnel_key) search.set('funnel_key', params.funnel_key)
  if (params.month_key !== undefined) search.set('month_key', String(params.month_key))

  const qs = search.toString()
  return qs ? `?${qs}` : ''
}

async function getJson<T>(url: string, init?: RequestInit): Promise<T> {
  const res = await fetch(url, init)

  if (!res.ok) {
    let detail = ''
    try {
      const body = await res.json()
      detail = typeof body?.detail === 'string' ? body.detail : ''
    } catch {
      // 본문이 JSON이 아니면 무시하고 기본 메시지를 사용한다.
    }
    throw new ApiError(res.status, detail || `요청 실패 (${res.status}): ${url}`)
  }

  return (await res.json()) as T
}

function authHeaders(token: string): HeadersInit {
  return { Authorization: `Bearer ${token}` }
}

function authedJson<T>(url: string, token: string): Promise<T> {
  return getJson<T>(url, { headers: authHeaders(token) })
}

function postJson<T>(url: string, body: unknown, token?: string): Promise<T> {
  return getJson<T>(url, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      ...(token ? authHeaders(token) : {}),
    },
    body: JSON.stringify(body),
  })
}

function patchJson<T>(url: string, body: unknown, token: string): Promise<T> {
  return getJson<T>(url, {
    method: 'PATCH',
    headers: {
      'Content-Type': 'application/json',
      ...authHeaders(token),
    },
    body: JSON.stringify(body),
  })
}

function deleteJson<T>(url: string, token: string): Promise<T> {
  return getJson<T>(url, { method: 'DELETE', headers: authHeaders(token) })
}

function putJson<T>(url: string, body: unknown, token: string): Promise<T> {
  return getJson<T>(url, {
    method: 'PUT',
    headers: {
      'Content-Type': 'application/json',
      ...authHeaders(token),
    },
    body: JSON.stringify(body),
  })
}

// "DB 관리" 탭의 연도 선택(26년/27년) — 생략하면 백엔드 기본값(올해).
function yearQuery(year?: number): string {
  return year !== undefined ? `?year=${year}` : ''
}

// AUTH_MODE=sso일 때 /meta·/dashboard·/status-detail은 require_viewer로 게이트돼
// 있어 토큰 없이는 401이 난다(local 모드는 서버가 no-op이라 토큰 없이 넘겨도 안전).
export function fetchMeta(token?: string, year?: number): Promise<MetaResponse> {
  const qs = year !== undefined ? `?year=${year}` : ''
  return getJson<MetaResponse>(`${API_BASE}/meta${qs}`, token ? { headers: authHeaders(token) } : undefined)
}

export function fetchDashboard(params: CommonFilterParams, token?: string): Promise<DashboardResponse> {
  return getJson<DashboardResponse>(
    `${API_BASE}/dashboard${buildQuery(params)}`,
    token ? { headers: authHeaders(token) } : undefined,
  )
}

export function fetchStatusDetail(params: CommonFilterParams, token?: string): Promise<StatusDetailResponse> {
  return getJson<StatusDetailResponse>(
    `${API_BASE}/status-detail${buildQuery(params)}`,
    token ? { headers: authHeaders(token) } : undefined,
  )
}

export function login(payload: LoginRequest): Promise<LoginResponse> {
  return postJson<LoginResponse>(`${API_BASE}/auth/login`, payload)
}

// 프론트가 로그인 여부를 판단하기 이전에 지금이 로그인 게이트가 필요한 모드인지부터
// 알아야 하는 완전 공개 엔드포인트(/meta는 sso 모드에서 게이트돼 있어 로그인 전에는
// 못 부른다).
export interface AuthModeInfo {
  auth_mode: 'local' | 'sso'
  sso_allow_local_login: boolean
  sso_broker_configured: boolean
  sso_silent_login_enabled: boolean
  admin_contact_email: string
}

export function fetchAuthMode(): Promise<AuthModeInfo> {
  return getJson<AuthModeInfo>(`${API_BASE}/auth/mode`)
}

// SSO 로그인은 fetch가 아니라 실제 페이지 이동으로 시작해야 한다(IdP 리다이렉트를
// 타야 하므로) — 그래서 함수가 아니라 이동할 URL 문자열만 내보낸다.
export const SSO_LOGIN_URL = `${API_BASE}/auth/sso/login`

// 사내에서 이미 SSO로 로그인돼 있으면(다른 사내 페이지 등) 버튼 클릭 없이 조용히
// 재인증하기 위한 prompt=none 시도용 URL. IdP 세션이 없으면 로그인 폼 대신
// login_required류 오류로 돌아오고, 백엔드가 그걸 "#sso_required=1"로 변환해준다.
export const SSO_SILENT_LOGIN_URL = `${API_BASE}/auth/sso/login?silent=1`

export function logout(token: string): Promise<StatusResponse> {
  return postJson<StatusResponse>(`${API_BASE}/auth/logout`, {}, token)
}

export function changePassword(payload: ChangePasswordRequest, token: string): Promise<StatusResponse> {
  return postJson<StatusResponse>(`${API_BASE}/auth/change-password`, payload, token)
}

export function fetchAdminRawData(token: string, year?: number): Promise<RawDataResponse> {
  return authedJson<RawDataResponse>(`${API_BASE}/admin/raw-data${yearQuery(year)}`, token)
}

export function editAdminRow(
  no: number | string,
  payload: RowEditRequest,
  token: string,
  year?: number,
): Promise<RowResponse> {
  return patchJson<RowResponse>(`${API_BASE}/admin/rows/${no}${yearQuery(year)}`, payload, token)
}

export function addAdminRow(payload: RowEditRequest, token: string, year?: number): Promise<RowResponse> {
  return postJson<RowResponse>(`${API_BASE}/admin/rows${yearQuery(year)}`, payload, token)
}

export function deleteAdminRow(no: number | string, token: string, year?: number): Promise<StatusResponse> {
  return deleteJson<StatusResponse>(`${API_BASE}/admin/rows/${no}${yearQuery(year)}`, token)
}

export function restoreAdminBackup(token: string, year?: number): Promise<StatusResponse> {
  return postJson<StatusResponse>(`${API_BASE}/admin/rows/restore${yearQuery(year)}`, {}, token)
}

export function addAdminColumn(payload: AddColumnRequest, token: string, year?: number): Promise<StatusResponse> {
  return postJson<StatusResponse>(`${API_BASE}/admin/columns${yearQuery(year)}`, payload, token)
}

export function deleteAdminColumn(key: string, token: string, year?: number): Promise<StatusResponse> {
  return deleteJson<StatusResponse>(`${API_BASE}/admin/columns/${encodeURIComponent(key)}${yearQuery(year)}`, token)
}

export async function fetchAdminCsvBlob(token: string, year?: number): Promise<Blob> {
  const res = await fetch(`${API_BASE}/admin/export/csv${yearQuery(year)}`, { headers: authHeaders(token) })
  if (!res.ok) {
    throw new ApiError(res.status, `CSV 다운로드 실패 (${res.status})`)
  }
  return res.blob()
}

// 운영 DB 백업 스냅샷(.dat) 다운로드 — 로컬 개발 환경을 이 파일로 재시딩할 때 쓴다
// (backend/scripts/reseed_from_dat.py --file <다운로드파일> --reset).
export async function fetchAdminDatBlob(token: string, year?: number): Promise<Blob> {
  const res = await fetch(`${API_BASE}/admin/export/dat${yearQuery(year)}`, { headers: authHeaders(token) })
  if (!res.ok) {
    throw new ApiError(res.status, `dat 다운로드 실패 (${res.status})`)
  }
  return res.blob()
}

// SSO 로그인 접근 제어 목록("접근 권한 관리" 탭) — 누가 로그인할 수 있는지/누가
// admin인지 관리자가 직접 등록·수정·삭제한다.
export function fetchAccessUsers(token: string): Promise<AllowedUser[]> {
  return authedJson<AllowedUser[]>(`${API_BASE}/admin/access-users`, token)
}

export function createAccessUser(payload: AllowedUserCreateRequest, token: string): Promise<AllowedUser> {
  return postJson<AllowedUser>(`${API_BASE}/admin/access-users`, payload, token)
}

export function updateAccessUser(
  ssoId: string,
  payload: AllowedUserUpdateRequest,
  token: string,
): Promise<AllowedUser> {
  return patchJson<AllowedUser>(`${API_BASE}/admin/access-users/${encodeURIComponent(ssoId)}`, payload, token)
}

export function deleteAccessUser(ssoId: string, token: string): Promise<StatusResponse> {
  return deleteJson<StatusResponse>(`${API_BASE}/admin/access-users/${encodeURIComponent(ssoId)}`, token)
}

// 붙여넣기 기반 DB 전체 재시딩("DB 관리" 탭) — 목업→실데이터 교체, 운영 중 데이터
// 복원 둘 다 같은 기능으로 해결한다(검증된 전체 데이터셋으로 DB를 통째로 교체).
export function validateAdminImport(text: string, token: string, year?: number): Promise<ImportCheckResponse> {
  return postJson<ImportCheckResponse>(`${API_BASE}/admin/import/validate${yearQuery(year)}`, { text }, token)
}

export function commitAdminImport(text: string, token: string, year?: number): Promise<ImportCommitResponse> {
  return postJson<ImportCommitResponse>(`${API_BASE}/admin/import/commit${yearQuery(year)}`, { text }, token)
}

// 읽기 전용 SQL 조회("DB 관리" 탭) — SELECT/WITH 단일 문장만 허용된다(서버에서도 재검증).
export function runAdminSqlQuery(sql: string, token: string): Promise<SqlQueryResponse> {
  return postJson<SqlQueryResponse>(`${API_BASE}/admin/sql/query`, { sql } satisfies SqlQueryRequest, token)
}

export async function fetchAdminSqlQueryCsvBlob(sql: string, token: string): Promise<Blob> {
  const res = await fetch(`${API_BASE}/admin/sql/query/csv`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', ...authHeaders(token) },
    body: JSON.stringify({ sql } satisfies SqlQueryRequest),
  })
  if (!res.ok) {
    throw new ApiError(res.status, `SQL 결과 CSV 다운로드 실패 (${res.status})`)
  }
  return res.blob()
}

// 다른 DB 인스턴스로 복제 가능한 전체 DB SQL 덤프(CREATE TABLE + INSERT) 다운로드.
export async function fetchAdminSqlDumpBlob(token: string): Promise<Blob> {
  const res = await fetch(`${API_BASE}/admin/export/sql`, { headers: authHeaders(token) })
  if (!res.ok) {
    throw new ApiError(res.status, `전체 SQL 덤프 다운로드 실패 (${res.status})`)
  }
  return res.blob()
}

// 입력값 -> 계산값 -> 화면 관계 문서("데이터 흐름" 탭) — DB/연도와 무관한 정적 문서.
export function fetchFieldLineage(token: string): Promise<FieldLineageResponse> {
  return authedJson<FieldLineageResponse>(`${API_BASE}/admin/field-lineage`, token)
}

// 26년/27년 종합현황 탭 사용여부 — App.vue가 로그인 전에도 알아야 하는 공개 조회.
export function fetchScreenSettings(): Promise<ScreenSetting[]> {
  return getJson<ScreenSetting[]>(`${API_BASE}/screen-settings`)
}

// "화면 관리" 탭 — 관리자 전용 조회/수정.
export function fetchAdminScreenSettings(token: string): Promise<ScreenSetting[]> {
  return authedJson<ScreenSetting[]>(`${API_BASE}/admin/screen-settings`, token)
}

export function updateScreenSetting(token: string, key: string, enabled: boolean): Promise<ScreenSetting> {
  return patchJson<ScreenSetting>(
    `${API_BASE}/admin/screen-settings/${encodeURIComponent(key)}`,
    { enabled },
    token,
  )
}

export function reorderScreenSettings(token: string, order: string[]): Promise<ScreenSetting[]> {
  return putJson<ScreenSetting[]>(`${API_BASE}/admin/screen-settings/order`, { order }, token)
}

// 테이블 둘러보기("DB 관리" 탭) — SQL 콘솔과 같은 허용 테이블 목록을 페이지 단위로 조회한다.
export function fetchAdminTableList(token: string): Promise<TableListResponse> {
  return authedJson<TableListResponse>(`${API_BASE}/admin/tables`, token)
}

export function fetchAdminTablePage(
  tableName: string,
  page: number,
  pageSize: number,
  token: string,
): Promise<TablePageResponse> {
  const search = new URLSearchParams({ page: String(page), page_size: String(pageSize) })
  return authedJson<TablePageResponse>(
    `${API_BASE}/admin/tables/${encodeURIComponent(tableName)}?${search.toString()}`,
    token,
  )
}

// 증분 병합(upsert) 가져오기("DB 관리" 탭) — 전체교체(/import/validate·commit)와 공존하는
// 선택적 모드. NO가 있으면 갱신, 없으면 추가하고, 붙여넣지 않은 기존 행은 지우지 않는다.
export function validateAdminMergeImport(text: string, token: string, year?: number): Promise<MergeCheckResponse> {
  return postJson<MergeCheckResponse>(`${API_BASE}/admin/import/merge/validate${yearQuery(year)}`, { text }, token)
}

export function commitAdminMergeImport(text: string, token: string, year?: number): Promise<MergeCommitResponse> {
  return postJson<MergeCommitResponse>(`${API_BASE}/admin/import/merge/commit${yearQuery(year)}`, { text }, token)
}

// WBS 집행 현황 붙여넣기 -> Step별 집계표("DB 관리" 탭) — investment_rows/연도와 무관한
// 독립 도구라 year를 받지 않는다.
export function previewWbsSummary(text: string, token: string): Promise<WbsSummaryResponse> {
  return postJson<WbsSummaryResponse>(`${API_BASE}/admin/wbs-summary`, { text }, token)
}

export async function fetchWbsSummaryCsvBlob(text: string, token: string): Promise<Blob> {
  const res = await fetch(`${API_BASE}/admin/wbs-summary/csv`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', ...authHeaders(token) },
    body: JSON.stringify({ text }),
  })
  if (!res.ok) {
    throw new ApiError(res.status, `WBS 집계표 CSV 다운로드 실패 (${res.status})`)
  }
  return res.blob()
}
