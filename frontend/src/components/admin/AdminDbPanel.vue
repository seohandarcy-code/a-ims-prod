<template>
  <div class="db-panel">
    <section class="db-section">
      <h4 class="db-section-title">
        연도 선택
      </h4>
      <p class="db-section-desc">
        아래 "데이터 가져오기"가 어느 연도 데이터를 대상으로 할지 고릅니다(테이블
        둘러보기·SQL 조회·전체 DB 백업은 연도 컬럼이 포함된 전체를 그대로 봅니다 —
        필요하면 SQL 콘솔에서 `WHERE 연도=...`로 직접 좁히면 됩니다).
      </p>
      <div class="mode-toggle">
        <button
          v-for="y in availableYears"
          :key="y"
          type="button"
          class="toolbar-btn"
          :class="{ active: selectedYear === y }"
          @click="switchAdminYear(y)"
        >
          {{ y }}년
        </button>
      </div>
    </section>

    <section class="db-section">
      <h4 class="db-section-title">
        데이터 가져오기 (붙여넣기) — {{ selectedYear }}년
      </h4>
      <p class="db-section-desc">
        "전체 데이터" 탭의 "dat 백업 다운로드"로 받은 내용과 같은 형식의 텍스트를 그대로
        붙여넣으세요. 검증을 통과해야 저장할 수 있고, 저장 직전 현재 데이터는 자동으로
        백업됩니다.
      </p>

      <div class="mode-toggle">
        <button
          type="button"
          class="toolbar-btn"
          :class="{ active: importMode === 'replace' }"
          @click="switchImportMode('replace')"
        >
          전체 교체
        </button>
        <button
          type="button"
          class="toolbar-btn"
          :class="{ active: importMode === 'merge' }"
          @click="switchImportMode('merge')"
        >
          병합(추가/갱신만)
        </button>
      </div>
      <p class="db-section-desc">
        {{
          importMode === 'replace'
            ? 'DB 전체를 붙여넣은 내용으로 완전히 대체합니다 — 붙여넣지 않은 기존 행은 삭제됩니다.'
            : 'NO가 같으면 갱신, 없으면 추가만 합니다 — 붙여넣지 않은 기존 행은 삭제되지 않습니다(일부 행만 붙여넣어도 안전).'
        }}
      </p>

      <div class="template-toolbar">
        <button
          type="button"
          class="toolbar-btn"
          :disabled="templateLoading"
          @click="toggleTemplate"
        >
          {{ showTemplate ? '양식 숨기기' : '입력 양식 보기' }}
        </button>
        <button
          type="button"
          class="toolbar-btn"
          :disabled="!templateColumns"
          @click="handleCopyHeader"
        >
          헤더 복사
        </button>
        <span
          v-if="copyMessage"
          class="template-copy-message"
        >{{ copyMessage }}</span>
      </div>

      <p
        v-if="templateError"
        class="admin-error"
      >
        {{ templateError }}
      </p>

      <div
        v-if="showTemplate"
        class="template-box"
      >
        <p
          v-if="templateLoading"
          class="db-section-desc"
        >
          불러오는 중...
        </p>
        <table
          v-else-if="templateColumns"
          class="template-table"
        >
          <thead>
            <tr>
              <th>헤더</th>
              <th>설명</th>
            </tr>
          </thead>
          <tbody>
            <tr
              v-for="col in templateColumns"
              :key="col.key"
            >
              <td class="mono">
                {{ col.key }}
              </td>
              <td>{{ describeFieldType(col) }}</td>
            </tr>
          </tbody>
        </table>
      </div>

      <p
        v-if="pastedHeaderDiff"
        class="template-diff-notice"
      >
        <template v-if="pastedHeaderDiff.missing.length">
          누락된 헤더: {{ pastedHeaderDiff.missing.join(', ') }}
        </template>
        <template v-if="pastedHeaderDiff.missing.length && pastedHeaderDiff.unknown.length">
          ·
        </template>
        <template v-if="pastedHeaderDiff.unknown.length">
          모르는 헤더(신규 커스텀 컬럼으로 등록됨): {{ pastedHeaderDiff.unknown.join(', ') }}
        </template>
      </p>

      <textarea
        v-model="importText"
        class="paste-area"
        rows="8"
        placeholder="여기에 .dat 형식 텍스트를 붙여넣으세요"
      />

      <template v-if="importMode === 'replace'">
        <div class="db-actions">
          <button
            type="button"
            class="toolbar-btn"
            :disabled="!importText.trim() || checking"
            @click="handleValidate"
          >
            {{ checking ? '검증 중...' : '검증' }}
          </button>

          <template v-if="confirmingCommit">
            <span class="confirm-text">정말 교체할까요? 현재 데이터는 자동 백업됩니다.</span>
            <button
              type="button"
              class="toolbar-btn danger"
              :disabled="committing"
              @click="handleCommit"
            >
              {{ committing ? '교체 중...' : '교체 확정' }}
            </button>
            <button
              type="button"
              class="toolbar-btn"
              @click="confirmingCommit = false"
            >
              취소
            </button>
          </template>
          <button
            v-else
            type="button"
            class="toolbar-btn danger"
            :disabled="!checkResult?.ok"
            @click="confirmingCommit = true"
          >
            저장 (DB 교체)
          </button>
        </div>

        <p
          v-if="importError"
          class="admin-error"
        >
          {{ importError }}
        </p>
        <p
          v-if="commitSuccessMessage"
          class="admin-success"
        >
          {{ commitSuccessMessage }}
        </p>

        <div
          v-if="checkResult"
          class="check-result"
        >
          <p v-if="checkResult.ok">
            검증 통과 — {{ checkResult.row_count }}행 / {{ checkResult.column_count }}컬럼
            (현재 DB {{ checkResult.current_row_count }}행)
            <span v-if="checkResult.custom_columns.length">
              · 신규 커스텀 컬럼: {{ checkResult.custom_columns.join(', ') }}
            </span>
          </p>
          <ul
            v-else
            class="check-errors"
          >
            <li
              v-for="(err, idx) in checkResult.errors"
              :key="idx"
            >
              {{ err }}
            </li>
          </ul>

          <div
            v-if="checkResult.ok && checkResult.preview_rows.length"
            class="table-scroll"
          >
            <table class="preview-table">
              <thead>
                <tr>
                  <th
                    v-for="key in previewColumns"
                    :key="key"
                  >
                    {{ key }}
                  </th>
                </tr>
              </thead>
              <tbody>
                <tr
                  v-for="(row, idx) in checkResult.preview_rows"
                  :key="idx"
                >
                  <td
                    v-for="key in previewColumns"
                    :key="key"
                  >
                    {{ row[key] }}
                  </td>
                </tr>
              </tbody>
            </table>
          </div>
        </div>
      </template>

      <template v-else>
        <div class="db-actions">
          <button
            type="button"
            class="toolbar-btn"
            :disabled="!importText.trim() || mergeChecking"
            @click="handleValidateMerge"
          >
            {{ mergeChecking ? '검증 중...' : '검증' }}
          </button>

          <template v-if="confirmingMergeCommit">
            <span class="confirm-text">이 내용을 반영할까요? 반영 전 상태는 자동 백업됩니다.</span>
            <button
              type="button"
              class="toolbar-btn danger"
              :disabled="mergeCommitting"
              @click="handleCommitMerge"
            >
              {{ mergeCommitting ? '반영 중...' : '반영 확정' }}
            </button>
            <button
              type="button"
              class="toolbar-btn"
              @click="confirmingMergeCommit = false"
            >
              취소
            </button>
          </template>
          <button
            v-else
            type="button"
            class="toolbar-btn danger"
            :disabled="!mergeCheckResult?.ok"
            @click="confirmingMergeCommit = true"
          >
            저장 (병합 반영)
          </button>
        </div>

        <p
          v-if="mergeError"
          class="admin-error"
        >
          {{ mergeError }}
        </p>
        <p
          v-if="mergeCommitSuccessMessage"
          class="admin-success"
        >
          {{ mergeCommitSuccessMessage }}
        </p>

        <div
          v-if="mergeCheckResult"
          class="check-result"
        >
          <p v-if="mergeCheckResult.ok">
            검증 통과 — 추가 {{ mergeCheckResult.insert_count }}건 · 갱신 {{ mergeCheckResult.update_count }}건
            <span v-if="mergeCheckResult.custom_columns.length">
              · 신규 커스텀 컬럼: {{ mergeCheckResult.custom_columns.join(', ') }}
            </span>
          </p>
          <ul
            v-else
            class="check-errors"
          >
            <li
              v-for="(err, idx) in mergeCheckResult.errors"
              :key="idx"
            >
              {{ err }}
            </li>
          </ul>

          <div
            v-if="mergeCheckResult.ok && mergeCheckResult.row_actions.length"
            class="table-scroll"
          >
            <table class="preview-table">
              <thead>
                <tr>
                  <th>행</th>
                  <th>NO</th>
                  <th>처리</th>
                </tr>
              </thead>
              <tbody>
                <tr
                  v-for="action in mergeCheckResult.row_actions"
                  :key="action.row_number"
                >
                  <td>{{ action.row_number }}</td>
                  <td>{{ action.no }}</td>
                  <td>
                    <span :class="['action-badge', action.action === '추가' ? 'insert' : 'update']">
                      {{ action.action }}
                    </span>
                  </td>
                </tr>
              </tbody>
            </table>
          </div>
        </div>
      </template>
    </section>

    <section class="db-section">
      <h4 class="db-section-title">
        테이블 둘러보기
      </h4>
      <p class="db-section-desc">
        SQL 없이 허용된 테이블을 페이지 단위로 조회합니다(SQL 콘솔과 동일한 허용 목록).
      </p>
      <div class="table-list">
        <button
          v-for="t in tables"
          :key="t"
          type="button"
          class="toolbar-btn"
          :class="{ active: selectedTable === t }"
          @click="handleSelectTable(t)"
        >
          {{ t }}
        </button>
      </div>

      <p
        v-if="tableError"
        class="admin-error"
      >
        {{ tableError }}
      </p>

      <div
        v-if="tablePage"
        class="query-result"
      >
        <p class="query-meta">
          {{ tablePage.table_name }} — 전체 {{ tablePage.total }}행 중 {{ tablePage.rows.length }}행 표시
          ({{ tablePage.page }}페이지)
        </p>
        <div class="table-scroll">
          <table class="preview-table">
            <thead>
              <tr>
                <th
                  v-for="col in tablePage.columns"
                  :key="col"
                >
                  {{ col }}
                </th>
              </tr>
            </thead>
            <tbody>
              <tr
                v-for="(row, idx) in tablePage.rows"
                :key="idx"
              >
                <td
                  v-for="col in tablePage.columns"
                  :key="col"
                >
                  {{ row[col] }}
                </td>
              </tr>
            </tbody>
          </table>
        </div>
        <div class="db-actions">
          <button
            type="button"
            class="toolbar-btn"
            :disabled="tableLoading || tablePage.page <= 1"
            @click="handleSelectTable(tablePage.table_name, tablePage.page - 1)"
          >
            이전
          </button>
          <button
            type="button"
            class="toolbar-btn"
            :disabled="tableLoading || tablePage.page * tablePage.page_size >= tablePage.total"
            @click="handleSelectTable(tablePage.table_name, tablePage.page + 1)"
          >
            다음
          </button>
        </div>
      </div>
    </section>

    <section class="db-section">
      <h4 class="db-section-title">
        SQL 조회 (읽기 전용)
      </h4>
      <p class="db-section-desc">
        SELECT(또는 WITH) 문만 실행할 수 있습니다.
      </p>
      <textarea
        v-model="sqlText"
        class="paste-area sql-area"
        rows="4"
        placeholder="예: SELECT no, 투자명 FROM investment_rows"
      />
      <div class="db-actions">
        <button
          type="button"
          class="toolbar-btn"
          :disabled="!sqlText.trim() || querying"
          @click="handleRunQuery"
        >
          {{ querying ? '실행 중...' : '실행' }}
        </button>
        <button
          type="button"
          class="toolbar-btn"
          :disabled="!sqlText.trim()"
          @click="handleDownloadCsv"
        >
          CSV 다운로드
        </button>
      </div>

      <p
        v-if="queryError"
        class="admin-error"
      >
        {{ queryError }}
      </p>

      <div
        v-if="queryResult"
        class="query-result"
      >
        <p class="query-meta">
          {{ queryResult.row_count }}행 반환
          <span v-if="queryResult.truncated">(1000행까지만 표시됨 — 전체는 CSV 다운로드)</span>
        </p>
        <div class="table-scroll">
          <table class="preview-table">
            <thead>
              <tr>
                <th
                  v-for="col in queryResult.columns"
                  :key="col"
                >
                  {{ col }}
                </th>
              </tr>
            </thead>
            <tbody>
              <tr
                v-for="(row, idx) in queryResult.rows"
                :key="idx"
              >
                <td
                  v-for="col in queryResult.columns"
                  :key="col"
                >
                  {{ row[col] }}
                </td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>
    </section>

    <section class="db-section">
      <h4 class="db-section-title">
        전체 DB 백업
      </h4>
      <p class="db-section-desc">
        다른 DB 인스턴스로 복제할 수 있는 전체 SQL 덤프(CREATE TABLE + INSERT)를
        내려받습니다.
      </p>
      <div class="db-actions">
        <button
          type="button"
          class="toolbar-btn"
          @click="downloadSqlDump"
        >
          전체 DB SQL 다운로드
        </button>
      </div>
    </section>

    <section class="db-section">
      <h4 class="db-section-title">
        WBS 집행 집계표
      </h4>
      <p class="db-section-desc">
        엑셀에서 복사한 'WBS Element, WBS Desc., Step, Block Type, Setted Block,
        Fiscal Year, Month, Balance E.Curr, 대표투자명, 센터, 팀, 담당자' 형식 텍스트를
        붙여넣으면, WBS별로 Step(10/20/30/40/50/80) 금액 합계표를 만들어 보여줍니다
        (기존 데이터와 무관한 독립 도구 — DB에 저장되지 않습니다).
      </p>
      <textarea
        v-model="wbsText"
        class="paste-area"
        rows="6"
        placeholder="여기에 WBS 집행 현황 텍스트를 붙여넣으세요"
      />
      <div class="db-actions">
        <button
          type="button"
          class="toolbar-btn"
          :disabled="!wbsText.trim() || wbsSummaryChecking"
          @click="handlePreviewWbs"
        >
          {{ wbsSummaryChecking ? '집계 중...' : '미리보기' }}
        </button>
        <button
          type="button"
          class="toolbar-btn"
          :disabled="!wbsText.trim()"
          @click="handleDownloadWbsCsv"
        >
          CSV 다운로드
        </button>
      </div>

      <p
        v-if="wbsSummaryError"
        class="admin-error"
      >
        {{ wbsSummaryError }}
      </p>

      <div
        v-if="wbsSummaryResult"
        class="query-result"
      >
        <p class="query-meta">
          {{ wbsSummaryResult.row_count }}개 WBS
          <span v-if="wbsSummaryResult.ignored_row_count">
            · Step이 10/20/30/40/50/80이 아닌 {{ wbsSummaryResult.ignored_row_count }}행은 집계에서 제외됨
          </span>
        </p>
        <div class="table-scroll">
          <table class="preview-table">
            <thead>
              <tr>
                <th
                  v-for="col in wbsSummaryResult.columns"
                  :key="col"
                >
                  {{ col }}
                </th>
              </tr>
            </thead>
            <tbody>
              <tr
                v-for="(row, idx) in wbsSummaryResult.rows"
                :key="idx"
              >
                <td
                  v-for="col in wbsSummaryResult.columns"
                  :key="col"
                >
                  {{ typeof row[col] === 'number' ? Number(row[col]).toLocaleString() : row[col] }}
                </td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>
    </section>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { fetchAdminRawData } from '../../api/client'
