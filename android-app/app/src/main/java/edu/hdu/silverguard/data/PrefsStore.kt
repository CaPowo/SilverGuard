package edu.hdu.silverguard.data

import android.content.Context
import android.content.SharedPreferences
import java.util.UUID

enum class AppRole(val key: String) {
    UNSET(""),
    ELDER("ELDER"),
    CHILD("CHILD");

    companion object {
        fun fromKey(raw: String?): AppRole = entries.firstOrNull { it.key == raw } ?: UNSET
    }
}

class PrefsStore(context: Context) {
    private val prefs: SharedPreferences =
        context.applicationContext.getSharedPreferences("silverguard_prefs", Context.MODE_PRIVATE)

    var serverUrl: String
        get() = normalizeUrl(prefs.getString(KEY_SERVER_URL, DEFAULT_SERVER_URL) ?: DEFAULT_SERVER_URL)
        set(value) = prefs.edit().putString(KEY_SERVER_URL, normalizeUrl(value)).apply()

    fun wsBaseUrl(): String {
        val base = serverUrl
        return when {
            base.startsWith("https://", ignoreCase = true) -> "wss://" + base.removePrefix("https://")
            base.startsWith("http://", ignoreCase = true) -> "ws://" + base.removePrefix("http://")
            else -> "ws://$base"
        }
    }

    var role: AppRole
        get() = AppRole.fromKey(prefs.getString(KEY_ROLE, ""))
        set(value) = prefs.edit().putString(KEY_ROLE, value.key).apply()

    // ---------- Elder Device Credentials ----------
    val deviceUid: String
        get() {
            val existing = prefs.getString(KEY_DEVICE_UID, null)
            if (!existing.isNullOrBlank()) return existing
            val created = "sg-and-${UUID.randomUUID().toString().replace("-", "").take(16)}"
            prefs.edit().putString(KEY_DEVICE_UID, created).apply()
            return created
        }

    var deviceId: String?
        get() = prefs.getString(KEY_DEVICE_ID, null)?.takeIf { it.isNotBlank() }
        set(value) = prefs.edit().putString(KEY_DEVICE_ID, value ?: "").apply()

    var deviceToken: String?
        get() = prefs.getString(KEY_DEVICE_TOKEN, null)?.takeIf { it.isNotBlank() }
        set(value) = prefs.edit().putString(KEY_DEVICE_TOKEN, value ?: "").apply()

    var elderName: String
        get() = prefs.getString(KEY_ELDER_NAME, "家中长辈")?.takeIf { it.isNotBlank() } ?: "家中长辈"
        set(value) = prefs.edit().putString(KEY_ELDER_NAME, value.trim().ifBlank { "家中长辈" }).apply()

    var ttsEnabled: Boolean
        get() = prefs.getBoolean(KEY_TTS_ENABLED, true)
        set(value) = prefs.edit().putBoolean(KEY_TTS_ENABLED, value).apply()

    var boundGuardians: List<String>
        get() = prefs.getString(KEY_BOUND_GUARDIANS, "")
            ?.split("|")
            ?.map { it.trim() }
            ?.filter { it.isNotBlank() }
            ?: emptyList()
        set(value) = prefs.edit().putString(KEY_BOUND_GUARDIANS, value.joinToString("|")).apply()

    var blockedPackages: Set<String>
        get() = (prefs.getStringSet(KEY_BLOCKED_PACKAGES, emptySet()) ?: emptySet())
            .map { it.trim() }
            .filter { it.isNotBlank() }
            .toSet()
        set(value) = prefs.edit()
            .putStringSet(KEY_BLOCKED_PACKAGES, value.map { it.trim() }.filter { it.isNotBlank() }.toSet())
            .apply()

    fun hasElderCredentials(): Boolean = !deviceId.isNullOrBlank() && !deviceToken.isNullOrBlank()

    fun clearElderCredentials() {
        prefs.edit()
            .remove(KEY_DEVICE_ID)
            .remove(KEY_DEVICE_TOKEN)
            .remove(KEY_BOUND_GUARDIANS)
            .remove(KEY_BLOCKED_PACKAGES)
            .apply()
    }

