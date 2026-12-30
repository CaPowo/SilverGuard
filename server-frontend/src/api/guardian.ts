import { apiDelete, apiGet, apiPatch, apiPost } from './http'
import type {
  BindingLogItem,
  BoundDeviceSummary,
  CommandType,
  DeviceOverviewData,
  PaginatedData,
  RemoteCommandItem,
  SecurityEventItem,
} from '@/types/api'

export const guardianApi = {
  listDevices: () => apiGet<{ items: BoundDeviceSummary[] }>('/api/v1/guardian/devices'),

  bindDevice: (payload: { bind_code: string; relation_label: string }) =>
    apiPost<{
      binding: {
        id: number
        device_id: string
        relation_label: string
        bind_role: 'OWNER' | 'MEMBER'
        elder_name: string
        device_model: string
      }
    }>('/api/v1/guardian/bindings', payload, { silentError: true }),

  updateBindingLabel: (deviceId: string, relation_label: string) =>
    apiPatch<{ binding_id: number; device_id: string; relation_label: string }>(
      `/api/v1/guardian/bindings/${deviceId}`,
      { relation_label }
    ),

  unbindDevice: (deviceId: string) =>
    apiDelete<{ unbound: boolean }>(`/api/v1/guardian/bindings/${deviceId}`),

  getDeviceOverview: (deviceId: string) =>
    apiGet<DeviceOverviewData>(`/api/v1/guardian/devices/${deviceId}/overview`),

  getBindingLogs: (deviceId: string, page = 1, page_size = 15) =>
    apiGet<PaginatedData<BindingLogItem>>(`/api/v1/guardian/devices/${deviceId}/binding-logs`, {
      params: { page, page_size },
    }),

  sendCommand: (
    deviceId: string,
    payload: {
      command_type: CommandType
      target_package?: string
      target_app_name?: string
      message?: string
    }
  ) =>
    apiPost<{ command: RemoteCommandItem; delivered_live: boolean }>(
      `/api/v1/guardian/devices/${deviceId}/commands`,
      payload
    ),

  handleEvent: (eventId: number) =>
    apiPost<{ event: SecurityEventItem }>(`/api/v1/guardian/events/${eventId}/handle`),

  removeDeviceApp: (deviceId: string, packageName: string) =>
    apiDelete<{ removed: boolean; package_name: string; health_score: number }>(
      `/api/v1/guardian/devices/${deviceId}/apps/${encodeURIComponent(packageName)}`
    ),
}
