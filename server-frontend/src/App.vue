<script setup lang="ts">
import { useRouter } from 'vue-router'
import { AlertTriangle, CheckCircle2, Info, ShieldAlert, X } from 'lucide-vue-next'
import { useToastStore, type ToastKind } from '@/stores/toast'

const toast = useToastStore()
const router = useRouter()

function toneClass(kind: ToastKind): string {
  if (kind === 'alert' || kind === 'error') {
    return 'bg-[#FDFBF5] border-[#E6B8B4] text-[#26221C]'
  }
  return 'bg-[#FDFBF5] border-[#DDD2BA] text-[#26221C]'
}

function iconColor(kind: ToastKind): string {
  if (kind === 'alert' || kind === 'error') return 'text-[#B91C1C]'
  if (kind === 'success') return 'text-[#2D6A4F]'
  return 'text-[#6E6558]'
}

function goAction(id: number, routePath?: string) {
  toast.remove(id)
  if (routePath) {
    router.push(routePath)
  }
}
</script>

<template>
  <RouterView />

  <!-- Calm Top-Right Toast Stack -->
  <div class="fixed top-5 right-5 z-50 flex flex-col gap-2.5 w-[350px] max-w-[calc(100vw-2rem)] pointer-events-none">
    <TransitionGroup name="toast">
      <div
        v-for="item in toast.items"
        :key="item.id"
        class="pointer-events-auto rounded-xl border px-4 py-3 shadow-sm transition-all"
        :class="toneClass(item.kind)"
      >
        <div class="flex items-start gap-3">
          <div class="mt-0.5 shrink-0" :class="iconColor(item.kind)">
            <CheckCircle2 v-if="item.kind === 'success'" class="w-4 h-4" />
            <AlertTriangle v-else-if="item.kind === 'warning'" class="w-4 h-4" />
            <ShieldAlert v-else-if="item.kind === 'alert' || item.kind === 'error'" class="w-4 h-4" />
            <Info v-else class="w-4 h-4" />
          </div>
          <div class="flex-1 min-w-0">
            <div class="text-sm font-semibold leading-snug">{{ item.title }}</div>
            <p v-if="item.message" class="mt-0.5 text-xs text-[#6E6558] leading-relaxed break-words">
              {{ item.message }}
            </p>
            <button
              v-if="item.actionLabel && item.actionRoute"
              type="button"
              class="mt-1.5 inline-flex items-center text-xs font-semibold text-[#2D6A4F] hover:underline cursor-pointer"
              @click="goAction(item.id, item.actionRoute)"
            >
              {{ item.actionLabel }} →
            </button>
          </div>
          <button
            type="button"
            class="text-[#968C7C] hover:text-[#26221C] cursor-pointer"
            @click="toast.remove(item.id)"
          >
            <X class="w-4 h-4" />
          </button>
        </div>
      </div>
    </TransitionGroup>
  </div>
</template>

<style scoped>
.toast-enter-active,
.toast-leave-active {
  transition: all 0.2s ease;
}
.toast-enter-from {
  opacity: 0;
  transform: translateY(-6px);
}
.toast-leave-to {
  opacity: 0;
  transform: translateX(12px);
}
</style>
