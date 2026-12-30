package edu.hdu.silverguard.data

import com.google.gson.Gson
import com.google.gson.JsonParser
import com.google.gson.reflect.TypeToken
import edu.hdu.silverguard.data.model.*
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import kotlinx.coroutines.withContext
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.RequestBody.Companion.toRequestBody
import java.io.IOException
import java.lang.reflect.Type
import java.util.concurrent.TimeUnit

class ApiException(
    val httpCode: Int,
    val errorCode: String,
    override val message: String
) : Exception(message)

class ApiClient(private val prefs: PrefsStore) {

    val gson: Gson = Gson()

    val okHttp: OkHttpClient = OkHttpClient.Builder()
        .connectTimeout(10, TimeUnit.SECONDS)
        .readTimeout(45, TimeUnit.SECONDS)
        .writeTimeout(20, TimeUnit.SECONDS)
        .pingInterval(20, TimeUnit.SECONDS)
        .build()

    private val refreshMutex = Mutex()
    private val jsonMedia = "application/json; charset=utf-8".toMediaType()

    private fun url(path: String): String = "${prefs.serverUrl}$path"

    private suspend fun <T> executeRequest(
        method: String,
        path: String,
        bodyObj: Any? = null,
        authMode: AuthMode = AuthMode.NONE,
        dataType: Type,
        allowRetryRefresh: Boolean = true
    ): T = withContext(Dispatchers.IO) {
        val builder = Request.Builder().url(url(path))
        when (authMode) {
            AuthMode.ELDER -> {
                val devId = prefs.deviceId
                val devTok = prefs.deviceToken
                if (devId.isNullOrBlank() || devTok.isNullOrBlank()) {
                    throw ApiException(401, "DEVICE_AUTH_FAILED", "本机尚未完成守护注册")
                }
                builder.header("X-Device-Id", devId)
                builder.header("X-Device-Token", devTok)
            }
            AuthMode.CHILD -> {
                val tok = prefs.accessToken
                if (tok.isNullOrBlank()) {
                    throw ApiException(401, "AUTH_TOKEN_MISSING", "请先登录家庭账号")
                }
                builder.header("Authorization", "Bearer $tok")
            }
            AuthMode.NONE -> Unit
        }

        val reqBody = when {
            bodyObj != null -> gson.toJson(bodyObj).toRequestBody(jsonMedia)
            method in setOf("POST", "PUT", "PATCH") -> "{}".toRequestBody(jsonMedia)
            else -> null
        }

        when (method) {
            "GET" -> builder.get()
            "DELETE" -> if (reqBody != null) builder.delete(reqBody) else builder.delete()
            else -> builder.method(method, reqBody)
        }

        val response = try {
            okHttp.newCall(builder.build()).execute()
        } catch (e: IOException) {
            throw ApiException(0, "NETWORK_ERROR", "无法连接守护服务器，请检查网络或服务器地址")
        }

        val rawBody = response.body?.string().orEmpty()
        val httpCode = response.code
        response.close()

        // Silent single-flight access-token refresh for Child JWT calls
        if (httpCode == 401 && authMode == AuthMode.CHILD && allowRetryRefresh) {
            val errCode = extractErrorCode(rawBody)
            if (errCode == "AUTH_TOKEN_EXPIRED" || errCode == "AUTH_TOKEN_INVALID") {
                val refreshed = tryRefreshChildToken()
                if (refreshed) {
                    return@withContext executeRequest(
                        method = method,
                        path = path,
                        bodyObj = bodyObj,
                        authMode = authMode,
                        dataType = dataType,
                        allowRetryRefresh = false
                    )
                }
            }
        }

        if (httpCode !in 200..299) {
            val (code, msg) = extractError(rawBody, httpCode)
            throw ApiException(httpCode, code, msg)
        }

        val envelopeType = TypeToken.getParameterized(ApiEnvelope::class.java, dataType).type
        val env: ApiEnvelope<T> = try {
            gson.fromJson(rawBody, envelopeType)
        } catch (e: Exception) {
            throw ApiException(httpCode, "PARSE_ERROR", "服务器返回格式异常")
        }

        if (env.code != "OK") {
            throw ApiException(httpCode, env.code, env.message.ifBlank { "请求失败" })
        }
        @Suppress("UNCHECKED_CAST")
        return@withContext env.data as T
    }

    private fun extractErrorCode(raw: String): String {
        return try {
            JsonParser.parseString(raw).asJsonObject.get("code")?.asString ?: ""
        } catch (_: Exception) {
            ""
        }
    }

