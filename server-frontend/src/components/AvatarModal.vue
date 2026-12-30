<script setup lang="ts">
import { ref, watch } from 'vue'
import { Camera, Trash2, Upload, Volume2, X } from 'lucide-vue-next'
import { useAuthStore } from '@/stores/auth'
import { useToastStore } from '@/stores/toast'

const props = defineProps<{ open: boolean }>()
const emit = defineEmits<{ (e: 'close'): void }>()

const auth = useAuthStore()
const toast = useToastStore()

const previewData = ref('')
const saving = ref(false)
const fileInput = ref<HTMLInputElement | null>(null)

watch(
  () => props.open,
  (isOpen) => {
    if (isOpen) {
      previewData.value = auth.user?.avatar_data || ''
    }
  }
)

function compressImageToSquareDataUrl(file: File): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader()
    reader.onerror = () => reject(new Error('读取图片失败'))
    reader.onload = () => {
      const img = new Image()
      img.onerror = () => reject(new Error('不支持的图片格式'))
      img.onload = () => {
        const size = 240
        const canvas = document.createElement('canvas')
        canvas.width = size
        canvas.height = size
        const ctx = canvas.getContext('2d')
        if (!ctx) {
          reject(new Error('无法创建图片画布'))
          return
        }
        const side = Math.min(img.width, img.height)
        const sx = (img.width - side) / 2
        const sy = (img.height - side) / 2
        ctx.drawImage(img, sx, sy, side, side, 0, 0, size, size)
        resolve(canvas.toDataURL('image/jpeg', 0.84))
      }
      img.src = String(reader.result || '')
    }
    reader.readAsDataURL(file)
  })
}

async function handleFileSelect(ev: Event) {
  const input = ev.target as HTMLInputElement
  const file = input.files?.[0]
  if (!file) return
  if (!file.type.startsWith('image/')) {
    toast.warning('请选择图片文件（JPG / PNG / WebP）')
    return
  }
  try {
    previewData.value = await compressImageToSquareDataUrl(file)
  } catch (err) {
    toast.warning(err instanceof Error ? err.message : '图片处理失败')
  } finally {
    input.value = ''
  }
}

async function handleSave() {
  saving.value = true
  try {
    await auth.updateAvatar(previewData.value)
    toast.success('亲情头像已保存', '已实时同步到绑定的长辈端安全提示框')
    emit('close')
  } finally {
    saving.value = false
  }
}
</script>

<template>
  <Teleport to="body">
    <div
      v-if="open"
      class="fixed inset-0 z-50 flex items-center justify-center bg-[#26221C]/40 p-4"
      @click.self="emit('close')"
    >
      <div class="sg-card w-full max-w-md p-6 space-y-5">
        <div class="flex items-center justify-between">
          <div>
            <h3 class="text-base font-bold text-[#26221C]">设置亲情头像</h3>
            <p class="text-xs text-[#6E6558] mt-0.5">长辈端弹出拦截与语音提醒时，会直接展示您的照片让父母一眼认出</p>
          </div>
          <button type="button" class="text-[#968C7C] hover:text-[#26221C] cursor-pointer" @click="emit('close')">
            <X class="w-5 h-5" />
          </button>
        </div>

        <!-- Live Preview of Elder Overlay Card -->
        <div class="rounded-2xl border-2 border-[#B91C1C]/75 bg-[#FDFBF5] p-4 space-y-3 text-center">
          <div class="text-[11px] font-medium text-[#8A8070]">长辈端风险拦截弹窗实时预览</div>
          <div class="flex flex-col items-center gap-2">
            <div class="w-20 h-20 rounded-full overflow-hidden border-3 border-[#2D6A4F] bg-[#EFE6D2] flex items-center justify-center">
              <img v-if="previewData" :src="previewData" alt="亲情头像预览" class="w-full h-full object-cover" />
              <span v-else class="text-2xl font-bold text-[#2D6A4F]">
                {{ (auth.user?.display_name || auth.user?.username || '家').slice(0, 1) }}
              </span>
            </div>
            <div class="text-sm font-bold text-[#26221C]">
              {{ auth.user?.display_name || auth.user?.username }} 提醒您
            </div>
            <div class="inline-flex items-center gap-1.5 px-3 py-1 rounded-full bg-[#E6F2EC] text-[#2D6A4F] text-xs font-semibold">
              <Volume2 class="w-3.5 h-3.5" />
              <span>正在大声播报语音提醒 · 10秒后自动阻止</span>
            </div>
          </div>
        </div>

        <input ref="fileInput" type="file" accept="image/*" class="hidden" @change="handleFileSelect" />

        <div class="flex items-center gap-2.5">
          <button
            type="button"
            class="sg-btn-secondary flex-1 inline-flex items-center justify-center gap-1.5 py-2.5 text-xs font-semibold cursor-pointer"
            @click="fileInput?.click()"
          >
            <Upload class="w-3.5 h-3.5 text-[#2D6A4F]" />
            <span>{{ previewData ? '更换照片' : '上传清晰头像照片' }}</span>
          </button>
          <button
            v-if="previewData"
            type="button"
            class="sg-btn-secondary inline-flex items-center gap-1 px-3 py-2.5 text-xs text-[#B91C1C] cursor-pointer"
            @click="previewData = ''"
          >
            <Trash2 class="w-3.5 h-3.5" />
            <span>清除</span>
          </button>
        </div>

        <div class="flex items-center justify-between pt-2 border-t border-[#ECE4D2]">
          <span class="inline-flex items-center gap-1 text-[11px] text-[#8A8070]">
            <Camera class="w-3.5 h-3.5" /> 自动居中裁剪为清晰圆头像
          </span>
          <div class="flex items-center gap-2">
            <button type="button" class="sg-btn-secondary px-4 py-2 text-xs cursor-pointer" @click="emit('close')">取消</button>
            <button
              type="button"
              class="sg-btn-primary px-4 py-2 text-xs cursor-pointer"
              :disabled="saving"
              @click="handleSave"
            >
              {{ saving ? '同步中...' : '保存并同步长辈端' }}
            </button>
          </div>
        </div>
      </div>
    </div>
  </Teleport>
</template>