import { useAdminImport } from '../../composables/useAdminImport'
import { useAdminAuth } from '../../composables/useAdminAuth'
import type { AdminRowColumn } from '../../types/api'
import { describeFieldType } from '../../utils/fieldTypes'

const { token } = useAdminAuth()

const {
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
} = useAdminImport()

// "데이터 가져오기"가 대상으로 할 연도(26년/27년) — 테이블 둘러보기/SQL 콘솔/전체
// DB 백업은 연도와 무관하게 그대로 둔다(app/db/sql_query.py의 허용 목록 참고).
const availableYears = [2026, 2027]
const selectedYear = ref(2026)

const importText = ref('')
const confirmingCommit = ref(false)
const confirmingMergeCommit = ref(false)
const importMode = ref<'replace' | 'merge'>('replace')
const sqlText = ref('')
const wbsText = ref('')

// 입력 양식 보기 / 헤더 복사 — 이미 있는 /admin/raw-data의 컬럼 메타데이터를
// 그대로 재사용한다(붙여넣기 전용 백엔드 엔드포인트를 새로 만들지 않는다).
const showTemplate = ref(false)
const templateColumns = ref<AdminRowColumn[] | null>(null)
const templateLoading = ref(false)
const templateError = ref<string | null>(null)
const copyMessage = ref<string | null>(null)

