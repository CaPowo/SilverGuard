import type { CommunityVerdict, ControlStatus, EventType, MlAlgorithm, RiskLevel } from '@/types/api'

/* Restrained 4-tone warm earth chart palette: pine, warm sand, stone gray, muted danger */
export const WARM_CHART_PALETTE = ['#2D6A4F', '#C2A373', '#8D8170', '#B91C1C']

export const EVENT_TYPE_LABEL: Record<EventType, string> = {
  AD_POPUP: '诱导广告弹窗',
  ILLEGAL_JUMP: '高频非法跳转',
  SETTINGS_HIJACK: '敏感设置劫持',
  BLOCKED_LAUNCH: '已拉黑应用强启',
  INSTALL_BLOCKED: '阻止高危软件安装',
}

export const RISK_LEVEL_LABEL: Record<RiskLevel, string> = {
  SAFE: '安全',
  MEDIUM: '中危',
  HIGH: '高危',
  CRITICAL: '极危',
}

export const CONTROL_STATUS_LABEL: Record<ControlStatus, string> = {
  NORMAL: '正常监测',
  BLOCKED: '已拉黑',
  TRUSTED: '已信任',
}

export const VERDICT_LABEL: Record<CommunityVerdict, string> = {
  OBSERVING: '持续观察',
  CONFIRMED_ROGUE: '确证流氓',
  FALSE_POSITIVE: '已定性误报',
}

export const ALGORITHM_LABEL: Record<MlAlgorithm, string> = {
  rule_tree: 'RuleTree 特征规则树',
  logistic_regression: 'Logistic Regression',
  random_forest: 'Random Forest 随机森林',
  gbdt: 'GBDT 梯度提升树',
  mlp: 'MLP 多层感知机',
}

export const SAMPLE_SOURCE_LABEL: Record<string, string> = {
  PUBLIC_DATASET: '公开真实数据集 (NATICUSdroid)',
  SEED_CORPUS: '中文适老领域语料',
  LLM_VERIFIED: 'LLM 主动学习回流',
  ADMIN_CONFIRMED: '管理员人工定性',
  USER_FEEDBACK: '家庭端反馈标注',
}

export function formatDateTime(iso: string | null | undefined): string {
  if (!iso) return '—'
  const dt = new Date(iso)
  if (Number.isNaN(dt.getTime())) return iso
  const pad = (n: number) => String(n).padStart(2, '0')
  return `${dt.getFullYear()}-${pad(dt.getMonth() + 1)}-${pad(dt.getDate())} ${pad(dt.getHours())}:${pad(
    dt.getMinutes()
  )}:${pad(dt.getSeconds())}`
}

export function formatRelativeTime(iso: string | null | undefined): string {
  if (!iso) return '从未同步'
  const dt = new Date(iso)
  if (Number.isNaN(dt.getTime())) return iso
  const diffSec = Math.max(0, Math.floor((Date.now() - dt.getTime()) / 1000))
  if (diffSec < 60) return `${diffSec} 秒前`
  if (diffSec < 3600) return `${Math.floor(diffSec / 60)} 分钟前`
  if (diffSec < 86400) return `${Math.floor(diffSec / 3600)} 小时前`
  return `${Math.floor(diffSec / 86400)} 天前`
}

export function healthScoreTone(score: number): { text: string; label: string } {
  if (score >= 80) {
    return { text: 'text-[#2D6A4F]', label: '状态安稳' }
  }
  if (score >= 60) {
    return { text: 'text-[#7A5724]', label: '存在隐患' }
  }
  return { text: 'text-[#B91C1C]', label: '需要处理' }
}