    // ---------- Child Account Session ----------
    var accessToken: String?
        get() = prefs.getString(KEY_ACCESS_TOKEN, null)?.takeIf { it.isNotBlank() }
        set(value) = prefs.edit().putString(KEY_ACCESS_TOKEN, value ?: "").apply()

    var refreshToken: String?
        get() = prefs.getString(KEY_REFRESH_TOKEN, null)?.takeIf { it.isNotBlank() }
        set(value) = prefs.edit().putString(KEY_REFRESH_TOKEN, value ?: "").apply()

    var userId: String?
        get() = prefs.getString(KEY_USER_ID, null)?.takeIf { it.isNotBlank() }
        set(value) = prefs.edit().putString(KEY_USER_ID, value ?: "").apply()

    var username: String
        get() = prefs.getString(KEY_USERNAME, "") ?: ""
        set(value) = prefs.edit().putString(KEY_USERNAME, value).apply()

    var displayName: String
        get() = prefs.getString(KEY_DISPLAY_NAME, "") ?: ""
        set(value) = prefs.edit().putString(KEY_DISPLAY_NAME, value).apply()

    var userRole: String
        get() = prefs.getString(KEY_USER_ROLE, "USER") ?: "USER"
        set(value) = prefs.edit().putString(KEY_USER_ROLE, value).apply()

    var selectedChildDeviceId: String?
        get() = prefs.getString(KEY_SELECTED_DEVICE_ID, null)?.takeIf { it.isNotBlank() }
        set(value) = prefs.edit().putString(KEY_SELECTED_DEVICE_ID, value ?: "").apply()

    fun hasChildSession(): Boolean = !accessToken.isNullOrBlank() && !refreshToken.isNullOrBlank()

    fun saveChildSession(
        access: String,
        refresh: String,
        uid: String,
        uname: String,
        dname: String,
        roleStr: String
    ) {
        prefs.edit()
            .putString(KEY_ACCESS_TOKEN, access)
            .putString(KEY_REFRESH_TOKEN, refresh)
            .putString(KEY_USER_ID, uid)
            .putString(KEY_USERNAME, uname)
            .putString(KEY_DISPLAY_NAME, dname)
            .putString(KEY_USER_ROLE, roleStr)
            .apply()
    }

    fun clearChildSession() {
        prefs.edit()
            .remove(KEY_ACCESS_TOKEN)
            .remove(KEY_REFRESH_TOKEN)
            .remove(KEY_USER_ID)
            .remove(KEY_USERNAME)
            .remove(KEY_DISPLAY_NAME)
            .remove(KEY_USER_ROLE)
            .remove(KEY_SELECTED_DEVICE_ID)
            .apply()
    }

    companion object {
        const val DEFAULT_SERVER_URL = "http://10.0.2.2:8000"

        private const val KEY_SERVER_URL = "server_url"
        private const val KEY_ROLE = "app_role"
        private const val KEY_DEVICE_UID = "elder_device_uid"
        private const val KEY_DEVICE_ID = "elder_device_id"
        private const val KEY_DEVICE_TOKEN = "elder_device_token"
        private const val KEY_ELDER_NAME = "elder_name"
        private const val KEY_TTS_ENABLED = "elder_tts_enabled"
        private const val KEY_BOUND_GUARDIANS = "elder_bound_guardians"
        private const val KEY_BLOCKED_PACKAGES = "elder_blocked_packages"
        private const val KEY_ACCESS_TOKEN = "child_access_token"
        private const val KEY_REFRESH_TOKEN = "child_refresh_token"
        private const val KEY_USER_ID = "child_user_id"
        private const val KEY_USERNAME = "child_username"
        private const val KEY_DISPLAY_NAME = "child_display_name"
        private const val KEY_USER_ROLE = "child_user_role"
        private const val KEY_SELECTED_DEVICE_ID = "child_selected_device_id"

        fun normalizeUrl(raw: String): String {
            val trimmed = raw.trim().trimEnd('/')
            if (trimmed.isBlank()) return DEFAULT_SERVER_URL
            return if (trimmed.startsWith("http://") || trimmed.startsWith("https://")) {
                trimmed
            } else {
                "http://$trimmed"
            }
        }
    }
}
