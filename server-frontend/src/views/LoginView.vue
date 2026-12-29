<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { CheckCircle2, Shield } from 'lucide-vue-next'
import { authApi } from '@/api/auth'
import { ApiClientError } from '@/api/http'
import { useAuthStore } from '@/stores/auth'
import { useRealtimeStore } from '@/stores/realtime'
import { useToastStore } from '@/stores/toast'
import type { CommunityItem, HealthData } from '@/types/api'

const auth = useAuthStore()
const realtime = useRealtimeStore()
const toast = useToastStore()
const router = useRouter()
const route = useRoute()

const mode = ref<'login' | 'register'>('login')
const health = ref<HealthData | null>(null)
const communities = ref<CommunityItem[]>([])

const loginUsername = ref('')
const loginPassword = ref('')
const submitting = ref(false)
const errorBanner = ref('')
const lockCountdown = ref(0)
let lockTimer: number | null = null

const regUsername = ref('')
const regDisplayName = ref('')
const regPhone = ref('')
const regPassword = ref('')
const regCommunityId = ref<number | null>(null)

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

function fillDemoChild(username: 'demo_child_a' | 'demo_child_b') {
  mode.value = 'login'
  loginUsername.value = username
  loginPassword.value = 'DemoPass123'
  errorBanner.value = ''
}

function redirectAfterAuth() {
  realtime.connect()
  const redirect = typeof route.query.redirect === 'string' ? route.query.redirect : ''
  if (redirect && redirect !== '/login') {
    router.replace(redirect)
    return
  }
  router.replace(auth.isAdmin ? '/admin/intelligence' : '/guardian')
}

async function handleLogin() {
  errorBanner.value = ''
  if (!loginUsername.value.trim() || !loginPassword.value) {
    errorBanner.value = '请输入用户名和密码'
    return
  }
  submitting.value = true
  try {
    const res = await auth.login(loginUsername.value.trim(), loginPassword.value)
    toast.success('登录成功', `欢迎回来，${res.user.display_name || res.user.username}`)
    redirectAfterAuth()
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
      errorBanner.value = '登录失败，请稍后重试'
    }
  } finally {
    submitting.value = false
  }
}

async function handleRegister() {
  errorBanner.value = ''
  if (regUsername.value.trim().length < 3) {
    errorBanner.value = '用户名长度需为 3~64 个字符'
    return
  }
  if (regPassword.value.length < 6) {
    errorBanner.value = '密码长度至少为 6 位'
    return
  }
  if (!regDisplayName.value.trim()) {
    errorBanner.value = '请填写您的称呼或姓名'
    return
  }
  submitting.value = true
  try {
    await auth.register({
      username: regUsername.value.trim(),
      password: regPassword.value,
      display_name: regDisplayName.value.trim(),
      phone: regPhone.value.trim() || null,
      community_id: regCommunityId.value,
    })
    toast.success('注册成功', '已自动登录银龄守护盾')
    redirectAfterAuth()
  } catch (err) {
    errorBanner.value = err instanceof Error ? err.message : '注册失败'
  } finally {
    submitting.value = false
  }
}

onMounted(async () => {
  const [hRes, cRes] = await Promise.allSettled([authApi.getHealth(), authApi.getCommunities()])
  if (hRes.status === 'fulfilled') health.value = hRes.value
  if (cRes.status === 'fulfilled') {
    communities.value = cRes.value.items
    if (communities.value.length > 0) {
      regCommunityId.value = communities.value[0].id
    }
  }
})

onBeforeUnmount(() => {
  if (lockTimer !== null) window.clearInterval(lockTimer)
})
</script>

