package edu.hdu.silverguard.service

import android.accessibilityservice.AccessibilityService
import android.content.Intent
import android.graphics.Color
import android.graphics.PixelFormat
import android.graphics.Typeface
import android.graphics.drawable.GradientDrawable
import android.net.Uri
import android.os.CountDownTimer
import android.os.Handler
import android.os.Looper
import android.util.TypedValue
import android.view.Gravity
import android.view.View
import android.view.WindowManager
import android.view.accessibility.AccessibilityEvent
import android.view.accessibility.AccessibilityNodeInfo
import android.widget.Button
import android.widget.FrameLayout
import android.widget.ImageView
import android.widget.LinearLayout
import android.widget.TextView
import androidx.core.content.ContextCompat
import edu.hdu.silverguard.R
import edu.hdu.silverguard.SilverGuardApp
import edu.hdu.silverguard.data.AppRole
import edu.hdu.silverguard.data.RuntimeBus
import edu.hdu.silverguard.data.model.DirectiveDto
import edu.hdu.silverguard.data.model.WindowTelemetryReq
import kotlinx.coroutines.*

/**
 * Pure Thin-Client Accessibility Sensor + Illiterate-Friendly Cloud Directive Actuator.
 * - ZERO local scam keyword lists or classification heuristics.
 * - Displays the bound child's circular face avatar + crisp speaker icon + automatic TTS voice broadcast
 *   on EVERY overlay so elders who cannot read immediately recognize their child and hear the warning.
 * - Never forces complex decisions: every overlay runs an automatic countdown fallback (default 10s)
 *   that automatically cancels risky installs, returns to safe Home, or dismisses cleanly.
 */
