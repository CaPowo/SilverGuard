<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { ChevronDown, ChevronUp } from 'lucide-vue-next'
import { adminApi } from '@/api/admin'
import { authApi } from '@/api/auth'
import PaginationBar from '@/components/PaginationBar.vue'
import RiskBadge from '@/components/RiskBadge.vue'
import type {
  AdminAuditLogItem,
  CommunityItem,
  DeviceDetail,
  PaginationMeta,
  SecurityEventItem,
} from '@/types/api'
import { EVENT_TYPE_LABEL, formatDateTime, formatRelativeTime } from '@/utils/format'

const activeTab = ref<'logs' | 'devices' | 'events'>('logs')

const logs = ref<AdminAuditLogItem[]>([])
const logsPage = ref<PaginationMeta>({ page: 1, page_size: 15, total: 0, total_pages: 1 })
const actionFilter = ref('')
const expandedLogId = ref<number | null>(null)

const communities = ref<CommunityItem[]>([])
const deviceCommFilter = ref<string>('')
const devices = ref<DeviceDetail[]>([])
const devicesPage = ref<PaginationMeta>({ page: 1, page_size: 15, total: 0, total_pages: 1 })

const eventTypeFilter = ref('')
const eventRiskFilter = ref('')
const events = ref<SecurityEventItem[]>([])
const eventsPage = ref<PaginationMeta>({ page: 1, page_size: 15, total: 0, total_pages: 1 })

async function loadLogs(page = 1) {
  const res = await adminApi.listAuditLogs({ action: actionFilter.value.trim() || undefined, page, page_size: 15 })
  logs.value = res.items
  logsPage.value = res.pagination
}

async function loadDevices(page = 1) {
  const res = await adminApi.listDevices({
    community_id: deviceCommFilter.value ? Number(deviceCommFilter.value) : undefined,
    page,
    page_size: 15,
  })
  devices.value = res.items
  devicesPage.value = res.pagination
}

async function loadEvents(page = 1) {
  const res = await adminApi.listEvents({
    event_type: eventTypeFilter.value || undefined,
    risk_level: eventRiskFilter.value || undefined,
    page,
    page_size: 15,
  })
  events.value = res.items
  eventsPage.value = res.pagination
}

function switchTab(tab: 'logs' | 'devices' | 'events') {
  activeTab.value = tab
  if (tab === 'logs') loadLogs(1)
  else if (tab === 'devices') loadDevices(1)
  else loadEvents(1)
}

onMounted(async () => {
  const [cRes] = await Promise.all([authApi.getCommunities(), loadLogs(1)])
  communities.value = cRes.items
})
</script>

