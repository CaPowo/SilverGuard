<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { RefreshCw, X } from 'lucide-vue-next'
import { adminApi } from '@/api/admin'
import { useToastStore } from '@/stores/toast'
import PaginationBar from '@/components/PaginationBar.vue'
import RiskBadge from '@/components/RiskBadge.vue'
import type { CommunityVerdict, PaginationMeta, ThreatIntelligenceItem } from '@/types/api'
import { VERDICT_LABEL, formatDateTime } from '@/utils/format'

const toast = useToastStore()
const items = ref<ThreatIntelligenceItem[]>([])
const pagination = ref<PaginationMeta>({ page: 1, page_size: 15, total: 0, total_pages: 1 })
const verdictFilter = ref<string>('')
const loading = ref(false)

const activeThreat = ref<ThreatIntelligenceItem | null>(null)
const draftVerdict = ref<CommunityVerdict>('CONFIRMED_ROGUE')
const draftNote = ref('')
const saving = ref(false)

async function loadThreats(page = 1) {
  loading.value = true
  try {
    const res = await adminApi.listThreats({ verdict: verdictFilter.value || undefined, page, page_size: 15 })
    items.value = res.items
    pagination.value = res.pagination
  } finally {
    loading.value = false
  }
}

function openVerdictModal(item: ThreatIntelligenceItem) {
  activeThreat.value = item
  draftVerdict.value = item.community_verdict === 'OBSERVING' ? 'CONFIRMED_ROGUE' : item.community_verdict
  draftNote.value = ''
}

async function submitVerdict() {
  if (!activeThreat.value) return
  saving.value = true
  try {
    await adminApi.updateThreatVerdict(activeThreat.value.package_name, {
      community_verdict: draftVerdict.value,
      note: draftNote.value.trim() || undefined,
    })
    toast.success('社区定性已生效', `已标记为「${VERDICT_LABEL[draftVerdict.value]}」并回流训练样本库`)
    activeThreat.value = null
    await loadThreats(pagination.value.page)
  } finally {
    saving.value = false
  }
}

onMounted(() => loadThreats(1))
</script>

<template>
  <div class="sg-card p-6">
    <div class="flex flex-wrap items-center justify-between gap-3 pb-4 border-b border-[#ECE4D2]">
      <div class="flex flex-wrap items-center gap-1.5">
        <button
          v-for="opt in [
            { value: '', label: '全部' },
            { value: 'OBSERVING', label: '持续观察' },
            { value: 'CONFIRMED_ROGUE', label: '确证流氓' },
            { value: 'FALSE_POSITIVE', label: '已定性误报' },
          ]"
          :key="opt.value"
          type="button"
          class="px-3 py-1.5 rounded-lg text-xs font-medium transition-colors cursor-pointer"
          :class="verdictFilter === opt.value ? 'bg-[#26221C] text-[#FDFBF5]' : 'text-[#6E6558] hover:bg-[#F5EEDC]'"
          @click="
            verdictFilter = opt.value;
            loadThreats(1)
          "
        >
          {{ opt.label }}
        </button>
      </div>

      <button type="button" class="sg-btn-secondary inline-flex items-center gap-1.5 px-3 py-1.5 text-xs cursor-pointer" @click="loadThreats(pagination.page)">
        <RefreshCw class="w-3.5 h-3.5" :class="loading ? 'animate-spin' : ''" />
        刷新
      </button>
    </div>

    <div v-if="!loading && items.length === 0" class="py-14 text-center text-sm text-[#968C7C]">暂无记录</div>
    <div v-else class="divide-y divide-[#EFE8D8]">
      <div v-for="t in items" :key="t.id" class="py-4 flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div class="min-w-0 flex-1 space-y-1">
          <div class="flex flex-wrap items-center gap-2.5">
            <span class="font-semibold text-sm text-[#26221C]">{{ t.app_name }}</span>
            <RiskBadge :level="t.max_risk_level" :score="Math.round(t.avg_risk_score)" compact />
            <span class="text-xs font-medium" :class="t.community_verdict === 'CONFIRMED_ROGUE' ? 'text-[#B91C1C]' : 'text-[#6E6558]'">
              · {{ VERDICT_LABEL[t.community_verdict] }}
            </span>
          </div>
          <p class="text-xs text-[#6E6558] line-clamp-2">{{ t.latest_ai_summary || '—' }}</p>
          <div class="text-[11px] text-[#968C7C] tabular-nums">
            <span class="font-mono">{{ t.package_name }}</span> · 波及 {{ t.affected_device_count }} 台设备 · {{ t.total_event_count }} 次事件 ·
            {{ formatDateTime(t.last_seen_at) }}
          </div>
        </div>
        <button type="button" class="sg-btn-primary px-3.5 py-1.5 text-xs shrink-0 cursor-pointer" @click="openVerdictModal(t)">
          社区定性
        </button>
      </div>
    </div>

    <PaginationBar :pagination="pagination" @change="loadThreats" />

    <!-- Verdict Modal -->
    <Teleport to="body">
      <div v-if="activeThreat" class="fixed inset-0 z-50 flex items-center justify-center bg-[#26221C]/35 p-4" @click.self="activeThreat = null">
        <div class="sg-card w-full max-w-md p-6">
          <div class="flex items-start justify-between gap-2">
            <div>
              <h3 class="text-base font-bold text-[#26221C]">定性：{{ activeThreat.app_name }}</h3>
              <p class="text-xs font-mono text-[#968C7C] mt-0.5">{{ activeThreat.package_name }}</p>
            </div>
            <button type="button" class="text-[#968C7C] cursor-pointer" @click="activeThreat = null">
              <X class="w-5 h-5" />
            </button>
          </div>

          <div class="mt-4 space-y-2.5">
            <label
              v-for="choice in [
                { val: 'CONFIRMED_ROGUE' as CommunityVerdict, title: '确证流氓软件', desc: '全社区 0-Token 短路拦阻并回流恶意样本。' },
                { val: 'FALSE_POSITIVE' as CommunityVerdict, title: '定性为误报', desc: '加入社区白名单并回流良性样本纠偏。' },
                { val: 'OBSERVING' as CommunityVerdict, title: '恢复持续观察', desc: '交由正常检测流水线动态评估。' },
              ]"
              :key="choice.val"
              class="block p-3.5 rounded-xl border cursor-pointer"
              :class="draftVerdict === choice.val ? 'border-[#2D6A4F] bg-[#F5EEDC]' : 'border-[#E5DCC7]'"
            >
              <div class="flex items-center gap-2">
                <input v-model="draftVerdict" type="radio" :value="choice.val" class="accent-[#2D6A4F]" />
                <span class="text-xs font-semibold text-[#26221C]">{{ choice.title }}</span>
              </div>
              <p class="mt-1 pl-5 text-xs text-[#6E6558]">{{ choice.desc }}</p>
            </label>

            <textarea v-model="draftNote" rows="2" placeholder="可选定性说明..." class="sg-input w-full resize-none mt-2" />
          </div>

          <div class="mt-5 flex justify-end gap-2">
            <button type="button" class="sg-btn-secondary px-4 py-2 text-xs cursor-pointer" @click="activeThreat = null">取消</button>
            <button type="button" class="sg-btn-primary px-4 py-2 text-xs cursor-pointer" :disabled="saving" @click="submitVerdict">
              {{ saving ? '提交中...' : '确认生效' }}
            </button>
          </div>
        </div>
      </div>
    </Teleport>
  </div>
</template>
