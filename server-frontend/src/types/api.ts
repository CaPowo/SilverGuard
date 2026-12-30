export type UserRole = 'USER' | 'ADMIN'
export type RiskLevel = 'SAFE' | 'MEDIUM' | 'HIGH' | 'CRITICAL'
export type ControlStatus = 'NORMAL' | 'BLOCKED' | 'TRUSTED'
export type EventType = 'AD_POPUP' | 'ILLEGAL_JUMP' | 'SETTINGS_HIJACK' | 'BLOCKED_LAUNCH' | 'INSTALL_BLOCKED'
export type CommandType = 'VOICE_WARN' | 'BLOCK_APP' | 'TRUST_APP' | 'TRIGGER_SCAN'
export type CommunityVerdict = 'OBSERVING' | 'CONFIRMED_ROGUE' | 'FALSE_POSITIVE'
export type MlAlgorithm = 'rule_tree' | 'logistic_regression' | 'random_forest' | 'gbdt' | 'mlp'

export interface ApiEnvelope<T> {
  code: string
  message: string
  data: T
  request_id: string
}

export interface PaginationMeta {
  page: number
  page_size: number
  total: number
  total_pages: number
}

export interface PaginatedData<T> {
  items: T[]
  pagination: PaginationMeta
}

export interface CommunityItem {
  id: number
  code: string
  name: string
  city: string
  district: string
}

export interface UserProfile {
  id: string
  username: string
  phone?: string | null
  display_name: string
  avatar_data?: string
  role: UserRole
  community_id?: number | null
  is_active: boolean
  created_at: string
}

export interface AuthTokenData {
  access_token: string
  refresh_token: string
  token_type: string
  expires_in: number
  user: UserProfile
}

export interface HealthData {
  status: string
  service: string
  database_ok: boolean
  cache_backend: string
  cache_ok: boolean
  active_algorithm: string
  active_model_version: string
  threshold_low: number
  threshold_high: number
  active_llm_provider_count: number
  timestamp: number
}

export interface BoundDeviceSummary {
  binding_id: number
  device_id: string
  relation_label: string
  bind_role: 'OWNER' | 'MEMBER'
  elder_name: string
  device_model: string
  elder_online: boolean
  guard_enabled: boolean
  health_score: number
  high_risk_count: number
  today_event_count: number
  last_seen_at: string | null
}

export interface DeviceDetail {
  id: string
  elder_name: string
  device_model: string
  os_version: string
  community_id: number | null
  guard_enabled: boolean
  health_score: number
  online: boolean
  last_seen_at: string | null
}

export interface AppAuditItem {
  id: number
  device_id: string
  package_name: string
  app_name: string
  version_name: string
  installer_source: string
  is_sideloaded: boolean
  permissions: string[]
  high_risk_perms: string[]
  sensitive_behaviors: string[]
  blacklist_hit: boolean
  ml_score: number
  ml_algorithm: string
  ml_model_version: string
  feature_explanations: string[]
  llm_triggered: boolean
  cache_hit: boolean
  risk_score: number
  risk_level: RiskLevel
  analysis_engine: string
  summary: string
  mismatch_reason: string
  elder_speech: string
  child_advice: string
  control_status: ControlStatus
  updated_at: string | null
}

export interface SecurityEventItem {
  id: number
  device_id: string
  package_name: string
  app_name: string
  event_type: EventType
  risk_level: RiskLevel
  title: string
  captured_text: string
  jump_chain: string
  ai_analysis: string
  elder_speech: string
  analysis_engine: string
  handled: boolean
  handled_at: string | null
  created_at: string | null
}

export interface DeviceOverviewData {
  device: DeviceDetail
  stats: {
    total_apps: number
    high_risk_count: number
    blocked_count: number
    today_event_count: number
    ml_fast_pass_count: number
    cache_hit_count: number
    llm_verified_count: number
    token_saved_percent: number
    active_algorithm: string
    active_model_version: string
    threshold_low: number
    threshold_high: number
  }
  blocked_packages: string[]
  apps: AppAuditItem[]
  events: SecurityEventItem[]
}

export interface BindingLogItem {
  id: number
  action: string
  actor_user_id: string | null
  code_masked: string
  detail: string
  created_at: string | null
}

export interface ThreatIntelligenceItem {
  id: number
  package_name: string
  app_name: string
  affected_device_count: number
  total_event_count: number
  avg_risk_score: number
  max_risk_level: RiskLevel
  common_high_risk_perms: string[]
  latest_ai_summary: string
  community_verdict: CommunityVerdict
  first_seen_at: string | null
  last_seen_at: string | null
}

