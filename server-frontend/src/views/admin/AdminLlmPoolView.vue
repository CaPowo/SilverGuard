<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { Activity, Edit3, Plus, Power, RefreshCw, RotateCcw, Trash2, X } from 'lucide-vue-next'
import { adminApi, type LlmProviderCreatePayload } from '@/api/admin'
import { useToastStore } from '@/stores/toast'
import type { LlmProviderItem, LlmTestResultData } from '@/types/api'
import { formatDateTime } from '@/utils/format'

const toast = useToastStore()
const providers = ref<LlmProviderItem[]>([])
const loading = ref(false)
const testResults = ref<Record<number, LlmTestResultData>>({})
const testingId = ref<number | null>(null)

const modalOpen = ref(false)
const editingId = ref<number | null>(null)
const form = ref<LlmProviderCreatePayload>({
  name: '',
  provider_type: 'openai_compatible',
  base_url: 'https://api.deepseek.com/v1',
  model_name: 'deepseek-chat',
  api_key: '',
  priority: 10,
  timeout_seconds: 18,
  daily_token_limit: 500000,
  is_enabled: true,
})
const saving = ref(false)

async function loadProviders() {
  loading.value = true
  try {
    const res = await adminApi.listLlmProviders()
    providers.value = res.items
  } finally {
    loading.value = false
  }
}

function openCreate() {
  editingId.value = null
  form.value = {
    name: '',
    provider_type: 'openai_compatible',
    base_url: 'https://api.deepseek.com/v1',
    model_name: 'deepseek-chat',
    api_key: '',
    priority: (providers.value.length + 1) * 10,
    timeout_seconds: 18,
    daily_token_limit: 500000,
    is_enabled: true,
  }
  modalOpen.value = true
}

function openEdit(p: LlmProviderItem) {
  editingId.value = p.id
  form.value = {
    name: p.name,
    provider_type: p.provider_type,
    base_url: p.base_url,
    model_name: p.model_name,
    api_key: '',
    priority: p.priority,
    timeout_seconds: p.timeout_seconds,
    daily_token_limit: p.daily_token_limit,
    is_enabled: p.is_enabled,
  }
  modalOpen.value = true
}

async function saveProvider() {
  if (!form.value.name.trim() || !form.value.base_url.trim() || !form.value.model_name.trim()) {
    toast.warning('请完整填写供应商信息')
    return
  }
  saving.value = true
  try {
    if (editingId.value === null) {
      await adminApi.createLlmProvider({ ...form.value })
      toast.success('已新增大模型通道')
    } else {
      const payload = { ...form.value } as Partial<LlmProviderCreatePayload>
      if (!payload.api_key) delete payload.api_key
      await adminApi.updateLlmProvider(editingId.value, payload)
      toast.success('配置已更新')
    }
    modalOpen.value = false
    await loadProviders()
  } finally {
    saving.value = false
  }
}

async function toggleEnabled(p: LlmProviderItem) {
  await adminApi.updateLlmProvider(p.id, { is_enabled: !p.is_enabled })
  await loadProviders()
}

async function testConnectivity(p: LlmProviderItem) {
  testingId.value = p.id
  try {
    const res = await adminApi.testLlmProvider(p.id)
    testResults.value[p.id] = res
    if (res.reachable) toast.success(`「${p.name}」连通正常`, `延迟 ${res.latency_ms ?? 0} ms`)
    else toast.warning(`「${p.name}」探测失败`, res.error || '')
  } finally {
    testingId.value = null
  }
}

async function resetCooldown(p: LlmProviderItem) {
  await adminApi.resetLlmProviderCooldown(p.id)
  toast.success('已解除熔断冷却')
  await loadProviders()
}

async function removeProvider(p: LlmProviderItem) {
  if (!window.confirm(`确认删除「${p.name}」？`)) return
  await adminApi.deleteLlmProvider(p.id)
  await loadProviders()
}

function quotaPercent(p: LlmProviderItem): number {
  if (!p.daily_token_limit || p.daily_token_limit <= 0) return 0
  return Math.min(100, Math.round((p.daily_tokens_used / p.daily_token_limit) * 100))
}

onMounted(loadProviders)
</script>

