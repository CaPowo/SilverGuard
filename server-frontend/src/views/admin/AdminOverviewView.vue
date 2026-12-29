<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { RefreshCw } from 'lucide-vue-next'
import type { EChartsCoreOption } from 'echarts/core'
import { adminApi } from '@/api/admin'
import { useRealtimeStore } from '@/stores/realtime'
import EChartBox from '@/components/EChartBox.vue'
import RiskBadge from '@/components/RiskBadge.vue'
import type { AdminOverviewData, EventType } from '@/types/api'
import { EVENT_TYPE_LABEL, VERDICT_LABEL, WARM_CHART_PALETTE, formatDateTime } from '@/utils/format'

const router = useRouter()
const realtime = useRealtimeStore()
const data = ref<AdminOverviewData | null>(null)
const loading = ref(false)

async function loadOverview() {
  loading.value = true
  try {
    const res = await adminApi.getOverview()
    data.value = res
    realtime.seedAdminFeed(res.recent_high_risk_events)
  } finally {
    loading.value = false
  }
}

const guardRate = computed(() => {
  if (!data.value || data.value.platform_metrics.total_devices === 0) return 0
  return Math.round(
    (data.value.platform_metrics.guard_enabled_devices / data.value.platform_metrics.total_devices) * 100
  )
})

const liveFeed = computed(() => {
  if (realtime.adminThreatFeed.length > 0) return realtime.adminThreatFeed
  return data.value?.recent_high_risk_events ?? []
})

const costChartOption = computed<EChartsCoreOption>(() => {
  const cf = data.value?.cost_funnel_metrics
  return {
    color: WARM_CHART_PALETTE,
    tooltip: { trigger: 'item', formatter: '{b}: {c} 次 ({d}%)' },
    legend: { bottom: 0, textStyle: { color: '#6E6558', fontSize: 12 } },
    series: [
      {
        name: '判定分流',
        type: 'pie',
        radius: ['48%', '72%'],
        center: ['50%', '43%'],
        itemStyle: { borderColor: '#FDFBF5', borderWidth: 3, borderRadius: 4 },
        label: { show: false },
        data: [
          { name: '阶段一 ML 直出', value: cf?.ml_fast_pass_count ?? 0 },
          { name: '缓存 0-Token 复用', value: cf?.cache_saved_count ?? 0 },
          { name: '阶段二 LLM 复核', value: cf?.llm_triggered_count ?? 0 },
        ],
      },
    ],
  }
})

const eventChartOption = computed<EChartsCoreOption>(() => {
  const bd = data.value?.event_type_breakdown ?? ({} as Record<EventType, number>)
  const keys: EventType[] = ['AD_POPUP', 'SETTINGS_HIJACK', 'ILLEGAL_JUMP', 'BLOCKED_LAUNCH']
  return {
    grid: { left: 98, right: 20, top: 14, bottom: 24 },
    tooltip: { trigger: 'axis', axisPointer: { type: 'shadow' } },
    xAxis: {
      type: 'value',
      axisLabel: { color: '#6E6558', fontSize: 11 },
      splitLine: { lineStyle: { color: '#EFE8D8' } },
    },
    yAxis: {
      type: 'category',
      data: keys.map((k) => EVENT_TYPE_LABEL[k]),
      axisLabel: { color: '#26221C', fontSize: 12 },
      axisLine: { lineStyle: { color: '#E5DCC7' } },
    },
    series: [
      {
        type: 'bar',
        barWidth: 18,
        data: keys.map((k) => bd[k] ?? 0),
        itemStyle: { color: '#2D6A4F', borderRadius: [0, 4, 4, 0] },
      },
    ],
  }
})

