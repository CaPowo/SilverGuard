<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ArrowLeft, Cpu, Radar, ShieldCheck, Sparkles } from 'lucide-vue-next'
import { authApi } from '@/api/auth'
import { ApiClientError } from '@/api/http'
import { useAuthStore } from '@/stores/auth'
import { useRealtimeStore } from '@/stores/realtime'
import { useToastStore } from '@/stores/toast'
import type { HealthData } from '@/types/api'

const auth = useAuthStore()
const realtime = useRealtimeStore()
const toast = useToastStore()
const router = useRouter()
const route = useRoute()

const health = ref<HealthData | null>(null)
const username = ref('')
const password = ref('')
const submitting = ref(false)
const errorBanner = ref('')
const lockCountdown = ref(0)
let lockTimer: number | null = null

function startCountdown(seconds: number) {
  if (lockTimer !== null) window.clearInterval(lockTimer)
  lockCountdown.value = Math.max(1, Math.ceil(seconds))
  lockTimer = window.setInterval(() => {
    lockCountdown.value -= 1
    if (lockCountdown.value <= 0 && lockTimer !== null) {
      window.clearInterval(lockTimer)
      lockTimer = null
    }
  }, 1000)
}

function fillDevAdmin() {
  username.value = 'admin'
  password.value = 'SilverAdmin!2026'
  errorBanner.value = ''
}

async function handleAdminLogin() {
  errorBanner.value = ''
  if (!username.value.trim() || !password.value) {
    errorBanner.value = '请输入管理员账号和密码'
    return
  }
  submitting.value = true
  try {
    realtime.disconnect()
    const res = await auth.login(username.value.trim(), password.value)
    if (res.user.role !== 'ADMIN') {
      await auth.logout()
      errorBanner.value = '该账号不是平台管理员，请前往普通亲情监护端登录。'
      return
    }
    realtime.connect()
    toast.success('管理员登录成功', `欢迎进入平台管理中心，${res.user.display_name || res.user.username}`)
    const redirect = typeof route.query.redirect === 'string' ? route.query.redirect : ''
    if (redirect && redirect.startsWith('/admin') && redirect !== '/admin/login') {
      router.replace(redirect)
      return
    }
    router.replace('/admin/intelligence')
  } catch (err) {
    if (err instanceof ApiClientError) {
      if (err.code === 'AUTH_LOGIN_LOCKED') {
        const retry = Number((err.data as { retry_after_seconds?: number } | null)?.retry_after_seconds ?? 300)
        startCountdown(retry)
        errorBanner.value = `连续登录失败过多，请 ${retry} 秒后再试。`
      } else {
        errorBanner.value = err.message
      }
    } else {
      errorBanner.value = '登录失败，请检查服务连接后重试'
    }
  } finally {
    submitting.value = false
  }
}

onMounted(async () => {
  try {
    health.value = await authApi.getHealth()
  } catch {
    health.value = null
  }
})

onBeforeUnmount(() => {
  if (lockTimer !== null) window.clearInterval(lockTimer)
})
</script>

