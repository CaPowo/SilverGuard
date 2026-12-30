<script setup lang="ts">
import { computed, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import {
  Cpu,
  FileSearch,
  HeartHandshake,
  KeyRound,
  LogOut,
  Menu,
  Radar,
  Shield,
  ShieldAlert,
  SlidersHorizontal,
  Sparkles,
  X,
} from 'lucide-vue-next'
import { useAuthStore } from '@/stores/auth'
import { useRealtimeStore } from '@/stores/realtime'
import PasswordModal from '@/components/PasswordModal.vue'

const auth = useAuthStore()
const realtime = useRealtimeStore()
const route = useRoute()
const router = useRouter()

const mobileNavOpen = ref(false)
const showPasswordModal = ref(false)

const navGroups = [
  {
    label: '社区联防',
    items: [
      { to: '/admin/intelligence', title: '反诈情报总览', icon: Radar },
      { to: '/admin/threats', title: '威胁情报库', icon: ShieldAlert },
    ],
  },
  {
    label: '模型与大模型',
    items: [
      { to: '/admin/ml-lab', title: '特征库与 5 算法实验', icon: Cpu },
      { to: '/admin/llm-pool', title: 'LLM 故障转移池', icon: Sparkles },
    ],
  },
  {
    label: '策略与审计',
    items: [
      { to: '/admin/configs', title: '动态策略与社区', icon: SlidersHorizontal },
      { to: '/admin/audit-logs', title: '全平台设备与审计', icon: FileSearch },
    ],
  },
]

const currentNavTitle = computed(() => {
  for (const g of navGroups) {
    const found = g.items.find((i) => i.to === route.path)
    if (found) return found.title
  }
  return '管理控制台'
})

async function handleLogout() {
  realtime.disconnect()
  await auth.logout()
  router.replace('/admin/login')
}
</script>

<template>
  <div class="min-h-screen bg-[#F5EEDC] text-[#26221C] flex">
    <!-- Calm Warm Oat Sidebar (#EFE6D2) -->
    <aside class="hidden lg:flex lg:flex-col lg:w-60 lg:shrink-0 bg-[#EFE6D2] border-r border-[#E4DAC3] sticky top-0 h-screen">
      <div class="px-5 h-15 flex items-center gap-2.5 border-b border-[#E4DAC3]">
        <div class="w-8 h-8 rounded-lg bg-[#2D6A4F] text-[#FDFBF5] flex items-center justify-center shrink-0">
          <Shield class="w-4 h-4" />
        </div>
        <div class="min-w-0">
          <div class="font-bold text-sm text-[#26221C] truncate">银龄守护盾</div>
          <div class="text-[11px] text-[#6E6558] truncate">平台管理中心</div>
        </div>
      </div>

      <nav class="flex-1 overflow-y-auto px-3 py-5 space-y-6">
        <div v-for="group in navGroups" :key="group.label">
          <div class="px-3 mb-1.5 text-[11px] font-medium text-[#968C7C]">
            {{ group.label }}
          </div>
          <div class="space-y-0.5">
            <RouterLink
              v-for="item in group.items"
              :key="item.to"
              :to="item.to"
              class="flex items-center gap-2.5 px-3 py-2 rounded-lg text-sm transition-colors"
              :class="
                route.path === item.to
                  ? 'bg-[#2D6A4F] text-[#FDFBF5] font-medium'
                  : 'text-[#4F473C] hover:bg-[#E5DAC2] hover:text-[#26221C]'
              "
            >
              <component
                :is="item.icon"
                class="w-4 h-4 shrink-0"
                :class="route.path === item.to ? 'text-[#FDFBF5]' : 'text-[#8B8171]'"
              />
              <span class="truncate">{{ item.title }}</span>
            </RouterLink>
          </div>
        </div>
      </nav>

      <div class="p-3 border-t border-[#E4DAC3] space-y-2">
        <RouterLink
          to="/guardian"
          class="flex items-center justify-center gap-2 w-full px-3 py-2 rounded-lg text-xs font-medium bg-[#FDFBF5] border border-[#DDD2BA] text-[#26221C] hover:bg-[#F7F1E3] transition-colors"
        >
          <HeartHandshake class="w-3.5 h-3.5 text-[#2D6A4F]" />
          <span>前往亲情守护台</span>
        </RouterLink>

        <div class="flex items-center justify-between px-2 pt-1">
          <span class="text-xs font-medium text-[#26221C] truncate">
            {{ auth.user?.display_name || auth.user?.username }}
          </span>
          <div class="flex items-center gap-1">
            <button
              type="button"
              title="修改密码"
              class="p-1.5 rounded-lg text-[#6E6558] hover:bg-[#E5DAC2] hover:text-[#26221C] cursor-pointer"
              @click="showPasswordModal = true"
            >
              <KeyRound class="w-3.5 h-3.5" />
            </button>
            <button
              type="button"
              title="退出"
              class="p-1.5 rounded-lg text-[#6E6558] hover:bg-[#E5DAC2] hover:text-[#B91C1C] cursor-pointer"
              @click="handleLogout"
            >
              <LogOut class="w-3.5 h-3.5" />
            </button>
          </div>
        </div>
      </div>
    </aside>

    <!-- Mobile Drawer -->
    <div v-if="mobileNavOpen" class="fixed inset-0 z-40 lg:hidden bg-[#26221C]/35" @click.self="mobileNavOpen = false">
      <aside class="w-64 h-full bg-[#EFE6D2] border-r border-[#E4DAC3] flex flex-col">
        <div class="px-5 h-15 flex items-center justify-between border-b border-[#E4DAC3]">
          <span class="font-bold text-sm text-[#26221C]">银龄守护盾 · 管理端</span>
          <button type="button" class="text-[#6E6558]" @click="mobileNavOpen = false">
            <X class="w-5 h-5" />
          </button>
        </div>
        <nav class="flex-1 overflow-y-auto px-3 py-4 space-y-5">
          <div v-for="group in navGroups" :key="group.label">
            <div class="px-3 mb-1.5 text-[11px] font-medium text-[#968C7C]">{{ group.label }}</div>
            <div class="space-y-0.5">
              <RouterLink
                v-for="item in group.items"
                :key="item.to"
                :to="item.to"
                class="flex items-center gap-2.5 px-3 py-2 rounded-lg text-sm"
                :class="route.path === item.to ? 'bg-[#2D6A4F] text-[#FDFBF5] font-medium' : 'text-[#4F473C]'"
                @click="mobileNavOpen = false"
              >
                <component :is="item.icon" class="w-4 h-4 shrink-0" />
                <span>{{ item.title }}</span>
              </RouterLink>
            </div>
          </div>
        </nav>
      </aside>
    </div>

    <!-- Main Content -->
    <div class="flex-1 min-w-0 flex flex-col">
      <header class="sticky top-0 z-20 h-15 bg-[#F5EEDC]/92 backdrop-blur-sm border-b border-[#E5DCC7] px-5 sm:px-8 flex items-center justify-between gap-4">
        <div class="flex items-center gap-3 min-w-0">
          <button type="button" class="lg:hidden sg-btn-secondary p-2 cursor-pointer" @click="mobileNavOpen = true">
            <Menu class="w-4 h-4" />
          </button>
          <h1 class="text-base font-bold text-[#26221C] truncate">{{ currentNavTitle }}</h1>
        </div>

        <div class="flex items-center gap-1.5 text-xs text-[#6E6558]">
          <span
            class="w-1.5 h-1.5 rounded-full"
            :class="realtime.status === 'connected' ? 'bg-[#2D6A4F]' : 'bg-[#B5AC9C]'"
          />
          <span>{{ realtime.status === 'connected' ? '实时在线' : '连接中' }}</span>
        </div>
      </header>

      <main class="flex-1 p-5 sm:p-8 max-w-7xl w-full mx-auto">
        <RouterView />
      </main>
    </div>

    <PasswordModal :open="showPasswordModal" @close="showPasswordModal = false" />
  </div>
</template>
