<script setup lang="ts">
import { ref } from 'vue'
import { useRouter } from 'vue-router'
import { KeyRound, LayoutDashboard, LogOut, Shield } from 'lucide-vue-next'
import { useAuthStore } from '@/stores/auth'
import { useRealtimeStore } from '@/stores/realtime'
import PasswordModal from '@/components/PasswordModal.vue'

const auth = useAuthStore()
const realtime = useRealtimeStore()
const router = useRouter()
const showPasswordModal = ref(false)

async function handleLogout() {
  realtime.disconnect()
  await auth.logout()
  router.replace('/login')
}
</script>

<template>
  <div class="min-h-screen bg-[#F5EEDC] text-[#26221C] flex flex-col">
    <!-- Calm, Airy Header (Blended warm parchment, minimal visual weight) -->
    <header class="sticky top-0 z-30 bg-[#F5EEDC]/92 backdrop-blur-sm border-b border-[#E5DCC7]">
      <div class="max-w-6xl mx-auto px-4 sm:px-6 h-15 flex items-center justify-between gap-4">
        <div class="flex items-center gap-2.5 min-w-0">
          <div class="w-8 h-8 rounded-lg bg-[#2D6A4F] text-[#FDFBF5] flex items-center justify-center shrink-0">
            <Shield class="w-4 h-4" />
          </div>
          <span class="font-bold text-base tracking-tight text-[#26221C]">银龄守护盾</span>
          <span
            class="hidden sm:inline-flex items-center gap-1.5 ml-2 text-xs text-[#6E6558]"
            :title="realtime.status === 'connected' ? '实时连接正常' : '正在连接'"
          >
            <span
              class="w-1.5 h-1.5 rounded-full"
              :class="realtime.status === 'connected' ? 'bg-[#2D6A4F]' : 'bg-[#B5AC9C]'"
            />
            <span>{{ realtime.status === 'connected' ? '守护在线' : '连接中' }}</span>
          </span>
        </div>

        <div class="flex items-center gap-2.5">
          <RouterLink
            v-if="auth.isAdmin"
            to="/admin/intelligence"
            class="sg-btn-secondary inline-flex items-center gap-1.5 px-3 py-1.5 text-xs"
          >
            <LayoutDashboard class="w-3.5 h-3.5 text-[#6E6558]" />
            <span>管理后台</span>
          </RouterLink>

          <span class="hidden sm:inline text-sm font-medium text-[#26221C] px-1">
            {{ auth.user?.display_name || auth.user?.username }}
          </span>

          <button
            type="button"
            title="修改密码"
            class="p-2 rounded-lg text-[#6E6558] hover:bg-[#EAE0CA] hover:text-[#26221C] transition-colors cursor-pointer"
            @click="showPasswordModal = true"
          >
            <KeyRound class="w-4 h-4" />
          </button>

          <button
            type="button"
            class="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg text-xs text-[#6E6558] hover:bg-[#EAE0CA] hover:text-[#26221C] transition-colors cursor-pointer"
            @click="handleLogout"
          >
            <LogOut class="w-3.5 h-3.5" />
            <span class="hidden sm:inline">退出</span>
          </button>
        </div>
      </div>
    </header>

    <main class="flex-1 max-w-6xl w-full mx-auto px-4 sm:px-6 py-7">
      <RouterView />
    </main>

    <PasswordModal :open="showPasswordModal" @close="showPasswordModal = false" />
  </div>
</template>
