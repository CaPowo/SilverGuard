package edu.hdu.silverguard.service

import android.app.Notification
import android.app.NotificationManager
import android.app.PendingIntent
import android.app.Service
import android.content.ComponentName
import android.content.Context
import android.content.Intent
import android.content.pm.ServiceInfo
import android.os.Build
import android.os.IBinder
import android.provider.Settings
import androidx.core.app.NotificationCompat
import com.google.gson.JsonParser
import edu.hdu.silverguard.MainActivity
import edu.hdu.silverguard.R
import edu.hdu.silverguard.SilverGuardApp
import edu.hdu.silverguard.data.AppRole
import edu.hdu.silverguard.data.RuntimeBus
import edu.hdu.silverguard.data.model.DirectiveDto
import edu.hdu.silverguard.data.model.RemoteCommandDto
import edu.hdu.silverguard.data.model.WindowTelemetryReq
import kotlinx.coroutines.*
import okhttp3.Request
import okhttp3.Response
import okhttp3.WebSocket
import okhttp3.WebSocketListener
import java.net.URLEncoder
import java.util.Collections

class ElderGuardForegroundService : Service() {

    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.IO)
    private var webSocket: WebSocket? = null
    private var heartbeatJob: Job? = null
    private var reconnectJob: Job? = null
    private var pendingPollJob: Job? = null
    private var pingJob: Job? = null
    private val handledCommandIds = Collections.synchronizedSet(mutableSetOf<Long>())

    override fun onCreate() {
        super.onCreate()
        activeInstance = this
        SpeechHelper.init(this)
    }

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        if (intent?.action == ACTION_STOP) {
            stopSelf()
            return START_NOT_STICKY
        }
        startAsForeground()
        startLoops()
        return START_STICKY
    }

    override fun onBind(intent: Intent?): IBinder? = null

    override fun onDestroy() {
        activeInstance = null
        RuntimeBus.setElderWsConnected(false)
        closeWebSocket()
        scope.cancel()
        super.onDestroy()
    }

    private fun startAsForeground() {
        val openIntent = Intent(this, MainActivity::class.java)
        val pi = PendingIntent.getActivity(
            this, 100, openIntent,
            PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE
        )
        val notif: Notification = NotificationCompat.Builder(this, SilverGuardApp.CHANNEL_GUARD_SERVICE)
            .setSmallIcon(R.drawable.ic_notification_shield)
            .setContentTitle("银龄守护盾 · 正在保护本机")
            .setContentText("已连接云端守护中心，实时护航防弹窗诈骗")
            .setOngoing(true)
            .setContentIntent(pi)
            .build()

        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.UPSIDE_DOWN_CAKE) {
            startForeground(NOTIF_ID, notif, ServiceInfo.FOREGROUND_SERVICE_TYPE_SPECIAL_USE)
        } else {
            startForeground(NOTIF_ID, notif)
        }
    }

    private fun startLoops() {
        connectWebSocket()

        heartbeatJob?.cancel()
        heartbeatJob = scope.launch {
            while (isActive) {
                val prefs = SilverGuardApp.instance.prefs
                if (prefs.role == AppRole.ELDER && prefs.hasElderCredentials()) {
                    val accEnabled = isAccessibilityEnabled(applicationContext)
                    RuntimeBus.setAccessibilityActive(accEnabled)
                    try {
                        val res = SilverGuardApp.instance.api.sendHeartbeat(
                            guardEnabled = accEnabled,
                            deviceModel = "${Build.MANUFACTURER} ${Build.MODEL}",
                            elderName = prefs.elderName
                        )
                        RuntimeBus.updateElderHealthScore(res.healthScore)
                    } catch (_: Exception) {
                        // Retry on next heartbeat cycle
                    }
                }
                delay(20_000L)
            }
        }

        // Fallback pending command polling when WS is momentarily offline
        pendingPollJob?.cancel()
        pendingPollJob = scope.launch {
            while (isActive) {
                delay(12_000L)
                val prefs = SilverGuardApp.instance.prefs
                if (prefs.role == AppRole.ELDER && prefs.hasElderCredentials()) {
                    try {
                        val pending = SilverGuardApp.instance.api.getPendingCommands()
                        for (cmd in pending.items) {
                            handleRemoteCommand(cmd)
                        }
                    } catch (_: Exception) {
                    }
                }
            }
        }
    }

    private fun connectWebSocket() {
        closeWebSocket()
        val prefs = SilverGuardApp.instance.prefs
        val devId = prefs.deviceId ?: return
        val devTok = prefs.deviceToken ?: return
        if (prefs.role != AppRole.ELDER) return

        val encodedTok = URLEncoder.encode(devTok, "UTF-8")
        val wsUrl = "${prefs.wsBaseUrl()}/ws/v1/device/$devId?device_token=$encodedTok"
        val req = Request.Builder().url(wsUrl).build()

        webSocket = SilverGuardApp.instance.api.okHttp.newWebSocket(req, object : WebSocketListener() {
            override fun onOpen(webSocket: WebSocket, response: Response) {
                RuntimeBus.setElderWsConnected(true)
                pingJob?.cancel()
                pingJob = scope.launch {
                    while (isActive) {
                        delay(20_000L)
                        webSocket.send("ping")
                    }
                }
            }

            override fun onMessage(webSocket: WebSocket, text: String) {
                scope.launch { handleWsMessage(text) }
            }

            override fun onClosed(webSocket: WebSocket, code: Int, reason: String) {
                RuntimeBus.setElderWsConnected(false)
                scheduleReconnect()
            }

            override fun onFailure(webSocket: WebSocket, t: Throwable, response: Response?) {
                RuntimeBus.setElderWsConnected(false)
                scheduleReconnect()
            }
        })
    }

    private fun scheduleReconnect() {
        reconnectJob?.cancel()
        reconnectJob = scope.launch {
            delay(4_000L)
            if (SilverGuardApp.instance.prefs.role == AppRole.ELDER) {
                connectWebSocket()
            }
        }
    }

    private fun closeWebSocket() {
        pingJob?.cancel()
        try {
            webSocket?.close(1000, "closing")
        } catch (_: Exception) {
        }
        webSocket = null
    }

    /**
     * Dispatches raw foreground window telemetry from AccessibilityService over live WebSocket,
     * falling back to HTTP POST /api/v1/elder/telemetry/window if WS is temporarily unavailable.
     */
    fun sendWindowTelemetry(req: WindowTelemetryReq) {
        val ws = webSocket
        if (ws != null && RuntimeBus.elderWsConnected.value) {
            val payload = SilverGuardApp.instance.api.gson.toJson(
                mapOf(
                    "type" to "TELEMETRY_WINDOW",
                    "package_name" to req.packageName,
                    "app_name" to req.appName,
                    "class_name" to req.className,
                    "visible_text" to req.visibleText,
                    "jump_chain" to req.jumpChain
                )
            )
            if (ws.send(payload)) return
        }
        // HTTP fallback
        scope.launch {
            try {
                val res = SilverGuardApp.instance.api.reportWindowTelemetry(req)
                RuntimeBus.updateElderHealthScore(res.healthScore)
                executeDirective(res.directive)
            } catch (_: Exception) {
            }
        }
    }

    private suspend fun handleWsMessage(raw: String) {
        try {
            val obj = JsonParser.parseString(raw).asJsonObject
            when (obj.get("type")?.asString) {
                "DIRECTIVE" -> {
                    val dirEl = obj.get("directive") ?: return
                    val directive = SilverGuardApp.instance.api.gson.fromJson(dirEl, DirectiveDto::class.java)
                    executeDirective(directive)
                }
                "REMOTE_COMMAND" -> {
                    val cmdEl = obj.get("command") ?: return
                    val cmd = SilverGuardApp.instance.api.gson.fromJson(cmdEl, RemoteCommandDto::class.java)
                    handleRemoteCommand(cmd)
                }
                "PONG" -> Unit
            }
        } catch (_: Exception) {
        }
    }

    private fun executeDirective(directive: DirectiveDto) {
        if (directive.action == "NOOP" || directive.action.isBlank()) return
        RuntimeBus.addElderRecord(
            title = directive.title.ifBlank { "安全防护拦截" },
            message = directive.message.ifBlank { directive.elderSpeech },
            riskLevel = directive.riskLevel,
            isFamilyVoice = directive.action == "SHOW_FAMILY_MESSAGE"
        )
        RuntimeBus.emitCloudDirective(directive)
        if (!isAccessibilityEnabled(applicationContext)) {
            // Accessibility overlay isn't active: still speak TTS & show high-priority notification
            if (directive.elderSpeech.isNotBlank()) {
                SpeechHelper.speak(applicationContext, directive.elderSpeech)
            }
            if (directive.action == "SHOW_FAMILY_MESSAGE") {
                RuntimeBus.showFamilyNotice(directive.message.ifBlank { directive.elderSpeech })
            }
            postElderAlertNotification(
                title = directive.title.ifBlank { "银龄守护提醒" },
                body = directive.message.ifBlank { directive.elderSpeech }
            )
        }
    }

    private suspend fun handleRemoteCommand(cmd: RemoteCommandDto) {
        if (cmd.id > 0 && !handledCommandIds.add(cmd.id)) return
        when (cmd.commandType) {
            "VOICE_WARN" -> {
                val msg = cmd.message?.takeIf { it.isNotBlank() }
                    ?: "家人发来提醒：请注意手机里的可疑弹窗，不要轻易点击允许。"
                executeDirective(
                    DirectiveDto(
                        action = "SHOW_FAMILY_MESSAGE",
                        riskLevel = "HIGH",
                        title = "家人发来语音提醒",
                        message = msg,
                        elderSpeech = "家人给您发来语音提醒：$msg"
                    )
                )
            }
            "BLOCK_APP" -> {
                val name = cmd.targetAppName?.takeIf { it.isNotBlank() } ?: cmd.targetPackage ?: "可疑应用"
                val text = "家人已将《$name》加入拦截保护，如再次打开守护盾将自动为您关闭。"
                RuntimeBus.addElderRecord("已开启应用拦截", text, "HIGH")
                SpeechHelper.speak(applicationContext, text)
            }
            "TRUST_APP" -> {
                val name = cmd.targetAppName?.takeIf { it.isNotBlank() } ?: cmd.targetPackage ?: "该应用"
                RuntimeBus.addElderRecord("已标记信任应用", "家人已将《$name》标记为信任应用。", "SAFE")
            }
            "TRIGGER_SCAN" -> {
                RuntimeBus.addElderRecord("收到远程体检指令", "正在按家人要求扫描本机应用安全状态…", "MEDIUM")
                RuntimeBus.emitRemoteScanRequest()
                // Also run scan directly in background so even if UI is minimized it completes!
                try {
                    val scanned = AppScanner.scanInstalledThirdPartyApps(applicationContext)
                    val res = SilverGuardApp.instance.api.uploadAppScan(scanned)
                    RuntimeBus.updateElderScan(res.healthScore, res.apps)
                    val speech = if (res.highRiskCount > 0) {
                        "体检完成，发现 ${res.highRiskCount} 个需要留意的风险应用，已同步告知您的家人。"
                    } else {
                        "体检完成，目前手机应用很安全，请放心使用。"
                    }
                    SpeechHelper.speak(applicationContext, speech)
                } catch (_: Exception) {
                }
            }
        }
        if (cmd.id > 0) {
            try {
                SilverGuardApp.instance.api.ackCommand(cmd.id)
            } catch (_: Exception) {
            }
        }
    }

    private fun postElderAlertNotification(title: String, body: String) {
        val pi = PendingIntent.getActivity(
            this, 101, Intent(this, MainActivity::class.java),
            PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE
        )
        val notif = NotificationCompat.Builder(this, SilverGuardApp.CHANNEL_URGENT_ALERT)
            .setSmallIcon(R.drawable.ic_notification_shield)
            .setContentTitle(title)
            .setContentText(body)
            .setStyle(NotificationCompat.BigTextStyle().bigText(body))
            .setPriority(NotificationCompat.PRIORITY_HIGH)
            .setAutoCancel(true)
            .setContentIntent(pi)
            .build()
        val nm = getSystemService(NotificationManager::class.java)
        nm.notify((System.currentTimeMillis() % 10000).toInt() + 2000, notif)
    }

    companion object {
        const val ACTION_START = "edu.hdu.silverguard.ELDER_START"
        const val ACTION_STOP = "edu.hdu.silverguard.ELDER_STOP"
        private const val NOTIF_ID = 1001

        @Volatile
        var activeInstance: ElderGuardForegroundService? = null
            private set

        fun start(context: Context) {
            val intent = Intent(context, ElderGuardForegroundService::class.java).setAction(ACTION_START)
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
                context.startForegroundService(intent)
            } else {
                context.startService(intent)
            }
        }

        fun stop(context: Context) {
            context.stopService(Intent(context, ElderGuardForegroundService::class.java))
        }

        fun isAccessibilityEnabled(context: Context): Boolean {
            return try {
                val expected = ComponentName(context, SilverGuardAccessibilityService::class.java).flattenToString()
                val enabled = Settings.Secure.getString(
                    context.contentResolver,
                    Settings.Secure.ENABLED_ACCESSIBILITY_SERVICES
                ) ?: return false
                enabled.split(':').any { it.equals(expected, ignoreCase = true) || it.endsWith("/.service.SilverGuardAccessibilityService") }
            } catch (_: Exception) {
                false
            }
        }
    }
}
