<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { Play, Plus, Upload, X, Zap } from 'lucide-vue-next'
import type { EChartsCoreOption } from 'echarts/core'
import { adminApi, type FeatureSamplePayload } from '@/api/admin'
import { useToastStore } from '@/stores/toast'
import EChartBox from '@/components/EChartBox.vue'
import PaginationBar from '@/components/PaginationBar.vue'
import type {
  MlAlgorithm,
  MlModelsListData,
  MlPredictPreviewData,
  MlSampleListData,
  PaginationMeta,
} from '@/types/api'
import { ALGORITHM_LABEL, SAMPLE_SOURCE_LABEL, formatDateTime } from '@/utils/format'

const toast = useToastStore()

const PERM_OPTIONS = [
  { key: 'android.permission.READ_SMS', label: '读取短信验证码' },
  { key: 'android.permission.RECEIVE_SMS', label: '监听短信' },
  { key: 'android.permission.READ_CONTACTS', label: '读取通讯录' },
  { key: 'android.permission.READ_CALL_LOG', label: '读取通话记录' },
  { key: 'android.permission.SYSTEM_ALERT_WINDOW', label: '全局悬浮窗' },
  { key: 'android.permission.REQUEST_INSTALL_PACKAGES', label: '请求安装 APK' },
  { key: 'android.permission.BIND_ACCESSIBILITY_SERVICE', label: '无障碍服务' },
  { key: 'android.permission.RECEIVE_BOOT_COMPLETED', label: '开机自启' },
  { key: 'android.permission.QUERY_ALL_PACKAGES', label: '读取应用列表' },
  { key: 'android.permission.ACCESS_FINE_LOCATION', label: '精准定位' },
  { key: 'android.permission.RECORD_AUDIO', label: '录音权限' },
  { key: 'android.permission.CAMERA', label: '相机权限' },
]

const BEHAVIOR_OPTIONS = ['CLIPBOARD_ACCESS', '开机自启广播', '后台保活唤醒', '频繁拉起广告页', '引导关闭安全检测']

const sandboxAppName = ref('天天免费领鸡蛋')
const sandboxPkgName = ref('edu.hdu.demo.freeeggs')
const sandboxSideloaded = ref(true)
const sandboxPerms = ref<string[]>([
  'android.permission.READ_SMS',
  'android.permission.READ_CONTACTS',
  'android.permission.SYSTEM_ALERT_WINDOW',
  'android.permission.REQUEST_INSTALL_PACKAGES',
  'android.permission.RECEIVE_BOOT_COMPLETED',
])
const sandboxBehaviors = ref<string[]>(['CLIPBOARD_ACCESS', '开机自启广播'])
const sandboxRunning = ref(false)
const sandboxResult = ref<MlPredictPreviewData | null>(null)

function applyPreset(kind: 'eggs' | 'cleaner' | 'calc') {
  if (kind === 'eggs') {
    sandboxAppName.value = '天天免费领鸡蛋'
    sandboxPkgName.value = 'edu.hdu.demo.freeeggs'
    sandboxSideloaded.value = true
    sandboxPerms.value = [
      'android.permission.READ_SMS',
      'android.permission.READ_CONTACTS',
      'android.permission.READ_CALL_LOG',
      'android.permission.SYSTEM_ALERT_WINDOW',
      'android.permission.REQUEST_INSTALL_PACKAGES',
      'android.permission.RECEIVE_BOOT_COMPLETED',
    ]
    sandboxBehaviors.value = ['CLIPBOARD_ACCESS', '开机自启广播']
  } else if (kind === 'cleaner') {
    sandboxAppName.value = '强力手机清理大师'
    sandboxPkgName.value = 'com.boost.supercleaner.ad'
    sandboxSideloaded.value = true
    sandboxPerms.value = [
      'android.permission.SYSTEM_ALERT_WINDOW',
      'android.permission.BIND_ACCESSIBILITY_SERVICE',
      'android.permission.QUERY_ALL_PACKAGES',
      'android.permission.RECEIVE_BOOT_COMPLETED',
    ]
    sandboxBehaviors.value = ['频繁拉起广告页', '后台保活唤醒']
  } else {
    sandboxAppName.value = '标准科学计算器'
    sandboxPkgName.value = 'com.android.calculator2'
    sandboxSideloaded.value = false
    sandboxPerms.value = []
    sandboxBehaviors.value = []
  }
  runSandbox()
}

