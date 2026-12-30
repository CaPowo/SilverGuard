<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { Plus, Save, X } from 'lucide-vue-next'
import { adminApi } from '@/api/admin'
import { authApi } from '@/api/auth'
import { useToastStore } from '@/stores/toast'
import type { CommunityItem, DynamicSystemConfig } from '@/types/api'

const toast = useToastStore()
const cfg = ref<DynamicSystemConfig | null>(null)
const communities = ref<CommunityItem[]>([])
const saving = ref(false)

const newPopupKw = ref('')
const newSettingsKw = ref('')

const commCode = ref('')
const commName = ref('')
const commCity = ref('杭州市')
const commDistrict = ref('钱塘区')
const addingComm = ref(false)

async function loadAll() {
  const [cRes, commRes] = await Promise.all([adminApi.getConfigs(), authApi.getCommunities()])
  cfg.value = cRes
  communities.value = commRes.items
}

function addKeyword(target: 'popup' | 'settings') {
  if (!cfg.value) return
  const raw = (target === 'popup' ? newPopupKw.value : newSettingsKw.value).trim()
  if (!raw) return
  const arr = target === 'popup' ? cfg.value.popup_keywords : cfg.value.sensitive_settings_keywords
  if (!arr.includes(raw)) arr.push(raw)
  if (target === 'popup') newPopupKw.value = ''
  else newSettingsKw.value = ''
}

function removeKeyword(target: 'popup' | 'settings', word: string) {
  if (!cfg.value) return
  if (target === 'popup') cfg.value.popup_keywords = cfg.value.popup_keywords.filter((w) => w !== word)
  else cfg.value.sensitive_settings_keywords = cfg.value.sensitive_settings_keywords.filter((w) => w !== word)
}

async function saveConfigs() {
  if (!cfg.value) return
  if (cfg.value.ml_threshold_low >= cfg.value.ml_threshold_high) {
    toast.warning('阈值配置有误', '低阈值必须小于高阈值')
    return
  }
  saving.value = true
  try {
    cfg.value = await adminApi.updateConfigs({ ...cfg.value })
    toast.success('策略已更新并立即生效')
  } finally {
    saving.value = false
  }
}

async function addCommunity() {
  if (!commCode.value.trim() || !commName.value.trim()) {
    toast.warning('请填写社区编码和名称')
    return
  }
  addingComm.value = true
  try {
    await adminApi.createCommunity({
      code: commCode.value.trim(),
      name: commName.value.trim(),
      city: commCity.value.trim() || '杭州市',
      district: commDistrict.value.trim() || '钱塘区',
    })
    toast.success('社区已新增')
    commCode.value = ''
    commName.value = ''
    const res = await authApi.getCommunities()
    communities.value = res.items
  } finally {
    addingComm.value = false
  }
}

onMounted(loadAll)
</script>

