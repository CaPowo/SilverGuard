<script setup lang="ts">
import { computed } from 'vue'
import type { RiskLevel } from '@/types/api'
import { RISK_LEVEL_LABEL } from '@/utils/format'

const props = defineProps<{
  level: RiskLevel
  score?: number | null
  compact?: boolean
}>()

/* Only HIGH and CRITICAL carry red visual weight; MEDIUM is understated warm ink; SAFE is quiet neutral */
const badgeStyle = computed(() => {
  switch (props.level) {
    case 'CRITICAL':
      return 'bg-[#FBECEB] text-[#B91C1C] border-[#ECC1BD]'
    case 'HIGH':
      return 'bg-[#FBF0EC] text-[#B43C1A] border-[#EBCAC0]'
    case 'MEDIUM':
      return 'bg-[#F6EFE0] text-[#7A5724] border-[#DFCFAF]'
    default:
      return 'bg-transparent text-[#6E6558] border-[#E5DCC7]'
  }
})
</script>

<template>
  <span
    class="inline-flex items-center gap-1.5 rounded-full border font-medium tabular-nums whitespace-nowrap"
    :class="[badgeStyle, compact ? 'px-2 py-0.5 text-[11px]' : 'px-2.5 py-0.5 text-xs']"
  >
    <span
      v-if="level === 'CRITICAL' || level === 'HIGH'"
      class="w-1.5 h-1.5 rounded-full bg-[#B91C1C]"
    />
    <span>{{ RISK_LEVEL_LABEL[level] ?? level }}</span>
    <span v-if="score !== undefined && score !== null" class="opacity-75">{{ score }}</span>
  </span>
</template>
