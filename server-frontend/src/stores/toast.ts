import { defineStore } from 'pinia'
import { ref } from 'vue'

export type ToastKind = 'success' | 'info' | 'warning' | 'error' | 'alert'

export interface ToastItem {
  id: number
  kind: ToastKind
  title: string
  message: string
  actionLabel?: string
  actionRoute?: string
}

let nextId = 1

export const useToastStore = defineStore('toast', () => {
  const items = ref<ToastItem[]>([])

  function push(
    kind: ToastKind,
    title: string,
    message = '',
    options?: { durationMs?: number; actionLabel?: string; actionRoute?: string }
  ) {
    const id = nextId++
    items.value.push({
      id,
      kind,
      title,
      message,
      actionLabel: options?.actionLabel,
      actionRoute: options?.actionRoute,
    })
    const duration = options?.durationMs ?? (kind === 'alert' ? 9000 : kind === 'error' ? 5200 : 3600)
    if (duration > 0) {
      window.setTimeout(() => remove(id), duration)
    }
    return id
  }

  function remove(id: number) {
    items.value = items.value.filter((t) => t.id !== id)
  }

  return {
    items,
    push,
    remove,
    success: (title: string, message = '') => push('success', title, message),
    info: (title: string, message = '') => push('info', title, message),
    warning: (title: string, message = '') => push('warning', title, message),
    error: (title: string, message = '') => push('error', title, message),
    alert: (title: string, message = '', actionLabel?: string, actionRoute?: string) =>
      push('alert', title, message, { durationMs: 10000, actionLabel, actionRoute }),
  }
})