    private fun extractError(raw: String, httpCode: Int): Pair<String, String> {
        return try {
            val obj = JsonParser.parseString(raw).asJsonObject
            val code = obj.get("code")?.asString ?: "HTTP_$httpCode"
            val msg = obj.get("message")?.asString ?: "请求失败 ($httpCode)"
            code to msg
        } catch (_: Exception) {
            "HTTP_$httpCode" to "请求失败 ($httpCode)"
        }
    }

    private suspend fun tryRefreshChildToken(): Boolean = refreshMutex.withLock {
        val currentRt = prefs.refreshToken ?: return false
        val body = gson.toJson(mapOf("refresh_token" to currentRt)).toRequestBody(jsonMedia)
        val req = Request.Builder().url(url("/api/v1/auth/refresh")).post(body).build()
        return try {
            okHttp.newCall(req).execute().use { resp ->
                if (!resp.isSuccessful) {
                    prefs.clearChildSession()
                    return false
                }
                val raw = resp.body?.string().orEmpty()
                val type = TypeToken.getParameterized(ApiEnvelope::class.java, AuthData::class.java).type
                val env: ApiEnvelope<AuthData> = gson.fromJson(raw, type)
                val data = env.data ?: return false
                prefs.saveChildSession(
                    access = data.accessToken,
                    refresh = data.refreshToken,
                    uid = data.user.id,
                    uname = data.user.username,
                    dname = data.user.displayName,
                    roleStr = data.user.role
                )
                true
            }
        } catch (_: Exception) {
            false
        }
    }

    // ==================== Health ====================

    suspend fun checkHealth(): HealthData =
        executeRequest("GET", "/api/v1/health", null, AuthMode.NONE, HealthData::class.java)

    // ==================== Elder APIs (/api/v1/elder/*) ====================

    suspend fun registerElderDevice(
        deviceUid: String,
        elderName: String,
        deviceModel: String,
        osVersion: String
    ): RegisterDeviceData = executeRequest(
        method = "POST",
        path = "/api/v1/elder/register",
        bodyObj = mapOf(
            "device_uid" to deviceUid,
            "elder_name" to elderName,
            "device_model" to deviceModel,
            "os_version" to osVersion
        ),
        authMode = AuthMode.NONE,
        dataType = RegisterDeviceData::class.java
    )

    suspend fun issueBindCode(forceRefresh: Boolean = false): BindCodeData = executeRequest(
        method = "POST",
        path = "/api/v1/elder/bind-code",
        bodyObj = mapOf("force_refresh" to forceRefresh),
        authMode = AuthMode.ELDER,
        dataType = BindCodeData::class.java
    )

    suspend fun sendHeartbeat(
        guardEnabled: Boolean,
        deviceModel: String,
        elderName: String
    ): HeartbeatData = executeRequest(
        method = "POST",
        path = "/api/v1/elder/heartbeat",
        bodyObj = mapOf(
            "guard_enabled" to guardEnabled,
            "device_model" to deviceModel,
            "elder_name" to elderName
        ),
        authMode = AuthMode.ELDER,
        dataType = HeartbeatData::class.java
    )

    suspend fun uploadAppScan(apps: List<AppScanItemReq>, fullScan: Boolean = false): AppScanData = executeRequest(
        method = "POST",
        path = "/api/v1/elder/apps/scan",
        bodyObj = mapOf("apps" to apps, "full_scan" to fullScan),
        authMode = AuthMode.ELDER,
        dataType = AppScanData::class.java
    )

    suspend fun reportAppUninstalled(packageName: String): AppUninstalledData = executeRequest(
        method = "DELETE",
        path = "/api/v1/elder/apps/${java.net.URLEncoder.encode(packageName.trim(), "UTF-8")}",
        bodyObj = null,
        authMode = AuthMode.ELDER,
        dataType = AppUninstalledData::class.java
    )

    suspend fun reportWindowTelemetry(req: WindowTelemetryReq): WindowTelemetryData = executeRequest(
        method = "POST",
        path = "/api/v1/elder/telemetry/window",
        bodyObj = req,
        authMode = AuthMode.ELDER,
        dataType = WindowTelemetryData::class.java
    )

    suspend fun getPendingCommands(): PendingCommandsData = executeRequest(
        method = "GET",
        path = "/api/v1/elder/commands/pending",
        bodyObj = null,
        authMode = AuthMode.ELDER,
        dataType = PendingCommandsData::class.java
    )

    suspend fun ackCommand(commandId: Long): CommandAckData = executeRequest(
        method = "POST",
        path = "/api/v1/elder/commands/$commandId/ack",
        bodyObj = emptyMap<String, Any>(),
        authMode = AuthMode.ELDER,
        dataType = CommandAckData::class.java
    )

    // ==================== Child Auth & Guardian APIs ====================