<template>
  <div class="sg-card p-6">
    <div class="flex items-center gap-6 border-b border-[#ECE4D2] pb-3 mb-5">
      <button
        type="button"
        class="text-sm font-semibold pb-3 -mb-[13px] border-b-2 transition-colors cursor-pointer"
        :class="activeTab === 'logs' ? 'border-[#2D6A4F] text-[#26221C]' : 'border-transparent text-[#968C7C] hover:text-[#26221C]'"
        @click="switchTab('logs')"
      >
        管理员操作审计
      </button>
      <button
        type="button"
        class="text-sm font-semibold pb-3 -mb-[13px] border-b-2 transition-colors cursor-pointer"
        :class="activeTab === 'devices' ? 'border-[#2D6A4F] text-[#26221C]' : 'border-transparent text-[#968C7C] hover:text-[#26221C]'"
        @click="switchTab('devices')"
      >
        全平台长辈设备
      </button>
      <button
        type="button"
        class="text-sm font-semibold pb-3 -mb-[13px] border-b-2 transition-colors cursor-pointer"
        :class="activeTab === 'events' ? 'border-[#2D6A4F] text-[#26221C]' : 'border-transparent text-[#968C7C] hover:text-[#26221C]'"
        @click="switchTab('events')"
      >
        全平台告警事件
      </button>
    </div>

    <!-- Tab 1 -->
    <div v-if="activeTab === 'logs'">
      <div class="flex items-center justify-end gap-2 mb-4">
        <input v-model="actionFilter" class="sg-input py-1.5 text-xs w-52" placeholder="按动作筛选如 UPDATE_CONFIG" @keyup.enter="loadLogs(1)" />
        <button type="button" class="sg-btn-secondary px-3 py-1.5 text-xs cursor-pointer" @click="loadLogs(1)">筛选</button>
      </div>
      <div class="divide-y divide-[#EFE8D8]">
        <div v-if="logs.length === 0" class="py-12 text-center text-xs text-[#968C7C]">暂无记录</div>
        <div v-for="log in logs" :key="log.id" class="py-3 text-xs">
          <div class="flex items-center justify-between gap-2 cursor-pointer" @click="expandedLogId = expandedLogId === log.id ? null : log.id">
            <div class="flex items-center gap-2.5">
              <span class="font-mono font-semibold text-[#2D6A4F]">{{ log.action }}</span>
              <span class="text-[#26221C]">{{ log.target_type }}</span>
              <span class="font-mono text-[#968C7C]">#{{ log.target_id }}</span>
            </div>
            <div class="flex items-center gap-2 text-[#968C7C] tabular-nums">
              <span>{{ formatDateTime(log.created_at) }}</span>
              <ChevronUp v-if="expandedLogId === log.id" class="w-4 h-4" />
              <ChevronDown v-else class="w-4 h-4" />
            </div>
          </div>
          <div v-if="expandedLogId === log.id" class="mt-3 grid grid-cols-1 md:grid-cols-2 gap-3">
            <pre class="p-3 rounded-xl bg-[#F7F1E3] text-[11px] overflow-x-auto text-[#4F473C]">{{ JSON.stringify(log.before_state, null, 2) }}</pre>
            <pre class="p-3 rounded-xl bg-[#F5EEDC] text-[11px] overflow-x-auto text-[#26221C]">{{ JSON.stringify(log.after_state, null, 2) }}</pre>
          </div>
        </div>
      </div>
      <PaginationBar :pagination="logsPage" @change="loadLogs" />
    </div>

    <!-- Tab 2 -->
    <div v-else-if="activeTab === 'devices'">
      <div class="flex justify-end mb-4">
        <select v-model="deviceCommFilter" class="sg-input py-1.5 text-xs" @change="loadDevices(1)">
          <option value="">全部社区</option>
          <option v-for="c in communities" :key="c.id" :value="String(c.id)">{{ c.name }}</option>
        </select>
      </div>
      <div class="divide-y divide-[#EFE8D8]">
        <div v-for="d in devices" :key="d.id" class="py-3.5 flex items-center justify-between gap-3 text-xs">
          <div>
            <div class="font-semibold text-sm text-[#26221C]">{{ d.elder_name }}</div>
            <div class="text-[#968C7C]">{{ d.device_model }} · {{ d.os_version || 'Android' }}</div>
          </div>
          <div class="flex items-center gap-5 tabular-nums">
            <span :class="d.online ? 'text-[#2D6A4F] font-medium' : 'text-[#968C7C]'">{{ d.online ? '在线' : '离线' }}</span>
            <span class="font-bold text-[#26221C]">{{ d.health_score }} 分</span>
            <span class="text-[#968C7C]">{{ formatRelativeTime(d.last_seen_at) }}</span>
          </div>
        </div>
      </div>
      <PaginationBar :pagination="devicesPage" @change="loadDevices" />
    </div>

    <!-- Tab 3 -->
    <div v-else>
      <div class="flex justify-end gap-2 mb-4">
        <select v-model="eventTypeFilter" class="sg-input py-1.5 text-xs" @change="loadEvents(1)">
          <option value="">全部行为</option>
          <option value="AD_POPUP">诱导广告弹窗</option>
          <option value="SETTINGS_HIJACK">敏感设置劫持</option>
          <option value="ILLEGAL_JUMP">高频非法跳转</option>
          <option value="BLOCKED_LAUNCH">已拉黑应用强启</option>
        </select>
        <select v-model="eventRiskFilter" class="sg-input py-1.5 text-xs" @change="loadEvents(1)">
          <option value="">全部级别</option>
          <option value="CRITICAL">极危</option>
          <option value="HIGH">高危</option>
          <option value="MEDIUM">中危</option>
        </select>
      </div>
      <div class="divide-y divide-[#EFE8D8]">
        <div v-for="e in events" :key="e.id" class="py-3.5 space-y-1 text-xs">
          <div class="flex items-center justify-between gap-2">
            <div class="flex items-center gap-2">
              <RiskBadge :level="e.risk_level" compact />
              <span class="text-[#6E6558]">{{ EVENT_TYPE_LABEL[e.event_type] || e.event_type }}</span>
              <span class="font-semibold text-[#26221C]">{{ e.app_name || e.package_name }}</span>
            </div>
            <span class="text-[#968C7C] tabular-nums">{{ formatDateTime(e.created_at) }}</span>
          </div>
          <div class="text-sm font-medium text-[#26221C]">{{ e.title }}</div>
          <div v-if="e.ai_analysis" class="text-[#6E6558]">{{ e.ai_analysis }}</div>
        </div>
      </div>
      <PaginationBar :pagination="eventsPage" @change="loadEvents" />
    </div>
  </div>
</template>