async function loadTemplateColumns(): Promise<void> {
  if (!token.value) return
  templateLoading.value = true
  templateError.value = null
  try {
    const data = await fetchAdminRawData(token.value, selectedYear.value)
    templateColumns.value = data.columns
  } catch (err) {
    templateError.value = err instanceof Error ? err.message : String(err)
  } finally {
    templateLoading.value = false
  }
}

async function toggleTemplate(): Promise<void> {
  showTemplate.value = !showTemplate.value
  if (showTemplate.value && !templateColumns.value) {
    await loadTemplateColumns()
  }
}

async function handleCopyHeader(): Promise<void> {
  if (!templateColumns.value) return
  const header = templateColumns.value.map((c) => c.key).join('\t')
  await navigator.clipboard.writeText(header)
  copyMessage.value = `헤더 ${templateColumns.value.length}개 컬럼을 복사했습니다 — 엑셀 첫 행에 붙여넣으세요.`
}

// 붙여넣은 내용의 첫 줄(헤더)을 양식과 비교해 제출 전에 미리 알려준다 — 실제
// 검증은 기존 validate/validateMerge가 그대로 담당(여긴 안내일 뿐).
const pastedHeaderDiff = computed(() => {
  if (!templateColumns.value) return null
  const firstLine = importText.value.split(/\r?\n/, 1)[0]?.trim()
  if (!firstLine) return null
  const pasted = firstLine.split('\t').map((h) => h.trim()).filter(Boolean)
  const templateKeys = new Set(templateColumns.value.map((c) => c.key))
  const pastedKeys = new Set(pasted)
  const missing = templateColumns.value.map((c) => c.key).filter((k) => !pastedKeys.has(k))
  const unknown = pasted.filter((h) => !templateKeys.has(h))
  if (!missing.length && !unknown.length) return null
  return { missing, unknown }
})

