import { defineStore } from 'pinia'
import { ref } from 'vue'
import { useAuthStore } from './auth'
import { useToastStore } from './toast'
import type { SecurityEventItem } from '@/types/api'

export type WsStatus = 'disconnected' | 'connecting' | 'connected'

export interface WsEnvelope {
  type: string
  device_id?: string
  event?: SecurityEventItem
  command_id?: number
  status?: string
  health_score?: number
  online?: boolean
  guard_enabled?: boolean
  [key: string]: unknown
}

type WsListener = (msg: WsEnvelope) => void

export const useRealtimeStore = defineStore('realtime', () => {
  const status = ref<WsStatus>('disconnected')
  const lastPongAt = ref<number | null>(null)
  const lastMessage = ref<WsEnvelope | null>(null)
  const adminThreatFeed = ref<SecurityEventItem[]>([])

  let ws: WebSocket | null = null
  let pingTimer: number | null = null
  let reconnectTimer: number | null = null
  let backoffMs = 1000
  let manualClose = false
  const listeners = new Set<WsListener>()

  function subscribe(fn: WsListener): () => void {
    listeners.add(fn)
    return () => listeners.delete(fn)
  }

  function clearTimers() {
    if (pingTimer !== null) {
      window.clearInterval(pingTimer)
      pingTimer = null
    }
    if (reconnectTimer !== null) {
      window.clearTimeout(reconnectTimer)
      reconnectTimer = null
    }
  }

  function buildWsUrl(token: string): string {
    const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:'
    return `${protocol}//${window.location.host}/ws/v1/user?token=${encodeURIComponent(token)}`
  }

  function connect() {
    const auth = useAuthStore()
    if (!auth.accessToken || !auth.isAuthenticated) return
    if (ws && (ws.readyState === WebSocket.OPEN || ws.readyState === WebSocket.CONNECTING)) {
      return
    }

    manualClose = false
    clearTimers()
    status.value = 'connecting'

    const socket = new WebSocket(buildWsUrl(auth.accessToken))
    ws = socket

    socket.onopen = () => {
      status.value = 'connected'
      backoffMs = 1000
      lastPongAt.value = Date.now()
      pingTimer = window.setInterval(() => {
        if (ws && ws.readyState === WebSocket.OPEN) {
          ws.send('ping')
        }
      }, 25000)
    }

    socket.onmessage = (ev) => {
      let msg: WsEnvelope
      try {
        msg = JSON.parse(ev.data) as WsEnvelope
      } catch {
        return
      }
      if (msg.type === 'PONG') {
        lastPongAt.value = Date.now()
        return
      }

      lastMessage.value = msg
      const toast = useToastStore()

      if (msg.type === 'NEW_EVENT' && msg.event) {
        toast.alert(
          `长辈设备安全告警：${msg.event.app_name || msg.event.package_name}`,
          msg.event.title,
          '查看守护台',
          '/guardian'
        )
      } else if (msg.type === 'ADMIN_THREAT_UPDATE' && msg.event) {
        adminThreatFeed.value = [msg.event, ...adminThreatFeed.value.filter((e) => e.id !== msg.event!.id)].slice(
          0,
          30
        )
        toast.alert(
          `社区实时高危情报：${msg.event.app_name || msg.event.package_name}`,
          msg.event.title,
          '查看大屏',
          '/admin/intelligence'
        )
      } else if (msg.type === 'COMMAND_ACKED') {
        toast.success('长辈手机已收到指令', '提醒或拦截操作已在长辈手机生效')
      }

      for (const fn of listeners) {
        try {
          fn(msg)
        } catch {
          // isolate subscriber failures
        }
      }
    }

    socket.onclose = () => {
      clearTimers()
      ws = null
      status.value = 'disconnected'
      if (!manualClose && auth.isAuthenticated) {
        const delay = backoffMs
        backoffMs = Math.min(15000, backoffMs * 2)
        reconnectTimer = window.setTimeout(() => connect(), delay)
      }
    }

    socket.onerror = () => {
      socket.close()
    }
  }

  function disconnect() {
    manualClose = true
    clearTimers()
    if (ws) {
      ws.close()
      ws = null
    }
    status.value = 'disconnected'
  }

  function seedAdminFeed(events: SecurityEventItem[]) {
    if (adminThreatFeed.value.length === 0 && events.length > 0) {
      adminThreatFeed.value = events.slice(0, 30)
    }
  }

  return {
    status,
    lastPongAt,
    lastMessage,
    adminThreatFeed,
    connect,
    disconnect,
    subscribe,
    seedAdminFeed,
  }
})