<template>
  <div class="space-y-6">
    <div v-if="cfg" class="space-y-5">
      <div class="flex flex-wrap items-center justify-between gap-3">
        <p class="text-xs text-[#6E6558]">以下运行参数实时落库 PostgreSQL，保存后立即热生效</p>
        <button type="button" class="sg-btn-primary inline-flex items-center gap-1.5 px-4 py-2 text-xs cursor-pointer" :disabled="saving" @click="saveConfigs">
          <Save class="w-3.5 h-3.5" /> {{ saving ? '保存中...' : '保存配置' }}
        </button>
      </div>

      <section class="sg-card p-6 space-y-5">
        <h2 class="text-sm font-bold text-[#26221C]">双阈值与主动学习</h2>
        <div>
          <div class="flex justify-between text-xs text-[#6E6558] mb-1.5 tabular-nums">
            <span>安全直出 ≤ {{ cfg.ml_threshold_low }}</span>
            <span>灰区触发 LLM ({{ cfg.ml_threshold_low }} ~ {{ cfg.ml_threshold_high }})</span>
            <span class="text-[#B91C1C]">极危直出 ≥ {{ cfg.ml_threshold_high }}</span>
          </div>
          <div class="h-2.5 rounded-full overflow-hidden flex bg-[#EFE8D8]">
            <div class="bg-[#2D6A4F]" :style="{ width: `${cfg.ml_threshold_low}%` }" />
            <div class="bg-[#C2A373]" :style="{ width: `${Math.max(0, cfg.ml_threshold_high - cfg.ml_threshold_low)}%` }" />
            <div class="bg-[#B91C1C] flex-1" />
          </div>
        </div>

        <div class="grid grid-cols-2 lg:grid-cols-4 gap-4 text-xs">
          <div><label class="block text-[#6E6558] mb-1">低阈值 T_low</label><input v-model.number="cfg.ml_threshold_low" type="number" class="sg-input w-full tabular-nums" /></div>
          <div><label class="block text-[#6E6558] mb-1">高阈值 T_high</label><input v-model.number="cfg.ml_threshold_high" type="number" class="sg-input w-full tabular-nums" /></div>
          <div><label class="block text-[#6E6558] mb-1">回流恶意高分线</label><input v-model.number="cfg.auto_feedback_high_score" type="number" class="sg-input w-full tabular-nums" /></div>
          <div><label class="block text-[#6E6558] mb-1">回流良性低分线</label><input v-model.number="cfg.auto_feedback_low_score" type="number" class="sg-input w-full tabular-nums" /></div>
        </div>

        <div class="flex flex-wrap gap-6 pt-3 border-t border-[#ECE4D2] text-xs">
          <label class="inline-flex items-center gap-2 cursor-pointer"><input v-model="cfg.llm_enable_stage2" type="checkbox" class="accent-[#2D6A4F]" /> 启用阶段二 LLM 灰区复核</label>
          <label class="inline-flex items-center gap-2 cursor-pointer"><input v-model="cfg.llm_fallback_on_all_failed" type="checkbox" class="accent-[#2D6A4F]" /> 全通道不可用时启用兜底引擎</label>
        </div>
      </section>

      <section class="sg-card p-6 space-y-4">
        <div>
          <h2 class="text-sm font-bold text-[#26221C]">安装拦截与适老自动兜底</h2>
          <p class="text-xs text-[#6E6558] mt-0.5">默认采用「智能分级拦截」（仅自动取消高危/黑名单/诱饵或强跳拉起的侧载安装，不误拦官方正版）</p>
        </div>
        <div class="grid grid-cols-1 lg:grid-cols-3 gap-4 text-xs items-center">
          <label class="inline-flex items-center gap-2 cursor-pointer">
            <input v-model="cfg.block_sideload_install" type="checkbox" class="accent-[#2D6A4F]" />
            <span>严控模式：一刀切禁止所有未知侧载 APK 安装</span>
          </label>
          <label class="inline-flex items-center gap-2 cursor-pointer">
            <input v-model="cfg.auto_block_critical_apps" type="checkbox" class="accent-[#2D6A4F]" />
            <span>极危新装应用自动落黑锁死（无法打开）</span>
          </label>
          <div class="flex items-center gap-2">
            <label class="text-[#6E6558] shrink-0">长辈端默认倒计时(秒)</label>
            <input v-model.number="cfg.overlay_auto_action_seconds" type="number" min="3" max="30" class="sg-input w-24 tabular-nums" />
          </div>
        </div>
      </section>

      <section class="sg-card p-6 space-y-4">
        <h2 class="text-sm font-bold text-[#26221C]">时效与限流参数</h2>
        <div class="grid grid-cols-2 lg:grid-cols-3 gap-4 text-xs">
          <div><label class="block text-[#6E6558] mb-1">绑定码有效期(秒)</label><input v-model.number="cfg.bind_code_ttl_seconds" type="number" class="sg-input w-full" /></div>
          <div><label class="block text-[#6E6558] mb-1">心跳超时(秒)</label><input v-model.number="cfg.device_heartbeat_ttl_seconds" type="number" class="sg-input w-full" /></div>
          <div><label class="block text-[#6E6558] mb-1">告警防抖间隔(秒)</label><input v-model.number="cfg.event_rate_limit_seconds" type="number" class="sg-input w-full" /></div>
          <div><label class="block text-[#6E6558] mb-1">登录失败锁定次数</label><input v-model.number="cfg.login_max_attempts" type="number" class="sg-input w-full" /></div>
          <div><label class="block text-[#6E6558] mb-1">登录锁定时长(秒)</label><input v-model.number="cfg.login_lock_seconds" type="number" class="sg-input w-full" /></div>
          <div><label class="block text-[#6E6558] mb-1">绑定码每分钟上限</label><input v-model.number="cfg.bind_max_attempts_per_min" type="number" class="sg-input w-full" /></div>
        </div>
      </section>

      <section class="grid grid-cols-1 lg:grid-cols-2 gap-5">
        <div class="sg-card p-6">
          <h3 class="text-sm font-bold text-[#26221C] mb-3">诱导广告弹窗词库</h3>
          <div class="flex gap-2 mb-3">
            <input v-model="newPopupKw" class="sg-input flex-1 text-xs" placeholder="新增诱导词..." @keyup.enter="addKeyword('popup')" />
            <button type="button" class="sg-btn-secondary px-3 text-xs cursor-pointer" @click="addKeyword('popup')">添加</button>
          </div>
          <div class="flex flex-wrap gap-1.5">
            <span v-for="w in cfg.popup_keywords" :key="w" class="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg text-xs bg-[#F5EEDC] text-[#26221C]">
              {{ w }} <button type="button" class="text-[#968C7C] cursor-pointer" @click="removeKeyword('popup', w)"><X class="w-3 h-3" /></button>
            </span>
          </div>
        </div>

        <div class="sg-card p-6">
          <h3 class="text-sm font-bold text-[#26221C] mb-3">敏感系统设置词库</h3>
          <div class="flex gap-2 mb-3">
            <input v-model="newSettingsKw" class="sg-input flex-1 text-xs" placeholder="新增敏感词..." @keyup.enter="addKeyword('settings')" />
            <button type="button" class="sg-btn-secondary px-3 text-xs cursor-pointer" @click="addKeyword('settings')">添加</button>
          </div>
          <div class="flex flex-wrap gap-1.5">
            <span v-for="w in cfg.sensitive_settings_keywords" :key="w" class="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg text-xs bg-[#F5EEDC] text-[#26221C]">
              {{ w }} <button type="button" class="text-[#968C7C] cursor-pointer" @click="removeKeyword('settings', w)"><X class="w-3 h-3" /></button>
            </span>
          </div>
        </div>
      </section>
    </div>

    <section class="sg-card p-6 space-y-4">
      <h2 class="text-sm font-bold text-[#26221C]">合作社区管理</h2>
      <div class="grid grid-cols-1 sm:grid-cols-5 gap-2.5 text-xs">
        <input v-model="commCode" class="sg-input font-mono" placeholder="编码 HZ_QT_002" />
        <input v-model="commName" class="sg-input sm:col-span-2" placeholder="社区名称" />
        <div class="flex gap-2">
          <input v-model="commCity" class="sg-input w-1/2" placeholder="城市" />
          <input v-model="commDistrict" class="sg-input w-1/2" placeholder="区县" />
        </div>
        <button type="button" class="sg-btn-primary inline-flex items-center justify-center gap-1 px-3 py-2 cursor-pointer" :disabled="addingComm" @click="addCommunity">
          <Plus class="w-3.5 h-3.5" /> 新增社区
        </button>
      </div>

      <div class="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3">
        <div v-for="c in communities" :key="c.id" class="rounded-xl border border-[#ECE4D2] bg-[#FAF6EC] px-4 py-3 flex items-center justify-between">
          <div>
            <div class="text-sm font-semibold text-[#26221C]">{{ c.name }}</div>
            <div class="text-xs text-[#968C7C]">{{ c.city }} · {{ c.district }}</div>
          </div>
          <span class="font-mono text-xs text-[#6E6558]">{{ c.code }}</span>
        </div>
      </div>
    </section>
  </div>
</template>
