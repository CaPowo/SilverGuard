<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import {
  Check,
  CheckCircle2,
  ChevronRight,
  Edit3,
  History,
  Megaphone,
  Plus,
  RefreshCw,
  ScanSearch,
  Smartphone,
  Trash2,
  X,
} from 'lucide-vue-next'
import { guardianApi } from '@/api/guardian'
import { useRealtimeStore } from '@/stores/realtime'
import { useToastStore } from '@/stores/toast'
import BindDeviceModal from '@/components/BindDeviceModal.vue'
import PaginationBar from '@/components/PaginationBar.vue'
import RiskBadge from '@/components/RiskBadge.vue'
import type {
  AppAuditItem,
  BindingLogItem,
  BoundDeviceSummary,
  DeviceOverviewData,
  PaginationMeta,
  SecurityEventItem,
} from '@/types/api'
import {
  CONTROL_STATUS_LABEL,
  EVENT_TYPE_LABEL,
  formatDateTime,
  formatRelativeTime,
  healthScoreTone,
} from '@/utils/format'

const toast = useToastStore()
const realtime = useRealtimeStore()

const devices = ref<BoundDeviceSummary[]>([])
const selectedDeviceId = ref<string>('')
const overview = ref<DeviceOverviewData | null>(null)
const loadingDevices = ref(false)
const loadingOverview = ref(false)

const activeTab = ref<'apps' | 'events' | 'voice'>('apps')
const appFilter = ref<'all' | 'risk' | 'blocked'>('all')

const showBindModal = ref(false)
const selectedApp = ref<AppAuditItem | null>(null)
const expandedEventId = ref<number | null>(null)
const showLogsDrawer = ref(false)
const bindingLogs = ref<BindingLogItem[]>([])
const bindingLogsPage = ref<PaginationMeta>({ page: 1, page_size: 15, total: 0, total_pages: 1 })
const loadingLogs = ref(false)

const editingLabel = ref(false)
const labelDraft = ref('')

const voiceMessage = ref('')
const sendingVoice = ref(false)
const sendingScan = ref(false)
const actionBusyKey = ref('')

const voicePresets = [
  '妈，领鸡蛋和领红包的弹窗软件是骗人的，千万别点允许权限！',
  '爸，刚才拦截了一个流氓广告软件，您先放下手机我一会儿给您打视频。',
  '千万不要在手机里输入银行卡号或短信验证码，马上退回桌面！',
]

const BIND_LOG_ACTION_LABEL: Record<string, string> = {
  CODE_ISSUED: '生成亲情绑定码',
  BOUND: '完成亲情绑定',
  UNBOUND: '解除设备绑定',
  LABEL_UPDATED: '修改设备备注',
  BIND_FAILED: '绑定验证未通过',
}

const currentBinding = computed(() => devices.value.find((d) => d.device_id === selectedDeviceId.value) || null)
const scoreStyle = computed(() => healthScoreTone(overview.value?.device.health_score ?? 100))
const unhandledEventCount = computed(() => overview.value?.events.filter((e) => !e.handled).length ?? 0)

const sortedFilteredApps = computed(() => {
  let list = [...(overview.value?.apps ?? [])].sort((a, b) => b.risk_score - a.risk_score)
  if (appFilter.value === 'risk') {
    list = list.filter((a) => a.risk_level !== 'SAFE')
  } else if (appFilter.value === 'blocked') {
    list = list.filter((a) => a.control_status === 'BLOCKED')
  }
  return list
})

const heroHeadline = computed(() => {
  if (!overview.value) return ''
  const highRisk = overview.value.stats.high_risk_count
  const unhandled = unhandledEventCount.value
  if (highRisk > 0 && unhandled > 0) {
    return `发现 ${highRisk} 款高危应用、${unhandled} 条异常提醒待确认，建议优先处理`
  }
  if (highRisk > 0) {
    return `发现 ${highRisk} 款高危应用，建议点开查看并远程拉黑`
  }
  if (unhandled > 0) {
    return `有 ${unhandled} 条近期异常拦截提醒待确认`
  }
  return '当前手机状态安稳，暂未发现高危应用或未处理异常'
})

async function fetchDevices(preferId?: string) {
  loadingDevices.value = true
  try {
    const res = await guardianApi.listDevices()
    devices.value = res.items
    if (devices.value.length === 0) {
      selectedDeviceId.value = ''
      overview.value = null
      selectedApp.value = null
      return
    }
    const targetId =
      preferId && devices.value.some((d) => d.device_id === preferId)
        ? preferId
        : devices.value.some((d) => d.device_id === selectedDeviceId.value)
        ? selectedDeviceId.value
        : devices.value[0].device_id
    selectedDeviceId.value = targetId
    await fetchOverview(targetId)
  } finally {
    loadingDevices.value = false
  }
}

async function fetchOverview(deviceId: string) {
  if (!deviceId) return
  loadingOverview.value = true
  try {
    overview.value = await guardianApi.getDeviceOverview(deviceId)
    if (selectedApp.value) {
      selectedApp.value =
        overview.value.apps.find((a) => a.package_name === selectedApp.value?.package_name) || null
    }
  } finally {
    loadingOverview.value = false
  }
}