    suspend fun login(username: String, password: String): AuthData = executeRequest(
        method = "POST",
        path = "/api/v1/auth/login",
        bodyObj = mapOf(
            "username" to username.trim(),
            "password" to password,
            "client_type" to "android"
        ),
        authMode = AuthMode.NONE,
        dataType = AuthData::class.java
    )

    suspend fun registerUser(
        username: String,
        password: String,
        displayName: String,
        phone: String?
    ): AuthData = executeRequest(
        method = "POST",
        path = "/api/v1/auth/register",
        bodyObj = buildMap {
            put("username", username.trim())
            put("password", password)
            put("display_name", displayName.trim())
            if (!phone.isNullOrBlank()) put("phone", phone.trim())
        },
        authMode = AuthMode.NONE,
        dataType = AuthData::class.java
    )

    suspend fun logout() {
        val rt = prefs.refreshToken
        if (!rt.isNullOrBlank()) {
            try {
                executeRequest<Map<String, Any>>(
                    method = "POST",
                    path = "/api/v1/auth/logout",
                    bodyObj = mapOf("refresh_token" to rt),
                    authMode = AuthMode.CHILD,
                    dataType = TypeToken.getParameterized(Map::class.java, String::class.java, Any::class.java).type,
                    allowRetryRefresh = false
                )
            } catch (_: Exception) {
                // Local clear still proceeds
            }
        }
        prefs.clearChildSession()
    }

    suspend fun fetchGuardianDevices(): GuardianDevicesData = executeRequest(
        method = "GET",
        path = "/api/v1/guardian/devices",
        bodyObj = null,
        authMode = AuthMode.CHILD,
        dataType = GuardianDevicesData::class.java
    )

    suspend fun bindDevice(bindCode: String, relationLabel: String): BindDeviceData = executeRequest(
        method = "POST",
        path = "/api/v1/guardian/bindings",
        bodyObj = mapOf(
            "bind_code" to bindCode.trim(),
            "relation_label" to relationLabel.trim()
        ),
        authMode = AuthMode.CHILD,
        dataType = BindDeviceData::class.java
    )

    suspend fun updateBindingLabel(deviceId: String, relationLabel: String): Map<String, Any> = executeRequest(
        method = "PATCH",
        path = "/api/v1/guardian/bindings/$deviceId",
        bodyObj = mapOf("relation_label" to relationLabel.trim()),
        authMode = AuthMode.CHILD,
        dataType = TypeToken.getParameterized(Map::class.java, String::class.java, Any::class.java).type
    )

    suspend fun unbindDevice(deviceId: String): Map<String, Any> = executeRequest(
        method = "DELETE",
        path = "/api/v1/guardian/bindings/$deviceId",
        bodyObj = null,
        authMode = AuthMode.CHILD,
        dataType = TypeToken.getParameterized(Map::class.java, String::class.java, Any::class.java).type
    )

    suspend fun fetchDeviceOverview(deviceId: String): DeviceOverviewData = executeRequest(
        method = "GET",
        path = "/api/v1/guardian/devices/$deviceId/overview",
        bodyObj = null,
        authMode = AuthMode.CHILD,
        dataType = DeviceOverviewData::class.java
    )

    suspend fun dispatchCommand(
        deviceId: String,
        commandType: String,
        targetPackage: String? = null,
        targetAppName: String? = null,
        message: String? = null
    ): CommandDispatchData = executeRequest(
        method = "POST",
        path = "/api/v1/guardian/devices/$deviceId/commands",
        bodyObj = buildMap {
            put("command_type", commandType)
            if (!targetPackage.isNullOrBlank()) put("target_package", targetPackage)
            if (!targetAppName.isNullOrBlank()) put("target_app_name", targetAppName)
            if (!message.isNullOrBlank()) put("message", message)
        },
        authMode = AuthMode.CHILD,
        dataType = CommandDispatchData::class.java
    )

    suspend fun markEventHandled(eventId: Long): HandleEventData = executeRequest(
        method = "POST",
        path = "/api/v1/guardian/events/$eventId/handle",
        bodyObj = emptyMap<String, Any>(),
        authMode = AuthMode.CHILD,
        dataType = HandleEventData::class.java
    )

    suspend fun getMe(): UserWrapperData = executeRequest(
        method = "GET",
        path = "/api/v1/auth/me",
        bodyObj = null,
        authMode = AuthMode.CHILD,
        dataType = UserWrapperData::class.java
    )

    suspend fun updateMyAvatar(avatarData: String): UserWrapperData = executeRequest(
        method = "PATCH",
        path = "/api/v1/auth/avatar",
        bodyObj = mapOf("avatar_data" to avatarData),
        authMode = AuthMode.CHILD,
        dataType = UserWrapperData::class.java
    )

    private enum class AuthMode { NONE, ELDER, CHILD }
}
