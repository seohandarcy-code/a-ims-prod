<template>
  <div class="screens-panel">
    <p class="screens-desc">
      대시보드 상단 탭 바에 어느 연도 종합현황 탭을 보여줄지, 어떤 순서로 보여줄지
      정합니다. 끈 탭은 새로고침 이후부터 탭 바에서 사라지고, 그 탭으로 가는 링크로
      들어와도 자동으로 켜져 있는 다른 탭으로 대체됩니다. 순서는 ↑/↓ 버튼으로
      바꿉니다.
    </p>

    <p
      v-if="error"
      class="admin-error"
    >
      {{ error }}
    </p>
    <p
      v-if="loading"
      class="admin-loading"
    >
      불러오는 중...
    </p>

    <table
      v-else
      class="screens-table"
    >
      <thead>
        <tr>
          <th>순서</th>
          <th>화면</th>
          <th>사용</th>
        </tr>
      </thead>
      <tbody>
        <tr
          v-for="(screen, idx) in screens"
          :key="screen.key"
        >
          <td class="screens-order-cell">
            <button
              type="button"
              class="screens-order-btn"
              :disabled="idx === 0 || reordering"
              @click="moveUp(idx)"
            >
              ↑
            </button>
            <button
              type="button"
              class="screens-order-btn"
              :disabled="idx === screens.length - 1 || reordering"
              @click="moveDown(idx)"
            >
              ↓
            </button>
          </td>
          <td>{{ screen.label }}</td>
          <td>
            <label class="screens-toggle">
              <input
                type="checkbox"
                :checked="screen.enabled"
                :disabled="pendingKey === screen.key"
                @change="handleToggle(screen.key, ($event.target as HTMLInputElement).checked)"
              >
              {{ screen.enabled ? '사용' : '미사용' }}
            </label>
          </td>
        </tr>
      </tbody>
    </table>
  </div>
</template>

<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { fetchAdminScreenSettings, reorderScreenSettings, updateScreenSetting } from '../../api/client'
import type { ScreenSetting } from '../../types/api'
import { useAdminAuth } from '../../composables/useAdminAuth'

const { token } = useAdminAuth()

const screens = ref<ScreenSetting[]>([])
const loading = ref(true)
const error = ref<string | null>(null)
const pendingKey = ref<string | null>(null)
const reordering = ref(false)

async function load(): Promise<void> {
  if (!token.value) return
  loading.value = true
  try {
    screens.value = await fetchAdminScreenSettings(token.value)
    error.value = null
  } catch (err) {
    error.value = err instanceof Error ? err.message : String(err)
  } finally {
    loading.value = false
  }
}

async function handleToggle(key: string, enabled: boolean): Promise<void> {
  if (!token.value) return
  pendingKey.value = key
  try {
    const updated = await updateScreenSetting(token.value, key, enabled)
    const target = screens.value.find((s) => s.key === key)
    if (target) target.enabled = updated.enabled
    error.value = null
  } catch (err) {
    error.value = err instanceof Error ? err.message : String(err)
  } finally {
    pendingKey.value = null
  }
}

async function handleReorder(order: string[]): Promise<void> {
  if (!token.value) return
  reordering.value = true
  try {
    screens.value = await reorderScreenSettings(token.value, order)
    error.value = null
  } catch (err) {
    error.value = err instanceof Error ? err.message : String(err)
  } finally {
    reordering.value = false
  }
}

function moveUp(idx: number): void {
  if (idx === 0) return
  const next = [...screens.value]
  ;[next[idx - 1], next[idx]] = [next[idx], next[idx - 1]]
  handleReorder(next.map((s) => s.key))
}

function moveDown(idx: number): void {
  if (idx === screens.value.length - 1) return
  const next = [...screens.value]
  ;[next[idx], next[idx + 1]] = [next[idx + 1], next[idx]]
  handleReorder(next.map((s) => s.key))
}

onMounted(load)
</script>

<style scoped>
.screens-panel {
  flex: 1;
  min-height: 0;
  display: flex;
  flex-direction: column;
}

.screens-desc {
  margin: 0 0 0.8rem;
  font-size: 0.78rem;
  color: var(--text-muted);
}

.screens-table {
  width: 100%;
  border-collapse: collapse;
  font-size: 0.85rem;
}

.screens-table th,
.screens-table td {
  padding: 0.5rem 0.6rem;
  border-bottom: 1px solid var(--border-color);
  text-align: left;
}

.screens-order-cell {
  display: flex;
  gap: 0.3rem;
}

.screens-order-btn {
  padding: 0.2rem 0.5rem;
  border: 1px solid var(--border-color);
  border-radius: 0.4rem;
  background: var(--neutral-soft);
  color: var(--text-main);
  font-size: 0.8rem;
  cursor: pointer;
}

.screens-order-btn:disabled {
  opacity: 0.4;
  cursor: not-allowed;
}

.screens-toggle {
  display: inline-flex;
  align-items: center;
  gap: 0.35rem;
  font-size: 0.82rem;
  color: var(--text-main);
  cursor: pointer;
}

.admin-error {
  font-size: 0.8rem;
  color: var(--tone-bad-border);
  margin: 0 0 0.6rem;
}

.admin-loading {
  font-size: 0.82rem;
  color: var(--text-muted);
  margin: 0 0 0.6rem;
}
</style>