async function selectDevice(deviceId: string) {
  if (deviceId === selectedDeviceId.value) return
  selectedDeviceId.value = deviceId
  editingLabel.value = false
  selectedApp.value = null
  appFilter.value = 'all'
  await fetchOverview(deviceId)
}

function startEditLabel() {
  if (!currentBinding.value) return
  labelDraft.value = currentBinding.value.relation_label
  editingLabel.value = true
}

async function saveLabel() {
  if (!selectedDeviceId.value || !labelDraft.value.trim()) return
  await guardianApi.updateBindingLabel(selectedDeviceId.value, labelDraft.value.trim())
  toast.success('备注已更新')
  editingLabel.value = false
  await fetchDevices(selectedDeviceId.value)
}

async function handleUnbind() {
  if (!currentBinding.value) return
  const ok = window.confirm(`确认解除与「${currentBinding.value.relation_label}」的绑定吗？`)
  if (!ok) return
  await guardianApi.unbindDevice(currentBinding.value.device_id)
  toast.info('已解除绑定')
  await fetchDevices()
}

async function openBindingLogs(page = 1) {
  if (!selectedDeviceId.value) return
  showLogsDrawer.value = true
  loadingLogs.value = true
  try {
    const res = await guardianApi.getBindingLogs(selectedDeviceId.value, page, 15)
    bindingLogs.value = res.items
    bindingLogsPage.value = res.pagination
  } finally {
    loadingLogs.value = false
  }
}

async function sendVoiceWarning(customText?: string) {
  if (!selectedDeviceId.value) return
  const text = (customText ?? voiceMessage.value).trim()
  if (!text) {
    toast.warning('请先输入或点选一条劝阻话术')
    return
  }
  sendingVoice.value = true
  try {
    const res = await guardianApi.sendCommand(selectedDeviceId.value, {
      command_type: 'VOICE_WARN',
      message: text,
    })
    toast.success(
      res.delivered_live ? '语音提醒已送达长辈手机' : '语音提醒已发送',
      res.delivered_live ? '长辈手机正在大字提示并播报' : '长辈手机联网后将立即弹出播报'
    )
    if (!customText) voiceMessage.value = ''
  } finally {
    sendingVoice.value = false
  }
}

async function sendRemoteScan() {
  if (!selectedDeviceId.value) return
  sendingScan.value = true
  try {
    const res = await guardianApi.sendCommand(selectedDeviceId.value, {
      command_type: 'TRIGGER_SCAN',
      message: '家人发起远程应用安全体检',
    })
    toast.success(res.delivered_live ? '已开始远程体检' : '体检任务已发送', '完成后列表会自动更新')
  } finally {
    sendingScan.value = false
  }
}

async function sendAppControl(app: AppAuditItem, type: 'BLOCK_APP' | 'TRUST_APP') {
  if (!selectedDeviceId.value) return
  actionBusyKey.value = `${type}:${app.package_name}`
  try {
    const res = await guardianApi.sendCommand(selectedDeviceId.value, {
      command_type: type,
      target_package: app.package_name,
      target_app_name: app.app_name,
      message:
        type === 'BLOCK_APP'
          ? `家人已为您拉黑风险应用「${app.app_name}」，打开时将自动拦截`
          : `家人已将「${app.app_name}」设为信任应用`,
    })
    toast.success(
      type === 'BLOCK_APP' ? `已拉黑「${app.app_name}」` : `已将「${app.app_name}」设为信任`,
      res.delivered_live ? '已同步至长辈手机生效' : '长辈手机联网后自动生效'
    )
    await fetchOverview(selectedDeviceId.value)
  } finally {
    actionBusyKey.value = ''
  }
}

async function markEventHandled(ev: SecurityEventItem) {
  actionBusyKey.value = `handle:${ev.id}`
  try {
    await guardianApi.handleEvent(ev.id)
    toast.success('已标记为已知晓')
    await fetchOverview(selectedDeviceId.value)
  } finally {
    actionBusyKey.value = ''
  }
}

async function removeUninstalledApp(app: AppAuditItem) {
  if (!selectedDeviceId.value) return
  const ok = window.confirm(`确认「${app.app_name}」已在长辈手机上卸载，并从体检列表中移除该记录吗？`)
  if (!ok) return
  actionBusyKey.value = `remove:${app.package_name}`
  try {
    await guardianApi.removeDeviceApp(selectedDeviceId.value, app.package_name)
    if (selectedApp.value?.package_name === app.package_name) {
      selectedApp.value = null
    }
    toast.success(`已移除「${app.app_name}」记录`)
    await fetchDevices(selectedDeviceId.value)
  } finally {
    actionBusyKey.value = ''
  }
}

let unsubscribeWs: (() => void) | null = null

