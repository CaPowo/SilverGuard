<script setup lang="ts">
import { ref, watch } from 'vue'
import { X } from 'lucide-vue-next'
import { authApi } from '@/api/auth'
import { useToastStore } from '@/stores/toast'

const props = defineProps<{ open: boolean }>()
const emit = defineEmits<{ (e: 'close'): void }>()

const toast = useToastStore()
const oldPassword = ref('')
const newPassword = ref('')
const confirmPassword = ref('')
const submitting = ref(false)
const localError = ref('')

watch(
  () => props.open,
  (val) => {
    if (val) {
      oldPassword.value = ''
      newPassword.value = ''
      confirmPassword.value = ''
      localError.value = ''
    }
  }
)

async function submit() {
  localError.value = ''
  if (newPassword.value.length < 6) {
    localError.value = '新密码长度至少为 6 位'
    return
  }
  if (newPassword.value !== confirmPassword.value) {
    localError.value = '两次输入的新密码不一致'
    return
  }
  submitting.value = true
  try {
    await authApi.changePassword({
      old_password: oldPassword.value,
      new_password: newPassword.value,
    })
    toast.success('密码修改成功')
    emit('close')
  } catch (err) {
    localError.value = err instanceof Error ? err.message : '修改失败'
  } finally {
    submitting.value = false
  }
}
</script>

<template>
  <Teleport to="body">
    <div
      v-if="open"
      class="fixed inset-0 z-50 flex items-center justify-center bg-[#26221C]/35 p-4"
      @click.self="emit('close')"
    >
      <div class="sg-card w-full max-w-sm p-6">
        <div class="flex items-center justify-between">
          <h3 class="text-base font-bold text-[#26221C]">修改密码</h3>
          <button type="button" class="text-[#968C7C] hover:text-[#26221C] cursor-pointer" @click="emit('close')">
            <X class="w-5 h-5" />
          </button>
        </div>

        <form class="mt-4 space-y-3.5" @submit.prevent="submit">
          <div>
            <label class="block text-xs font-medium text-[#6E6558] mb-1">当前密码</label>
            <input v-model="oldPassword" type="password" required class="sg-input w-full" placeholder="请输入原密码" />
          </div>
          <div>
            <label class="block text-xs font-medium text-[#6E6558] mb-1">新密码（至少 6 位）</label>
            <input v-model="newPassword" type="password" required class="sg-input w-full" placeholder="请输入新密码" />
          </div>
          <div>
            <label class="block text-xs font-medium text-[#6E6558] mb-1">确认新密码</label>
            <input v-model="confirmPassword" type="password" required class="sg-input w-full" placeholder="再次输入新密码" />
          </div>

          <div v-if="localError" class="rounded-lg border border-[#ECC1BD] bg-[#FBECEB] px-3 py-2 text-xs text-[#B91C1C]">
            {{ localError }}
          </div>

          <div class="flex justify-end gap-2 pt-2">
            <button type="button" class="sg-btn-secondary px-4 py-2 text-xs cursor-pointer" @click="emit('close')">
              取消
            </button>
            <button type="submit" class="sg-btn-primary px-4 py-2 text-xs cursor-pointer" :disabled="submitting">
              {{ submitting ? '提交中...' : '确认修改' }}
            </button>
          </div>
        </form>
      </div>
    </div>
  </Teleport>
</template>
