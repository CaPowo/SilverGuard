<script setup lang="ts">
import { useRouter } from 'vue-router'
import { ArrowLeft, ShieldOff } from 'lucide-vue-next'
import { useAuthStore } from '@/stores/auth'

const auth = useAuthStore()
const router = useRouter()

function goHome() {
  router.replace(auth.isAdmin ? '/admin/intelligence' : '/guardian')
}
</script>

<template>
  <div class="min-h-screen bg-[#F5EEDC] flex items-center justify-center p-6">
    <div class="sg-card max-w-md w-full p-8 text-center">
      <div class="w-12 h-12 mx-auto rounded-full bg-[#FBECEB] text-[#B91C1C] flex items-center justify-center">
        <ShieldOff class="w-6 h-6" />
      </div>
      <h1 class="mt-4 text-lg font-bold text-[#26221C]">暂无该页面访问权限</h1>
      <p class="mt-2 text-sm text-[#6E6558] leading-relaxed">
        该页面仅向平台管理员开放。请返回您的亲情守护台，继续查看和守护已绑定的长辈手机。
      </p>
      <button
        type="button"
        class="mt-6 sg-btn-primary inline-flex items-center gap-2 px-5 py-2.5 text-sm cursor-pointer"
        @click="goHome"
      >
        <ArrowLeft class="w-4 h-4" />
        返回亲情守护台
      </button>
    </div>
  </div>
</template>
