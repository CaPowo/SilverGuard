package edu.hdu.silverguard.data.model

import com.google.gson.annotations.SerializedName

data class ApiEnvelope<T>(
    val code: String = "",
    val message: String = "",
    val data: T? = null,
    @SerializedName("request_id") val requestId: String? = null
)

data class HealthData(
    val status: String = "",
    val service: String = "",
    @SerializedName("database_ok") val databaseOk: Boolean = false,
    @SerializedName("cache_ok") val cacheOk: Boolean = false
)

// ==================== Auth DTOs ====================

data class UserDto(
    val id: String = "",
    val username: String = "",
    val phone: String? = null,
    @SerializedName("display_name") val displayName: String = "",
    @SerializedName("avatar_data") val avatarData: String = "",
    val role: String = "USER",
    @SerializedName("community_id") val communityId: Int? = null,
    @SerializedName("is_active") val isActive: Boolean = true
)

data class UserWrapperData(
    val user: UserDto = UserDto()
)

data class AuthData(
    @SerializedName("access_token") val accessToken: String = "",
    @SerializedName("refresh_token") val refreshToken: String = "",
    @SerializedName("token_type") val tokenType: String = "bearer",
    @SerializedName("expires_in") val expiresIn: Int = 7200,
    val user: UserDto = UserDto()
)

// ==================== Elder DTOs ====================

data class ElderDeviceDto(
    val id: String = "",
    @SerializedName("elder_name") val elderName: String = "家中长辈",
    @SerializedName("device_model") val deviceModel: String = "",
    @SerializedName("os_version") val osVersion: String = "",
    @SerializedName("community_id") val communityId: Int? = null,
    @SerializedName("guard_enabled") val guardEnabled: Boolean = false,
    @SerializedName("health_score") val healthScore: Int = 100,
    val online: Boolean = true,
    @SerializedName("last_seen_at") val lastSeenAt: String? = null
)

data class RegisterDeviceData(
    val device: ElderDeviceDto = ElderDeviceDto(),
    @SerializedName("device_token") val deviceToken: String = "",
    @SerializedName("bound_guardian_count") val boundGuardianCount: Int = 0,
    @SerializedName("bound_guardians") val boundGuardians: List<String> = emptyList(),
    @SerializedName("primary_guardian_name") val primaryGuardianName: String = "",
    @SerializedName("primary_guardian_avatar") val primaryGuardianAvatar: String = "",
    @SerializedName("overlay_auto_action_seconds") val overlayAutoActionSeconds: Int = 10
)

data class BindCodeData(
    @SerializedName("bind_code") val bindCode: String = "",
    @SerializedName("expires_in") val expiresIn: Int = 600,
    @SerializedName("expires_at") val expiresAt: Long = 0L
)

data class HeartbeatData(
    val online: Boolean = true,
    @SerializedName("guard_enabled") val guardEnabled: Boolean = false,
    @SerializedName("health_score") val healthScore: Int = 100,
    @SerializedName("audited_packages") val auditedPackages: List<String> = emptyList(),
    @SerializedName("blocked_packages") val blockedPackages: List<String> = emptyList(),
    @SerializedName("trusted_packages") val trustedPackages: List<String> = emptyList(),
    @SerializedName("bound_guardian_count") val boundGuardianCount: Int = 0,
    @SerializedName("bound_guardians") val boundGuardians: List<String> = emptyList(),
    @SerializedName("primary_guardian_name") val primaryGuardianName: String = "",
    @SerializedName("primary_guardian_avatar") val primaryGuardianAvatar: String = "",
    @SerializedName("overlay_auto_action_seconds") val overlayAutoActionSeconds: Int = 10
)

data class AppScanItemReq(
    @SerializedName("package_name") val packageName: String,
    @SerializedName("app_name") val appName: String,
    @SerializedName("version_name") val versionName: String,
    @SerializedName("installer_source") val installerSource: String,
    @SerializedName("is_sideloaded") val isSideloaded: Boolean,
    val permissions: List<String>,
    @SerializedName("sensitive_behaviors") val sensitiveBehaviors: List<String>,
    @SerializedName("blacklist_hit") val blacklistHit: Boolean = false,
    @SerializedName("signing_cert_sha256") val signingCertSha256: String = "",
    @SerializedName("is_system_app") val isSystemApp: Boolean = false
)

data class AppAuditDto(
    val id: Long = 0,
    @SerializedName("device_id") val deviceId: String = "",
    @SerializedName("package_name") val packageName: String = "",
    @SerializedName("app_name") val appName: String = "",
    @SerializedName("version_name") val versionName: String? = "",
    @SerializedName("installer_source") val installerSource: String? = "",
    @SerializedName("is_sideloaded") val isSideloaded: Boolean = false,
    val permissions: List<String> = emptyList(),
    @SerializedName("high_risk_perms") val highRiskPerms: List<String> = emptyList(),
    @SerializedName("sensitive_behaviors") val sensitiveBehaviors: List<String> = emptyList(),
    @SerializedName("risk_score") val riskScore: Int = 0,
    @SerializedName("risk_level") val riskLevel: String = "SAFE",
    val summary: String = "",
    @SerializedName("mismatch_reason") val mismatchReason: String = "",
    @SerializedName("elder_speech") val elderSpeech: String = "",
    @SerializedName("child_advice") val childAdvice: String = "",
    @SerializedName("control_status") val controlStatus: String = "NORMAL",
    @SerializedName("updated_at") val updatedAt: String? = null
)