onMounted(async () => {
  await fetchDevices()
  unsubscribeWs = realtime.subscribe((msg) => {
    if (
      msg.type === 'NEW_EVENT' ||
      msg.type === 'SCAN_COMPLETED' ||
      msg.type === 'STATUS_UPDATE' ||
      msg.type === 'COMMAND_ACKED'
    ) {
      if (!msg.device_id || msg.device_id === selectedDeviceId.value) {
        fetchOverview(selectedDeviceId.value)
      }
      fetchDevices(selectedDeviceId.value)
    }
  })
})

onBeforeUnmount(() => {
  unsubscribeWs?.()
})
</script>

<template>
  <!-- Empty State when no devices bound -->
  <section v-if="!loadingDevices && devices.length === 0" class="sg-card max-w-lg mx-auto my-12 p-10 text-center">
    <div class="w-14 h-14 mx-auto rounded-2xl bg-[#F5EEDC] text-[#2D6A4F] flex items-center justify-center">
      <Smartphone class="w-7 h-7" />
    </div>
    <h2 class="mt-4 text-lg font-bold text-[#26221C]">尚未绑定长辈手机</h2>
    <p class="mt-2 text-sm text-[#6E6558] leading-relaxed">
      打开长辈手机上的《银龄守护盾》App，获取 6 位绑定码，输入即可随时查看手机安全并远程保护。
    </p>
    <button
      type="button"
      class="mt-6 sg-btn-primary inline-flex items-center gap-2 px-5 py-2.5 text-sm cursor-pointer"
      @click="showBindModal = true"
    >
      <Plus class="w-4 h-4" />
      绑定长辈手机
    </button>
  </section>

  <!-- Clean 2-Column Layout: Main Focus Left + Device Switcher Right -->
  <div v-else class="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
    <!-- LEFT MAIN COLUMN (8/12 -> 9/12) -->
    <div v-if="overview" class="lg:col-span-8 xl:col-span-9 space-y-6 order-2 lg:order-1">
      <!-- 1. Single Unified Hero Status Card (Immediate Visual Focal Point) -->
      <section class="sg-card p-6">
        <div class="flex flex-wrap items-start justify-between gap-4">
          <div class="space-y-2">
            <div class="flex items-center gap-2.5">
              <h1 class="text-lg font-bold text-[#26221C]">{{ currentBinding?.relation_label }}</h1>
              <span class="inline-flex items-center gap-1.5 text-xs text-[#6E6558]">
                <span
                  class="w-1.5 h-1.5 rounded-full"
                  :class="overview.device.online ? 'bg-[#2D6A4F]' : 'bg-[#B5AC9C]'"
                />
                {{ overview.device.online ? '在线' : '暂未联网' }}
              </span>
            </div>

            <div class="flex items-baseline gap-3 pt-1">
              <span class="text-4xl font-bold tracking-tight tabular-nums" :class="scoreStyle.text">
                {{ overview.device.health_score }}
              </span>
              <span class="text-sm font-medium text-[#6E6558]">/ 100 · {{ scoreStyle.label }}</span>
            </div>

            <p
              class="text-sm leading-relaxed"
              :class="
                overview.stats.high_risk_count > 0 || unhandledEventCount > 0
                  ? 'text-[#B91C1C] font-medium'
                  : 'text-[#6E6558]'
              "
            >
              {{ heroHeadline }}
            </p>
          </div>

          <div class="flex items-center gap-2">
            <button
              type="button"
              class="sg-btn-primary inline-flex items-center gap-1.5 px-4 py-2 text-sm cursor-pointer"
              :disabled="sendingScan"
              @click="sendRemoteScan"
            >
              <ScanSearch class="w-4 h-4" />
              {{ sendingScan ? '体检中...' : '远程体检' }}
            </button>
          </div>
        </div>

        <!-- Quiet Inline Summary Strip (No loud colored icon boxes) -->
        <div class="mt-6 pt-4 border-t border-[#ECE4D2] grid grid-cols-2 sm:grid-cols-4 gap-4">
          <div>
            <div class="text-xs text-[#968C7C]">高危应用</div>
            <div
              class="mt-1 text-lg font-bold tabular-nums"
              :class="overview.stats.high_risk_count > 0 ? 'text-[#B91C1C]' : 'text-[#26221C]'"
            >
              {{ overview.stats.high_risk_count }}
              <span class="text-xs font-normal text-[#968C7C]">/ {{ overview.stats.total_apps }} 款</span>
            </div>
          </div>
          <div>
            <div class="text-xs text-[#968C7C]">已远程拉黑</div>
            <div class="mt-1 text-lg font-bold tabular-nums text-[#26221C]">
              {{ overview.stats.blocked_count }} <span class="text-xs font-normal text-[#968C7C]">款</span>
            </div>
          </div>
          <div>
            <div class="text-xs text-[#968C7C]">近 24 小时拦截</div>
            <div
              class="mt-1 text-lg font-bold tabular-nums"
              :class="unhandledEventCount > 0 ? 'text-[#B91C1C]' : 'text-[#26221C]'"
            >
              {{ overview.stats.today_event_count }} <span class="text-xs font-normal text-[#968C7C]">次</span>
            </div>
          </div>
          <div>
            <div class="text-xs text-[#968C7C]">实时防护</div>
            <div
              class="mt-1 text-lg font-bold"
              :class="overview.device.guard_enabled ? 'text-[#2D6A4F]' : 'text-[#B91C1C]'"
            >
              {{ overview.device.guard_enabled ? '守护中' : '未开启' }}
            </div>
          </div>
        </div>
      </section>

      <!-- 2. Clean Tabbed Main Content Card -->
      <section class="sg-card overflow-hidden">
        <!-- Calm Underline Tab Navigation -->
        <div class="px-6 pt-4 border-b border-[#ECE4D2] flex flex-wrap items-center justify-between gap-3">
          <div class="flex items-center gap-6">
            <button
              type="button"
              class="pb-3 text-sm font-semibold border-b-2 transition-colors cursor-pointer"
              :class="
                activeTab === 'apps'
                  ? 'border-[#2D6A4F] text-[#26221C]'
                  : 'border-transparent text-[#968C7C] hover:text-[#26221C]'
              "
              @click="activeTab = 'apps'"
            >
              应用安全体检
              <span class="ml-1 text-xs font-normal text-[#968C7C] tabular-nums">{{ overview.apps.length }}</span>
            </button>

            <button
              type="button"
              class="pb-3 text-sm font-semibold border-b-2 transition-colors inline-flex items-center gap-1.5 cursor-pointer"
              :class="
                activeTab === 'events'
                  ? 'border-[#2D6A4F] text-[#26221C]'
                  : 'border-transparent text-[#968C7C] hover:text-[#26221C]'
              "
              @click="activeTab = 'events'"
            >
              <span>异常拦截记录</span>
              <span
                v-if="unhandledEventCount > 0"
                class="px-1.5 py-0.5 rounded-full text-[11px] font-semibold bg-[#FBECEB] text-[#B91C1C] tabular-nums"
              >
                {{ unhandledEventCount }}
              </span>
              <span v-else class="text-xs font-normal text-[#968C7C] tabular-nums">{{ overview.events.length }}</span>
            </button>

            <button
              type="button"
              class="pb-3 text-sm font-semibold border-b-2 transition-colors cursor-pointer"
              :class="
                activeTab === 'voice'
                  ? 'border-[#2D6A4F] text-[#26221C]'
                  : 'border-transparent text-[#968C7C] hover:text-[#26221C]'
              "
              @click="activeTab = 'voice'"
            >
              发送语音劝阻
            </button>
          </div>

          <!-- Quiet Filter Pills (Only on Apps Tab) -->
          <div v-if="activeTab === 'apps'" class="pb-2.5 flex items-center gap-1.5">
            <button
              v-for="f in [
                { key: 'all' as const, label: '全部' },
                { key: 'risk' as const, label: '仅看风险' },
                { key: 'blocked' as const, label: '已拉黑' },
              ]"
              :key="f.key"
              type="button"
              class="px-2.5 py-1 rounded-lg text-xs font-medium transition-colors cursor-pointer"
              :class="
                appFilter === f.key
                  ? 'bg-[#26221C] text-[#FDFBF5]'
                  : 'text-[#6E6558] hover:bg-[#F5EEDC]'
              "
              @click="appFilter = f.key"
            >
              {{ f.label }}
            </button>
          </div>
        </div>

        <!-- TAB 1: Apps List -->
        <div v-if="activeTab === 'apps'">
          <div v-if="sortedFilteredApps.length === 0" class="py-14 text-center text-sm text-[#968C7C]">
            {{ overview.apps.length === 0 ? '暂未收到应用体检数据，点击上方「远程体检」开始检查。' : '当前分类下暂无应用' }}
          </div>

          <div v-else class="divide-y divide-[#EFE8D8]">
            <div
              v-for="app in sortedFilteredApps"
              :key="app.id"
              class="px-6 py-4 flex flex-col sm:flex-row sm:items-center justify-between gap-3 hover:bg-[#FAF6EC] transition-colors cursor-pointer"
              @click="selectedApp = app"
            >
              <div class="min-w-0 flex-1 space-y-1">
                <div class="flex flex-wrap items-center gap-2.5">
                  <span class="font-semibold text-sm text-[#26221C]">{{ app.app_name }}</span>
                  <span
                    v-if="app.control_status === 'TRUSTED'"
                    class="inline-flex items-center px-2 py-0.5 rounded-full text-[11px] font-semibold bg-[#E6F2EC] text-[#2D6A4F]"
                  >
                    已信任 · 已放行
                  </span>
                  <RiskBadge v-else :level="app.risk_level" :score="app.risk_score" compact />
                  <span
                    v-if="app.control_status === 'BLOCKED'"
                    class="text-xs font-medium text-[#B91C1C]"
                  >
                    · 已拉黑拦截
                  </span>
                  <span
                    v-else-if="app.control_status === 'TRUSTED'"
                    class="text-xs text-[#6E6558]"
                  >
                    · 已信任
                  </span>
                </div>
                <p class="text-xs text-[#6E6558] line-clamp-1">
                  {{ app.summary || (app.risk_level === 'SAFE' ? '权限与用途相符，暂未发现异常' : '存在越权或诱导风险，建议查看详情') }}
                </p>
                <div class="text-[11px] text-[#968C7C]">
                  {{ app.installer_source || '来源未知' }}
                  <span v-if="app.high_risk_perms.length > 0">
                    · 涉及 {{ app.high_risk_perms.slice(0, 3).join('、')
                    }}{{ app.high_risk_perms.length > 3 ? ` 等 ${app.high_risk_perms.length} 项权限` : '' }}
                  </span>
                </div>
              </div>

              <div class="flex items-center gap-2 shrink-0" @click.stop>
                <button
                  v-if="app.control_status !== 'BLOCKED' && app.risk_level !== 'SAFE'"
                  type="button"
                  class="px-3 py-1.5 rounded-lg text-xs font-semibold bg-[#FBECEB] text-[#B91C1C] hover:bg-[#F5D8D6] transition-colors cursor-pointer"
                  :disabled="actionBusyKey === `BLOCK_APP:${app.package_name}`"
                  @click="sendAppControl(app, 'BLOCK_APP')"
                >
                  远程拉黑
                </button>
                <button
                  v-else-if="app.control_status !== 'BLOCKED'"
                  type="button"
                  class="sg-btn-secondary px-3 py-1.5 text-xs cursor-pointer"
                  :disabled="actionBusyKey === `BLOCK_APP:${app.package_name}`"
                  @click="sendAppControl(app, 'BLOCK_APP')"
                >
                  拉黑
                </button>
                <button
                  v-if="app.control_status !== 'TRUSTED'"
                  type="button"
                  class="sg-btn-secondary px-3 py-1.5 text-xs cursor-pointer"
                  :disabled="actionBusyKey === `TRUST_APP:${app.package_name}`"
                  @click="sendAppControl(app, 'TRUST_APP')"
                >
                  信任
                </button>
                <ChevronRight class="w-4 h-4 text-[#B5AC9C] hidden sm:block" />
              </div>
            </div>
          </div>
        </div>

        <!-- TAB 2: Security Events List -->
        <div v-else-if="activeTab === 'events'">
          <div v-if="overview.events.length === 0" class="py-14 text-center">
            <CheckCircle2 class="w-9 h-9 mx-auto text-[#2D6A4F]/55" />
            <p class="mt-2 text-sm text-[#6E6558]">近期未发现流氓弹窗或异常跳转</p>
          </div>

          <div v-else class="divide-y divide-[#EFE8D8]">
            <article
              v-for="ev in overview.events"
              :key="ev.id"
              class="px-6 py-4 transition-colors"
              :class="ev.handled ? 'opacity-75' : 'border-l-[3px] border-l-[#B91C1C]'"
            >
              <div class="flex flex-wrap items-start justify-between gap-3">
                <div class="space-y-1 min-w-0 flex-1">
                  <div class="flex flex-wrap items-center gap-2">
                    <RiskBadge :level="ev.risk_level" compact />
                    <span class="text-xs text-[#6E6558]">{{ EVENT_TYPE_LABEL[ev.event_type] || ev.event_type }}</span>
                    <span class="text-xs text-[#968C7C]">·</span>
                    <span class="text-xs font-medium text-[#26221C]">{{ ev.app_name || ev.package_name }}</span>
                    <span v-if="ev.handled" class="text-xs text-[#2D6A4F] inline-flex items-center gap-0.5">
                      <Check class="w-3 h-3" /> 已处理
                    </span>
                  </div>
                  <div class="text-sm font-semibold text-[#26221C]">{{ ev.title }}</div>
                  <div class="text-xs text-[#968C7C] tabular-nums">{{ formatDateTime(ev.created_at) }}</div>
                </div>

                <div class="flex items-center gap-2 shrink-0">
                  <button
                    type="button"
                    class="sg-btn-secondary px-3 py-1.5 text-xs cursor-pointer"
                    @click="expandedEventId = expandedEventId === ev.id ? null : ev.id"
                  >
                    {{ expandedEventId === ev.id ? '收起' : '详情' }}
                  </button>
                  <button
                    v-if="!ev.handled"
                    type="button"
                    class="sg-btn-primary px-3 py-1.5 text-xs cursor-pointer"
                    :disabled="actionBusyKey === `handle:${ev.id}`"
                    @click="markEventHandled(ev)"
                  >
                    标记已知晓
                  </button>
                </div>
              </div>

              <div v-if="expandedEventId === ev.id" class="mt-3 pt-3 border-t border-[#EFE8D8] space-y-2 text-xs text-[#4F473C]">
                <div v-if="ev.captured_text">
                  <span class="text-[#968C7C]">拦截页面文案：</span>{{ ev.captured_text }}
                </div>
                <div v-if="ev.jump_chain">
                  <span class="text-[#968C7C]">跳转路径：</span>{{ ev.jump_chain }}
                </div>
                <div v-if="ev.ai_analysis">
                  <span class="text-[#968C7C]">风险说明：</span>{{ ev.ai_analysis }}
                </div>
                <div class="pt-1">
                  <button
                    type="button"
                    class="inline-flex items-center gap-1.5 text-xs font-semibold text-[#2D6A4F] hover:underline cursor-pointer"
                    @click="
                      sendVoiceWarning(
                        ev.elder_speech ||
                          `提醒您，刚才「${ev.app_name || '不明软件'}」出现异常弹窗，千万不要点允许或下载！`
                      )
                    "
                  >
                    <Megaphone class="w-3.5 h-3.5" />
                    一键发送这条劝阻语音给长辈 →
                  </button>
                </div>
              </div>
            </article>
          </div>
        </div>

        <!-- TAB 3: Voice Warning Composer -->
        <div v-else class="p-6 space-y-5">
          <div>
            <div class="text-xs font-medium text-[#6E6558] mb-2.5">点选常用劝阻话术</div>
            <div class="space-y-2">
              <button
                v-for="preset in voicePresets"
                :key="preset"
                type="button"
                class="w-full text-left px-4 py-3 rounded-xl bg-[#F7F1E3] border border-[#E5DCC7] hover:border-[#2D6A4F] text-sm text-[#26221C] transition-colors cursor-pointer"
                @click="voiceMessage = preset"
              >
                “{{ preset }}”
              </button>
            </div>
          </div>

          <div>
            <label class="block text-xs font-medium text-[#6E6558] mb-2">播报内容（长辈手机将全屏大字提示并高音量朗读）</label>
            <textarea
              v-model="voiceMessage"
              rows="4"
              placeholder="输入要提醒长辈的话..."
              class="sg-input w-full resize-none"
            />
          </div>

          <div class="flex justify-end">
            <button
              type="button"
              class="sg-btn-primary inline-flex items-center gap-2 px-5 py-2.5 text-sm cursor-pointer"
              :disabled="sendingVoice"
              @click="sendVoiceWarning()"
            >
              <Megaphone class="w-4 h-4" />
              {{ sendingVoice ? '发送中...' : '立即发送语音提醒' }}
            </button>
          </div>
        </div>
      </section>
    </div>

    <!-- RIGHT SIDEBAR COLUMN (Device List on Right as Requested!) -->
    <aside class="lg:col-span-4 xl:col-span-3 space-y-4 order-1 lg:order-2 lg:sticky lg:top-20">
      <!-- Card 1: Bound Family Devices -->
      <section class="sg-card p-4">
        <div class="flex items-center justify-between mb-3 px-1">
          <h2 class="text-xs font-semibold text-[#6E6558]">我的家人设备</h2>
          <button
            type="button"
            title="刷新"
            class="p-1 rounded-lg text-[#968C7C] hover:text-[#26221C] hover:bg-[#F5EEDC] cursor-pointer"
            @click="fetchDevices(selectedDeviceId)"
          >
            <RefreshCw class="w-3.5 h-3.5" :class="loadingDevices || loadingOverview ? 'animate-spin' : ''" />
          </button>
        </div>

        <div class="space-y-1.5">
          <button
            v-for="dev in devices"
            :key="dev.device_id"
            type="button"
            class="w-full px-3.5 py-3 rounded-xl text-left border transition-all flex items-center justify-between gap-2 cursor-pointer"
            :class="
              dev.device_id === selectedDeviceId
                ? 'bg-[#F5EEDC] border-[#2D6A4F]/45'
                : 'bg-transparent border-transparent hover:bg-[#F7F1E3]'
            "
            @click="selectDevice(dev.device_id)"
          >
            <div class="min-w-0">
              <div class="flex items-center gap-2">
                <span
                  class="w-2 h-2 rounded-full shrink-0"
                  :class="dev.elder_online ? 'bg-[#2D6A4F]' : 'bg-[#C4BBA9]'"
                />
                <span class="text-sm font-semibold text-[#26221C] truncate">{{ dev.relation_label }}</span>
              </div>
              <div class="text-xs text-[#968C7C] mt-0.5 pl-4 truncate">{{ dev.elder_name }}</div>
            </div>

            <div class="text-right shrink-0">
              <div
                class="text-sm font-bold tabular-nums"
                :class="dev.health_score < 60 ? 'text-[#B91C1C]' : 'text-[#26221C]'"
              >
                {{ dev.health_score }}
              </div>
              <div v-if="dev.high_risk_count > 0" class="text-[11px] text-[#B91C1C] tabular-nums">
                {{ dev.high_risk_count }} 项高危
              </div>
              <div v-else class="text-[11px] text-[#968C7C]">安稳</div>
            </div>
          </button>
        </div>

        <button
          type="button"
          class="mt-3 w-full sg-btn-secondary inline-flex items-center justify-center gap-1.5 py-2 text-xs cursor-pointer"
          @click="showBindModal = true"
        >
          <Plus class="w-3.5 h-3.5 text-[#2D6A4F]" />
          绑定长辈手机
        </button>
      </section>

      <!-- Card 2: Current Device Details & Quiet Actions -->
      <section v-if="currentBinding && overview" class="sg-card p-4 space-y-3.5">
        <div class="text-xs font-semibold text-[#6E6558] px-1">当前设备信息</div>

        <div class="space-y-2 text-xs px-1">
          <div class="flex items-center justify-between gap-2">
            <span class="text-[#968C7C]">长辈称呼</span>
            <span class="text-[#26221C] font-medium">{{ overview.device.elder_name }}</span>
          </div>
          <div class="flex items-center justify-between gap-2">
            <span class="text-[#968C7C]">手机型号</span>
            <span class="text-[#26221C] font-medium truncate">{{ overview.device.device_model }}</span>
          </div>
          <div class="flex items-center justify-between gap-2">
            <span class="text-[#968C7C]">系统版本</span>
            <span class="text-[#6E6558]">{{ overview.device.os_version || 'Android' }}</span>
          </div>
          <div class="flex items-center justify-between gap-2">
            <span class="text-[#968C7C]">最近同步</span>
            <span class="text-[#6E6558] tabular-nums">{{ formatRelativeTime(overview.device.last_seen_at) }}</span>
          </div>
        </div>

        <!-- Inline Rename -->
        <div v-if="editingLabel" class="pt-3 border-t border-[#ECE4D2] space-y-2">
          <input v-model="labelDraft" type="text" maxlength="64" class="sg-input w-full text-xs py-1.5" @keyup.enter="saveLabel" />
          <div class="flex justify-end gap-1.5">
            <button type="button" class="sg-btn-secondary px-2.5 py-1 text-xs cursor-pointer" @click="editingLabel = false">
              取消
            </button>
            <button type="button" class="sg-btn-primary px-3 py-1 text-xs cursor-pointer" @click="saveLabel">
              保存
            </button>
          </div>
        </div>

        <!-- Quiet Text Actions -->
        <div v-else class="pt-3 border-t border-[#ECE4D2] flex flex-wrap items-center gap-x-4 gap-y-2 px-1 text-xs text-[#6E6558]">
          <button type="button" class="inline-flex items-center gap-1 hover:text-[#26221C] cursor-pointer" @click="startEditLabel">
            <Edit3 class="w-3.5 h-3.5" />
            改备注
          </button>
          <button type="button" class="inline-flex items-center gap-1 hover:text-[#26221C] cursor-pointer" @click="openBindingLogs(1)">
            <History class="w-3.5 h-3.5" />
            绑定记录
          </button>
          <button type="button" class="inline-flex items-center gap-1 hover:text-[#B91C1C] cursor-pointer" @click="handleUnbind">
            <Trash2 class="w-3.5 h-3.5" />
            解绑
          </button>
        </div>
      </section>
    </aside>
  </div>

  <!-- Calm Slide-Over App Detail Drawer -->
  <Teleport to="body">
    <div
      v-if="selectedApp"
      class="fixed inset-0 z-50 flex justify-end bg-[#26221C]/35"
      @click.self="selectedApp = null"
    >
      <div class="w-full max-w-md h-full bg-[#FDFBF5] border-l border-[#E5DCC7] flex flex-col">
        <div class="px-6 py-5 border-b border-[#ECE4D2] flex items-start justify-between gap-3">
          <div>
            <div class="flex flex-wrap items-center gap-2.5">
              <h3 class="text-base font-bold text-[#26221C]">{{ selectedApp.app_name }}</h3>
              <span
                v-if="selectedApp.control_status === 'TRUSTED'"
                class="inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-semibold bg-[#E6F2EC] text-[#2D6A4F]"
              >
                已信任 · 长辈端已放行
              </span>
              <RiskBadge v-else :level="selectedApp.risk_level" :score="selectedApp.risk_score" />
            </div>
            <p class="text-xs text-[#968C7C] mt-1">
              {{ selectedApp.installer_source || '来源未知' }}
              <span v-if="selectedApp.version_name"> · 版本 {{ selectedApp.version_name }}</span>
            </p>
          </div>
          <button type="button" class="text-[#968C7C] hover:text-[#26221C] cursor-pointer" @click="selectedApp = null">
            <X class="w-5 h-5" />
          </button>
        </div>

        <div class="flex-1 overflow-y-auto p-6 space-y-6 text-sm">
          <div class="space-y-2">
            <div class="text-xs font-semibold text-[#968C7C]">体检结论与建议</div>
            <p class="font-semibold text-[#26221C] leading-relaxed">
              {{ selectedApp.summary || '暂未发现明显风险' }}
            </p>
            <p v-if="selectedApp.mismatch_reason" class="text-xs text-[#6E6558] leading-relaxed">
              {{ selectedApp.mismatch_reason }}
            </p>
            <p v-if="selectedApp.child_advice" class="text-xs text-[#2D6A4F] leading-relaxed pt-1">
              建议：{{ selectedApp.child_advice }}
            </p>
          </div>

          <div class="space-y-2 pt-4 border-t border-[#EFE8D8]">
            <div class="text-xs font-semibold text-[#968C7C]">索要的敏感权限与异常行为</div>
            <div class="flex flex-wrap gap-1.5">
              <span
                v-if="selectedApp.is_sideloaded"
                class="px-2.5 py-1 rounded-lg text-xs bg-[#FBECEB] text-[#B91C1C]"
              >
                非官方应用商店安装
              </span>
              <span
                v-for="p in selectedApp.high_risk_perms"
                :key="p"
                class="px-2.5 py-1 rounded-lg text-xs bg-[#F5EEDC] text-[#26221C]"
              >
                {{ p }}
              </span>
              <span
                v-for="b in selectedApp.sensitive_behaviors"
                :key="b"
                class="px-2.5 py-1 rounded-lg text-xs bg-[#F5EEDC] text-[#26221C]"
              >
                {{ b }}
              </span>
              <span
                v-if="!selectedApp.is_sideloaded && selectedApp.high_risk_perms.length === 0 && selectedApp.sensitive_behaviors.length === 0"
                class="text-xs text-[#6E6558]"
              >
                未发现异常越权
              </span>
            </div>
          </div>

          <div v-if="selectedApp.elder_speech" class="space-y-2 pt-4 border-t border-[#EFE8D8]">
            <div class="text-xs font-semibold text-[#968C7C]">建议播报给长辈的提醒</div>
            <div class="p-3.5 rounded-xl bg-[#F7F1E3] text-xs text-[#26221C] leading-relaxed">
              “{{ selectedApp.elder_speech }}”
            </div>
          </div>
        </div>

        <div class="px-6 py-4 border-t border-[#ECE4D2] bg-[#FAF6EC] space-y-2.5">
          <div class="flex items-center justify-between gap-2">
            <button
              type="button"
              class="sg-btn-secondary px-3.5 py-2 text-xs cursor-pointer"
              @click="
                sendVoiceWarning(
                  selectedApp.elder_speech || `提醒您，「${selectedApp.app_name}」存在风险，请勿打开或授权！`
                )
              "
            >
              发语音提醒
            </button>
            <div class="flex items-center gap-2">
              <button
                type="button"
                class="sg-btn-secondary px-3.5 py-2 text-xs cursor-pointer"
                @click="sendAppControl(selectedApp, 'TRUST_APP')"
              >
                设为信任
              </button>
              <button
                type="button"
                class="px-4 py-2 rounded-xl text-xs font-semibold bg-[#B91C1C] text-[#FDFBF5] hover:bg-[#991B1B] cursor-pointer"
                @click="sendAppControl(selectedApp, 'BLOCK_APP')"
              >
                远程拉黑
              </button>
            </div>
          </div>
          <div class="flex justify-end">
            <button
              type="button"
              class="inline-flex items-center gap-1 text-xs text-[#968C7C] hover:text-[#B91C1C] transition-colors cursor-pointer"
              :disabled="actionBusyKey === `remove:${selectedApp.package_name}`"
              @click="removeUninstalledApp(selectedApp)"
            >
              <Trash2 class="w-3.5 h-3.5" />
              已在手机卸载？清除此条记录
            </button>
          </div>
        </div>
      </div>
    </div>
  </Teleport>

  <!-- Binding Logs Drawer -->
  <Teleport to="body">
    <div v-if="showLogsDrawer" class="fixed inset-0 z-50 flex justify-end bg-[#26221C]/35" @click.self="showLogsDrawer = false">
      <div class="w-full max-w-md h-full bg-[#FDFBF5] border-l border-[#E5DCC7] flex flex-col">
        <div class="px-6 py-4 border-b border-[#ECE4D2] flex items-center justify-between">
          <h3 class="text-sm font-bold text-[#26221C]">亲情绑定记录</h3>
          <button type="button" class="text-[#968C7C] hover:text-[#26221C] cursor-pointer" @click="showLogsDrawer = false">
            <X class="w-5 h-5" />
          </button>
        </div>
        <div class="flex-1 overflow-y-auto p-6 space-y-3">
          <div v-if="loadingLogs" class="text-xs text-[#968C7C] py-8 text-center">加载中...</div>
          <div v-else-if="bindingLogs.length === 0" class="text-xs text-[#968C7C] py-8 text-center">暂无记录</div>
          <div v-for="log in bindingLogs" :key="log.id" class="pb-3 border-b border-[#EFE8D8] text-xs">
            <div class="flex items-center justify-between">
              <span class="font-semibold text-[#26221C]">{{ BIND_LOG_ACTION_LABEL[log.action] || log.action }}</span>
              <span class="text-[#968C7C] tabular-nums">{{ formatDateTime(log.created_at) }}</span>
            </div>
            <p class="mt-1 text-[#6E6558]">{{ log.detail }}</p>
            <div v-if="log.code_masked" class="mt-0.5 text-[11px] text-[#968C7C]">绑定码：{{ log.code_masked }}</div>
          </div>
          <PaginationBar :pagination="bindingLogsPage" @change="openBindingLogs" />
        </div>
      </div>
    </div>
  </Teleport>

  <BindDeviceModal :open="showBindModal" @close="showBindModal = false" @bound="fetchDevices" />
</template>