function switchAdminYear(year: number): void {
  selectedYear.value = year
  checkResult.value = null
  mergeCheckResult.value = null
  confirmingCommit.value = false
  confirmingMergeCommit.value = false
  templateColumns.value = null
  if (showTemplate.value) loadTemplateColumns()
}

const previewColumns = computed(() =>
  checkResult.value?.preview_rows[0] ? Object.keys(checkResult.value.preview_rows[0]) : [],
)

function switchImportMode(mode: 'replace' | 'merge'): void {
  importMode.value = mode
  confirmingCommit.value = false
  confirmingMergeCommit.value = false
}

async function handleValidate(): Promise<void> {
  confirmingCommit.value = false
  await validate(importText.value, selectedYear.value)
}

async function handleCommit(): Promise<void> {
  const ok = await commit(importText.value, selectedYear.value)
  confirmingCommit.value = false
  if (ok) importText.value = ''
}

async function handleValidateMerge(): Promise<void> {
  confirmingMergeCommit.value = false
  await validateMerge(importText.value, selectedYear.value)
}

async function handleCommitMerge(): Promise<void> {
  const ok = await commitMerge(importText.value, selectedYear.value)
  confirmingMergeCommit.value = false
  if (ok) importText.value = ''
}

async function handlePreviewWbs(): Promise<void> {
  await previewWbs(wbsText.value)
}

