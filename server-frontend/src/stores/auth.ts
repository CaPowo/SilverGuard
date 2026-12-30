import { defineStore } from 'pinia'
import { computed, ref } from 'vue'
import { authApi } from '@/api/auth'
import { ACCESS_TOKEN_KEY, REFRESH_TOKEN_KEY } from '@/api/http'
import type { AuthTokenData, UserProfile } from '@/types/api'

export const useAuthStore = defineStore('auth', () => {
  const user = ref<UserProfile | null>(null)
  const accessToken = ref<string>(localStorage.getItem(ACCESS_TOKEN_KEY) || '')
  const refreshToken = ref<string>(localStorage.getItem(REFRESH_TOKEN_KEY) || '')
  const initialized = ref(false)
  const bootstrapping = ref(false)

  const isAuthenticated = computed(() => Boolean(accessToken.value && user.value))
  const isAdmin = computed(() => user.value?.role === 'ADMIN')

  function applyTokens(data: AuthTokenData) {
    accessToken.value = data.access_token
    refreshToken.value = data.refresh_token
    user.value = data.user
    localStorage.setItem(ACCESS_TOKEN_KEY, data.access_token)
    localStorage.setItem(REFRESH_TOKEN_KEY, data.refresh_token)
    initialized.value = true
  }

  function clearSession() {
    user.value = null
    accessToken.value = ''
    refreshToken.value = ''
    localStorage.removeItem(ACCESS_TOKEN_KEY)
    localStorage.removeItem(REFRESH_TOKEN_KEY)
  }

  async function bootstrap() {
    if (initialized.value || bootstrapping.value) return
    bootstrapping.value = true
    try {
      const savedToken = localStorage.getItem(ACCESS_TOKEN_KEY)
      if (!savedToken) {
        clearSession()
        return
      }
      accessToken.value = savedToken
      refreshToken.value = localStorage.getItem(REFRESH_TOKEN_KEY) || ''
      const res = await authApi.getMe()
      user.value = res.user
    } catch {
      clearSession()
    } finally {
      initialized.value = true
      bootstrapping.value = false
    }
  }

  async function login(username: string, password: string) {
    const data = await authApi.login({ username, password, client_type: 'web' })
    applyTokens(data)
    return data
  }

  async function register(payload: {
    username: string
    password: string
    display_name: string
    phone?: string | null
    community_id?: number | null
  }) {
    const data = await authApi.register(payload)
    applyTokens(data)
    return data
  }

  async function updateAvatar(avatarData: string) {
    const res = await authApi.updateAvatar(avatarData)
    user.value = res.user
    return res.user
  }

  async function logout() {
    const rt = refreshToken.value
    clearSession()
    if (rt) {
      try {
        await authApi.logout(rt)
      } catch {
        // Ignore network errors on logout
      }
    }
  }

  return {
    user,
    accessToken,
    refreshToken,
    initialized,
    isAuthenticated,
    isAdmin,
    applyTokens,
    clearSession,
    bootstrap,
    login,
    register,
    updateAvatar,
    logout,
  }
})
