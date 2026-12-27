<template>
  <div
    class="edit-scrim"
    @click="requestClose"
  />
  <div
    class="edit-panel"
    role="dialog"
    aria-modal="true"
    :aria-label="mode === 'add' ? '행 추가' : '행 수정'"
  >
    <div class="edit-panel-header">
      <h4>{{ mode === 'add' ? '행 추가' : `행 수정 (NO ${initialValues?.NO ?? ''})` }}</h4>
      <button
        type="button"
        class="edit-close"
        aria-label="닫기"
        @click="requestClose"
      >
        ×
      </button>
    </div>

    <p class="edit-freeform-notice">
      형식 안내가 없는 항목은 자유 입력입니다.
    </p>

    <div class="edit-panel-body">
      <label
        v-for="col in editableColumns"
        :key="col.key"
        class="edit-field"
        :class="{ 'has-error': errors[col.key] }"
      >
        <span>{{ col.label }}</span>

        <select
          v-if="col.type === 'status' && !useFreeform[col.key]"
          :value="values[col.key]"
          @change="handleStatusSelect(col, $event)"
        >
          <option value="">
            (빈칸)
          </option>
          <option
            v-for="opt in statusChoices(col)"
            :key="opt"
            :value="opt"
          >
            {{ opt }}
          </option>
          <option value="__freeform__">
            ➕ 직접 입력
          </option>
        </select>
        <input
          v-else-if="col.type === 'date'"
          :value="values[col.key]"
          type="date"
          @input="handleFieldInput(col, $event)"
        >
        <select
          v-else-if="col.type === 'month'"
          :value="values[col.key]"
          @change="handleFieldInput(col, $event)"
        >
          <option value="">
            (빈칸)
          </option>
          <option
            v-for="m in MONTH_OPTIONS"
            :key="m"
            :value="m"
          >
            {{ m }}
          </option>
        </select>
        <input
          v-else
          :value="values[col.key]"
          type="text"
          :inputmode="col.type === 'money' ? 'numeric' : 'text'"
          :placeholder="col.placeholder ?? undefined"
          @input="handleFieldInput(col, $event)"
        >

        <button
          v-if="col.type === 'status' && useFreeform[col.key]"
          type="button"
          class="edit-field-back-to-select"
          @click="useFreeform[col.key] = false"
        >
          ← 기존 값에서 선택
        </button>

        <span
          v-if="errors[col.key]"
          class="edit-field-error"
        >{{ errors[col.key] }}</span>
      </label>
    </div>

    <div
      v-if="confirmingClose"
      class="edit-panel-footer edit-confirm-close"
    >
      <span class="edit-confirm-close-text">저장하지 않은 변경이 있습니다. 닫을까요?</span>
      <button
        type="button"
        class="edit-cancel"
        @click="confirmingClose = false"
      >
        계속 편집
      </button>
      <button
        type="button"
        class="edit-save danger"
        @click="$emit('cancel')"
      >
        닫기
      </button>
    </div>
    <div
      v-else
      class="edit-panel-footer"
    >
      <button
        type="button"
        class="edit-cancel"
        @click="requestClose"
      >
        취소
      </button>
      <button
        type="button"
        class="edit-save"
        :disabled="saving || hasErrors"
        @click="handleSave"
      >
        {{ saving ? '저장 중...' : '저장' }}
      </button>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, reactive, ref } from 'vue'
import type { AdminRawRow, AdminRowColumn } from '../../types/api'

const props = defineProps<{
  columns: AdminRowColumn[]
  rows: AdminRawRow[]
  mode: 'add' | 'edit'
  initialValues?: AdminRawRow
  saving: boolean
}>()

const emit = defineEmits<{
  save: [fields: Record<string, string>]
  cancel: []
}>()

const MONTH_OPTIONS = Array.from({ length: 12 }, (_, i) => `${i + 1}월`)

// 기성_월/기성_금액, 기성_월_예측/기성_금액_예측 — 슬래시 구분 개수가 서로 일치해야 하는 쌍
// (backend/app/data/columns.py의 PROGRESS_PAIRS와 동일한 규칙을 프론트에서도 즉시 피드백용으로 미러링).
const PROGRESS_PAIRS: [string, string][] = [
  ['기성_월', '기성_금액'],
  ['기성_월_예측', '기성_금액_예측'],
]

// NO는 서버가 채번/식별에 쓰는 값이라 편집 폼에는 노출하지 않는다.
const editableColumns = computed(() => props.columns.filter((col) => col.key !== 'NO'))

const values = reactive<Record<string, string>>(
  Object.fromEntries(editableColumns.value.map((col) => [col.key, props.initialValues?.[col.key] ?? ''])),
)

// status 타입 필드별로 "직접 입력"(자유 텍스트)로 전환했는지 — 기본은 드롭다운.
const useFreeform = reactive<Record<string, boolean>>({})

// status 컬럼 드롭다운 옵션 — 기존 데이터의 고유값 + 현재 값(목록에 없으면 포함).
function statusChoices(col: AdminRowColumn): string[] {
  const distinct = new Set<string>()
  for (const row of props.rows) {
    const value = row[col.key]?.trim()
    if (value) distinct.add(value)
  }
  const current = values[col.key]?.trim()
  if (current) distinct.add(current)
  return [...distinct].sort()
}

function handleStatusSelect(col: AdminRowColumn, event: Event): void {
  const raw = (event.target as HTMLSelectElement).value
  if (raw === '__freeform__') {
    useFreeform[col.key] = true
    return
  }
  values[col.key] = raw
}