class SilverGuardAccessibilityService : AccessibilityService() {

    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.IO)
    private val mainHandler = Handler(Looper.getMainLooper())
    private var directiveCollectorJob: Job? = null

    private var lastSignature: String = ""
    private var lastSentAtMs: Long = 0L
    private var lastEnforcedBlockedPkg: String = ""
    private var lastEnforcedHomeAtMs: Long = 0L
    private var lastEnforcedOverlayAtMs: Long = 0L
    private var lastInstallBlockAtMs: Long = 0L
    private val recentPackages = ArrayDeque<String>(6)

    private var overlayView: View? = null
    private var activeCountdown: CountDownTimer? = null

    private val ignoredPackages = setOf(
        "edu.hdu.silverguard",
        "com.android.systemui",
        "com.google.android.inputmethod.latin",
        "com.sohu.inputmethod.sogou",
        "com.baidu.input",
        "com.iflytek.inputmethod"
    )

    override fun onServiceConnected() {
        super.onServiceConnected()
        isServiceRunning = true
        RuntimeBus.setAccessibilityActive(true)
        val prefs = SilverGuardApp.instance.prefs
        RuntimeBus.updateBlockedPackages(prefs.blockedPackages)
        RuntimeBus.updatePrimaryGuardian(prefs.primaryGuardianName, prefs.primaryGuardianAvatar)
        RuntimeBus.updateOverlayAutoActionSeconds(prefs.overlayAutoActionSeconds)
        SpeechHelper.init(this)

        if (prefs.role == AppRole.ELDER && prefs.hasElderCredentials() && ElderGuardForegroundService.activeInstance == null) {
            try {
                ElderGuardForegroundService.start(applicationContext)
            } catch (_: Exception) {
            }
        }

        directiveCollectorJob?.cancel()
        directiveCollectorJob = scope.launch {
            RuntimeBus.cloudDirectives.collect { directive ->
                mainHandler.post { executeCloudDirective(directive) }
            }
        }
    }

    override fun onAccessibilityEvent(event: AccessibilityEvent?) {
        if (event == null) return
        val prefs = SilverGuardApp.instance.prefs
        if (prefs.role != AppRole.ELDER || !prefs.hasElderCredentials()) return

        val pkg = event.packageName?.toString()?.trim().orEmpty()
        if (pkg.isBlank() || pkg in ignoredPackages) return

        currentForegroundPackage = pkg
        val className = event.className?.toString()?.trim().orEmpty()
        val now = System.currentTimeMillis()

        // Maintain recent 5-package jump chain (pure factual record for backend dynamic brain)
        if (recentPackages.lastOrNull() != pkg) {
            if (recentPackages.size >= 5) recentPackages.removeFirst()
            recentPackages.addLast(pkg)
        }
        val jumpChain = recentPackages.joinToString(" -> ")

        // Instant server-authorized blocklist actuation (<10ms FORCE_HOME, immune to network lag or 6s throttle).
        // Still reports TELEMETRY_WINDOW to backend so DB logs BLOCKED_LAUNCH & alerts bound guardians live.
        val blockedSet = RuntimeBus.blockedPackages.value.ifEmpty { prefs.blockedPackages }
        if (pkg in blockedSet) {
            val appName = resolveAppLabel(pkg)
            if (now - lastEnforcedHomeAtMs >= 300L || pkg != lastEnforcedBlockedPkg) {
                lastEnforcedHomeAtMs = now
                mainHandler.post {
                    performGlobalAction(GLOBAL_ACTION_HOME)
                }
                mainHandler.postDelayed({
                    if (currentForegroundPackage in RuntimeBus.blockedPackages.value) {
                        performGlobalAction(GLOBAL_ACTION_HOME)
                    }
                }, 380L)
            }
            if (pkg != lastEnforcedBlockedPkg || (now - lastEnforcedOverlayAtMs) >= 2_500L) {
                lastEnforcedBlockedPkg = pkg
                lastEnforcedOverlayAtMs = now
                val guardian = prefs.primaryGuardianName.ifBlank { "家人" }
                val autoSec = prefs.overlayAutoActionSeconds
                val speech = "${guardian}提醒您：「$appName」已经被标记为危险软件，守护盾已经帮您安全关闭，${autoSec}秒后自动收起。"
                val msg = "《$appName》已被${guardian}禁止打开，守护盾已自动为您退回安全桌面。"
                RuntimeBus.addElderRecord(
                    title = "已自动拦截黑名单应用：$appName",
                    message = msg,
                    riskLevel = "HIGH"
                )
                mainHandler.post {
                    showProtectionOverlay(
                        directive = DirectiveDto(
                            action = "FORCE_HOME_AND_WARN",
                            riskLevel = "HIGH",
                            title = "已自动关闭危险软件：$appName",
                            message = msg,
                            elderSpeech = speech,
                            autoActionSeconds = autoSec
                        ),
                        isFamilyCard = false
                    )
                    SpeechHelper.speak(this@SilverGuardAccessibilityService, speech, force = true)
                }
            }
            val blockSig = "BLOCKED|$pkg"
            if (blockSig != lastSignature || (now - lastSentAtMs) >= 1_500L) {
                lastSignature = blockSig
                lastSentAtMs = now
                dispatchTelemetry(
                    WindowTelemetryReq(
                        packageName = pkg,
                        appName = appName,
                        className = className,
                        visibleText = "已拦截黑名单应用启动",
                        jumpChain = jumpChain
                    )
                )
            }
            return
        }

        // Extract raw visible text safely from active window (bounded BFS <= 45 nodes, <= 1500 chars)
        val textBuilder = StringBuilder()
        event.text?.forEach { cs ->
            val s = cs?.toString()?.trim().orEmpty()
            if (s.isNotBlank() && textBuilder.length < 1400) {
                if (textBuilder.isNotEmpty()) textBuilder.append(' ')
                textBuilder.append(s)
            }
        }
        try {
            rootInActiveWindow?.let { root ->
                collectNodeText(root, textBuilder, maxNodes = 45, maxChars = 1500)
            }
        } catch (_: Exception) {
        }

        val visibleText = textBuilder.toString().trim().take(1500)
        val signature = "$pkg|$className|${visibleText.take(180).hashCode()}"
        val minInterval = if (event.eventType == AccessibilityEvent.TYPE_WINDOW_STATE_CHANGED) 450L else 950L
        if (signature == lastSignature && (now - lastSentAtMs) < minInterval) return
        if (visibleText.isBlank() && event.eventType != AccessibilityEvent.TYPE_WINDOW_STATE_CHANGED) return

        lastSignature = signature
        lastSentAtMs = now

        val appName = resolveAppLabel(pkg)
        dispatchTelemetry(
            WindowTelemetryReq(
                packageName = pkg,
                appName = appName,
                className = className,
                visibleText = visibleText,
                jumpChain = jumpChain
            )
        )
    }

    private fun dispatchTelemetry(req: WindowTelemetryReq) {
        val fg = ElderGuardForegroundService.activeInstance
        if (fg != null) {
            fg.sendWindowTelemetry(req)
        } else {
            scope.launch {
                try {
                    val res = SilverGuardApp.instance.api.reportWindowTelemetry(req)
                    RuntimeBus.updateElderHealthScore(res.healthScore)
                    if (res.directive.action != "NOOP") {
                        RuntimeBus.addElderRecord(
                            title = res.directive.title.ifBlank { "安全防护拦截" },
                            message = res.directive.message.ifBlank { res.directive.elderSpeech },
                            riskLevel = res.directive.riskLevel
                        )
                        mainHandler.post { executeCloudDirective(res.directive) }
                    }
                } catch (_: Exception) {
                }
            }
        }
    }

    override fun onInterrupt() {
        removeOverlay()
    }

    override fun onDestroy() {
        isServiceRunning = false
        currentForegroundPackage = ""
        RuntimeBus.setAccessibilityActive(false)
        removeOverlay()
        directiveCollectorJob?.cancel()
        scope.cancel()
        super.onDestroy()
    }

    private fun executeCloudDirective(directive: DirectiveDto) {
        val prefs = SilverGuardApp.instance.prefs
        val guardian = prefs.primaryGuardianName.ifBlank { "家人" }
        val rawSpeech = directive.elderSpeech.ifBlank { directive.message }
        val spoken = if (rawSpeech.isNotBlank() && !rawSpeech.startsWith(guardian)) {
            "${guardian}提醒您：$rawSpeech"
        } else {
            rawSpeech
        }

        when (directive.action) {
            "CANCEL_INSTALL_AND_WARN" -> {
                // Avoid stacking duplicate install-block overlays during an active 10s countdown
                val now = System.currentTimeMillis()
                if (overlayView != null && (now - lastInstallBlockAtMs) < 9_000L) return
                lastInstallBlockAtMs = now
                showProtectionOverlay(directive, isFamilyCard = false)
                if (spoken.isNotBlank()) {
                    SpeechHelper.speak(this, spoken, force = true)
                }
            }
            "FORCE_HOME_AND_WARN" -> {
                val recentlyBlockedLocally =
                    (System.currentTimeMillis() - lastEnforcedOverlayAtMs) < 3_000L &&
                        directive.title.contains("黑名单")
                if (recentlyBlockedLocally) {
                    if (currentForegroundPackage in RuntimeBus.blockedPackages.value) {
                        performGlobalAction(GLOBAL_ACTION_HOME)
                    }
                    return
                }
                performGlobalAction(GLOBAL_ACTION_HOME)
                showProtectionOverlay(directive, isFamilyCard = false)
                if (spoken.isNotBlank()) {
                    SpeechHelper.speak(this, spoken, force = true)
                }
            }
            "SHOW_WARNING_OVERLAY" -> {
                showProtectionOverlay(directive, isFamilyCard = false)
                if (spoken.isNotBlank()) {
                    SpeechHelper.speak(this, spoken, force = true)
                }
            }
            "SHOW_FAMILY_MESSAGE" -> {
                showProtectionOverlay(directive, isFamilyCard = true)
                if (spoken.isNotBlank()) {
                    SpeechHelper.speak(this, spoken, force = true)
                }
            }
            else -> Unit
        }
    }

    /**
     * Dismisses overlay, clicks PackageInstaller's native Cancel button if visible,
     * and returns cleanly to the safe Home launcher.
     */
    private fun cancelPendingInstallAndGoHome() {
        SpeechHelper.stop()
        removeOverlay()
        mainHandler.postDelayed({
            tryClickInstallerCancelButton()
            performGlobalAction(GLOBAL_ACTION_HOME)
        }, 90L)
        mainHandler.postDelayed({
            performGlobalAction(GLOBAL_ACTION_HOME)
        }, 350L)
    }

    private fun tryClickInstallerCancelButton(): Boolean {
        val root = try {
            rootInActiveWindow
        } catch (_: Exception) {
            null
        } ?: return false

        val cancelLabels = listOf("取消", "Cancel", "拒绝", "不安装", "禁止安装")
        for (label in cancelLabels) {
            val nodes = try {
                root.findAccessibilityNodeInfosByText(label)
            } catch (_: Exception) {
                emptyList()
            }
            for (node in nodes) {
                var target: AccessibilityNodeInfo? = node
                var depth = 0
                while (target != null && depth < 4) {
                    if (target.isClickable && target.isEnabled) {
                        if (target.performAction(AccessibilityNodeInfo.ACTION_CLICK)) {
                            return true
                        }
                    }
                    target = target.parent
                    depth++
                }
            }
        }
        return false
    }

    private fun showProtectionOverlay(directive: DirectiveDto, isFamilyCard: Boolean) {
        removeOverlay()
        val wm = getSystemService(WINDOW_SERVICE) as WindowManager
        val prefs = SilverGuardApp.instance.prefs

        val isInstallBlock = directive.action == "CANCEL_INSTALL_AND_WARN"
        val isAutoGoHome = isInstallBlock || (directive.action == "SHOW_WARNING_OVERLAY" && directive.targetPackage.isNullOrBlank())
        val uninstallPkg = directive.targetPackage?.takeIf { it.isNotBlank() }

        val defaultSec = prefs.overlayAutoActionSeconds.coerceIn(3, 30)
        val totalSeconds = when {
            isFamilyCard -> 15
            directive.autoActionSeconds in 3..30 -> directive.autoActionSeconds
            else -> defaultSec
        }

        val guardianName = prefs.primaryGuardianName.ifBlank {
            prefs.boundGuardians.firstOrNull()?.takeIf { it.isNotBlank() } ?: "家人"
        }
        val guardianAvatarData = prefs.primaryGuardianAvatar

        val accentColor = if (isFamilyCard) Color.parseColor("#2D6A4F") else Color.parseColor("#B91C1C")
        val pineColor = Color.parseColor("#2D6A4F")
        val cardBg = Color.parseColor("#FDFBF5")
        val inkColor = Color.parseColor("#26221C")
        val mutedColor = Color.parseColor("#574F44")

        val speechToReplay = directive.elderSpeech.ifBlank { directive.message }.let { raw ->
            if (raw.isNotBlank() && !raw.startsWith(guardianName)) "${guardianName}提醒您：$raw" else raw
        }

        val root = FrameLayout(this).apply {
            setBackgroundColor(Color.argb(198, 22, 18, 14))
            setPadding(dp(20), dp(40), dp(20), dp(40))
            isClickable = true
            isFocusable = true
        }

        val card = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            gravity = Gravity.CENTER_HORIZONTAL
            background = GradientDrawable().apply {
                setColor(cardBg)
                cornerRadius = dp(26).toFloat()
                setStroke(dp(3), accentColor)
            }
            setPadding(dp(22), dp(24), dp(22), dp(22))
        }

        // 1. Large Circular Guardian Face Photo (96dp) — illiterate elders recognize their child's face immediately
        val avatarPx = dp(96)
        val avatarBitmap = AvatarHelper.decodeCircularBitmap(guardianAvatarData, avatarPx, accentColor)
            ?: AvatarHelper.createFallbackPortraitBitmap(guardianName, avatarPx, accentColor)

        val avatarView = ImageView(this).apply {
            setImageBitmap(avatarBitmap)
            scaleType = ImageView.ScaleType.CENTER_CROP
            layoutParams = LinearLayout.LayoutParams(avatarPx, avatarPx)
        }

        val guardianTitle = TextView(this).apply {
            text = if (isFamilyCard) "$guardianName 发来语音提醒" else "$guardianName 正在保护您"
            setTextColor(accentColor)
            setTextSize(TypedValue.COMPLEX_UNIT_SP, 20f)
            setTypeface(null, Typeface.BOLD)
            gravity = Gravity.CENTER
            setPadding(0, dp(10), 0, dp(8))
        }

        // 2. Crisp Speaker Icon + Voice Broadcast Pill (tap anytime to replay voice!)
        val speakerPill = LinearLayout(this).apply {
            orientation = LinearLayout.HORIZONTAL
            gravity = Gravity.CENTER
            background = GradientDrawable().apply {
                setColor(Color.parseColor("#E6F2EC"))
                cornerRadius = dp(99).toFloat()
                setStroke(dp(1), pineColor)
            }
            setPadding(dp(16), dp(9), dp(18), dp(9))
            layoutParams = LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.WRAP_CONTENT,
                LinearLayout.LayoutParams.WRAP_CONTENT
            ).apply {
                bottomMargin = dp(14)
            }
            setOnClickListener {
                if (speechToReplay.isNotBlank()) {
                    SpeechHelper.speak(this@SilverGuardAccessibilityService, speechToReplay, force = true)
                }
            }
        }
        val speakerIcon = ImageView(this).apply {
            setImageDrawable(ContextCompat.getDrawable(this@SilverGuardAccessibilityService, R.drawable.ic_volume_speaker))
            setColorFilter(pineColor)
            layoutParams = LinearLayout.LayoutParams(dp(24), dp(24)).apply {
                rightMargin = dp(8)
            }
        }
        val speakerText = TextView(this).apply {
            text = "正在语音播报 · 点我再听一遍"
            setTextColor(pineColor)
            setTextSize(TypedValue.COMPLEX_UNIT_SP, 16f)
            setTypeface(null, Typeface.BOLD)
        }
        speakerPill.addView(speakerIcon)
        speakerPill.addView(speakerText)

        // 3. Big High-Contrast Headline & Simple Message
        val titleView = TextView(this).apply {
            text = directive.title.ifBlank {
                when {
                    isInstallBlock -> "危险软件，不要安装！"
                    isFamilyCard -> "家人暖心提醒"
                    else -> "检测到危险，已帮您拦住"
                }
            }
            setTextColor(inkColor)
            setTextSize(TypedValue.COMPLEX_UNIT_SP, 24f)
            setTypeface(null, Typeface.BOLD)
            gravity = Gravity.CENTER
            setPadding(0, 0, 0, dp(10))
        }

        val msgView = TextView(this).apply {
            text = directive.message.ifBlank { directive.elderSpeech }
            setTextColor(mutedColor)
            setTextSize(TypedValue.COMPLEX_UNIT_SP, 19f)
            setLineSpacing(dp(6).toFloat(), 1.0f)
            gravity = Gravity.CENTER
            setPadding(0, 0, 0, dp(16))
        }

        // 4. Prominent Automatic Safe Countdown Strip (No decisions forced on the elder!)
        val countdownView = TextView(this).apply {
            text = formatCountdownHint(totalSeconds, isInstallBlock, isAutoGoHome, isFamilyCard, uninstallPkg != null)
            setTextColor(if (isFamilyCard) pineColor else accentColor)
            setTextSize(TypedValue.COMPLEX_UNIT_SP, 17f)
            setTypeface(null, Typeface.BOLD)
            gravity = Gravity.CENTER
            background = GradientDrawable().apply {
                setColor(if (isFamilyCard) Color.parseColor("#E6F2EC") else Color.parseColor("#FBECEB"))
                cornerRadius = dp(14).toFloat()
            }
            setPadding(dp(14), dp(10), dp(14), dp(10))
            layoutParams = LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT,
                LinearLayout.LayoutParams.WRAP_CONTENT
            ).apply {
                bottomMargin = dp(16)
            }
        }

        // 5. Single Clear Safe Primary Action Button (no confusing multi-branch choices!)
        val primaryBtn = Button(this).apply {
            text = formatPrimaryButtonText(totalSeconds, isInstallBlock, isAutoGoHome, isFamilyCard, uninstallPkg != null)
            setTextColor(Color.WHITE)
            setTextSize(TypedValue.COMPLEX_UNIT_SP, 21f)
            setTypeface(null, Typeface.BOLD)
            background = GradientDrawable().apply {
                setColor(if (uninstallPkg != null) accentColor else pineColor)
                cornerRadius = dp(18).toFloat()
            }
            layoutParams = LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT,
                dp(64)
            )
            setOnClickListener {
                when {
                    isInstallBlock -> cancelPendingInstallAndGoHome()
                    uninstallPkg != null -> {
                        SpeechHelper.stop()
                        removeOverlay()
                        launchUninstallPackage(uninstallPkg)
                    }
                    isFamilyCard -> {
                        SpeechHelper.stop()
                        removeOverlay()
                    }
                    else -> {
                        SpeechHelper.stop()
                        performGlobalAction(GLOBAL_ACTION_HOME)
                        removeOverlay()
                    }
                }
            }
        }

        card.addView(avatarView)
        card.addView(guardianTitle)
        card.addView(speakerPill)
        card.addView(titleView)
        card.addView(msgView)
        card.addView(countdownView)
        card.addView(primaryBtn)

        // For post-install CRITICAL alert where primary button is Uninstall, also add a safe secondary button to stay locked on Home
        if (uninstallPkg != null) {
            val safeHomeBtn = Button(this).apply {
                text = "暂不卸载，保持锁死返回桌面"
                setTextColor(inkColor)
                setTextSize(TypedValue.COMPLEX_UNIT_SP, 17f)
                background = GradientDrawable().apply {
                    setColor(Color.parseColor("#EFE7D3"))
                    cornerRadius = dp(16).toFloat()
                }
                layoutParams = LinearLayout.LayoutParams(
                    LinearLayout.LayoutParams.MATCH_PARENT,
                    dp(54)
                ).apply {
                    topMargin = dp(10)
                }
                setOnClickListener {
                    SpeechHelper.stop()
                    performGlobalAction(GLOBAL_ACTION_HOME)
                    removeOverlay()
                }
            }
            card.addView(safeHomeBtn)
        }

        val cardLp = FrameLayout.LayoutParams(
            FrameLayout.LayoutParams.MATCH_PARENT,
            FrameLayout.LayoutParams.WRAP_CONTENT,
            Gravity.CENTER
        )
        root.addView(card, cardLp)

        val params = WindowManager.LayoutParams(
            WindowManager.LayoutParams.MATCH_PARENT,
            WindowManager.LayoutParams.MATCH_PARENT,
            WindowManager.LayoutParams.TYPE_ACCESSIBILITY_OVERLAY,
            WindowManager.LayoutParams.FLAG_LAYOUT_IN_SCREEN,
            PixelFormat.TRANSLUCENT
        )

        try {
            wm.addView(root, params)
            overlayView = root
            startAutoFallbackCountdown(
                totalSeconds = totalSeconds,
                isInstallBlock = isInstallBlock,
                isAutoGoHome = isAutoGoHome,
                isFamilyCard = isFamilyCard,
                hasUninstall = uninstallPkg != null,
                countdownView = countdownView,
                primaryBtn = primaryBtn
            )
        } catch (_: Exception) {
            overlayView = null
        }
    }

    private fun startAutoFallbackCountdown(
        totalSeconds: Int,
        isInstallBlock: Boolean,
        isAutoGoHome: Boolean,
        isFamilyCard: Boolean,
        hasUninstall: Boolean,
        countdownView: TextView,
        primaryBtn: Button
    ) {
        activeCountdown?.cancel()
        activeCountdown = object : CountDownTimer(totalSeconds * 1000L, 1000L) {
            override fun onTick(millisUntilFinished: Long) {
                val sec = ((millisUntilFinished + 900L) / 1000L).toInt().coerceAtLeast(1)
                countdownView.text = formatCountdownHint(sec, isInstallBlock, isAutoGoHome, isFamilyCard, hasUninstall)
                primaryBtn.text = formatPrimaryButtonText(sec, isInstallBlock, isAutoGoHome, isFamilyCard, hasUninstall)
            }

            override fun onFinish() {
                when {
                    isInstallBlock -> cancelPendingInstallAndGoHome()
                    isAutoGoHome -> {
                        SpeechHelper.stop()
                        performGlobalAction(GLOBAL_ACTION_HOME)
                        removeOverlay()
                    }
                    else -> {
                        removeOverlay()
                    }
                }
            }
        }.start()
    }

    private fun formatCountdownHint(
        sec: Int,
        isInstallBlock: Boolean,
        isAutoGoHome: Boolean,
        isFamilyCard: Boolean,
        hasUninstall: Boolean
    ): String = when {
        isInstallBlock -> "不用操作，${sec} 秒后自动阻止安装并返回桌面"
        hasUninstall -> "已为您自动锁死打不开 · ${sec} 秒后自动收起提示"
        isAutoGoHome -> "不用操作，${sec} 秒后自动返回安全桌面"
        isFamilyCard -> "${sec} 秒后自动收起（点上方喇叭可再听一遍）"
        else -> "已自动退回安全桌面 · ${sec} 秒后自动收起"
    }

    private fun formatPrimaryButtonText(
        sec: Int,
        isInstallBlock: Boolean,
        isAutoGoHome: Boolean,
        isFamilyCard: Boolean,
        hasUninstall: Boolean
    ): String = when {
        isInstallBlock -> "立即阻止安装 (${sec}秒)"
        hasUninstall -> "立即卸载这个危险软件"
        isFamilyCard -> "知道了 (${sec}秒)"
        isAutoGoHome -> "立即返回安全桌面 (${sec}秒)"
        else -> "知道了，保持在桌面 (${sec}秒)"
    }

    private fun launchUninstallPackage(pkg: String) {
        try {
            val intent = Intent(Intent.ACTION_DELETE, Uri.parse("package:$pkg")).apply {
                addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
            }
            startActivity(intent)
        } catch (_: Exception) {
            try {
                val fallback = Intent(
                    android.provider.Settings.ACTION_APPLICATION_DETAILS_SETTINGS,
                    Uri.parse("package:$pkg")
                ).apply {
                    addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
                }
                startActivity(fallback)
            } catch (_: Exception) {
            }
        }
    }

    private fun removeOverlay() {
        activeCountdown?.cancel()
        activeCountdown = null
        val v = overlayView ?: return
        overlayView = null
        try {
            val wm = getSystemService(WINDOW_SERVICE) as WindowManager
            wm.removeView(v)
        } catch (_: Exception) {
        }
    }

    private fun collectNodeText(
        root: AccessibilityNodeInfo,
        out: StringBuilder,
        maxNodes: Int,
        maxChars: Int
    ) {
        val queue = ArrayDeque<AccessibilityNodeInfo>()
        queue.add(root)
        var visited = 0
        while (queue.isNotEmpty() && visited < maxNodes && out.length < maxChars) {
            val node = queue.removeFirst()
            visited++
            val t = node.text?.toString()?.trim().orEmpty()
            val d = node.contentDescription?.toString()?.trim().orEmpty()
            if (t.isNotBlank() && !out.contains(t)) {
                if (out.isNotEmpty()) out.append(' ')
                out.append(t)
            } else if (d.isNotBlank() && !out.contains(d)) {
                if (out.isNotEmpty()) out.append(' ')
                out.append(d)
            }
            for (i in 0 until node.childCount) {
                val child = node.getChild(i) ?: continue
                queue.add(child)
            }
        }
    }

    private fun resolveAppLabel(packageName: String): String {
        return try {
            val info = packageManager.getApplicationInfo(packageName, 0)
            packageManager.getApplicationLabel(info)?.toString()?.trim().orEmpty().ifBlank { packageName }
        } catch (_: Exception) {
            packageName
        }
    }

    private fun dp(value: Int): Int =
        TypedValue.applyDimension(TypedValue.COMPLEX_UNIT_DIP, value.toFloat(), resources.displayMetrics).toInt()

    companion object {
        @Volatile
        var isServiceRunning: Boolean = false
            private set

        @Volatile
        var currentForegroundPackage: String = ""
            private set
    }
}
