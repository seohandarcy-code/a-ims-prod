import { ref } from 'vue'
import {
  commitAdminImport,
  fetchAdminSqlDumpBlob,
  fetchAdminSqlQueryCsvBlob,
  runAdminSqlQuery,
  validateAdminImport,
} from '../api/client'
import type { ImportCheckResponse, SqlQueryResponse } from '../types/api'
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

  async function validate(text: string): Promise<void> {
    if (!token.value) return
    checking.value = true
    importError.value = null
    commitSuccessMessage.value = null
    checkResult.value = null

    try {
      checkResult.value = await validateAdminImport(text, token.value)
    } catch (err) {
      importError.value = err instanceof Error ? err.message : String(err)
    } finally {
      checking.value = false
    }
  }

  async function commit(text: string): Promise<boolean> {
    if (!token.value) return false
    committing.value = true
    importError.value = null

    try {
      const res = await commitAdminImport(text, token.value)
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
  }
}
