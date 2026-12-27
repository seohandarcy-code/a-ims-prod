<template>
  <span class="flow-node">
    <template v-if="node.sources.length">
      <span class="flow-sources">
        <template
          v-for="(source, idx) in node.sources"
          :key="idx"
        >
          <AdminFieldFlowNode :node="source" />
          <span
            v-if="idx < node.sources.length - 1"
            class="flow-plus"
          >+</span>
        </template>
      </span>
      <span class="flow-arrow">→</span>
    </template>
    <span
      class="flow-chip"
      :class="node.type"
    >{{ node.label }}</span>
  </span>
</template>

<script setup lang="ts">
import type { FlowNode } from '../../types/api'

defineProps<{ node: FlowNode }>()
</script>

<style scoped>
.flow-node {
  display: inline-flex;
  align-items: center;
  gap: 0.3rem;
  flex-wrap: wrap;
}

.flow-sources {
  display: inline-flex;
  align-items: center;
  gap: 0.3rem;
  flex-wrap: wrap;
}

.flow-plus {
  font-size: 0.72rem;
  font-weight: 700;
  color: var(--text-subtle);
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

.flow-chip.input {
  background: var(--neutral-soft);
  color: var(--text-main);
}

.flow-chip.computed {
  background: var(--stage-contract-wash);
  color: var(--stage-contract-ink);
}
</style>