function toggleItem(list: string[], value: string) {
  const idx = list.indexOf(value)
  if (idx >= 0) list.splice(idx, 1)
  else list.push(value)
}

async function runSandbox() {
  sandboxRunning.value = true
  try {
    sandboxResult.value = await adminApi.predictPreview({
      package_name: sandboxPkgName.value.trim() || 'com.demo.sample',
      app_name: sandboxAppName.value.trim() || '待测应用',
      permissions: sandboxPerms.value,
      behaviors: sandboxBehaviors.value,
      is_sideloaded: sandboxSideloaded.value,
    })
  } finally {
    sandboxRunning.value = false
  }
}

const modelsData = ref<MlModelsListData | null>(null)
const selectedTrainAlgos = ref<MlAlgorithm[]>(['logistic_regression', 'random_forest', 'gbdt', 'mlp'])
const autoActivateBest = ref(true)
const training = ref(false)
const activatingId = ref<number | null>(null)

async function loadModels() {
  modelsData.value = await adminApi.listMlModels()
}

async function triggerTraining() {
  if (selectedTrainAlgos.value.length === 0) {
    toast.warning('请至少勾选一种算法')
    return
  }
  training.value = true
  try {
    const res = await adminApi.trainMlModels({
      algorithms: selectedTrainAlgos.value,
      auto_activate_best: autoActivateBest.value,
    })
    toast.success('训练完成', `基于 ${res.sample_count} 条样本更新模型，当前激活：${res.active_algorithm}`)
    await loadModels()
    await runSandbox()
  } finally {
    training.value = false
  }
}

async function activateModel(id: number) {
  activatingId.value = id
  try {
    const res = await adminApi.activateMlModel(id)
    toast.success('热切换成功', `已激活 ${res.active_model_version}`)
    await loadModels()
    await runSandbox()
  } finally {
    activatingId.value = null
  }
}

const modelMetricsChartOption = computed<EChartsCoreOption>(() => {
  const rows = modelsData.value?.items ?? []
  const trainable: MlAlgorithm[] = ['logistic_regression', 'random_forest', 'gbdt', 'mlp']
  const latestMap = new Map<MlAlgorithm, (typeof rows)[number]>()
  for (const r of rows) {
    if (trainable.includes(r.algorithm) && !latestMap.has(r.algorithm)) latestMap.set(r.algorithm, r)
  }
  const algos = trainable.filter((a) => latestMap.has(a))
  const metrics = [
    { key: 'accuracy', label: 'Accuracy' },
    { key: 'f1', label: 'F1' },
    { key: 'cv_f1', label: 'CV-F1' },
    { key: 'roc_auc', label: 'ROC-AUC' },
  ] as const

  return {
    color: ['#2D6A4F', '#C2A373', '#6E6558', '#B91C1C'],
    tooltip: { trigger: 'axis', axisPointer: { type: 'shadow' } },
    legend: { bottom: 0, textStyle: { color: '#6E6558', fontSize: 11 } },
    grid: { left: 38, right: 14, top: 14, bottom: 36 },
    xAxis: {
      type: 'category',
      data: algos.map((a) => a.toUpperCase()),
      axisLabel: { color: '#26221C', fontSize: 11 },
      axisLine: { lineStyle: { color: '#E5DCC7' } },
    },
    yAxis: {
      type: 'value',
      min: 0,
      max: 1,
      axisLabel: { color: '#6E6558', fontSize: 11 },
      splitLine: { lineStyle: { color: '#EFE8D8' } },
    },
    series: metrics.map((m) => ({
      name: m.label,
      type: 'bar',
      barMaxWidth: 18,
      data: algos.map((a) => Number(((latestMap.get(a)?.metrics?.[m.key] ?? 0) as number).toFixed(3))),
    })),
  }
})

const sampleList = ref<MlSampleListData | null>(null)
const sampleLabelFilter = ref<'' | '0' | '1'>('')
const sampleSourceFilter = ref<string>('')
const samplePagination = ref<PaginationMeta>({ page: 1, page_size: 10, total: 0, total_pages: 1 })

const showAddSampleModal = ref(false)
const newSample = ref<FeatureSamplePayload>({
  package_name: '',
  app_name: '',
  permissions: [],
  behaviors: [],
  is_sideloaded: true,
  label: 1,
})