<template>
  <div class="min-h-screen bg-[#F5EEDC] text-[#26221C] flex items-center justify-center p-4 sm:p-8">
    <div class="w-full max-w-4xl grid grid-cols-1 lg:grid-cols-12 rounded-2xl overflow-hidden border border-[#E5DCC7] bg-[#FDFBF5]">
      <!-- Left Calm Brand Summary -->
      <section class="lg:col-span-5 bg-[#EFE6D2] p-8 sm:p-10 flex flex-col justify-between border-b lg:border-b-0 lg:border-r border-[#E5DCC7]">
        <div>
          <div class="flex items-center gap-2.5">
            <div class="w-9 h-9 rounded-xl bg-[#2D6A4F] text-[#FDFBF5] flex items-center justify-center">
              <Shield class="w-5 h-5" />
            </div>
            <span class="font-bold text-base text-[#26221C]">银龄守护盾</span>
          </div>

          <h1 class="mt-8 text-2xl sm:text-3xl font-bold tracking-tight text-[#26221C] leading-snug">
            替父母守好手机安全
          </h1>
          <p class="mt-3 text-sm text-[#6E6558] leading-relaxed">
            识破伪装福利软件、及时拦截诱导弹窗与敏感权限修改，子女随时查看安全状况并发送语音提醒。
          </p>

          <ul class="mt-8 space-y-3 text-sm text-[#4F473C]">
            <li class="flex items-start gap-2.5">
              <CheckCircle2 class="w-4 h-4 text-[#2D6A4F] mt-0.5 shrink-0" />
              <span>自动排查越权读取短信、通讯录的流氓软件</span>
            </li>
            <li class="flex items-start gap-2.5">
              <CheckCircle2 class="w-4 h-4 text-[#2D6A4F] mt-0.5 shrink-0" />
              <span>实时拦截诱导广告弹窗与恶意跳转</span>
            </li>
            <li class="flex items-start gap-2.5">
              <CheckCircle2 class="w-4 h-4 text-[#2D6A4F] mt-0.5 shrink-0" />
              <span>一键远程拉黑风险应用并发送大字语音劝阻</span>
            </li>
          </ul>
        </div>

        <div class="mt-10 pt-4 border-t border-[#E2D8C0] flex items-center gap-2 text-xs text-[#6E6558]">
          <span
            class="w-2 h-2 rounded-full"
            :class="health?.database_ok ? 'bg-[#2D6A4F]' : 'bg-[#B5AC9C]'"
          />
          <span>{{ health?.database_ok ? '守护服务运行正常' : '正在连接服务...' }}</span>
        </div>
      </section>

      <!-- Right Clean Form -->
      <section class="lg:col-span-7 p-8 sm:p-10 flex flex-col justify-center">
        <div class="flex items-center gap-6 border-b border-[#ECE4D2] pb-3">
          <button
            type="button"
            class="text-sm font-semibold pb-3 -mb-[13px] border-b-2 transition-colors cursor-pointer"
            :class="mode === 'login' ? 'border-[#2D6A4F] text-[#26221C]' : 'border-transparent text-[#968C7C] hover:text-[#26221C]'"
            @click="
              mode = 'login';
              errorBanner = ''
            "
          >
            账号登录
          </button>
          <button
            type="button"
            class="text-sm font-semibold pb-3 -mb-[13px] border-b-2 transition-colors cursor-pointer"
            :class="mode === 'register' ? 'border-[#2D6A4F] text-[#26221C]' : 'border-transparent text-[#968C7C] hover:text-[#26221C]'"
            @click="
              mode = 'register';
              errorBanner = ''
            "
          >
            新用户注册
          </button>
        </div>

        <div
          v-if="errorBanner"
          class="mt-5 rounded-xl border border-[#ECC1BD] bg-[#FBECEB] px-3.5 py-2.5 text-xs text-[#B91C1C]"
        >
          <div>{{ errorBanner }}</div>
          <div v-if="lockCountdown > 0" class="mt-1 font-semibold tabular-nums">请等待 {{ lockCountdown }} 秒后重试</div>
        </div>

        <form v-if="mode === 'login'" class="mt-6 space-y-4" @submit.prevent="handleLogin">
          <div>
            <label class="block text-xs font-medium text-[#6E6558] mb-1.5">用户名</label>
            <input v-model="loginUsername" type="text" autocomplete="username" required placeholder="请输入用户名" class="sg-input w-full py-2.5" />
          </div>

          <div>
            <label class="block text-xs font-medium text-[#6E6558] mb-1.5">密码</label>
            <input v-model="loginPassword" type="password" autocomplete="current-password" required placeholder="请输入密码" class="sg-input w-full py-2.5" />
          </div>

          <button
            type="submit"
            class="sg-btn-primary w-full py-2.5 text-sm cursor-pointer"
            :disabled="submitting || lockCountdown > 0"
          >
            {{ submitting ? '登录中...' : lockCountdown > 0 ? `请稍候 (${lockCountdown}s)` : '登录' }}
          </button>

          <div class="pt-4 border-t border-[#ECE4D2]">
            <div class="text-xs text-[#968C7C] mb-2">快速体验示范账号</div>
            <div class="flex flex-wrap gap-2">
              <button
                type="button"
                class="sg-btn-secondary px-3 py-1.5 text-xs cursor-pointer"
                @click="fillDemoChild('demo_child_a')"
              >
                示范账号 A（2 台设备）
              </button>
              <button
                type="button"
                class="sg-btn-secondary px-3 py-1.5 text-xs cursor-pointer"
                @click="fillDemoChild('demo_child_b')"
              >
                示范账号 B（1 台设备）
              </button>
            </div>
          </div>
        </form>

        <form v-else class="mt-6 space-y-3.5" @submit.prevent="handleRegister">
          <div class="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <div>
              <label class="block text-xs font-medium text-[#6E6558] mb-1">用户名</label>
              <input v-model="regUsername" type="text" required placeholder="3~64 位字符" class="sg-input w-full" />
            </div>
            <div>
              <label class="block text-xs font-medium text-[#6E6558] mb-1">您的称呼</label>
              <input v-model="regDisplayName" type="text" required placeholder="如：张先生" class="sg-input w-full" />
            </div>
          </div>

          <div class="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <div>
              <label class="block text-xs font-medium text-[#6E6558] mb-1">手机号（可选）</label>
              <input v-model="regPhone" type="tel" placeholder="方便紧急联系" class="sg-input w-full" />
            </div>
            <div>
              <label class="block text-xs font-medium text-[#6E6558] mb-1">所属社区</label>
              <select v-model="regCommunityId" class="sg-input w-full">
                <option v-for="c in communities" :key="c.id" :value="c.id">{{ c.name }}</option>
                <option v-if="communities.length === 0" :value="null">默认社区</option>
              </select>
            </div>
          </div>

          <div>
            <label class="block text-xs font-medium text-[#6E6558] mb-1">设置密码（至少 6 位）</label>
            <input v-model="regPassword" type="password" required placeholder="请输入密码" class="sg-input w-full" />
          </div>

          <button type="submit" class="sg-btn-primary w-full py-2.5 text-sm cursor-pointer" :disabled="submitting">
            {{ submitting ? '注册中...' : '注册并进入守护台' }}
          </button>
        </form>
      </section>
    </div>
  </div>
</template>
