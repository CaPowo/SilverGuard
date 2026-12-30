<script setup lang="ts">
import { ref, watch } from 'vue'
import { ShieldCheck, X } from 'lucide-vue-next'
import { guardianApi } from '@/api/guardian'
import { ApiClientError } from '@/api/http'
import { useToastStore } from '@/stores/toast'

const props = defineProps<{
  open: boolean
}>()

const emit = defineEmits<{
  (e: 'close'): void
  (e: 'bound', deviceId: string): void
}>()

const toast = useToastStore()
const bindCode = ref('')
const relationLabel = ref('妈妈的手机')
const submitting = ref(false)
const errorText = ref('')

const presets = ['妈妈的手机', '爸爸的手机', '奶奶的手机', '爷爷的手机']

watch(
  () => props.open,
  (val) => {
    if (val) {
      bindCode.value = ''
      errorText.value = ''
    }
  }
)

function onCodeInput(e: Event) {
  const target = e.target as HTMLInputElement
  bindCode.value = target.value.replace(/\D/g, '').slice(0, 6)
}

async function submit() {
  errorText.value = ''
  if (bindCode.value.length !== 6) {
    errorText.value = '请输入长辈端生成的完整 6 位数字绑定码'
    return
  }
  if (!relationLabel.value.trim()) {
    errorText.value = '请填写称呼备注，方便区分家中设备'
    return
  }

  submitting.value = true
  try {
    const res = await guardianApi.bindDevice({
      bind_code: bindCode.value,
      relation_label: relationLabel.value.trim(),
    })
    toast.success('绑定成功', `已关联「${res.binding.relation_label}」`)
    emit('bound', res.binding.device_id)
    emit('close')
  } catch (err) {
    if (err instanceof ApiClientError) {
      if (err.code === 'BIND_RATE_LIMITED') {
        errorText.value = '输入错误次数过多，请 1 分钟后再试。'
      } else if (err.code === 'BIND_CODE_EXPIRED_OR_INVALID') {
        errorText.value = '绑定码无效或已过期，请在长辈手机上重新获取。'
      } else {
        errorText.value = err.message
      }
    } else {
      errorText.value = '绑定失败，请稍后重试'
    }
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
      <div class="sg-card w-full max-w-md p-6">
        <div class="flex items-start justify-between gap-3">
          <div>
            <h3 class="text-base font-bold text-[#26221C]">绑定长辈手机</h3>
            <p class="text-xs text-[#6E6558] mt-1">输入长辈手机上的 6 位数字绑定码（10 分钟内有效）</p>
          </div>
          <button type="button" class="text-[#968C7C] hover:text-[#26221C] cursor-pointer" @click="emit('close')">
            <X class="w-5 h-5" />
          </button>
        </div>

        <form class="mt-5 space-y-4" @submit.prevent="submit">
          <div>
            <label class="block text-xs font-medium text-[#6E6558] mb-1.5">6 位绑定码</label>
            <input
              :value="bindCode"
              type="text"
              inputmode="numeric"
              maxlength="6"
              placeholder="000000"
              class="sg-input w-full text-center text-2xl font-bold tracking-[0.45em] tabular-nums py-3"
              @input="onCodeInput"
            />
          </div>

          <div>
            <label class="block text-xs font-medium text-[#6E6558] mb-1.5">设备备注</label>
            <input v-model="relationLabel" type="text" maxlength="64" placeholder="如：妈妈的手机" class="sg-input w-full" />
            <div class="mt-2 flex flex-wrap gap-1.5">
              <button
                v-for="tag in presets"
                :key="tag"
                type="button"
                class="px-2.5 py-1 rounded-full text-xs border transition-colors cursor-pointer"
                :class="
                  relationLabel === tag
                    ? 'bg-[#26221C] text-[#FDFBF5] border-[#26221C]'
                    : 'bg-transparent text-[#6E6558] border-[#DFD5BE] hover:bg-[#F7F1E3]'
                "
                @click="relationLabel = tag"
              >
                {{ tag }}
              </button>
            </div>
          </div>

          <div
            v-if="errorText"
            class="rounded-xl border border-[#ECC1BD] bg-[#FBECEB] px-3.5 py-2.5 text-xs text-[#B91C1C]"
          >
            {{ errorText }}
          </div>

          <div class="flex items-center justify-end gap-2 pt-2">
            <button type="button" class="sg-btn-secondary px-4 py-2 text-sm cursor-pointer" @click="emit('close')">
              取消
            </button>
            <button
              type="submit"
              class="sg-btn-primary inline-flex items-center gap-1.5 px-5 py-2 text-sm cursor-pointer"
              :disabled="submitting"
            >
              <ShieldCheck class="w-4 h-4" />
              {{ submitting ? '验证中...' : '确认绑定' }}
            </button>
          </div>
        </form>
      </div>
    </div>
  </Teleport>
</template>