const showBulkModal = ref(false)
const bulkJson = ref(
  JSON.stringify(
    [
      {
        package_name: 'com.fake.redpacket.elder',
        app_name: '天天抢大额红包',
        permissions: ['android.permission.READ_SMS', 'android.permission.SYSTEM_ALERT_WINDOW'],
        behaviors: ['CLIPBOARD_ACCESS'],
        is_sideloaded: true,
        label: 1,
      },
      {
        package_name: 'com.official.calendar.lite',
        app_name: '极简万年历',
        permissions: [],
        behaviors: [],
        is_sideloaded: false,
        label: 0,
      },
    ],
    null,
    2
  )
)

async function loadSamples(page = 1) {
  const res = await adminApi.listMlSamples({
    label: sampleLabelFilter.value === '' ? undefined : Number(sampleLabelFilter.value),
    label_source: sampleSourceFilter.value || undefined,
    page,
    page_size: 10,
  })
  sampleList.value = res
  samplePagination.value = res.pagination
}

async function submitSingleSample() {
  if (!newSample.value.package_name.trim() || !newSample.value.app_name.trim()) {
    toast.warning('请填写包名和应用名')
    return
  }
  await adminApi.createMlSample({ ...newSample.value })
  toast.success('样本已入库')
  showAddSampleModal.value = false
  newSample.value = { package_name: '', app_name: '', permissions: [], behaviors: [], is_sideloaded: true, label: 1 }
  await loadSamples(1)
}

async function submitBulkSamples() {
  try {
    const parsed = JSON.parse(bulkJson.value) as FeatureSamplePayload[]
    if (!Array.isArray(parsed) || parsed.length === 0) {
      toast.warning('JSON 必须是非空数组')
      return
    }
    const res = await adminApi.bulkImportMlSamples(parsed)
    toast.success('批量导入成功', `写入 ${res.imported_count} 条样本`)
    showBulkModal.value = false
    await loadSamples(1)
  } catch (err) {
    toast.error('JSON 格式错误', err instanceof Error ? err.message : '')
  }
}

onMounted(async () => {
  await Promise.all([loadModels(), loadSamples(1), runSandbox()])
})
</script>

