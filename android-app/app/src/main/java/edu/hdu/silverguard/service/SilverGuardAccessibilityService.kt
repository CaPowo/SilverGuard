package edu.hdu.silverguard.service

import android.accessibilityservice.AccessibilityService
import android.graphics.Color
import android.graphics.PixelFormat
import android.graphics.Typeface
import android.graphics.drawable.GradientDrawable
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
import android.widget.LinearLayout
import android.widget.TextView
import edu.hdu.silverguard.SilverGuardApp
import edu.hdu.silverguard.data.AppRole
import edu.hdu.silverguard.data.RuntimeBus
import edu.hdu.silverguard.data.model.DirectiveDto
import edu.hdu.silverguard.data.model.WindowTelemetryReq
import kotlinx.coroutines.*

/**
 * Pure Thin-Client Accessibility Sensor + Cloud Directive Overlay Actuator.
 * - ZERO local scam keyword lists or risk logic.
 * - Captures raw foreground package/class/visible text & recent package jump chain -> sends to Cloud Dynamic Brain.
 * - Renders high-contrast elder-friendly TYPE_ACCESSIBILITY_OVERLAY cards & triggers GLOBAL_ACTION_HOME + TTS per cloud directive.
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
    private val recentPackages = ArrayDeque<String>(6)
    private var overlayView: View? = null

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
                // Secondary guard in case splash -> main Activity finishes launching mid-transition
                mainHandler.postDelayed({
                    if (currentForegroundPackage in RuntimeBus.blockedPackages.value) {
                        performGlobalAction(GLOBAL_ACTION_HOME)
                    }
                }, 380L)
            }
            if (pkg != lastEnforcedBlockedPkg || (now - lastEnforcedOverlayAtMs) >= 2_500L) {
                lastEnforcedBlockedPkg = pkg
                lastEnforcedOverlayAtMs = now
                val speech = "“$appName”已经被您的家人标记为危险软件，守护盾已帮您安全关闭。"
                val msg = "《$appName》已被您的家人加入拦截保护，守护盾已为您自动退回安全桌面。"
                RuntimeBus.addElderRecord(
                    title = "已自动拦截黑名单应用：$appName",
                    message = msg,
                    riskLevel = "HIGH"
                )
                mainHandler.post {
                    showProtectionOverlay(
                        DirectiveDto(
                            action = "FORCE_HOME_AND_WARN",
                            riskLevel = "HIGH",
                            title = "已自动拦截风险应用：$appName",
                            message = msg,
                            elderSpeech = speech
                        ),
                        isFamilyCard = false
                    )
                    SpeechHelper.speak(this@SilverGuardAccessibilityService, speech)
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
        when (directive.action) {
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
                if (directive.elderSpeech.isNotBlank()) {
                    SpeechHelper.speak(this, directive.elderSpeech)
                }
            }
            "SHOW_WARNING_OVERLAY" -> {
                showProtectionOverlay(directive, isFamilyCard = false)
                if (directive.elderSpeech.isNotBlank()) {
                    SpeechHelper.speak(this, directive.elderSpeech)
                }
            }
            "SHOW_FAMILY_MESSAGE" -> {
                showProtectionOverlay(directive, isFamilyCard = true)
                if (directive.elderSpeech.isNotBlank()) {
                    SpeechHelper.speak(this, directive.elderSpeech, force = true)
                }
            }
            else -> Unit
        }
    }

    private fun showProtectionOverlay(directive: DirectiveDto, isFamilyCard: Boolean) {
        removeOverlay()
        val wm = getSystemService(WINDOW_SERVICE) as WindowManager

        val accentColor = if (isFamilyCard) Color.parseColor("#2D6A4F") else Color.parseColor("#B91C1C")
        val cardBg = Color.parseColor("#FDFBF5")
        val inkColor = Color.parseColor("#26221C")
        val mutedColor = Color.parseColor("#574F44")

        val root = FrameLayout(this).apply {
            setBackgroundColor(Color.argb(178, 22, 18, 14))
            setPadding(dp(20), dp(48), dp(20), dp(48))
        }

        val card = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            background = GradientDrawable().apply {
                setColor(cardBg)
                cornerRadius = dp(24).toFloat()
                setStroke(dp(3), accentColor)
            }
            setPadding(dp(24), dp(26), dp(24), dp(24))
        }

        val badge = TextView(this).apply {
            text = if (isFamilyCard) "家人暖心语音提醒" else "银龄守护盾 · 风险拦截"
            setTextColor(Color.WHITE)
            setTextSize(TypedValue.COMPLEX_UNIT_SP, 16f)
            setTypeface(null, Typeface.BOLD)
            background = GradientDrawable().apply {
                setColor(accentColor)
                cornerRadius = dp(99).toFloat()
            }
            setPadding(dp(16), dp(6), dp(16), dp(6))
            layoutParams = LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.WRAP_CONTENT,
                LinearLayout.LayoutParams.WRAP_CONTENT
            )
        }

        val titleView = TextView(this).apply {
            text = directive.title.ifBlank { if (isFamilyCard) "家人发来安全提醒" else "检测到可疑诱导行为" }
            setTextColor(inkColor)
            setTextSize(TypedValue.COMPLEX_UNIT_SP, 24f)
            setTypeface(null, Typeface.BOLD)
            setPadding(0, dp(16), 0, dp(12))
        }

        val msgView = TextView(this).apply {
            text = directive.message.ifBlank { directive.elderSpeech }
            setTextColor(mutedColor)
            setTextSize(TypedValue.COMPLEX_UNIT_SP, 20f)
            setLineSpacing(dp(6).toFloat(), 1.0f)
            setPadding(0, 0, 0, dp(22))
        }

        val primaryBtn = Button(this).apply {
            text = if (isFamilyCard) "再听一遍语音" else "立即返回安全桌面"
            setTextColor(Color.WHITE)
            setTextSize(TypedValue.COMPLEX_UNIT_SP, 20f)
            setTypeface(null, Typeface.BOLD)
            background = GradientDrawable().apply {
                setColor(Color.parseColor("#2D6A4F"))
                cornerRadius = dp(16).toFloat()
            }
            layoutParams = LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT,
                dp(62)
            )
            setOnClickListener {
                if (isFamilyCard) {
                    SpeechHelper.speak(this@SilverGuardAccessibilityService, directive.elderSpeech.ifBlank { directive.message }, force = true)
                } else {
                    SpeechHelper.stop()
                    performGlobalAction(GLOBAL_ACTION_HOME)
                    removeOverlay()
                }
            }
        }

        val closeBtn = Button(this).apply {
            text = if (isFamilyCard) "知道了，让家人放心" else "我知道了，关闭提示"
            setTextColor(inkColor)
            setTextSize(TypedValue.COMPLEX_UNIT_SP, 18f)
            background = GradientDrawable().apply {
                setColor(Color.parseColor("#EFE7D3"))
                cornerRadius = dp(16).toFloat()
            }
            layoutParams = LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT,
                dp(56)
            ).apply {
                topMargin = dp(12)
            }
            setOnClickListener {
                SpeechHelper.stop()
                removeOverlay()
            }
        }

        card.addView(badge)
        card.addView(titleView)
        card.addView(msgView)
        card.addView(primaryBtn)
        card.addView(closeBtn)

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
            WindowManager.LayoutParams.FLAG_LAYOUT_IN_SCREEN or WindowManager.LayoutParams.FLAG_NOT_TOUCH_MODAL,
            PixelFormat.TRANSLUCENT
        )

        try {
            wm.addView(root, params)
            overlayView = root
        } catch (_: Exception) {
            overlayView = null
        }
    }

    private fun removeOverlay() {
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
