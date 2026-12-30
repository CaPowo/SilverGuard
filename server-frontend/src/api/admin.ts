import { apiDelete, apiGet, apiPatch, apiPost, apiPut } from './http'
import type {
  AdminAuditLogItem,
  AdminOverviewData,
  CommunityItem,
  CommunityVerdict,
  DeviceDetail,
  DynamicSystemConfig,
  FeatureSampleItem,
  LlmFetchModelsData,
  LlmPromptDefaultsData,
  LlmPromptTestResultData,
  LlmProviderItem,
  LlmTestResultData,
  MlAlgorithm,
  MlModelsListData,
  MlModelVersionItem,
  MlPredictPreviewData,
  MlSampleListData,
  MlTrainResultData,
  PaginatedData,
  SecurityEventItem,
  ThreatIntelligenceItem,
} from '@/types/api'

export interface LlmProviderCreatePayload {
  name: string
  provider_type: 'openai_compatible' | 'ollama'
  base_url: string
  model_name: string
  api_key: string
  priority: number
  timeout_seconds: number
  daily_token_limit: number | null
  is_enabled: boolean
}

export interface LlmProviderPatchPayload {
  name?: string
  provider_type?: 'openai_compatible' | 'ollama'
  base_url?: string
  model_name?: string
  api_key?: string
  priority?: number
  timeout_seconds?: number
  daily_token_limit?: number | null
  is_enabled?: boolean
}

export interface FeatureSamplePayload {
  package_name: string
  app_name: string
  permissions: string[]
  behaviors: string[]
  is_sideloaded: boolean
  label: 0 | 1
}

export const adminApi = {
  // Overview & Threat Intelligence
  getOverview: () => apiGet<AdminOverviewData>('/api/v1/admin/intelligence/overview'),

  listThreats: (params: { verdict?: string; page?: number; page_size?: number }) =>
    apiGet<PaginatedData<ThreatIntelligenceItem>>('/api/v1/admin/intelligence/threats', { params }),

  updateThreatVerdict: (packageName: string, payload: { community_verdict: CommunityVerdict; note?: string }) =>
    apiPatch<{ threat: ThreatIntelligenceItem }>(
      `/api/v1/admin/intelligence/threats/${encodeURIComponent(packageName)}`,
      payload
    ),

  // Multi-LLM Failover Pool
  listLlmProviders: () => apiGet<{ items: LlmProviderItem[] }>('/api/v1/admin/llm-providers'),

  createLlmProvider: (payload: LlmProviderCreatePayload) =>
    apiPost<{ provider: LlmProviderItem }>('/api/v1/admin/llm-providers', payload),

  updateLlmProvider: (providerId: number, payload: LlmProviderPatchPayload) =>
    apiPatch<{ provider: LlmProviderItem }>(`/api/v1/admin/llm-providers/${providerId}`, payload),

  deleteLlmProvider: (providerId: number) =>
    apiDelete<{ deleted: boolean }>(`/api/v1/admin/llm-providers/${providerId}`),

  testLlmProvider: (providerId: number) =>
    apiPost<LlmTestResultData>(`/api/v1/admin/llm-providers/${providerId}/test`),

  fetchLlmModels: (payload: {
    base_url: string
    api_key?: string
    provider_type: 'openai_compatible' | 'ollama'
    provider_id?: number | null
  }) => apiPost<LlmFetchModelsData>('/api/v1/admin/llm-providers/fetch-models', payload),

  getLlmPromptDefaults: () => apiGet<LlmPromptDefaultsData>('/api/v1/admin/llm-prompts/defaults'),

  testLlmPrompt: (payload: {
    scene: 'static' | 'dynamic'
    system_prompt: string
    sample_input: Record<string, unknown>
    provider_id?: number | null
    temperature?: number
    force_json_object?: boolean
  }) => apiPost<LlmPromptTestResultData>('/api/v1/admin/llm-providers/test-prompt', payload),

  resetLlmProviderCooldown: (providerId: number) =>
    apiPost<{ provider: LlmProviderItem }>(`/api/v1/admin/llm-providers/${providerId}/reset-cooldown`),

  // Dynamic System Configs & Communities
  getConfigs: () => apiGet<DynamicSystemConfig>('/api/v1/admin/configs'),

  updateConfigs: (payload: Partial<DynamicSystemConfig>) =>
    apiPut<DynamicSystemConfig>('/api/v1/admin/configs', payload),

  createCommunity: (payload: { code: string; name: string; city: string; district: string }) =>
    apiPost<{ community: CommunityItem }>('/api/v1/admin/communities', payload),

  // Dedicated ML Feature Library & Registry
  listMlSamples: (params: { label?: number; label_source?: string; page?: number; page_size?: number }) =>
    apiGet<MlSampleListData>('/api/v1/admin/ml/samples', { params }),

  createMlSample: (payload: FeatureSamplePayload) =>
    apiPost<{ sample: FeatureSampleItem }>('/api/v1/admin/ml/samples', payload),

  bulkImportMlSamples: (samples: FeatureSamplePayload[]) =>
    apiPost<{ imported_count: number }>('/api/v1/admin/ml/samples/bulk', { samples }),

  trainMlModels: (payload: { algorithms: MlAlgorithm[]; auto_activate_best: boolean }) =>
    apiPost<MlTrainResultData>('/api/v1/admin/ml/train', payload),

  listMlModels: () => apiGet<MlModelsListData>('/api/v1/admin/ml/models'),

  activateMlModel: (modelId: number) =>
    apiPost<{ active_algorithm: string; active_model_version: string; model: MlModelVersionItem }>(
      `/api/v1/admin/ml/models/${modelId}/activate`
    ),

  predictPreview: (payload: {
    package_name: string
    app_name: string
    permissions: string[]
    behaviors: string[]
    is_sideloaded: boolean
  }) => apiPost<MlPredictPreviewData>('/api/v1/admin/ml/predict-preview', payload),

  // Global Paginated Devices, Events & Audit Logs
  listDevices: (params: { community_id?: number; page?: number; page_size?: number }) =>
    apiGet<PaginatedData<DeviceDetail>>('/api/v1/admin/devices', { params }),

  listEvents: (params: { event_type?: string; risk_level?: string; page?: number; page_size?: number }) =>
    apiGet<PaginatedData<SecurityEventItem>>('/api/v1/admin/events', { params }),

  listAuditLogs: (params: { action?: string; page?: number; page_size?: number }) =>
    apiGet<PaginatedData<AdminAuditLogItem>>('/api/v1/admin/audit-logs', { params }),
}
