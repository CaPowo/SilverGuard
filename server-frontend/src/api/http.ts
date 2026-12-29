import axios, { type AxiosError, type AxiosRequestConfig, type InternalAxiosRequestConfig } from 'axios'
import type { ApiEnvelope, AuthTokenData } from '@/types/api'

export const ACCESS_TOKEN_KEY = 'sg_access_token'
export const REFRESH_TOKEN_KEY = 'sg_refresh_token'

export class ApiClientError extends Error {
  status: number
  code: string
  data: unknown
  requestId: string

  constructor(status: number, code: string, message: string, data?: unknown, requestId = '') {
    super(message)
    this.name = 'ApiClientError'
    this.status = status
    this.code = code
    this.data = data
    this.requestId = requestId
  }
}

interface ExtendedRequestConfig extends InternalAxiosRequestConfig {
  _retry?: boolean
  silentError?: boolean
}

export interface RequestOptions extends AxiosRequestConfig {
  silentError?: boolean
}

type AuthBridge = {
  onTokensRefreshed?: (data: AuthTokenData) => void
  onSessionExpired?: () => void
  onErrorToast?: (title: string, message: string) => void
}

const bridge: AuthBridge = {}

export function registerHttpBridge(hooks: AuthBridge) {
  Object.assign(bridge, hooks)
}

const ERROR_TITLE_MAP: Record<string, string> = {
  AUTH_LOGIN_LOCKED: '账号暂时锁定',
  AUTH_INVALID_CREDENTIALS: '账号或密码不正确',
  AUTH_USER_DISABLED: '账号已被停用',
  BIND_RATE_LIMITED: '绑定尝试过于频繁',
  BIND_CODE_EXPIRED_OR_INVALID: '绑定码无效或已过期',
  RBAC_ADMIN_REQUIRED: '需要管理员权限',
  RBAC_DEVICE_FORBIDDEN: '无权访问该设备',
  ML_INSUFFICIENT_SAMPLES: '样本数量或类别不足',
  RESOURCE_NOT_FOUND: '目标资源不存在',
  VALIDATION_ERROR: '输入参数格式有误',
  BAD_REQUEST: '请求参数不合法',
}

export const rawHttp = axios.create({
  baseURL: '',
  timeout: 25000,
  headers: {
    'Content-Type': 'application/json',
  },
})

let isRefreshing = false
let pendingQueue: Array<{
  resolve: (token: string) => void
  reject: (err: unknown) => void
}> = []

function flushQueue(err: unknown, token: string | null) {
  for (const waiter of pendingQueue) {
    if (err || !token) {
      waiter.reject(err)
    } else {
      waiter.resolve(token)
    }
  }
  pendingQueue = []
}

rawHttp.interceptors.request.use((config) => {
  const token = localStorage.getItem(ACCESS_TOKEN_KEY)
  if (token) {
    config.headers = config.headers || {}
    if (!config.headers.Authorization) {
      config.headers.Authorization = `Bearer ${token}`
    }
  }
  return config
})

rawHttp.interceptors.response.use(
  (response) => {
    const body = response.data as ApiEnvelope<unknown>
    if (body && typeof body === 'object' && typeof body.code === 'string') {
      if (body.code === 'OK') {
        return response
      }
      return Promise.reject(
        new ApiClientError(response.status, body.code, body.message || '请求失败', body.data, body.request_id || '')
      )
    }
    return response
  },
  async (error: AxiosError<ApiEnvelope<unknown>>) => {
    const originalConfig = error.config as ExtendedRequestConfig | undefined
    const status = error.response?.status ?? 0
    const envelope = error.response?.data
    const code = envelope?.code ?? (status === 0 ? 'NETWORK_ERROR' : 'HTTP_ERROR')
    const message =
      envelope?.message ?? (status === 0 ? '无法连接后端服务，请确认服务已启动' : error.message || '请求发生错误')
    const data = envelope?.data ?? null
    const requestId = envelope?.request_id ?? ''

    // Seamless 401 access token refresh with concurrent queue lock
    const refreshToken = localStorage.getItem(REFRESH_TOKEN_KEY)
    const isAuthRefreshUrl = originalConfig?.url?.includes('/api/v1/auth/refresh')
    if (status === 401 && code === 'AUTH_TOKEN_EXPIRED' && refreshToken && originalConfig && !originalConfig._retry && !isAuthRefreshUrl) {
      if (isRefreshing) {
        return new Promise((resolve, reject) => {
          pendingQueue.push({
            resolve: (newToken: string) => {
              originalConfig.headers.Authorization = `Bearer ${newToken}`
              resolve(rawHttp(originalConfig))
            },
            reject,
          })
        })
      }

      originalConfig._retry = true
      isRefreshing = true
      try {
        const refreshRes = await axios.post<ApiEnvelope<AuthTokenData>>('/api/v1/auth/refresh', {
          refresh_token: refreshToken,
        })
        const tokenData = refreshRes.data.data
        localStorage.setItem(ACCESS_TOKEN_KEY, tokenData.access_token)
        localStorage.setItem(REFRESH_TOKEN_KEY, tokenData.refresh_token)
        bridge.onTokensRefreshed?.(tokenData)
        flushQueue(null, tokenData.access_token)
        originalConfig.headers.Authorization = `Bearer ${tokenData.access_token}`
        return rawHttp(originalConfig)
      } catch (refreshErr) {
        localStorage.removeItem(ACCESS_TOKEN_KEY)
        localStorage.removeItem(REFRESH_TOKEN_KEY)
        flushQueue(refreshErr, null)
        bridge.onSessionExpired?.()
        return Promise.reject(
          new ApiClientError(401, 'AUTH_REFRESH_INVALID', '登录会话已过期，请重新登录', null, requestId)
        )
      } finally {
        isRefreshing = false
      }
    }

    if (status === 401 && (code === 'AUTH_TOKEN_INVALID' || code === 'AUTH_REFRESH_INVALID' || code === 'AUTH_TOKEN_MISSING')) {
      if (!originalConfig?.url?.includes('/api/v1/auth/login')) {
        localStorage.removeItem(ACCESS_TOKEN_KEY)
        localStorage.removeItem(REFRESH_TOKEN_KEY)
        bridge.onSessionExpired?.()
      }
    }

    const clientErr = new ApiClientError(status, code, message, data, requestId)
    if (!originalConfig?.silentError) {
      const title = ERROR_TITLE_MAP[code] || '操作未完成'
      bridge.onErrorToast?.(title, message)
    }
    return Promise.reject(clientErr)
  }
)

export async function apiGet<T>(url: string, config?: RequestOptions): Promise<T> {
  const res = await rawHttp.get<ApiEnvelope<T>>(url, config)
  return res.data.data
}

export async function apiPost<T>(url: string, payload?: unknown, config?: RequestOptions): Promise<T> {
  const res = await rawHttp.post<ApiEnvelope<T>>(url, payload, config)
  return res.data.data
}

export async function apiPatch<T>(url: string, payload?: unknown, config?: RequestOptions): Promise<T> {
  const res = await rawHttp.patch<ApiEnvelope<T>>(url, payload, config)
  return res.data.data
}

export async function apiPut<T>(url: string, payload?: unknown, config?: RequestOptions): Promise<T> {
  const res = await rawHttp.put<ApiEnvelope<T>>(url, payload, config)
  return res.data.data
}

export async function apiDelete<T>(url: string, config?: RequestOptions): Promise<T> {
  const res = await rawHttp.delete<ApiEnvelope<T>>(url, config)
  return res.data.data
}
