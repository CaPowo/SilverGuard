import { apiGet, apiPatch, apiPost } from './http'
import type { AuthTokenData, CommunityItem, HealthData, UserProfile } from '@/types/api'

export const authApi = {
  getHealth: () => apiGet<HealthData>('/api/v1/health', { silentError: true }),

  getCommunities: () => apiGet<{ items: CommunityItem[] }>('/api/v1/communities', { silentError: true }),

  login: (payload: { username: string; password: string; client_type?: 'web' | 'android' }) =>
    apiPost<AuthTokenData>(
      '/api/v1/auth/login',
      { ...payload, client_type: payload.client_type ?? 'web' },
      { silentError: true }
    ),

  register: (payload: {
    username: string
    password: string
    display_name: string
    phone?: string | null
    community_id?: number | null
  }) => apiPost<AuthTokenData>('/api/v1/auth/register', payload, { silentError: true }),

  logout: (refresh_token: string) =>
    apiPost<{ revoked: boolean }>('/api/v1/auth/logout', { refresh_token }, { silentError: true }),

  getMe: () => apiGet<{ user: UserProfile }>('/api/v1/auth/me', { silentError: true }),

  changePassword: (payload: { old_password: string; new_password: string }) =>
    apiPatch<{ updated: boolean }>('/api/v1/auth/password', payload),

  updateAvatar: (avatar_data: string) =>
    apiPatch<{ user: UserProfile }>('/api/v1/auth/avatar', { avatar_data }),
}