async function handleDownloadWbsCsv(): Promise<void> {
  await downloadWbsSummaryCsv(wbsText.value)
}

async function handleRunQuery(): Promise<void> {
  await runQuery(sqlText.value)
}

async function handleDownloadCsv(): Promise<void> {
  await downloadQueryCsv(sqlText.value)
}

async function handleSelectTable(tableName: string, page = 1): Promise<void> {
  await fetchTablePage(tableName, page)
}

onMounted(() => {
  void listTables()
})
</script>

<style scoped>
.db-panel {
  flex: 1;
  min-height: 0;
  overflow-y: auto;
  display: flex;
  flex-direction: column;
  gap: 1.4rem;
}

.db-section {
  border: 1px solid var(--border-color);
  border-radius: 0.7rem;
  padding: 1rem 1.1rem;
}

.db-section-title {
  margin: 0 0 0.3rem;
  font-size: 0.92rem;
  font-weight: 700;
  color: var(--text-main);
}

.db-section-desc {
  margin: 0 0 0.6rem;
  font-size: 0.78rem;
  color: var(--text-muted);
}

.paste-area {
  width: 100%;
  box-sizing: border-box;
  padding: 0.6rem 0.7rem;
  border: 1px solid var(--border-color);
  border-radius: 0.5rem;
  font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
  font-size: 0.76rem;
  resize: vertical;
  background: var(--card-bg);
  color: var(--text-main);
}

