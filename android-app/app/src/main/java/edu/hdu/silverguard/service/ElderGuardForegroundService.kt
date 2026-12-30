package edu.hdu.silverguard.service

import android.app.Notification
import android.app.NotificationManager
import android.app.PendingIntent
import android.app.Service
import android.content.BroadcastReceiver
import android.content.ComponentName
import android.content.Context
import android.content.Intent
import android.content.IntentFilter
import android.content.pm.PackageManager
import android.content.pm.ServiceInfo
import android.os.Build
import android.os.IBinder
import android.provider.Settings
import androidx.core.app.NotificationCompat
import androidx.core.content.ContextCompat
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
    private var periodicScanJob: Job? = null
    private var pingJob: Job? = null
    private val handledCommandIds = Collections.synchronizedSet(mutableSetOf<Long>())
    private var packageReceiverRegistered = false

    private val packageInstallReceiver = object : BroadcastReceiver() {
        override fun onReceive(context: Context?, intent: Intent?) {
            val action = intent?.action ?: return
            val pkg = intent.data?.schemeSpecificPart?.trim().orEmpty()
            if (pkg.isBlank() || pkg == packageName) return
            val replacing = intent.getBooleanExtra(Intent.EXTRA_REPLACING, false)
            when (action) {
                Intent.ACTION_PACKAGE_ADDED -> {
                    if (!replacing) scope.launch { inspectNewlyInstalledPackage(pkg) }
                }
                Intent.ACTION_PACKAGE_REPLACED -> {
                    scope.launch { inspectNewlyInstalledPackage(pkg) }
                }
                Intent.ACTION_PACKAGE_REMOVED -> {
                    if (!replacing) {
                        val prefs = SilverGuardApp.instance.prefs
                        prefs.blockedPackages = prefs.blockedPackages - pkg
                        RuntimeBus.removeElderApp(pkg)
                        RuntimeBus.addElderRecord(
                            title = "已卸载风险软件",
                            message = "该软件已从手机中彻底删除，请放心使用。",
                            riskLevel = "SAFE"
                        )
                        SpeechHelper.speak(applicationContext, "太好了，软件已经成功卸载，手机更安全了。")
                        if (prefs.role == AppRole.ELDER && prefs.hasElderCredentials()) {
                            scope.launch {
                                try {
                                    val res = SilverGuardApp.instance.api.reportAppUninstalled(pkg)
                                    RuntimeBus.updateElderHealthScore(res.healthScore)
                                } catch (_: Exception) {
                                }
                            }
                        }
                    }
                }
            }
        }
    }

    override fun onCreate() {
        super.onCreate()
        activeInstance = this
        SpeechHelper.init(this)
        registerPackageInstallReceiver()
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
        unregisterPackageInstallReceiver()
        closeWebSocket()
        scope.cancel()
        super.onDestroy()
    }

    private fun registerPackageInstallReceiver() {
        if (packageReceiverRegistered) return
        try {
            val filter = IntentFilter().apply {
                addAction(Intent.ACTION_PACKAGE_ADDED)
                addAction(Intent.ACTION_PACKAGE_REPLACED)
                addAction(Intent.ACTION_PACKAGE_REMOVED)
                addDataScheme("package")
            }
            ContextCompat.registerReceiver(
                this,
                packageInstallReceiver,
                filter,
                ContextCompat.RECEIVER_EXPORTED
            )
            packageReceiverRegistered = true
        } catch (_: Exception) {
        }
    }

    private fun unregisterPackageInstallReceiver() {
        if (!packageReceiverRegistered) return
        try {
            unregisterReceiver(packageInstallReceiver)
        } catch (_: Exception) {
        }
        packageReceiverRegistered = false
    }

    /**
     * Defense Line 2: Instant post-install scan triggered within ~1s of ACTION_PACKAGE_ADDED,
     * before the elder even opens the newly installed app.
     */
    private suspend fun inspectNewlyInstalledPackage(pkg: String) {
        val prefs = SilverGuardApp.instance.prefs
        if (prefs.role != AppRole.ELDER || !prefs.hasElderCredentials()) return
        // Give AccessibilityService (500ms) first turn so it draws overlay directly on its own context
        delay(950L)
        if (!RuntimeBus.tryAcquireSingleScanSlot(pkg)) return
        val scanned = AppScanner.scanSinglePackage(applicationContext, pkg) ?: return
        try {
            val res = SilverGuardApp.instance.api.uploadAppScan(listOf(scanned))
            val audit = res.apps.firstOrNull() ?: return
            RuntimeBus.mergeSingleElderAudit(res.healthScore, audit)
            if (res.blockedPackages.isNotEmpty() || res.autoBlockedPackages.isNotEmpty()) {
                val mergedBlocked = (prefs.blockedPackages + res.blockedPackages + res.autoBlockedPackages)
                    .map { it.trim() }.filter { it.isNotBlank() }.toSet()
                prefs.blockedPackages = mergedBlocked
                RuntimeBus.updateBlockedPackages(mergedBlocked)
            }

            val isCriticalAutoBlocked =
                audit.riskLevel == "CRITICAL" || audit.controlStatus == "BLOCKED" || pkg in res.autoBlockedPackages
            val isHighRisk = audit.riskLevel in setOf("CRITICAL", "HIGH") && audit.controlStatus != "TRUSTED"
            if (isHighRisk || isCriticalAutoBlocked) {
                val appLabel = audit.appName.ifBlank { scanned.appName }
                val guardian = prefs.primaryGuardianName.ifBlank { "家人" }
                val autoSec = prefs.overlayAutoActionSeconds
                val speech = if (isCriticalAutoBlocked) {
                    "${guardian}提醒您：刚刚安装的软件《$appLabel》非常危险，守护盾已经帮您自动锁死打不开，点红色大按钮可以立即卸载，${autoSec}秒后自动收起。"
                } else {
                    audit.elderSpeech.ifBlank {
                        "${guardian}提醒您：刚刚安装的软件《$appLabel》不太安全，可能会乱弹广告或骗您误点，千万不要打开，已经通知您的家人。"
                    }
                }
                val title = if (isCriticalAutoBlocked) "危险软件《$appLabel》已自动锁死" else "刚安装的《$appLabel》有风险"
                postElderAlertNotification(title, speech)
                executeDirective(
                    DirectiveDto(
                        action = if (isCriticalAutoBlocked) "FORCE_HOME_AND_WARN" else "SHOW_WARNING_OVERLAY",
                        riskLevel = audit.riskLevel,
                        title = title,
                        message = speech,
                        elderSpeech = speech,
                        autoActionSeconds = autoSec,
                        targetPackage = pkg
                    )
                )
            }
        } catch (_: Exception) {
        }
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
                        val names = res.boundGuardians.ifEmpty {
                            if (res.boundGuardianCount > 0) listOf("家人") else emptyList()
                        }
                        prefs.boundGuardians = names
                        RuntimeBus.updateBoundGuardians(names)
                        val pName = res.primaryGuardianName.ifBlank { names.firstOrNull().orEmpty() }
                        prefs.primaryGuardianName = pName
                        prefs.primaryGuardianAvatar = res.primaryGuardianAvatar
                        prefs.overlayAutoActionSeconds = res.overlayAutoActionSeconds
                        RuntimeBus.updatePrimaryGuardian(pName, res.primaryGuardianAvatar)
                        RuntimeBus.updateOverlayAutoActionSeconds(res.overlayAutoActionSeconds)
                        val blockedSet = res.blockedPackages.map { it.trim() }.filter { it.isNotBlank() }.toSet()
                        val trustedSet = res.trustedPackages.map { it.trim() }.filter { it.isNotBlank() }.toSet()
                        prefs.blockedPackages = blockedSet
                        RuntimeBus.updateBlockedPackages(blockedSet)
                        RuntimeBus.syncControlListsFromHeartbeat(blockedSet, trustedSet)
                        // HyperOS-proof per-package uninstall reconciliation via getPackageInfo(pkg)
                        reconcileServerPackages(applicationContext, res.auditedPackages)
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

        // Defense Line 4: Periodic silent background full scan (initial sync if empty + every 6 hours)
        periodicScanJob?.cancel()
        periodicScanJob = scope.launch {
            delay(25_000L)
            while (isActive) {
                val prefs = SilverGuardApp.instance.prefs
                if (prefs.role == AppRole.ELDER && prefs.hasElderCredentials()) {
                    try {
                        val apps = AppScanner.scanInstalledThirdPartyApps(applicationContext)
                        if (apps.isNotEmpty()) {
                            val res = SilverGuardApp.instance.api.uploadAppScan(apps, fullScan = true)
                            RuntimeBus.updateElderScan(res.healthScore, res.apps)
                            if (res.blockedPackages.isNotEmpty()) {
                                val bs = res.blockedPackages.map { it.trim() }.filter { it.isNotBlank() }.toSet()
                                prefs.blockedPackages = bs
                                RuntimeBus.updateBlockedPackages(bs)
                            }
                        }
                    } catch (_: Exception) {
                    }
                }
                delay(PERIODIC_SCAN_INTERVAL_MS)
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
                    if (obj.has("health_score") && !obj.get("health_score").isJsonNull) {
                        RuntimeBus.updateElderHealthScore(obj.get("health_score").asInt)
                    }
                    handleRemoteCommand(cmd)
                }
                "BINDING_UPDATED" -> {
                    val prevEmpty = RuntimeBus.boundGuardians.value.isEmpty()
                    val count = obj.get("bound_guardian_count")?.asInt ?: 0
                    val arr = obj.getAsJsonArray("bound_guardians")
                    val names = mutableListOf<String>()
                    arr?.forEach { el ->
                        val s = el.asString?.trim().orEmpty()
                        if (s.isNotBlank()) names.add(s)
                    }
                    val finalNames = if (names.isEmpty() && count > 0) listOf("家人") else names
                    val pName = obj.get("primary_guardian_name")?.asString?.trim().orEmpty()
                        .ifBlank { finalNames.firstOrNull().orEmpty() }
                    val pAvatar = obj.get("primary_guardian_avatar")?.asString?.trim().orEmpty()
                    SilverGuardApp.instance.prefs.boundGuardians = finalNames
                    SilverGuardApp.instance.prefs.primaryGuardianName = pName
                    if (obj.has("primary_guardian_avatar")) {
                        SilverGuardApp.instance.prefs.primaryGuardianAvatar = pAvatar
                    }
                    RuntimeBus.updateBoundGuardians(finalNames)
                    RuntimeBus.updatePrimaryGuardian(
                        pName,
                        SilverGuardApp.instance.prefs.primaryGuardianAvatar
                    )
                    if (prevEmpty && finalNames.isNotEmpty()) {
                        val who = finalNames.joinToString("、")
                        RuntimeBus.addElderRecord(
                            title = "亲情守护已绑定",
                            message = "您的手机已和 $who 绑定成功，今后有危险会自动提醒家人。",
                            riskLevel = "SAFE",
                            isFamilyVoice = true
                        )
                        SpeechHelper.speak(applicationContext, "已成功绑定 $who 守护您的手机，请放心使用。")
                    }
                }
                "APP_REMOVED" -> {
                    val pkg = obj.get("package_name")?.asString?.trim().orEmpty()
                    if (pkg.isNotBlank()) {
                        SilverGuardApp.instance.prefs.blockedPackages =
                            SilverGuardApp.instance.prefs.blockedPackages - pkg
                        RuntimeBus.removeElderApp(pkg)
                    }
                    if (obj.has("health_score") && !obj.get("health_score").isJsonNull) {
                        RuntimeBus.updateElderHealthScore(obj.get("health_score").asInt)
                    }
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
        val acc = SilverGuardAccessibilityService.activeInstance
        if (acc != null) {
            // Direct invocation avoids SharedFlow buffer drop when service was reconnecting
            acc.dispatchDirectiveFromService(directive)
        } else {
            RuntimeBus.emitCloudDirective(directive)
            // Accessibility service is not actively connected: speak TTS & show high-priority notification immediately
            if (directive.elderSpeech.isNotBlank()) {
                SpeechHelper.speak(applicationContext, directive.elderSpeech, force = true)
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
                val pkg = cmd.targetPackage?.trim().orEmpty()
                if (pkg.isNotBlank()) {
                    val updated = SilverGuardApp.instance.prefs.blockedPackages + pkg
                    SilverGuardApp.instance.prefs.blockedPackages = updated
                    RuntimeBus.updateBlockedPackages(updated)
                    RuntimeBus.updateAppControlStatus(pkg, "BLOCKED")
                }
                val name = cmd.targetAppName?.takeIf { it.isNotBlank() } ?: pkg.ifBlank { "可疑应用" }
                val text = "家人已将《$name》加入拦截保护，如再次打开守护盾将自动为您关闭。"
                RuntimeBus.addElderRecord("已开启应用拦截", text, "HIGH")
                if (pkg.isNotBlank() && SilverGuardAccessibilityService.currentForegroundPackage == pkg) {
                    executeDirective(
                        DirectiveDto(
                            action = "FORCE_HOME_AND_WARN",
                            riskLevel = "HIGH",
                            title = "已自动拦截风险应用：$name",
                            message = text,
                            elderSpeech = text
                        )
                    )
                } else {
                    SpeechHelper.speak(applicationContext, text)
                }
            }
            "TRUST_APP" -> {
                val pkg = cmd.targetPackage?.trim().orEmpty()
                if (pkg.isNotBlank()) {
                    val updated = SilverGuardApp.instance.prefs.blockedPackages - pkg
                    SilverGuardApp.instance.prefs.blockedPackages = updated
                    RuntimeBus.updateBlockedPackages(updated)
                    RuntimeBus.updateAppControlStatus(pkg, "TRUSTED")
                }
                val name = cmd.targetAppName?.takeIf { it.isNotBlank() } ?: pkg.ifBlank { "该应用" }
                RuntimeBus.addElderRecord("已标记信任应用", "家人已将《$name》标记为信任应用，可放心使用。", "SAFE")
            }
            "TRIGGER_SCAN" -> {
                RuntimeBus.addElderRecord("收到远程体检指令", "正在按家人要求扫描本机应用安全状态…", "MEDIUM")
                RuntimeBus.emitRemoteScanRequest()
                // Also run scan directly in background so even if UI is minimized it completes!
                try {
                    val scanned = AppScanner.scanInstalledThirdPartyApps(applicationContext)
                    if (scanned.isNotEmpty()) {
                        val res = SilverGuardApp.instance.api.uploadAppScan(scanned, fullScan = true)
                        RuntimeBus.updateElderScan(res.healthScore, res.apps)
                        val bs = res.blockedPackages.map { it.trim() }.filter { it.isNotBlank() }.toSet()
                        SilverGuardApp.instance.prefs.blockedPackages = bs
                        RuntimeBus.updateBlockedPackages(bs)
                        reconcileServerPackages(applicationContext, res.auditedPackages)
                        val speech = if (res.highRiskCount > 0) {
                            "体检完成，发现 ${res.highRiskCount} 个需要留意的风险应用，已同步告知您的家人。"
                        } else {
                            "体检完成，目前手机应用很安全，请放心使用。"
                        }
                        SpeechHelper.speak(applicationContext, speech)
                    } else {
                        // HyperOS/MIUI blank-passed getInstalledPackages(): reconcile every server-audited package individually
                        val hb = SilverGuardApp.instance.api.sendHeartbeat(
                            guardEnabled = isAccessibilityEnabled(applicationContext),
                            deviceModel = "${Build.MANUFACTURER} ${Build.MODEL}",
                            elderName = SilverGuardApp.instance.prefs.elderName
                        )
                        val stillInstalled = reconcileServerPackages(applicationContext, hb.auditedPackages)
                        val rescanned = stillInstalled.mapNotNull { AppScanner.scanSinglePackage(applicationContext, it) }
                        if (rescanned.isNotEmpty()) {
                            val res = SilverGuardApp.instance.api.uploadAppScan(rescanned, fullScan = false)
                            RuntimeBus.updateElderScan(res.healthScore, res.apps)
                            val bs = res.blockedPackages.map { it.trim() }.filter { it.isNotBlank() }.toSet()
                            SilverGuardApp.instance.prefs.blockedPackages = bs
                            RuntimeBus.updateBlockedPackages(bs)
                            val speech = if (res.highRiskCount > 0) {
                                "体检完成，发现 ${res.highRiskCount} 个需要留意的风险应用，已同步告知您的家人。"
                            } else {
                                "体检完成，目前手机应用很安全，请放心使用。"
                            }
                            SpeechHelper.speak(applicationContext, speech)
                        } else {
                            SpeechHelper.speak(applicationContext, "体检完成，已清理已卸载软件记录，手机目前很安全。")
                        }
                    }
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
        private const val PERIODIC_SCAN_INTERVAL_MS = 6L * 60L * 60L * 1000L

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

        fun isPackageInstalled(context: Context, packageName: String): Boolean {
            val clean = packageName.trim()
            if (clean.isBlank()) return false
            return try {
                if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
                    context.packageManager.getPackageInfo(clean, PackageManager.PackageInfoFlags.of(0L))
                } else {
                    @Suppress("DEPRECATION")
                    context.packageManager.getPackageInfo(clean, 0)
                }
                true
            } catch (_: PackageManager.NameNotFoundException) {
                false
            } catch (_: Exception) {
                // Non-NameNotFoundException: assume installed to avoid accidental false deletion
                true
            }
        }

        /**
         * HyperOS-proof per-package reconciliation:
         * Even when MIUI/HyperOS blank-passes getInstalledPackages() to empty [],
         * PackageManager.getPackageInfo(pkg, 0) accurately verifies each audited package.
         * Any package genuinely uninstalled is deleted immediately from both local UI and backend DB.
         * Returns the list of packages confirmed still installed on this device.
         */
        suspend fun reconcileServerPackages(
            context: Context,
            serverAuditedPackages: Collection<String>
        ): List<String> {
            val prefs = SilverGuardApp.instance.prefs
            if (prefs.role != AppRole.ELDER || !prefs.hasElderCredentials()) return emptyList()
            val candidates = (
                serverAuditedPackages +
                    RuntimeBus.elderApps.value.map { it.packageName } +
                    prefs.blockedPackages
                ).map { it.trim() }.filter { it.isNotBlank() }.distinct()

            val stillInstalled = mutableListOf<String>()
            for (pkg in candidates) {
                if (isPackageInstalled(context, pkg)) {
                    stillInstalled.add(pkg)
                } else {
                    prefs.blockedPackages = prefs.blockedPackages - pkg
                    RuntimeBus.removeElderApp(pkg)
                    try {
                        val r = SilverGuardApp.instance.api.reportAppUninstalled(pkg)
                        RuntimeBus.updateElderHealthScore(r.healthScore)
                    } catch (_: Exception) {
                    }
                }
            }
            return stillInstalled
        }

        fun isAccessibilityEnabled(context: Context): Boolean {
            if (SilverGuardAccessibilityService.isServiceRunning) return true
            return try {
                val masterEnabled = Settings.Secure.getInt(
                    context.contentResolver,
                    Settings.Secure.ACCESSIBILITY_ENABLED,
                    0
                ) == 1
                if (!masterEnabled) return false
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
