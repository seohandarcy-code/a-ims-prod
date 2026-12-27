<template>
  <div class="lineage-panel">
    <p
      v-if="error"
      class="admin-error"
    >
      {{ error }}
    </p>

    <section
      v-if="data"
      class="lineage-section"
    >
      <h4 class="lineage-section-title">
        화면별 데이터 흐름
      </h4>
      <p class="lineage-section-desc">
        각 화면이 실제로 어떤 입력 필드·계산 필드로 만들어지는지 보여줍니다. 회색 칩은
        입력 필드, 보라색 칩은 계산(파생) 필드, 초록색 칩은 그 값이 꽂히는 화면입니다.
        화살표를 따라가면 입력 → 계산 → 화면 연결을 그대로 읽을 수 있습니다.
      </p>

      <div class="flow-screens">
        <div
          v-for="screenFlow in data.screens"
          :key="screenFlow.screen"
          class="flow-screen-block"
        >
          <div class="flow-screen-title">
            {{ screenFlow.screen }}
          </div>
          <div class="flow-screen-rows">
            <div
              v-for="(flow, idx) in screenFlow.flows"
              :key="idx"
              class="flow-row"
            >
              <AdminFieldFlowNode :node="flow" />
              <span class="flow-arrow">→</span>
              <span class="flow-chip screen">{{ screenFlow.screen }}</span>
            </div>
          </div>
        </div>
      </div>
    </section>

    <section
      v-if="data"
      class="lineage-section lineage-section-ref"
    >
      <h4 class="lineage-section-title">
        입력 필드 참고
      </h4>
      <p class="lineage-section-desc">
        현재 입력받는 전체 필드(COL)입니다. "미사용"은 위 화면별 흐름 어디에도(직접도,
        계산을 거쳐서도) 닿지 않는 필드 — 삭제/정리 후보입니다.
      </p>
      <div class="table-scroll">
        <table class="lineage-table">
          <thead>
            <tr>
              <th>내부 키</th>
              <th>필드명</th>
              <th>사용 여부</th>
            </tr>
          </thead>
          <tbody>
            <tr
              v-for="field in data.inputs"
              :key="field.key"
            >
              <td class="key-cell">
                {{ field.key }}
              </td>
              <td>{{ field.label }}</td>
              <td>
                <span
                  class="used-badge"
                  :class="{ unused: !field.used }"
                >
                  {{ field.used ? '사용' : '미사용' }}
                </span>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </section>

    <section
      v-if="data"
      class="lineage-section lineage-section-ref"
    >
      <h4 class="lineage-section-title">
        계산(파생) 필드 참고
      </h4>
      <p class="lineage-section-desc">
        입력 필드가 아니라 읽는 시점에 계산되는 값입니다(DB에는 저장되지 않습니다).
      </p>
      <div class="table-scroll">
        <table class="lineage-table">
          <thead>
            <tr>
              <th>계산 필드</th>
              <th>원천 필드</th>
              <th>계산식</th>
              <th>사용 여부</th>
            </tr>
          </thead>
          <tbody>
            <tr
              v-for="field in data.computed"
              :key="field.key"
            >
              <td class="key-cell">
                {{ field.label }}
              </td>
              <td>
                <span
                  v-for="(src, idx) in field.source_fields"
                  :key="idx"
                  class="screen-badge"
                >
                  {{ src }}
                </span>
              </td>
              <td class="formula-cell">
                {{ field.formula }}
              </td>
              <td>
                <span
                  class="used-badge"
                  :class="{ unused: !field.used }"
                >
                  {{ field.used ? '사용' : '미사용' }}
                </span>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </section>
  </div>
</template>

<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { fetchFieldLineage } from '../../api/client'
import type { FieldLineageResponse } from '../../types/api'
import { useAdminAuth } from '../../composables/useAdminAuth'
import AdminFieldFlowNode from './AdminFieldFlowNode.vue'

const { token } = useAdminAuth()

const data = ref<FieldLineageResponse | null>(null)
const error = ref<string | null>(null)

onMounted(async () => {
  if (!token.value) return
  try {
    data.value = await fetchFieldLineage(token.value)
  } catch (err) {
    error.value = err instanceof Error ? err.message : String(err)
  }
})
</script>

<style scoped>
.lineage-panel {
  flex: 1;
  min-height: 0;
  overflow-y: auto;
  display: flex;
  flex-direction: column;
  gap: 1.4rem;
}

.lineage-section {
  border: 1px solid var(--border-color);
  border-radius: 0.7rem;
  padding: 1rem 1.1rem;
}

.lineage-section-ref {
  opacity: 0.92;
}

.lineage-section-title {
  margin: 0 0 0.3rem;
  font-size: 0.92rem;
  font-weight: 700;
  color: var(--text-main);
}

.lineage-section-desc {
  margin: 0 0 0.6rem;
  font-size: 0.78rem;
  color: var(--text-muted);
}

.admin-error {
  font-size: 0.8rem;
  color: var(--tone-bad-border);
  margin: 0.6rem 0 0;
}

.flow-screens {
  display: flex;
  flex-direction: column;
  gap: 0.9rem;
  max-height: 560px;
  overflow-y: auto;
  padding-right: 0.3rem;
}

.flow-screen-block {
  border: 1px solid var(--border-color);
  border-radius: 0.6rem;
  padding: 0.65rem 0.8rem;
  background: var(--neutral-soft);
}

.flow-screen-title {
  font-size: 0.82rem;
  font-weight: 700;
  color: var(--text-main);
  margin-bottom: 0.45rem;
}

.flow-screen-rows {
  display: flex;
  flex-direction: column;
  gap: 0.4rem;
}

.flow-row {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 0.3rem;
  background: #fff;
  border: 1px solid var(--border-color);
  border-radius: 0.5rem;
  padding: 0.35rem 0.55rem;
}

.flow-arrow {
  font-size: 0.78rem;
  font-weight: 700;
  color: var(--text-subtle);
}

.flow-chip {
  display: inline-block;
  padding: 0.12rem 0.55rem;
  border-radius: 1rem;
  font-size: 0.74rem;
  font-weight: 650;
  white-space: nowrap;
}

.flow-chip.screen {
  background: var(--stage-execution-wash);
  color: var(--stage-execution-ink);
}

.table-scroll {
  max-height: 340px;
  overflow: auto;
  border: 1px solid var(--border-color);
  border-radius: 0.5rem;
}

.lineage-table {
  border-collapse: collapse;
  font-size: 0.76rem;
  width: 100%;
}

.lineage-table th,
.lineage-table td {
  padding: 0.4rem 0.6rem;
  border-bottom: 1px solid var(--border-color);
  text-align: left;
  vertical-align: top;
}

.lineage-table th {
  background: var(--neutral-soft);
  position: sticky;
  top: 0;
}

.key-cell {
  font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
  white-space: nowrap;
  font-weight: 650;
}

.formula-cell {
  font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
  color: var(--text-muted);
}

.screen-badge {
  display: inline-block;
  margin: 0.08rem 0.25rem 0.08rem 0;
  padding: 0.05rem 0.5rem;
  border-radius: 1rem;
  font-size: 0.72rem;
  font-weight: 600;
  background: var(--neutral-soft);
  color: var(--text-main);
}

.used-badge {
  display: inline-block;
  padding: 0.05rem 0.5rem;
  border-radius: 1rem;
  font-size: 0.72rem;
  font-weight: 650;
  background: var(--stage-execution-wash);
  color: var(--stage-execution-ink);
}

.used-badge.unused {
  background: var(--neutral-soft);
  color: var(--text-subtle);
  font-weight: 500;
}
</style>