.sql-area {
  min-height: 4rem;
}

.template-toolbar {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 0.5rem;
  margin-bottom: 0.5rem;
}

.template-copy-message {
  font-size: 0.76rem;
  color: var(--text-muted);
}

.template-box {
  max-height: 220px;
  overflow-y: auto;
  border: 1px solid var(--border-color);
  border-radius: 0.5rem;
  margin-bottom: 0.6rem;
}

.template-table {
  width: 100%;
  border-collapse: collapse;
  font-size: 0.76rem;
}

.template-table th,
.template-table td {
  text-align: left;
  padding: 0.3rem 0.6rem;
  border-bottom: 1px solid var(--border-color);
}

.template-table th {
  position: sticky;
  top: 0;
  background: var(--card-bg);
  color: var(--text-main);
}

.mono {
  font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
}

.template-diff-notice {
  font-size: 0.76rem;
  color: var(--tone-bad-border);
  margin: 0 0 0.6rem;
}

.db-actions {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 0.5rem;
  margin-top: 0.6rem;
}

.toolbar-btn {
  padding: 0.45rem 0.9rem;
  border: 1px solid var(--border-color);
  border-radius: 0.5rem;
  background: var(--neutral-soft);
  color: var(--text-main);
  font-size: 0.8rem;
  font-weight: 650;
  cursor: pointer;
}

.toolbar-btn:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}

.toolbar-btn.danger {
  background: #fff;
  color: var(--tone-bad-border);
  border-color: var(--tone-bad-border);
}

.toolbar-btn.active {
  background: var(--select-fill);
  color: var(--select-fill-text);
  border-color: transparent;
}

.mode-toggle {
  display: flex;
  gap: 0.5rem;
  margin-bottom: 0.5rem;
}

.table-list {
  display: flex;
  flex-wrap: wrap;
  gap: 0.4rem;
  margin-bottom: 0.6rem;
}

.action-badge {
  display: inline-block;
  padding: 0.05rem 0.5rem;
  border-radius: 1rem;
  font-size: 0.72rem;
  font-weight: 650;
}

.action-badge.insert {
  background: var(--stage-execution-wash);
  color: var(--stage-execution-ink);
}

.action-badge.update {
  background: var(--neutral-soft);
  color: var(--text-main);
}

.confirm-text {
  font-size: 0.78rem;
  color: var(--tone-bad-border);
}

.admin-error {
  font-size: 0.8rem;
  color: var(--tone-bad-border);
  margin: 0.6rem 0 0;
}

.admin-success {
  font-size: 0.8rem;
  color: var(--text-main);
  margin: 0.6rem 0 0;
}

.check-result {
  margin-top: 0.7rem;
  font-size: 0.8rem;
  color: var(--text-main);
}

.check-errors {
  margin: 0;
  padding-left: 1.1rem;
  color: var(--tone-bad-border);
}

.query-meta {
  font-size: 0.78rem;
  color: var(--text-muted);
  margin: 0 0 0.4rem;
}

.table-scroll {
  margin-top: 0.5rem;
  max-height: 260px;
  overflow: auto;
  border: 1px solid var(--border-color);
  border-radius: 0.5rem;
}

.preview-table {
  border-collapse: collapse;
  font-size: 0.74rem;
  white-space: nowrap;
}

.preview-table th,
.preview-table td {
  padding: 0.3rem 0.55rem;
  border-bottom: 1px solid var(--border-color);
  text-align: left;
}

.preview-table th {
  background: var(--neutral-soft);
  position: sticky;
  top: 0;
}
</style>
