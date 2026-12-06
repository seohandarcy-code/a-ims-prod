<template>
  <div class="db-panel">
    <section class="db-section">
      <h4 class="db-section-title">
        데이터 가져오기 (붙여넣기 재시딩)
      </h4>
      <p class="db-section-desc">
        "전체 데이터" 탭의 "dat 백업 다운로드"로 받은 내용과 같은 형식의 텍스트를 그대로
        붙여넣으세요. 검증을 통과해야 저장할 수 있고, 저장 직전 현재 데이터는 자동으로
        백업됩니다.
      </p>
      <textarea
        v-model="importText"
        class="paste-area"
        rows="8"
        placeholder="여기에 .dat 형식 텍스트를 붙여넣으세요"
      />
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
  </div>
</template>

<script setup lang="ts">
import { computed, ref } from 'vue'
import { useAdminImport } from '../../composables/useAdminImport'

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
} = useAdminImport()

const importText = ref('')
const confirmingCommit = ref(false)
const sqlText = ref('')

const previewColumns = computed(() =>
  checkResult.value?.preview_rows[0] ? Object.keys(checkResult.value.preview_rows[0]) : [],
)

async function handleValidate(): Promise<void> {
  confirmingCommit.value = false
  await validate(importText.value)
}

async function handleCommit(): Promise<void> {
  const ok = await commit(importText.value)
  confirmingCommit.value = false
  if (ok) importText.value = ''
}

async function handleRunQuery(): Promise<void> {
  await runQuery(sqlText.value)
}

async function handleDownloadCsv(): Promise<void> {
  await downloadQueryCsv(sqlText.value)
}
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