<template>
  <div class="space-y-6">
    <!-- Section A: 5-Algorithm Sandbox -->
    <section class="sg-card p-6">
      <div class="flex flex-wrap items-center justify-between gap-3 pb-4 border-b border-[#ECE4D2]">
        <div>
          <h2 class="text-sm font-bold text-[#26221C]">5 算法同屏沙箱预测对比</h2>
          <p class="text-xs text-[#968C7C] mt-0.5">同屏对比 RuleTree / LR / RF / GBDT / MLP 的风险打分与贡献因子</p>
        </div>
        <div class="flex flex-wrap gap-1.5">
          <button type="button" class="sg-btn-secondary px-3 py-1.5 text-xs cursor-pointer" @click="applyPreset('eggs')">
            案例：免费领鸡蛋
          </button>
          <button type="button" class="sg-btn-secondary px-3 py-1.5 text-xs cursor-pointer" @click="applyPreset('cleaner')">
            案例：伪装清理大师
          </button>
          <button type="button" class="sg-btn-secondary px-3 py-1.5 text-xs cursor-pointer" @click="applyPreset('calc')">
            案例：正规计算器
          </button>
        </div>
      </div>

      <div class="mt-5 grid grid-cols-1 lg:grid-cols-12 gap-6">
        <div class="lg:col-span-5 space-y-3.5 text-xs">
          <div class="grid grid-cols-2 gap-3">
            <div>
              <label class="block text-[#6E6558] mb-1">应用显示名</label>
              <input v-model="sandboxAppName" class="sg-input w-full text-xs" />
            </div>
            <div>
              <label class="block text-[#6E6558] mb-1">包名</label>
              <input v-model="sandboxPkgName" class="sg-input w-full text-xs font-mono" />
            </div>
          </div>

          <label class="inline-flex items-center gap-2 text-[#26221C] cursor-pointer">
            <input v-model="sandboxSideloaded" type="checkbox" class="accent-[#2D6A4F]" />
            <span>非官方商店侧载安装</span>
          </label>

          <div>
            <div class="text-[#6E6558] mb-1.5">勾选声明权限</div>
            <div class="grid grid-cols-2 gap-1.5 max-h-40 overflow-y-auto">
              <label v-for="p in PERM_OPTIONS" :key="p.key" class="flex items-center gap-1.5 text-[#4F473C] cursor-pointer">
                <input
                  type="checkbox"
                  :checked="sandboxPerms.includes(p.key)"
                  class="accent-[#2D6A4F]"
                  @change="toggleItem(sandboxPerms, p.key)"
                />
                <span class="truncate">{{ p.label }}</span>
              </label>
            </div>
          </div>

          <div>
            <div class="text-[#6E6558] mb-1.5">行为特征</div>
            <div class="flex flex-wrap gap-1.5">
              <button
                v-for="b in BEHAVIOR_OPTIONS"
                :key="b"
                type="button"
                class="px-2.5 py-1 rounded-lg border text-xs cursor-pointer"
                :class="sandboxBehaviors.includes(b) ? 'bg-[#26221C] text-[#FDFBF5] border-[#26221C]' : 'border-[#E5DCC7] text-[#6E6558]'"
                @click="toggleItem(sandboxBehaviors, b)"
              >
                {{ b }}
              </button>
            </div>
          </div>

          <button
            type="button"
            class="sg-btn-primary w-full py-2 text-xs inline-flex items-center justify-center gap-1.5 cursor-pointer"
            :disabled="sandboxRunning"
            @click="runSandbox"
          >
            <Play class="w-3.5 h-3.5" />
            {{ sandboxRunning ? '推理中...' : '运行 5 算法对比' }}
          </button>
        </div>

        <div class="lg:col-span-7 divide-y divide-[#EFE8D8]">
          <div v-for="item in sandboxResult?.comparisons ?? []" :key="item.algorithm" class="py-3.5 first:pt-0">
            <div class="flex items-center justify-between gap-2">
              <div class="flex items-center gap-2">
                <span class="text-sm font-semibold text-[#26221C]">{{ ALGORITHM_LABEL[item.algorithm] || item.algorithm }}</span>
                <span v-if="item.is_active" class="text-[11px] font-semibold text-[#2D6A4F]">· 当前线上激活</span>
              </div>
              <div class="text-sm font-bold tabular-nums" :class="item.score >= 85 ? 'text-[#B91C1C]' : 'text-[#26221C]'">
                {{ item.score }} 分
                <span class="text-xs font-normal text-[#968C7C]">({{ (item.probability * 100).toFixed(1) }}%)</span>
              </div>
            </div>
            <div class="mt-2 h-1.5 w-full rounded-full bg-[#EFE8D8] overflow-hidden">
              <div
                class="h-full rounded-full transition-all"
                :style="{
                  width: `${Math.min(100, Math.max(2, item.score))}%`,
                  backgroundColor: item.score >= 85 ? '#B91C1C' : item.score >= 35 ? '#C2A373' : '#2D6A4F',
                }"
              />
            </div>
            <div v-if="item.explanations.length > 0" class="mt-1.5 text-xs text-[#6E6558]">
              {{ item.explanations.slice(0, 2).join(' · ') }}
            </div>
          </div>
        </div>
      </div>
    </section>

    <!-- Section B: Training & Model Registry -->
    <section class="grid grid-cols-1 lg:grid-cols-12 gap-5">
      <div class="lg:col-span-5 sg-card p-6 space-y-4">
        <div class="flex items-center justify-between">
          <h2 class="text-sm font-bold text-[#26221C]">多算法训练与指标对比</h2>
          <button
            type="button"
            class="sg-btn-primary inline-flex items-center gap-1 px-3 py-1.5 text-xs cursor-pointer"
            :disabled="training"
            @click="triggerTraining"
          >
            <Zap class="w-3.5 h-3.5" />
            {{ training ? '训练中...' : '一键训练' }}
          </button>
        </div>

        <div class="flex flex-wrap gap-2 text-xs">
          <label
            v-for="algo in (['logistic_regression', 'random_forest', 'gbdt', 'mlp'] as MlAlgorithm[])"
            :key="algo"
            class="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-lg border cursor-pointer"
            :class="selectedTrainAlgos.includes(algo) ? 'border-[#2D6A4F] bg-[#F5EEDC] text-[#26221C]' : 'border-[#E5DCC7] text-[#6E6558]'"
          >
            <input type="checkbox" :checked="selectedTrainAlgos.includes(algo)" class="accent-[#2D6A4F]" @change="toggleItem(selectedTrainAlgos, algo)" />
            <span>{{ algo }}</span>
          </label>
        </div>

        <label class="inline-flex items-center gap-2 text-xs text-[#6E6558] cursor-pointer">
          <input v-model="autoActivateBest" type="checkbox" class="accent-[#2D6A4F]" />
          <span>训练后自动激活 CV-F1 最高模型</span>
        </label>

        <EChartBox :option="modelMetricsChartOption" height="230px" />
      </div>

      <div class="lg:col-span-7 sg-card p-6">
        <div class="flex items-center justify-between mb-4">
          <h2 class="text-sm font-bold text-[#26221C]">模型版本注册与热切换</h2>
          <span class="text-xs font-mono text-[#6E6558]">{{ modelsData?.active_model_version || '—' }}</span>
        </div>

        <div class="divide-y divide-[#EFE8D8] max-h-[340px] overflow-y-auto">
          <div v-for="m in modelsData?.items ?? []" :key="m.id" class="py-3 flex items-center justify-between gap-3 text-xs">
            <div class="min-w-0">
              <div class="font-semibold text-[#26221C]">{{ m.algorithm }}</div>
              <div class="text-[11px] font-mono text-[#968C7C]">{{ m.version }} · {{ m.training_sample_count }} 样本</div>
            </div>
            <div class="flex items-center gap-4 shrink-0">
              <span v-if="m.metrics?.f1 !== undefined" class="tabular-nums text-[#6E6558]">
                F1 {{ (m.metrics.f1 ?? 0).toFixed(2) }} · CV {{ (m.metrics.cv_f1 ?? 0).toFixed(2) }}
              </span>
              <span v-if="m.is_active" class="text-xs font-semibold text-[#2D6A4F]">已激活</span>
              <button
                v-else
                type="button"
                class="sg-btn-secondary px-2.5 py-1 text-xs cursor-pointer"
                :disabled="activatingId === m.id"
                @click="activateModel(m.id)"
              >
                激活上线
              </button>
            </div>
          </div>
        </div>
      </div>
    </section>

    <!-- Section C: Sample Library -->
    <section class="sg-card p-6">
      <div class="flex flex-wrap items-center justify-between gap-3 pb-4 border-b border-[#ECE4D2]">
        <div>
          <h2 class="text-sm font-bold text-[#26221C]">专属 {{ sampleList?.summary.feature_dim ?? 40 }} 维特征样本库</h2>
          <p v-if="sampleList" class="text-xs text-[#968C7C] mt-0.5 tabular-nums">
            共 {{ sampleList.summary.total_samples }} 条（恶意 {{ sampleList.summary.rogue_samples }} · 良性 {{ sampleList.summary.benign_samples }}）
          </p>
        </div>

        <div class="flex flex-wrap items-center gap-2">
          <select v-model="sampleLabelFilter" class="sg-input py-1.5 text-xs" @change="loadSamples(1)">
            <option value="">全部标签</option>
            <option value="1">恶意 (1)</option>
            <option value="0">良性 (0)</option>
          </select>
          <select v-model="sampleSourceFilter" class="sg-input py-1.5 text-xs" @change="loadSamples(1)">
            <option value="">全部来源</option>
            <option value="PUBLIC_DATASET">公开真实数据集</option>
            <option value="SEED_CORPUS">中文适老语料</option>
            <option value="LLM_VERIFIED">LLM 回流</option>
            <option value="ADMIN_CONFIRMED">人工定性</option>
            <option value="USER_FEEDBACK">家庭端反馈</option>
          </select>
          <button type="button" class="sg-btn-secondary inline-flex items-center gap-1 px-3 py-1.5 text-xs cursor-pointer" @click="showBulkModal = true">
            <Upload class="w-3.5 h-3.5" /> 批量导入
          </button>
          <button type="button" class="sg-btn-primary inline-flex items-center gap-1 px-3 py-1.5 text-xs cursor-pointer" @click="showAddSampleModal = true">
            <Plus class="w-3.5 h-3.5" /> 录入样本
          </button>
        </div>
      </div>

      <div class="divide-y divide-[#EFE8D8]">
        <div v-for="s in sampleList?.items ?? []" :key="s.id" class="py-3 flex flex-wrap items-center justify-between gap-2 text-xs">
          <div>
            <span class="font-semibold text-[#26221C]">{{ s.app_name }}</span>
            <span class="ml-2 font-mono text-[#968C7C]">{{ s.package_name }}</span>
          </div>
          <div class="flex items-center gap-4">
            <span :class="s.label === 1 ? 'text-[#B91C1C] font-semibold' : 'text-[#6E6558]'">
              {{ s.label === 1 ? '流氓样本' : '良性样本' }}
            </span>
            <span class="text-[#968C7C]">{{ SAMPLE_SOURCE_LABEL[s.label_source] || s.label_source }}</span>
            <span class="text-[#968C7C] tabular-nums">{{ formatDateTime(s.updated_at) }}</span>
          </div>
        </div>
      </div>

      <PaginationBar :pagination="samplePagination" @change="loadSamples" />
    </section>

    <!-- Modals -->
    <Teleport to="body">
      <div v-if="showAddSampleModal" class="fixed inset-0 z-50 flex items-center justify-center bg-[#26221C]/35 p-4" @click.self="showAddSampleModal = false">
        <div class="sg-card w-full max-w-lg p-6 max-h-[90vh] overflow-y-auto">
          <div class="flex items-center justify-between mb-4">
            <h3 class="text-base font-bold text-[#26221C]">录入特征样本</h3>
            <button type="button" class="text-[#968C7C] cursor-pointer" @click="showAddSampleModal = false"><X class="w-5 h-5" /></button>
          </div>
          <div class="space-y-3.5 text-xs">
            <div class="grid grid-cols-2 gap-3">
              <input v-model="newSample.app_name" class="sg-input" placeholder="应用显示名" />
              <input v-model="newSample.package_name" class="sg-input font-mono" placeholder="包名" />
            </div>
            <div class="flex items-center gap-5">
              <label class="inline-flex items-center gap-1.5 cursor-pointer"><input v-model="newSample.label" type="radio" :value="1" class="accent-[#B91C1C]" /> 流氓 (1)</label>
              <label class="inline-flex items-center gap-1.5 cursor-pointer"><input v-model="newSample.label" type="radio" :value="0" class="accent-[#2D6A4F]" /> 良性 (0)</label>
              <label class="inline-flex items-center gap-1.5 cursor-pointer"><input v-model="newSample.is_sideloaded" type="checkbox" class="accent-[#2D6A4F]" /> 非商店侧载</label>
            </div>
            <div class="grid grid-cols-2 gap-1.5">
              <label v-for="p in PERM_OPTIONS" :key="p.key" class="flex items-center gap-1.5 cursor-pointer">
                <input type="checkbox" :checked="newSample.permissions.includes(p.key)" class="accent-[#2D6A4F]" @change="toggleItem(newSample.permissions, p.key)" />
                <span class="truncate">{{ p.label }}</span>
              </label>
            </div>
          </div>
          <div class="mt-5 flex justify-end gap-2">
            <button type="button" class="sg-btn-secondary px-4 py-2 text-xs cursor-pointer" @click="showAddSampleModal = false">取消</button>
            <button type="button" class="sg-btn-primary px-4 py-2 text-xs cursor-pointer" @click="submitSingleSample">确认入库</button>
          </div>
        </div>
      </div>
    </Teleport>

    <Teleport to="body">
      <div v-if="showBulkModal" class="fixed inset-0 z-50 flex items-center justify-center bg-[#26221C]/35 p-4" @click.self="showBulkModal = false">
        <div class="sg-card w-full max-w-xl p-6">
          <div class="flex items-center justify-between mb-3">
            <h3 class="text-base font-bold text-[#26221C]">批量导入 JSON</h3>
            <button type="button" class="text-[#968C7C] cursor-pointer" @click="showBulkModal = false"><X class="w-5 h-5" /></button>
          </div>
          <textarea v-model="bulkJson" rows="12" class="sg-input w-full font-mono text-xs" />
          <div class="mt-4 flex justify-end gap-2">
            <button type="button" class="sg-btn-secondary px-4 py-2 text-xs cursor-pointer" @click="showBulkModal = false">取消</button>
            <button type="button" class="sg-btn-primary px-4 py-2 text-xs cursor-pointer" @click="submitBulkSamples">导入</button>
          </div>
        </div>
      </div>
    </Teleport>
  </div>
</template>