const communityChartOption = computed<EChartsCoreOption>(() => {
  const dist = data.value?.platform_metrics.community_device_distribution ?? {}
  const entries = Object.entries(dist)
  return {
    grid: { left: 38, right: 16, top: 16, bottom: 38 },
    tooltip: { trigger: 'axis', axisPointer: { type: 'shadow' } },
    xAxis: {
      type: 'category',
      data: entries.map(([name]) => name),
      axisLabel: { color: '#26221C', fontSize: 11, interval: 0 },
      axisLine: { lineStyle: { color: '#E5DCC7' } },
    },
    yAxis: {
      type: 'value',
      minInterval: 1,
      axisLabel: { color: '#6E6558', fontSize: 11 },
      splitLine: { lineStyle: { color: '#EFE8D8' } },
    },
    series: [
      {
        name: '接入设备',
        type: 'bar',
        barMaxWidth: 34,
        data: entries.map(([, cnt]) => cnt),
        itemStyle: { color: '#C2A373', borderRadius: [4, 4, 0, 0] },
      },
    ],
  }
})

let unsub: (() => void) | null = null

onMounted(async () => {
  await loadOverview()
  unsub = realtime.subscribe((msg) => {
    if (msg.type === 'ADMIN_THREAT_UPDATE' || msg.type === 'SCAN_COMPLETED' || msg.type === 'STATUS_UPDATE') {
      loadOverview()
    }
  })
})

onBeforeUnmount(() => {
  unsub?.()
})
</script>