data class AppScanData(
    @SerializedName("health_score") val healthScore: Int = 100,
    @SerializedName("high_risk_count") val highRiskCount: Int = 0,
    @SerializedName("auto_blocked_packages") val autoBlockedPackages: List<String> = emptyList(),
    @SerializedName("blocked_packages") val blockedPackages: List<String> = emptyList(),
    @SerializedName("audited_packages") val auditedPackages: List<String> = emptyList(),
    val apps: List<AppAuditDto> = emptyList()
)

data class AppUninstalledData(
    val removed: Boolean = false,
    @SerializedName("package_name") val packageName: String = "",
    @SerializedName("health_score") val healthScore: Int = 100
)

data class WindowTelemetryReq(
    @SerializedName("package_name") val packageName: String,
    @SerializedName("app_name") val appName: String,
    @SerializedName("class_name") val className: String,
    @SerializedName("visible_text") val visibleText: String,
    @SerializedName("jump_chain") val jumpChain: String
)

data class DirectiveDto(
    val action: String = "NOOP",
    @SerializedName("risk_level") val riskLevel: String = "SAFE",
    val title: String = "",
    val message: String = "",
    @SerializedName("elder_speech") val elderSpeech: String = "",
    @SerializedName("auto_action_seconds") val autoActionSeconds: Int = 10,
    @SerializedName("target_package") val targetPackage: String? = null,
    @SerializedName("event_id") val eventId: Long? = null
)

data class SecurityEventDto(
    val id: Long = 0,
    @SerializedName("device_id") val deviceId: String = "",
    @SerializedName("event_type") val eventType: String = "",
    @SerializedName("risk_level") val riskLevel: String = "HIGH",
    @SerializedName("package_name") val packageName: String = "",
    @SerializedName("app_name") val appName: String = "",
    @SerializedName("evidence_text") val evidenceText: String? = "",
    @SerializedName("jump_chain") val jumpChain: String? = "",
    @SerializedName("ai_analysis") val aiAnalysis: String? = "",
    @SerializedName("elder_speech") val elderSpeech: String? = "",
    val handled: Boolean = false,
    @SerializedName("created_at") val createdAt: String? = null
)

data class WindowTelemetryData(
    val throttled: Boolean = false,
    @SerializedName("detected_event_type") val detectedEventType: String? = null,
    @SerializedName("health_score") val healthScore: Int = 100,
    val directive: DirectiveDto = DirectiveDto(),
    val event: SecurityEventDto? = null
)

data class RemoteCommandDto(
    val id: Long = 0,
    @SerializedName("device_id") val deviceId: String = "",
    @SerializedName("command_type") val commandType: String = "",
    @SerializedName("target_package") val targetPackage: String? = null,
    @SerializedName("target_app_name") val targetAppName: String? = null,
    val message: String? = null,
    val status: String = "PENDING",
    @SerializedName("created_at") val createdAt: String? = null
)

data class PendingCommandsData(
    val items: List<RemoteCommandDto> = emptyList()
)

data class CommandAckData(
    val command: RemoteCommandDto = RemoteCommandDto()
)

// ==================== Guardian (Child) DTOs ====================

data class GuardianDeviceSummaryDto(
    @SerializedName("binding_id") val bindingId: Long = 0,
    @SerializedName("device_id") val deviceId: String = "",
    @SerializedName("relation_label") val relationLabel: String = "",
    @SerializedName("bind_role") val bindRole: String = "OWNER",
    @SerializedName("elder_name") val elderName: String = "",
    @SerializedName("device_model") val deviceModel: String = "",
    @SerializedName("elder_online") val elderOnline: Boolean = false,
    @SerializedName("guard_enabled") val guardEnabled: Boolean = false,
    @SerializedName("health_score") val healthScore: Int = 100,
    @SerializedName("high_risk_count") val highRiskCount: Int = 0,
    @SerializedName("today_event_count") val todayEventCount: Int = 0,
    @SerializedName("last_seen_at") val lastSeenAt: String? = null
)

data class GuardianDevicesData(
    val items: List<GuardianDeviceSummaryDto> = emptyList()
)

data class BindingCreatedDto(
    val id: Long = 0,
    @SerializedName("device_id") val deviceId: String = "",
    @SerializedName("relation_label") val relationLabel: String = "",
    @SerializedName("bind_role") val bindRole: String = "OWNER",
    @SerializedName("elder_name") val elderName: String = "",
    @SerializedName("device_model") val deviceModel: String = ""
)

data class BindDeviceData(
    val binding: BindingCreatedDto = BindingCreatedDto()
)

data class DeviceOverviewStatsDto(
    @SerializedName("total_apps") val totalApps: Int = 0,
    @SerializedName("high_risk_count") val highRiskCount: Int = 0,
    @SerializedName("blocked_count") val blockedCount: Int = 0,
    @SerializedName("today_event_count") val todayEventCount: Int = 0
)

data class DeviceOverviewData(
    val device: ElderDeviceDto = ElderDeviceDto(),
    val stats: DeviceOverviewStatsDto = DeviceOverviewStatsDto(),
    @SerializedName("blocked_packages") val blockedPackages: List<String> = emptyList(),
    val apps: List<AppAuditDto> = emptyList(),
    val events: List<SecurityEventDto> = emptyList()
)

data class CommandDispatchData(
    val command: RemoteCommandDto = RemoteCommandDto(),
    @SerializedName("delivered_live") val deliveredLive: Boolean = false
)

data class HandleEventData(
    val event: SecurityEventDto = SecurityEventDto()
)
