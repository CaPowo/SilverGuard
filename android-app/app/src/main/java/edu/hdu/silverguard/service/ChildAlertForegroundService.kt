package edu.hdu.silverguard.service

import android.app.Notification
import android.app.NotificationManager
import android.app.PendingIntent
import android.app.Service
import android.content.Context
import android.content.Intent
import android.content.pm.ServiceInfo
import android.os.Build
import android.os.IBinder
import androidx.core.app.NotificationCompat
import com.google.gson.JsonParser
import edu.hdu.silverguard.MainActivity
import edu.hdu.silverguard.R
import edu.hdu.silverguard.SilverGuardApp
import edu.hdu.silverguard.data.AppRole
import edu.hdu.silverguard.data.RuntimeBus
import kotlinx.coroutines.*
import okhttp3.Request
import okhttp3.Response
import okhttp3.WebSocket
import okhttp3.WebSocketListener
import java.net.URLEncoder

/**
 * Child Mode Real-Time Alert Service.
 * Connects to authenticated /ws/v1/user and delivers high-priority Android notifications
 * strictly for THIS guardian user's bound elder devices.
 */
class ChildAlertForegroundService : Service() {

    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.IO)
    private var webSocket: WebSocket? = null
    private var pingJob: Job? = null
    private var reconnectJob: Job? = null

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        if (intent?.action == ACTION_STOP) {
            stopSelf()
            return START_NOT_STICKY
        }
        startAsForeground()
        connectWebSocket()
        return START_STICKY
    }

    override fun onBind(intent: Intent?): IBinder? = null

    override fun onDestroy() {
        RuntimeBus.setChildWsConnected(false)
        closeWebSocket()
        scope.cancel()
        super.onDestroy()
    }

    private fun startAsForeground() {
        val pi = PendingIntent.getActivity(
            this, 200, Intent(this, MainActivity::class.java),
            PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE
        )
        val notif: Notification = NotificationCompat.Builder(this, SilverGuardApp.CHANNEL_GUARD_SERVICE)
            .setSmallIcon(R.drawable.ic_notification_shield)
            .setContentTitle("银龄守护盾 · 亲情实时监护中")
            .setContentText("正在接收家中长辈手机的安全预警消息")
            .setOngoing(true)
            .setContentIntent(pi)
            .build()

        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.UPSIDE_DOWN_CAKE) {
            startForeground(NOTIF_ID, notif, ServiceInfo.FOREGROUND_SERVICE_TYPE_SPECIAL_USE)
        } else {
            startForeground(NOTIF_ID, notif)
        }
    }

    private fun connectWebSocket() {
        closeWebSocket()
        val prefs = SilverGuardApp.instance.prefs
        val tok = prefs.accessToken ?: return
        if (prefs.role != AppRole.CHILD) return

        val encoded = URLEncoder.encode(tok, "UTF-8")
        val wsUrl = "${prefs.wsBaseUrl()}/ws/v1/user?token=$encoded"
        val req = Request.Builder().url(wsUrl).build()

        webSocket = SilverGuardApp.instance.api.okHttp.newWebSocket(req, object : WebSocketListener() {
            override fun onOpen(webSocket: WebSocket, response: Response) {
                RuntimeBus.setChildWsConnected(true)
                pingJob?.cancel()
                pingJob = scope.launch {
                    while (isActive) {
                        delay(20_000L)
                        webSocket.send("ping")
                    }
                }
            }

            override fun onMessage(webSocket: WebSocket, text: String) {
                handleMessage(text)
            }

            override fun onClosed(webSocket: WebSocket, code: Int, reason: String) {
                RuntimeBus.setChildWsConnected(false)
                scheduleReconnect()
            }

            override fun onFailure(webSocket: WebSocket, t: Throwable, response: Response?) {
                RuntimeBus.setChildWsConnected(false)
                scheduleReconnect()
            }
        })
    }

    private fun scheduleReconnect() {
        reconnectJob?.cancel()
        reconnectJob = scope.launch {
            delay(5_000L)
            val prefs = SilverGuardApp.instance.prefs
            if (prefs.role == AppRole.CHILD && prefs.hasChildSession()) {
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

    private fun handleMessage(raw: String) {
        try {
            val obj = JsonParser.parseString(raw).asJsonObject
            val type = obj.get("type")?.asString ?: return
            when (type) {
                "NEW_EVENT" -> {
                    val ev = obj.getAsJsonObject("event")
                    val appName = ev?.get("app_name")?.asString?.ifBlank { "可疑应用" } ?: "可疑应用"
                    val evType = formatEventTypeZh(ev?.get("event_type")?.asString ?: "")
                    val analysis = ev?.get("ai_analysis")?.asString?.ifBlank { "长辈手机触发实时安全拦截，请及时查看或发送语音提醒。" }
                        ?: "长辈手机触发实时安全拦截，请及时查看或发送语音提醒。"
                    postUrgentAlert(
                        title = "家人手机安全预警 · $evType",
                        body = "《$appName》：$analysis"
                    )
                    RuntimeBus.emitChildRefresh("NEW_EVENT")
                }
                "SCAN_COMPLETED" -> {
                    val highRisk = obj.get("high_risk_count")?.asInt ?: 0
                    if (highRisk > 0) {
                        postUrgentAlert(
                            title = "长辈手机体检发现 $highRisk 个高风险应用",
                            body = "请打开银龄守护盾查看详情，并及时协助长辈处理。"
                        )
                    }
                    RuntimeBus.emitChildRefresh("SCAN_COMPLETED")
                }
                "STATUS_UPDATE", "COMMAND_ACKED" -> {
                    RuntimeBus.emitChildRefresh(type)
                }
            }
        } catch (_: Exception) {
        }
    }

    private fun postUrgentAlert(title: String, body: String) {
        val pi = PendingIntent.getActivity(
            this, 201, Intent(this, MainActivity::class.java),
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
        nm.notify((System.currentTimeMillis() % 10000).toInt() + 5000, notif)
    }

    private fun formatEventTypeZh(type: String): String = when (type) {
        "AD_POPUP" -> "诱导弹窗拦截"
        "ILLEGAL_JUMP" -> "异常跳转拦截"
        "SETTINGS_HIJACK" -> "诱导修改系统设置"
        "BLOCKED_LAUNCH" -> "已拉黑应用启动阻断"
        else -> "安全异常拦截"
    }

    companion object {
        const val ACTION_START = "edu.hdu.silverguard.CHILD_START"
        const val ACTION_STOP = "edu.hdu.silverguard.CHILD_STOP"
        private const val NOTIF_ID = 1002

        fun start(context: Context) {
            val intent = Intent(context, ChildAlertForegroundService::class.java).setAction(ACTION_START)
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
                context.startForegroundService(intent)
            } else {
                context.startService(intent)
            }
        }

        fun stop(context: Context) {
            context.stopService(Intent(context, ChildAlertForegroundService::class.java))
        }
    }
}
