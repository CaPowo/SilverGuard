<script setup lang="ts">
import { ChevronLeft, ChevronRight } from 'lucide-vue-next'
import type { PaginationMeta } from '@/types/api'

defineProps<{
  pagination: PaginationMeta
}>()

const emit = defineEmits<{
  (e: 'change', page: number): void
}>()
</script>

<template>
  <div
    v-if="pagination.total > 0"
    class="flex flex-wrap items-center justify-between gap-3 pt-4 mt-4 border-t border-[#ECE4D2] text-xs text-[#6E6558]"
  >
    <div class="tabular-nums">
      共 <span class="font-semibold text-[#26221C]">{{ pagination.total }}</span> 条 · 第
      <span class="font-semibold text-[#26221C]">{{ pagination.page }}</span> / {{ Math.max(1, pagination.total_pages) }} 页
    </div>
    <div class="flex items-center gap-2">
      <button
        type="button"
        class="sg-btn-secondary inline-flex items-center gap-1 px-3 py-1.5 text-xs cursor-pointer"
        :disabled="pagination.page <= 1"
        @click="emit('change', pagination.page - 1)"
      >
        <ChevronLeft class="w-3.5 h-3.5" />
        上一页
      </button>
      <button
        type="button"
        class="sg-btn-secondary inline-flex items-center gap-1 px-3 py-1.5 text-xs cursor-pointer"
        :disabled="pagination.page >= pagination.total_pages"
        @click="emit('change', pagination.page + 1)"
      >
        下一页
        <ChevronRight class="w-3.5 h-3.5" />
      </button>
    </div>
  </div>
</template>