// 금액 컬럼은 숫자만 입력되도록 가볍게 걸러준다.
function handleFieldInput(col: AdminRowColumn, event: Event): void {
  const raw = (event.target as HTMLInputElement).value
  values[col.key] = col.type === 'money' ? raw.replace(/[^0-9]/g, '') : raw
}

function splitMulti(value: string): string[] {
  return value
    .split(/[/|;]+/)
    .map((token) => token.trim())
    .filter(Boolean)
}

// 백엔드 하이브리드 검증(금액 형식 + 기성 월/금액 개수 일치)을 저장 전에 미리 보여준다.
const errors = computed<Record<string, string>>(() => {
  const errs: Record<string, string> = {}

  for (const col of editableColumns.value) {
    const value = values[col.key]?.trim() ?? ''
    if (col.type === 'money' && value && !/^-?\d+$/.test(value)) {
      errs[col.key] = '숫자만 입력해주세요.'
    }
  }

  for (const [monthKey, amountKey] of PROGRESS_PAIRS) {
    const monthCount = splitMulti(values[monthKey] ?? '').length
    const amountCount = splitMulti(values[amountKey] ?? '').length
    if (monthCount !== amountCount) {
      const msg = `구분 개수가 일치해야 합니다 (${monthCount}개 vs ${amountCount}개).`
      errs[monthKey] = msg
      errs[amountKey] = msg
    }
  }

  return errs
})

const hasErrors = computed(() => Object.keys(errors.value).length > 0)

const hasUnsavedChanges = computed(() =>
  editableColumns.value.some((col) => (values[col.key] ?? '') !== (props.initialValues?.[col.key] ?? '')),
)

const confirmingClose = ref(false)

function requestClose(): void {
  if (hasUnsavedChanges.value) {
    confirmingClose.value = true
    return
  }
  emit('cancel')
}

function handleSave(): void {
  if (hasErrors.value) return

  if (props.mode === 'edit') {
    const changed: Record<string, string> = {}
    for (const col of editableColumns.value) {
      const current = values[col.key]
      const original = props.initialValues?.[col.key] ?? ''
      if (current !== original) changed[col.key] = current
    }

    if (Object.keys(changed).length === 0) {
      emit('cancel')
      return
    }

    emit('save', changed)
    return
  }

  emit('save', { ...values })
}
</script>

<style scoped>
.edit-scrim {
  position: fixed;
  inset: 0;
  background: rgba(15, 23, 42, 0.32);
  z-index: 105;
}

.edit-panel {
  position: fixed;
  top: 0;
  right: 0;
  width: min(630px, 95vw);
  height: 100vh;
  overflow-y: auto;
  background: var(--card-bg);
  box-shadow: -8px 0 30px rgba(15, 23, 42, 0.18);
  padding: 1.2rem 1.3rem 1.5rem;
  z-index: 110;
  box-sizing: border-box;
}

.edit-panel-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 0.5rem;
}

.edit-panel-header h4 {
  margin: 0;
  font-size: 1rem;
  color: var(--text-main);
}

.edit-close {
  border: none;
  background: none;
  font-size: 1.4rem;
  line-height: 1;
  color: var(--text-subtle);
  cursor: pointer;
}

.edit-close:hover {
  color: var(--text-main);
}

.edit-freeform-notice {
  font-size: 0.74rem;
  color: var(--text-subtle);
  margin: 0 0 0.8rem;
}

.edit-panel-body {
  display: flex;
  flex-direction: column;
  gap: 0.75rem;
}

.edit-field {
  display: flex;
  flex-direction: column;
  gap: 0.25rem;
  font-size: 0.78rem;
  color: var(--text-muted);
}

.edit-field input,
.edit-field select {
  padding: 0.4rem 0.55rem;
  border: 1px solid var(--border-color);
  border-radius: 0.4rem;
  font-size: 0.82rem;
  box-sizing: border-box;
  background: var(--card-bg);
  color: var(--text-main);
}

.edit-field.has-error input,
.edit-field.has-error select {
  border-color: var(--tone-bad-border);
}

.edit-field-error {
  font-size: 0.72rem;
  color: var(--tone-bad-border);
}

.edit-field-back-to-select {
  align-self: flex-start;
  border: none;
  background: none;
  padding: 0;
  font-size: 0.72rem;
  color: var(--text-main);
  text-decoration: underline;
  cursor: pointer;
}

.edit-panel-footer {
  display: flex;
  gap: 0.5rem;
  margin-top: 1.1rem;
  position: sticky;
  bottom: 0;
  background: var(--card-bg);
  padding-top: 0.6rem;
  border-top: 1px solid var(--border-color);
}

.edit-cancel,
.edit-save {
  flex: 1;
  padding: 0.5rem 0;
  border-radius: 0.5rem;
  font-weight: 700;
  cursor: pointer;
}

.edit-cancel {
  border: 1px solid var(--border-color);
  background: var(--card-bg);
  color: var(--text-main);
}

.edit-save {
  border: none;
  background: var(--select-fill);
  color: var(--select-fill-text);
}

.edit-save:disabled {
  opacity: 0.6;
  cursor: not-allowed;
}

.edit-confirm-close {
  flex-wrap: wrap;
  align-items: center;
}

.edit-confirm-close-text {
  flex-basis: 100%;
  font-size: 0.78rem;
  color: var(--tone-bad-border);
  margin-bottom: 0.2rem;
}

.edit-save.danger {
  background: #fff;
  color: var(--tone-bad-border);
  border: 1px solid var(--tone-bad-border);
}
</style>
