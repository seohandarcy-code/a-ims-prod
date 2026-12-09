import { ref } from 'vue'
import {
  commitAdminImport,
  commitAdminMergeImport,
  fetchAdminSqlDumpBlob,
  fetchAdminSqlQueryCsvBlob,
  fetchAdminTableList,
  fetchAdminTablePage,
  fetchWbsSummaryCsvBlob,
  previewWbsSummary,
  runAdminSqlQuery,
  validateAdminImport,
  validateAdminMergeImport,
} from '../api/client'
import type {
  ImportCheckResponse,
  MergeCheckResponse,
  SqlQueryResponse,
  TablePageResponse,
  WbsSummaryResponse,
} from '../types/api'
import { useAdminAuth } from './useAdminAuth'

function downloadBlob(blob: Blob, filename: string): void {
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = filename
  a.click()
  URL.revokeObjectURL(url)
}

export function useAdminImport() {
  const { token, bumpDataVersion } = useAdminAuth()

  const checkResult = ref<ImportCheckResponse | null>(null)
  const checking = ref(false)
  const committing = ref(false)
  const importError = ref<string | null>(null)
  const commitSuccessMessage = ref<string | null>(null)

  async function validate(text: string, year?: number): Promise<void> {
    if (!token.value) return
    checking.value = true
    importError.value = null
    commitSuccessMessage.value = null
    checkResult.value = null

    try {
      checkResult.value = await validateAdminImport(text, token.value, year)
    } catch (err) {
      importError.value = err instanceof Error ? err.message : String(err)
    } finally {
      checking.value = false
    }
  }

  async function commit(text: string, year?: number): Promise<boolean> {
    if (!token.value) return false
    committing.value = true
    importError.value = null

    try {
      const res = await commitAdminImport(text, token.value, year)
      commitSuccessMessage.value = `${res.row_count}행으로 교체 완료 (교체 전 백업: ${res.backup_file})`
      checkResult.value = null
      bumpDataVersion()
      return true
    } catch (err) {
      importError.value = err instanceof Error ? err.message : String(err)
      return false
    } finally {
      committing.value = false
    }
  }

  const queryResult = ref<SqlQueryResponse | null>(null)
  const querying = ref(false)
  const queryError = ref<string | null>(null)

  async function runQuery(sql: string): Promise<void> {
    if (!token.value) return
    querying.value = true
    queryError.value = null
    queryResult.value = null

    try {
      queryResult.value = await runAdminSqlQuery(sql, token.value)
    } catch (err) {
      queryError.value = err instanceof Error ? err.message : String(err)
    } finally {
      querying.value = false
    }
  }

  async function downloadQueryCsv(sql: string): Promise<void> {
    if (!token.value) return
    const blob = await fetchAdminSqlQueryCsvBlob(sql, token.value)
    downloadBlob(blob, 'sql_query_result.csv')
  }

  async function downloadSqlDump(): Promise<void> {
    if (!token.value) return
    const blob = await fetchAdminSqlDumpBlob(token.value)
    downloadBlob(blob, 'investment_db_dump.sql')
  }

  const tables = ref<string[]>([])
  const selectedTable = ref<string | null>(null)
  const tablePage = ref<TablePageResponse | null>(null)
  const tableLoading = ref(false)
  const tableError = ref<string | null>(null)

  async function listTables(): Promise<void> {
    if (!token.value) return
    tableError.value = null

    try {
      const res = await fetchAdminTableList(token.value)
      tables.value = res.tables
    } catch (err) {
      tableError.value = err instanceof Error ? err.message : String(err)
    }
  }

  async function fetchTablePage(tableName: string, page = 1, pageSize = 50): Promise<void> {
    if (!token.value) return
    tableLoading.value = true
    tableError.value = null
    selectedTable.value = tableName

    try {
      tablePage.value = await fetchAdminTablePage(tableName, page, pageSize, token.value)
    } catch (err) {
      tableError.value = err instanceof Error ? err.message : String(err)
      tablePage.value = null
    } finally {
      tableLoading.value = false
    }
  }

  const mergeCheckResult = ref<MergeCheckResponse | null>(null)
  const mergeChecking = ref(false)
  const mergeCommitting = ref(false)
  const mergeError = ref<string | null>(null)
  const mergeCommitSuccessMessage = ref<string | null>(null)

  async function validateMerge(text: string, year?: number): Promise<void> {
    if (!token.value) return
    mergeChecking.value = true
    mergeError.value = null
    mergeCommitSuccessMessage.value = null
    mergeCheckResult.value = null

    try {
      mergeCheckResult.value = await validateAdminMergeImport(text, token.value, year)
    } catch (err) {
      mergeError.value = err instanceof Error ? err.message : String(err)
    } finally {
      mergeChecking.value = false
    }
  }

  async function commitMerge(text: string, year?: number): Promise<boolean> {
    if (!token.value) return false
    mergeCommitting.value = true
    mergeError.value = null

    try {
      const res = await commitAdminMergeImport(text, token.value, year)
      mergeCommitSuccessMessage.value =
        `추가 ${res.inserted}건 · 갱신 ${res.updated}건 반영 완료 (반영 전 백업: ${res.backup_file})` +
        (res.new_columns.length ? ` · 신규 컬럼: ${res.new_columns.join(', ')}` : '')
      mergeCheckResult.value = null
      bumpDataVersion()
      return true
    } catch (err) {
      mergeError.value = err instanceof Error ? err.message : String(err)
      return false
    } finally {
      mergeCommitting.value = false
    }
  }

  // WBS 집행 현황 붙여넣기 -> Step별 집계표("DB 관리" 탭) — investment_rows/연도와
  // 무관한 독립 도구.
  const wbsSummaryResult = ref<WbsSummaryResponse | null>(null)
  const wbsSummaryChecking = ref(false)
  const wbsSummaryError = ref<string | null>(null)

  async function previewWbs(text: string): Promise<void> {
    if (!token.value) return
    wbsSummaryChecking.value = true
    wbsSummaryError.value = null
    wbsSummaryResult.value = null

    try {
      wbsSummaryResult.value = await previewWbsSummary(text, token.value)
    } catch (err) {
      wbsSummaryError.value = err instanceof Error ? err.message : String(err)
    } finally {
      wbsSummaryChecking.value = false
    }
  }

  async function downloadWbsSummaryCsv(text: string): Promise<void> {
    if (!token.value) return
    const blob = await fetchWbsSummaryCsvBlob(text, token.value)
    downloadBlob(blob, 'wbs_summary.csv')
  }

  return {
    checkResult,
    checking,
    committing,
    importError,
    commitSuccessMessage,
    validate,
    commit,
    queryResult,
    querying,
    queryError,
    runQuery,
    downloadQueryCsv,
    downloadSqlDump,
    tables,
    selectedTable,
    tablePage,
    tableLoading,
    tableError,
    listTables,
    fetchTablePage,
    mergeCheckResult,
    mergeChecking,
    mergeCommitting,
    mergeError,
    mergeCommitSuccessMessage,
    validateMerge,
    commitMerge,
    wbsSummaryResult,
    wbsSummaryChecking,
    wbsSummaryError,
    previewWbs,
    downloadWbsSummaryCsv,
  }
}