export interface AdminOverviewData {
  platform_metrics: {
    total_users: number
    total_devices: number
    online_devices: number
    guard_enabled_devices: number
    avg_health_score: number
    today_events_total: number
    critical_events_today: number
    feature_sample_count: number
    registered_model_count: number
    community_device_distribution: Record<string, number>
  }
  cost_funnel_metrics: {
    total_app_audits: number
    ml_fast_pass_count: number
    llm_triggered_count: number
    cache_saved_count: number
    llm_cache_reuse_hits: number
    effective_token_saved_percent: number
    active_algorithm: string
    active_model_version: string
    threshold_low: number
    threshold_high: number
  }
  event_type_breakdown: Record<EventType, number>
  top_threats: ThreatIntelligenceItem[]
  recent_high_risk_events: SecurityEventItem[]
}

export interface LlmProviderItem {
  id: number
  name: string
  provider_type: 'openai_compatible' | 'ollama'
  base_url: string
  model_name: string
  api_key_masked: string
  has_api_key: boolean
  priority: number
  timeout_seconds: number
  daily_token_limit: number | null
  daily_tokens_used: number
  daily_calls_count: number
  quota_date: string | null
  total_failures: number
  in_cooldown: boolean
  cooldown_until: string | null
  last_error: string
  is_enabled: boolean
  updated_at: string | null
}

export interface DynamicSystemConfig {
  ml_threshold_low: number
  ml_threshold_high: number
  auto_feedback_high_score: number
  auto_feedback_low_score: number
  bind_code_ttl_seconds: number
  device_heartbeat_ttl_seconds: number
  event_rate_limit_seconds: number
  login_max_attempts: number
  login_lock_seconds: number
  bind_max_attempts_per_min: number
  llm_enable_stage2: boolean
  llm_fallback_on_all_failed: boolean
  block_sideload_install: boolean
  auto_block_critical_apps: boolean
  overlay_auto_action_seconds: number
  llm_temperature: number
  llm_force_json_object: boolean
  llm_static_system_prompt: string
  llm_dynamic_system_prompt: string
  popup_keywords: string[]
  sensitive_settings_keywords: string[]
}

export interface FeatureSampleItem {
  id: number
  package_name: string
  app_name: string
  feature_schema_version: string
  is_sideloaded: boolean
  label: 0 | 1
  label_source: string
  sample_weight: number
  is_verified: boolean
  feature_vector: Record<string, number>
  updated_at: string | null
}

export interface MlModelVersionItem {
  id: number
  algorithm: MlAlgorithm
  version: string
  feature_schema_version: string
  training_sample_count: number
  metrics: {
    accuracy?: number
    precision?: number
    recall?: number
    f1?: number
    cv_f1?: number
    roc_auc?: number
    confusion_matrix?: number[][]
    note?: string
  }
  feature_importances: Record<string, number>
  is_active: boolean
  created_at: string | null
}

export interface SandboxComparisonItem {
  algorithm: MlAlgorithm
  model_version: string
  is_active: boolean
  score: number
  probability: number
  explanations: string[]
}

export interface AdminAuditLogItem {
  id: number
  admin_user_id: string | null
  action: string
  target_type: string
  target_id: string
  before_state: Record<string, unknown>
  after_state: Record<string, unknown>
  created_at: string | null
}

export interface RemoteCommandItem {
  id: number
  device_id: string
  issued_by_user_id: string | null
  command_type: CommandType
  target_package: string
  target_app_name: string
  message: string
  status: 'PENDING' | 'DELIVERED' | 'ACKED' | 'EXPIRED'
  created_at: string | null
  acked_at: string | null
}

export interface MlSampleSummary {
  total_samples: number
  rogue_samples: number
  benign_samples: number
  source_distribution: Record<string, number>
  feature_dim: number
  feature_labels: Record<string, string>
}

export interface MlSampleListData extends PaginatedData<FeatureSampleItem> {
  summary: MlSampleSummary
}

export interface MlModelsListData {
  supported_algorithms: MlAlgorithm[]
  active_algorithm: string
  active_model_version: string
  items: MlModelVersionItem[]
}

export interface MlTrainResultData {
  sample_count: number
  best_model_id: number | null
  active_algorithm: string
  active_model_version: string
  trained_models: MlModelVersionItem[]
}

export interface MlPredictPreviewData {
  app_name: string
  package_name: string
  feature_vector: Record<string, number>
  active_algorithm: string
  comparisons: SandboxComparisonItem[]
}

export interface LlmTestResultData {
  reachable: boolean
  latency_ms: number | null
  error: string | null
}

export interface LlmFetchModelsData {
  reachable: boolean
  models: string[]
  count: number
  latency_ms: number | null
  endpoint: string
  error: string | null
}

export interface LlmPromptSceneDefault {
  default_system_prompt: string
  sample_input: Record<string, unknown>
  output_schema: Record<string, string>
}

export interface LlmPromptDefaultsData {
  static: LlmPromptSceneDefault
  dynamic: LlmPromptSceneDefault
  default_temperature: number
  default_force_json_object: boolean
}

export interface LlmPromptTestResultData {
  ok: boolean
  provider_name: string
  model_name: string
  latency_ms: number
  tokens_used: number
  status_code: number
  raw_content: string
  parsed_json: Record<string, unknown> | null
  json_valid: boolean
  missing_fields: string[]
  error: string | null
}