<template>
  <div class="space-y-6">
    <div class="flex flex-wrap items-center justify-between gap-3">
      <p class="text-xs text-[#6E6558]">全社区脱敏反诈态势、两阶段降本漏斗与实时高危预警汇总</p>
      <button type="button" class="sg-btn-secondary inline-flex items-center gap-1.5 px-3 py-1.5 text-xs cursor-pointer" @click="loadOverview">
        <RefreshCw class="w-3.5 h-3.5" :class="loading ? 'animate-spin' : ''" />
        刷新
      </button>
    </div>

    <!-- Single Clean 5-KPI Row -->
    <section v-if="data" class="sg-card p-5 grid grid-cols-2 lg:grid-cols-5 gap-6">
      <div>
        <div class="text-xs text-[#968C7C]">注册用户</div>
        <div class="mt-1.5 text-2xl font-bold tabular-nums text-[#26221C]">{{ data.platform_metrics.total_users }}</div>
      </div>
      <div>
        <div class="text-xs text-[#968C7C]">接入 / 在线设备</div>
        <div class="mt-1.5 text-2xl font-bold tabular-nums text-[#26221C]">
          {{ data.platform_metrics.total_devices }}
          <span class="text-sm font-medium text-[#2D6A4F]">/ {{ data.platform_metrics.online_devices }}</span>
        </div>
      </div>
      <div>
        <div class="text-xs text-[#968C7C]">守护开启率</div>
        <div class="mt-1.5 text-2xl font-bold tabular-nums text-[#2D6A4F]">{{ guardRate }}%</div>
      </div>
      <div>
        <div class="text-xs text-[#968C7C]">今日拦截 / 极危</div>
        <div class="mt-1.5 text-2xl font-bold tabular-nums text-[#26221C]">
          {{ data.platform_metrics.today_events_total }}
          <span
            class="text-sm font-semibold"
            :class="data.platform_metrics.critical_events_today > 0 ? 'text-[#B91C1C]' : 'text-[#968C7C]'"
          >
            / {{ data.platform_metrics.critical_events_today }}
          </span>
        </div>
      </div>
      <div>
        <div class="text-xs text-[#968C7C]">样本 / 模型版本</div>
        <div class="mt-1.5 text-2xl font-bold tabular-nums text-[#26221C]">
          {{ data.platform_metrics.feature_sample_count }}
          <span class="text-sm font-normal text-[#968C7C]">/ {{ data.platform_metrics.registered_model_count }}</span>
        </div>
      </div>
    </section>

    <!-- 3 Charts -->
    <section v-if="data" class="grid grid-cols-1 lg:grid-cols-3 gap-5">
      <div class="sg-card p-5">
        <div class="flex items-center justify-between mb-1">
          <h2 class="text-sm font-bold text-[#26221C]">两阶段检测降本</h2>
          <span class="text-xs font-semibold text-[#2D6A4F] tabular-nums">
            省 {{ data.cost_funnel_metrics.effective_token_saved_percent }}% Token
          </span>
        </div>
        <p class="text-xs text-[#968C7C] mb-2 tabular-nums">
          激活：{{ data.cost_funnel_metrics.active_algorithm }} · 阈值 {{ data.cost_funnel_metrics.threshold_low }}/{{ data.cost_funnel_metrics.threshold_high }}
        </p>
        <EChartBox :option="costChartOption" height="230px" />
      </div>

      <div class="sg-card p-5">
        <h2 class="text-sm font-bold text-[#26221C] mb-1">动态异常行为分布</h2>
        <p class="text-xs text-[#968C7C] mb-2">弹窗、劫持、跳转与强启阻断统计</p>
        <EChartBox :option="eventChartOption" height="230px" />
      </div>

      <div class="sg-card p-5">
        <h2 class="text-sm font-bold text-[#26221C] mb-1">各社区设备分布</h2>
        <p class="text-xs text-[#968C7C] mb-2">多社区网格覆盖概览</p>
        <EChartBox :option="communityChartOption" height="230px" />
      </div>
    </section>

    <!-- Bottom 2 Columns -->
    <section v-if="data" class="grid grid-cols-1 lg:grid-cols-12 gap-5">
      <div class="lg:col-span-7 sg-card p-5">
        <div class="flex items-center justify-between mb-4">
          <h2 class="text-sm font-bold text-[#26221C]">社区高危应用 Top 10</h2>
          <button type="button" class="text-xs font-semibold text-[#2D6A4F] hover:underline cursor-pointer" @click="router.push('/admin/threats')">
            管理全部 →
          </button>
        </div>

        <div v-if="data.top_threats.length === 0" class="py-10 text-center text-xs text-[#968C7C]">暂无记录</div>
        <div v-else class="divide-y divide-[#EFE8D8]">
          <div
            v-for="t in data.top_threats"
            :key="t.id"
            class="py-3 flex items-center justify-between gap-3 hover:bg-[#FAF6EC] px-2 -mx-2 rounded-lg cursor-pointer"
            @click="router.push('/admin/threats')"
          >
            <div class="min-w-0">
              <div class="flex items-center gap-2">
                <span class="text-sm font-semibold text-[#26221C] truncate">{{ t.app_name }}</span>
                <RiskBadge :level="t.max_risk_level" :score="Math.round(t.avg_risk_score)" compact />
              </div>
              <div class="text-xs text-[#968C7C] font-mono truncate mt-0.5">{{ t.package_name }}</div>
            </div>
            <div class="text-right shrink-0">
              <div class="text-xs font-medium text-[#26221C] tabular-nums">{{ t.affected_device_count }} 台设备</div>
              <div class="text-[11px]" :class="t.community_verdict === 'CONFIRMED_ROGUE' ? 'text-[#B91C1C]' : 'text-[#968C7C]'">
                {{ VERDICT_LABEL[t.community_verdict] }}
              </div>
            </div>
          </div>
        </div>
      </div>

      <div class="lg:col-span-5 sg-card p-5">
        <h2 class="text-sm font-bold text-[#26221C] mb-4">实时高危告警流</h2>
        <div v-if="liveFeed.length === 0" class="py-10 text-center text-xs text-[#968C7C]">暂无近期高危告警</div>
        <div v-else class="divide-y divide-[#EFE8D8] max-h-[360px] overflow-y-auto">
          <div v-for="ev in liveFeed" :key="ev.id" class="py-3 space-y-1 text-xs">
            <div class="flex items-center justify-between gap-2">
              <div class="flex items-center gap-2 min-w-0">
                <RiskBadge :level="ev.risk_level" compact />
                <span class="font-semibold text-[#26221C] truncate">{{ ev.app_name || ev.package_name }}</span>
              </div>
              <span class="text-[11px] text-[#968C7C] tabular-nums shrink-0">{{ formatDateTime(ev.created_at) }}</span>
            </div>
            <div class="text-[#4F473C]">{{ ev.title }}</div>
          </div>
        </div>
      </div>
    </section>
  </div>
</template>