<template>
  <div class="space-y-5">
    <div class="flex flex-wrap items-center justify-between gap-3">
      <p class="text-xs text-[#6E6558]">按优先级调度外部大模型通道，单通道限流/欠费自动熔断切换，密钥加密存储</p>
      <div class="flex items-center gap-2">
        <button type="button" class="sg-btn-secondary inline-flex items-center gap-1.5 px-3 py-1.5 text-xs cursor-pointer" @click="loadProviders">
          <RefreshCw class="w-3.5 h-3.5" :class="loading ? 'animate-spin' : ''" /> 刷新
        </button>
        <button type="button" class="sg-btn-primary inline-flex items-center gap-1.5 px-4 py-1.5 text-xs cursor-pointer" @click="openCreate">
          <Plus class="w-3.5 h-3.5" /> 新增供应商
        </button>
      </div>
    </div>

    <section v-if="!loading && providers.length === 0" class="sg-card p-12 text-center">
      <h3 class="text-sm font-bold text-[#26221C]">尚未配置外部 LLM 供应商</h3>
      <p class="mt-1.5 max-w-md mx-auto text-xs text-[#6E6558]">
        当前阶段二灰区会自动降级使用内置兜底引擎。可随时添加 DeepSeek、通义千问、Kimi 或本地 Ollama。
      </p>
      <button type="button" class="mt-5 sg-btn-primary px-4 py-2 text-xs cursor-pointer" @click="openCreate">添加首个通道</button>
    </section>

    <section v-else class="grid grid-cols-1 xl:grid-cols-2 gap-4">
      <article v-for="p in providers" :key="p.id" class="sg-card p-5 flex flex-col justify-between gap-4">
        <div class="space-y-3">
          <div class="flex items-start justify-between gap-2">
            <div>
              <div class="flex items-center gap-2">
                <span class="text-xs font-mono text-[#968C7C]">P{{ p.priority }}</span>
                <span class="font-bold text-sm text-[#26221C]">{{ p.name }}</span>
              </div>
              <div class="text-xs font-mono text-[#6E6558] mt-0.5">{{ p.model_name }} · {{ p.base_url }}</div>
            </div>

            <span
              class="text-xs font-semibold shrink-0"
              :class="!p.is_enabled ? 'text-[#968C7C]' : p.in_cooldown ? 'text-[#B91C1C]' : 'text-[#2D6A4F]'"
            >
              {{ !p.is_enabled ? '已停用' : p.in_cooldown ? '熔断冷却中' : '可用' }}
            </span>
          </div>

          <div class="flex flex-wrap gap-4 text-xs text-[#6E6558] tabular-nums">
            <span>Key: <code class="font-mono">{{ p.api_key_masked || '无' }}</code></span>
            <span>今日调用 {{ p.daily_calls_count }} 次</span>
            <span>超时 {{ p.timeout_seconds }}s</span>
          </div>

          <div>
            <div class="flex justify-between text-[11px] text-[#968C7C] tabular-nums mb-1">
              <span>今日 Token 用量</span>
              <span>{{ p.daily_tokens_used.toLocaleString() }} / {{ p.daily_token_limit ? p.daily_token_limit.toLocaleString() : '不限' }}</span>
            </div>
            <div class="h-1.5 rounded-full bg-[#EFE8D8] overflow-hidden">
              <div
                class="h-full rounded-full"
                :style="{ width: `${p.daily_token_limit ? quotaPercent(p) : 6}%`, backgroundColor: quotaPercent(p) >= 90 ? '#B91C1C' : '#2D6A4F' }"
              />
            </div>
          </div>

          <div v-if="p.in_cooldown || p.last_error" class="rounded-lg bg-[#FBECEB] px-3 py-2 text-xs text-[#B91C1C]">
            <div v-if="p.in_cooldown">冷却截止：{{ formatDateTime(p.cooldown_until) }}</div>
            <div v-if="p.last_error" class="truncate">{{ p.last_error }}</div>
          </div>

          <div v-if="testResults[p.id]" class="text-xs" :class="testResults[p.id].reachable ? 'text-[#2D6A4F]' : 'text-[#B91C1C]'">
            {{ testResults[p.id].reachable ? `连通正常 · ${testResults[p.id].latency_ms} ms` : `探测失败：${testResults[p.id].error}` }}
          </div>
        </div>

        <div class="pt-3 border-t border-[#EFE8D8] flex flex-wrap items-center justify-between gap-2 text-xs">
          <div class="flex items-center gap-2">
            <button type="button" class="sg-btn-secondary inline-flex items-center gap-1 px-2.5 py-1 cursor-pointer" :disabled="testingId === p.id" @click="testConnectivity(p)">
              <Activity class="w-3.5 h-3.5" /> {{ testingId === p.id ? '探测中...' : '测试连通' }}
            </button>
            <button v-if="p.in_cooldown" type="button" class="sg-btn-secondary inline-flex items-center gap-1 px-2.5 py-1 cursor-pointer" @click="resetCooldown(p)">
              <RotateCcw class="w-3.5 h-3.5" /> 解除熔断
            </button>
          </div>
          <div class="flex items-center gap-1.5">
            <button type="button" class="sg-btn-secondary px-2.5 py-1 cursor-pointer" @click="toggleEnabled(p)">
              <Power class="w-3 h-3 inline mr-0.5" /> {{ p.is_enabled ? '停用' : '启用' }}
            </button>
            <button type="button" class="sg-btn-secondary px-2.5 py-1 cursor-pointer" @click="openEdit(p)">
              <Edit3 class="w-3 h-3 inline mr-0.5" /> 编辑
            </button>
            <button type="button" class="p-1.5 text-[#968C7C] hover:text-[#B91C1C] cursor-pointer" @click="removeProvider(p)">
              <Trash2 class="w-4 h-4" />
            </button>
          </div>
        </div>
      </article>
    </section>

    <Teleport to="body">
      <div v-if="modalOpen" class="fixed inset-0 z-50 flex items-center justify-center bg-[#26221C]/35 p-4" @click.self="modalOpen = false">
        <div class="sg-card w-full max-w-lg p-6">
          <div class="flex items-center justify-between mb-4">
            <h3 class="text-base font-bold text-[#26221C]">{{ editingId === null ? '新增 LLM 供应商' : '编辑供应商' }}</h3>
            <button type="button" class="text-[#968C7C] cursor-pointer" @click="modalOpen = false"><X class="w-5 h-5" /></button>
          </div>
          <form class="space-y-3.5 text-xs" @submit.prevent="saveProvider">
            <div class="grid grid-cols-2 gap-3">
              <div><label class="block text-[#6E6558] mb-1">通道名称</label><input v-model="form.name" required class="sg-input w-full" /></div>
              <div>
                <label class="block text-[#6E6558] mb-1">协议</label>
                <select v-model="form.provider_type" class="sg-input w-full">
                  <option value="openai_compatible">OpenAI 兼容</option>
                  <option value="ollama">Ollama</option>
                </select>
              </div>
            </div>
            <div><label class="block text-[#6E6558] mb-1">Base URL</label><input v-model="form.base_url" required class="sg-input w-full font-mono" /></div>
            <div class="grid grid-cols-2 gap-3">
              <div><label class="block text-[#6E6558] mb-1">模型名</label><input v-model="form.model_name" required class="sg-input w-full font-mono" /></div>
              <div><label class="block text-[#6E6558] mb-1">API Key</label><input v-model="form.api_key" type="password" class="sg-input w-full font-mono" /></div>
            </div>
            <div class="grid grid-cols-3 gap-3">
              <div><label class="block text-[#6E6558] mb-1">优先级</label><input v-model.number="form.priority" type="number" class="sg-input w-full" /></div>
              <div><label class="block text-[#6E6558] mb-1">超时(s)</label><input v-model.number="form.timeout_seconds" type="number" class="sg-input w-full" /></div>
              <div><label class="block text-[#6E6558] mb-1">日 Token 上限</label><input v-model.number="form.daily_token_limit" type="number" class="sg-input w-full" /></div>
            </div>
            <label class="inline-flex items-center gap-2 cursor-pointer"><input v-model="form.is_enabled" type="checkbox" class="accent-[#2D6A4F]" /> 立即启用</label>
            <div class="pt-2 flex justify-end gap-2">
              <button type="button" class="sg-btn-secondary px-4 py-2 cursor-pointer" @click="modalOpen = false">取消</button>
              <button type="submit" class="sg-btn-primary px-4 py-2 cursor-pointer" :disabled="saving">{{ saving ? '保存中...' : '保存' }}</button>
            </div>
          </form>
        </div>
      </div>
    </Teleport>
  </div>
</template>