<template>
  <div class="min-h-screen bg-[#F5EEDC] text-[#26221C] flex items-center justify-center p-4 sm:p-8">
    <div class="w-full max-w-4xl grid grid-cols-1 lg:grid-cols-12 rounded-2xl overflow-hidden border border-[#E5DCC7] bg-[#FDFBF5]">
      <!-- Left Admin Brand Panel -->
      <section class="lg:col-span-5 bg-[#EFE6D2] p-8 sm:p-10 flex flex-col justify-between border-b lg:border-b-0 lg:border-r border-[#E5DCC7]">
        <div>
          <div class="flex items-center gap-2.5">
            <div class="w-9 h-9 rounded-xl bg-[#2D6A4F] text-[#FDFBF5] flex items-center justify-center">
              <ShieldCheck class="w-5 h-5" />
            </div>
            <div>
              <div class="font-bold text-base text-[#26221C] leading-tight">银龄守护盾</div>
              <div class="text-[11px] text-[#6E6558]">社区反诈全局管理中心</div>
            </div>
          </div>

          <h1 class="mt-8 text-2xl font-bold tracking-tight text-[#26221C] leading-snug">
            平台管理员控制台
          </h1>
          <p class="mt-3 text-sm text-[#6E6558] leading-relaxed">
            仅供社区反诈运营人员与平台管理员使用，统一管理全平台威胁情报、机器学习特征库、多平台 LLM 转移池与动态风控策略。
          </p>

          <ul class="mt-8 space-y-3 text-sm text-[#4F473C]">
            <li class="flex items-start gap-2.5">
              <Radar class="w-4 h-4 text-[#2D6A4F] mt-0.5 shrink-0" />
              <span>跨社区高危流氓软件聚合研判与 0-Token 联防定性</span>
            </li>
            <li class="flex items-start gap-2.5">
              <Cpu class="w-4 h-4 text-[#2D6A4F] mt-0.5 shrink-0" />
              <span>40 维特征库样本治理与 5 算法模型在线训练 / 热切换</span>
            </li>
            <li class="flex items-start gap-2.5">
              <Sparkles class="w-4 h-4 text-[#2D6A4F] mt-0.5 shrink-0" />
              <span>多平台 LLM 故障转移池与双阈值动态配置</span>
            </li>
          </ul>
        </div>

        <div class="mt-10 pt-4 border-t border-[#E2D8C0] flex items-center justify-between text-xs text-[#6E6558]">
          <div class="flex items-center gap-2">
            <span
              class="w-2 h-2 rounded-full"
              :class="health?.database_ok ? 'bg-[#2D6A4F]' : 'bg-[#B5AC9C]'"
            />
            <span>{{ health?.database_ok ? '后端服务在线' : '正在连接服务...' }}</span>
          </div>
          <span v-if="health?.active_algorithm" class="font-mono text-[11px] text-[#7D7466]">
            {{ health.active_algorithm }}
          </span>
        </div>
      </section>

      <!-- Right Admin Login Form -->
      <section class="lg:col-span-7 p-8 sm:p-10 flex flex-col justify-center">
        <div class="flex items-center justify-between border-b border-[#ECE4D2] pb-3">
          <div>
            <h2 class="text-base font-bold text-[#26221C]">管理员身份验证</h2>
            <p class="text-xs text-[#8A8070] mt-0.5">请使用具备平台管理权限的账号登录</p>
          </div>
          <RouterLink
            to="/login"
            class="inline-flex items-center gap-1 text-xs font-medium text-[#2D6A4F] hover:underline"
          >
            <ArrowLeft class="w-3.5 h-3.5" />
            <span>普通监护端</span>
          </RouterLink>
        </div>

        <div
          v-if="auth.isAuthenticated && !auth.isAdmin"
          class="mt-5 rounded-xl border border-[#E6D5A9] bg-[#FBF4E1] px-3.5 py-2.5 text-xs text-[#8A5A00]"
        >
          当前浏览器已登录普通监护账号（{{ auth.user?.display_name || auth.user?.username }}），在此输入管理员账号登录后将自动切换为管理员会话。
        </div>

        <div
          v-if="errorBanner"
          class="mt-5 rounded-xl border border-[#ECC1BD] bg-[#FBECEB] px-3.5 py-2.5 text-xs text-[#B91C1C]"
        >
          <div>{{ errorBanner }}</div>
          <div v-if="lockCountdown > 0" class="mt-1 font-semibold tabular-nums">请等待 {{ lockCountdown }} 秒后重试</div>
        </div>

        <form class="mt-6 space-y-4" @submit.prevent="handleAdminLogin">
          <div>
            <label class="block text-xs font-medium text-[#6E6558] mb-1.5">管理员账号</label>
            <input
              v-model="username"
              type="text"
              autocomplete="username"
              required
              placeholder="请输入管理员用户名"
              class="sg-input w-full py-2.5"
            />
          </div>

          <div>
            <label class="block text-xs font-medium text-[#6E6558] mb-1.5">管理员密码</label>
            <input
              v-model="password"
              type="password"
              autocomplete="current-password"
              required
              placeholder="请输入管理员密码"
              class="sg-input w-full py-2.5"
            />
          </div>

          <button
            type="submit"
            class="sg-btn-primary w-full py-2.5 text-sm cursor-pointer"
            :disabled="submitting || lockCountdown > 0"
          >
            {{ submitting ? '正在验证权限...' : lockCountdown > 0 ? `请稍候 (${lockCountdown}s)` : '登录管理控制台' }}
          </button>

          <div class="pt-4 border-t border-[#ECE4D2] flex items-center justify-between gap-2">
            <span class="text-xs text-[#968C7C]">本地演示快速填充</span>
            <button
              type="button"
              class="sg-btn-secondary px-3 py-1.5 text-xs cursor-pointer"
              @click="fillDevAdmin"
            >
              填入默认管理员 (admin)
            </button>
          </div>
        </form>
      </section>
    </div>
  </div>
</template>
