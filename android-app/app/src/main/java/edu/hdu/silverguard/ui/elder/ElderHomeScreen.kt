package edu.hdu.silverguard.ui.elder

import android.content.Intent
import android.net.Uri
import android.os.Build
import android.provider.Settings
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import edu.hdu.silverguard.R
import edu.hdu.silverguard.SilverGuardApp
import edu.hdu.silverguard.data.RuntimeBus
import edu.hdu.silverguard.data.model.AppAuditDto
import edu.hdu.silverguard.service.AppScanner
import edu.hdu.silverguard.service.AvatarHelper
import edu.hdu.silverguard.service.ElderGuardForegroundService
import edu.hdu.silverguard.service.SpeechHelper
import edu.hdu.silverguard.ui.components.ServerConfigDialog
import edu.hdu.silverguard.ui.components.StatusPill
import edu.hdu.silverguard.ui.components.WarmCard
import edu.hdu.silverguard.ui.theme.SgColors
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext

@Composable
fun ElderHomeScreen(
    onSwitchMode: () -> Unit
) {
    val context = LocalContext.current
    val prefs = SilverGuardApp.instance.prefs
    val api = SilverGuardApp.instance.api
    val scope = rememberCoroutineScope()

    val wsConnected by RuntimeBus.elderWsConnected.collectAsState()
    val accActive by RuntimeBus.accessibilityActive.collectAsState()
    val healthScore by RuntimeBus.elderHealthScore.collectAsState()
    val boundGuardians by RuntimeBus.boundGuardians.collectAsState()
    val primaryGuardianName by RuntimeBus.primaryGuardianName.collectAsState()
    val primaryGuardianAvatar by RuntimeBus.primaryGuardianAvatar.collectAsState()
    val scannedApps by RuntimeBus.elderApps.collectAsState()
    val guardRecords by RuntimeBus.elderRecords.collectAsState()
    val familyNotice by RuntimeBus.activeFamilyNotice.collectAsState()
    val isBound = boundGuardians.isNotEmpty()
    val guardianDisplayName = primaryGuardianName.ifBlank { boundGuardians.firstOrNull().orEmpty().ifBlank { "家人" } }
    val guardianAvatarBitmap = remember(primaryGuardianAvatar, guardianDisplayName) {
        AvatarHelper.decodeCircularBitmap(primaryGuardianAvatar, 128)
            ?: AvatarHelper.createFallbackPortraitBitmap(guardianDisplayName, 128)
    }

    var registering by remember { mutableStateOf(false) }
    var scanning by remember { mutableStateOf(false) }
    var statusBanner by remember { mutableStateOf<String?>(null) }
    var errorBanner by remember { mutableStateOf<String?>(null) }
    var activeTab by remember { mutableIntStateOf(0) } // 0 = 体检结果, 1 = 守护记录

    var showBindCodeDialog by remember { mutableStateOf(false) }
    var bindCode by remember { mutableStateOf("") }
    var bindRemainSec by remember { mutableIntStateOf(0) }
    var bindLoading by remember { mutableStateOf(false) }

    var showSettingsDialog by remember { mutableStateOf(false) }
    var showServerDialog by remember { mutableStateOf(false) }
    var elderNameState by remember { mutableStateOf(prefs.elderName) }
    var ttsEnabledState by remember { mutableStateOf(prefs.ttsEnabled) }

    suspend fun ensureRegistered(): Boolean {
        if (prefs.hasElderCredentials()) return true
        registering = true
        errorBanner = null
        return try {
            val res = api.registerElderDevice(
                deviceUid = prefs.deviceUid,
                elderName = prefs.elderName,
                deviceModel = "${Build.MANUFACTURER} ${Build.MODEL}",
                osVersion = "Android ${Build.VERSION.RELEASE}"
            )
            prefs.deviceId = res.device.id
            prefs.deviceToken = res.deviceToken
            RuntimeBus.updateElderHealthScore(res.device.healthScore)
            val names = res.boundGuardians.ifEmpty {
                if (res.boundGuardianCount > 0) listOf("家人") else emptyList()
            }
            val pName = res.primaryGuardianName.ifBlank { names.firstOrNull().orEmpty() }
            prefs.boundGuardians = names
            prefs.primaryGuardianName = pName
            prefs.primaryGuardianAvatar = res.primaryGuardianAvatar
            prefs.overlayAutoActionSeconds = res.overlayAutoActionSeconds
            RuntimeBus.updateBoundGuardians(names)
            RuntimeBus.updatePrimaryGuardian(pName, res.primaryGuardianAvatar)
            RuntimeBus.updateOverlayAutoActionSeconds(res.overlayAutoActionSeconds)
            ElderGuardForegroundService.start(context)
            true
        } catch (e: Exception) {
            errorBanner = e.message ?: "连接守护中心失败，请点右上角检查服务器地址"
            false
        } finally {
            registering = false
        }
    }

    fun triggerFullScan() {
        if (scanning) return
        scope.launch {
            if (!ensureRegistered()) return@launch
            scanning = true
            errorBanner = null
            statusBanner = "正在扫描本机已安装的软件，请稍候…"
            try {
                val apps = withContext(Dispatchers.IO) {
                    AppScanner.scanInstalledThirdPartyApps(context)
                }
                if (apps.isEmpty()) {
                    // OEM ROMs (like Xiaomi HyperOS) may blank-pass getInstalledPackages() to [].
                    // Reconcile each server-audited package individually via getPackageInfo() instead of wiping!
                    val hb = api.sendHeartbeat(
                        guardEnabled = ElderGuardForegroundService.isAccessibilityEnabled(context),
                        deviceModel = "${Build.MANUFACTURER} ${Build.MODEL}",
                        elderName = prefs.elderName
                    )
                    val stillInstalled = withContext(Dispatchers.IO) {
                        ElderGuardForegroundService.reconcileServerPackages(context, hb.auditedPackages)
                    }
                    val rescanned = withContext(Dispatchers.IO) {
                        stillInstalled.mapNotNull { AppScanner.scanSinglePackage(context, it) }
                    }
                    if (rescanned.isNotEmpty()) {
                        val res = api.uploadAppScan(rescanned, fullScan = false)
                        RuntimeBus.updateElderScan(res.healthScore, res.apps)
                        val bs = res.blockedPackages.map { it.trim() }.filter { it.isNotBlank() }.toSet()
                        prefs.blockedPackages = bs
                        RuntimeBus.updateBlockedPackages(bs)
                        activeTab = 0
                        if (res.highRiskCount > 0) {
                            statusBanner = "体检完成：已同步卸载记录，仍有 ${res.highRiskCount} 个风险软件需留意"
                            SpeechHelper.speak(context, "体检完成，已更新软件状态，仍有 ${res.highRiskCount} 个风险软件需要留意。")
                        } else {
                            statusBanner = "体检完成：已检查 ${res.apps.size} 款软件，全部安全"
                            SpeechHelper.speak(context, "体检完成，检查了 ${res.apps.size} 个软件，目前都很安全，请放心使用。")
                        }
                    } else {
                        RuntimeBus.updateElderScan(hb.healthScore, emptyList())
                        statusBanner = "体检完成：已同步本机软件状态，当前暂无风险应用。"
                        SpeechHelper.speak(context, "体检完成，目前没有发现风险软件，请放心使用。")
                    }
                } else {
                    val res = api.uploadAppScan(apps, fullScan = true)
                    RuntimeBus.updateElderScan(res.healthScore, res.apps)
                    val blockedFromScan = (res.blockedPackages + res.autoBlockedPackages +
                        res.apps.filter { it.controlStatus == "BLOCKED" }.map { it.packageName })
                        .map { it.trim() }.filter { it.isNotBlank() }.toSet()
                    if (blockedFromScan.isNotEmpty()) {
                        val merged = prefs.blockedPackages + blockedFromScan
                        prefs.blockedPackages = merged
                        RuntimeBus.updateBlockedPackages(merged)
                    }
                    activeTab = 0
                    if (res.highRiskCount > 0) {
                        statusBanner = "体检完成：发现 ${res.highRiskCount} 个需要留意的风险软件"
                        val topSpeech = res.apps.firstOrNull { it.riskLevel in setOf("CRITICAL", "HIGH") }?.elderSpeech
                            ?.takeIf { it.isNotBlank() }
                            ?: "体检完成，发现 ${res.highRiskCount} 个风险软件，已同步告诉您的家人，请勿随意点击弹窗。"
                        SpeechHelper.speak(context, topSpeech)
                    } else {
                        statusBanner = "体检完成：已检查 ${res.apps.size} 款软件，全部安全"
                        SpeechHelper.speak(context, "体检完成，检查了 ${res.apps.size} 个软件，目前都很安全，请放心使用。")
                    }
                }
            } catch (e: Exception) {
                errorBanner = e.message ?: "体检失败，请检查网络连接"
                statusBanner = null
            } finally {
                scanning = false
            }
        }
    }

    fun requestBindCode(forceRefresh: Boolean) {
        scope.launch {
            if (!ensureRegistered()) return@launch
            bindLoading = true
            errorBanner = null
            try {
                val data = api.issueBindCode(forceRefresh = forceRefresh)
                bindCode = data.bindCode
                bindRemainSec = data.expiresIn
                showBindCodeDialog = true
            } catch (e: Exception) {
                errorBanner = e.message ?: "生成亲情绑定码失败"
            } finally {
                bindLoading = false
            }
        }
    }

    // Initial auto-registration, immediate heartbeat sync for binding status, & Accessibility status sync
    LaunchedEffect(Unit) {
        SpeechHelper.init(context)
        RuntimeBus.updateBoundGuardians(prefs.boundGuardians)
        RuntimeBus.setAccessibilityActive(ElderGuardForegroundService.isAccessibilityEnabled(context))
        if (ensureRegistered()) {
            ElderGuardForegroundService.start(context)
            try {
                val hb = api.sendHeartbeat(
                    guardEnabled = ElderGuardForegroundService.isAccessibilityEnabled(context),
                    deviceModel = "${Build.MANUFACTURER} ${Build.MODEL}",
                    elderName = prefs.elderName
                )
                RuntimeBus.updateElderHealthScore(hb.healthScore)
                val names = hb.boundGuardians.ifEmpty {
                    if (hb.boundGuardianCount > 0) listOf("家人") else emptyList()
                }
                val pName = hb.primaryGuardianName.ifBlank { names.firstOrNull().orEmpty() }
                prefs.boundGuardians = names
                prefs.primaryGuardianName = pName
                prefs.primaryGuardianAvatar = hb.primaryGuardianAvatar
                prefs.overlayAutoActionSeconds = hb.overlayAutoActionSeconds
                RuntimeBus.updateBoundGuardians(names)
                RuntimeBus.updatePrimaryGuardian(pName, hb.primaryGuardianAvatar)
                RuntimeBus.updateOverlayAutoActionSeconds(hb.overlayAutoActionSeconds)
                val blockedSet = hb.blockedPackages.map { it.trim() }.filter { it.isNotBlank() }.toSet()
                val trustedSet = hb.trustedPackages.map { it.trim() }.filter { it.isNotBlank() }.toSet()
                prefs.blockedPackages = blockedSet
                RuntimeBus.updateBlockedPackages(blockedSet)
                RuntimeBus.syncControlListsFromHeartbeat(blockedSet, trustedSet)
                // Immediately prune uninstalled apps & restore still-installed audited list on app start
                val stillInstalled = withContext(Dispatchers.IO) {
                    ElderGuardForegroundService.reconcileServerPackages(context, hb.auditedPackages)
                }
                if (RuntimeBus.elderApps.value.isEmpty() && stillInstalled.isNotEmpty()) {
                    val synced = withContext(Dispatchers.IO) {
                        stillInstalled.mapNotNull { AppScanner.scanSinglePackage(context, it) }
                    }
                    if (synced.isNotEmpty()) {
                        val r = api.uploadAppScan(synced, fullScan = false)
                        RuntimeBus.updateElderScan(r.healthScore, r.apps)
                    }
                }
            } catch (_: Exception) {
            }
        }
    }

    // Automatically close bind-code modal the moment a guardian binds this device
    LaunchedEffect(isBound) {
        if (isBound && showBindCodeDialog) {
            showBindCodeDialog = false
        }
    }

    LaunchedEffect(Unit) {
        while (true) {
            delay(2_000L)
            RuntimeBus.setAccessibilityActive(ElderGuardForegroundService.isAccessibilityEnabled(context))
            // Keep local Elder list clean if any app was uninstalled via system Settings
            val currentApps = RuntimeBus.elderApps.value
            if (currentApps.isNotEmpty()) {
                val pm = context.packageManager
                val removed = currentApps.filter { app ->
                    try {
                        pm.getApplicationInfo(app.packageName, 0)
                        false
                    } catch (_: Exception) {
                        true
                    }
                }
                removed.forEach { app ->
                    RuntimeBus.removeElderApp(app.packageName)
                    prefs.blockedPackages = prefs.blockedPackages - app.packageName
                    scope.launch {
                        try {
                            val r = api.reportAppUninstalled(app.packageName)
                            RuntimeBus.updateElderHealthScore(r.healthScore)
                        } catch (_: Exception) {
                        }
                    }
                }
            }
        }
    }

    // Live 1-second countdown while bind code modal is open
    LaunchedEffect(showBindCodeDialog, bindRemainSec) {
        if (showBindCodeDialog && bindRemainSec > 0) {
            delay(1_000L)
            bindRemainSec = (bindRemainSec - 1).coerceAtLeast(0)
        }
    }

    val riskyApps = scannedApps.filter {
        it.controlStatus == "BLOCKED" || (it.riskLevel in setOf("CRITICAL", "HIGH", "MEDIUM") && it.controlStatus != "TRUSTED")
    }
    val highRiskCount = scannedApps.count { it.riskLevel in setOf("CRITICAL", "HIGH") && it.controlStatus != "TRUSTED" }
    val safeAppCount = (scannedApps.size - riskyApps.size).coerceAtLeast(0)

    Column(
        modifier = Modifier
            .fillMaxSize()
            .background(SgColors.Canvas)
            .statusBarsPadding()
            .navigationBarsPadding()
            .verticalScroll(rememberScrollState())
            .padding(horizontal = 18.dp, vertical = 16.dp),
        verticalArrangement = Arrangement.spacedBy(16.dp)
    ) {
        // Top Header
        Row(
            modifier = Modifier.fillMaxWidth(),
            horizontalArrangement = Arrangement.SpaceBetween,
            verticalAlignment = Alignment.CenterVertically
        ) {
            Column(verticalArrangement = Arrangement.spacedBy(3.dp)) {
                Text(
                    text = "银龄守护盾",
                    fontSize = 26.sp,
                    fontWeight = FontWeight.Bold,
                    color = SgColors.InkPrimary
                )
                Row(
                    horizontalArrangement = Arrangement.spacedBy(8.dp),
                    verticalAlignment = Alignment.CenterVertically
                ) {
                    if (isBound) {
                        Image(
                            bitmap = guardianAvatarBitmap.asImageBitmap(),
                            contentDescription = "守护家人头像",
                            contentScale = ContentScale.Crop,
                            modifier = Modifier.size(30.dp).clip(CircleShape)
                        )
                        StatusPill(
                            text = if (boundGuardians.size == 1) "已由 $guardianDisplayName 守护" else "已由 $guardianDisplayName 等家人守护",
                            textColor = SgColors.PineDark,
                            bgColor = SgColors.PineSoft,
                            dotColor = SgColors.Pine,
                            fontSize = 13.sp
                        )
                    } else {
                        Text(
                            text = elderNameState,
                            fontSize = 15.sp,
                            color = SgColors.InkSecondary
                        )
                        StatusPill(
                            text = if (wsConnected) "守护已连接" else if (registering) "连接中…" else "待连接",
                            textColor = if (wsConnected) SgColors.Pine else SgColors.Amber,
                            bgColor = if (wsConnected) SgColors.PineSoft else SgColors.AmberSoft,
                            dotColor = if (wsConnected) SgColors.Pine else SgColors.Amber,
                            fontSize = 12.sp
                        )
                    }
                }
            }
            OutlinedButton(
                onClick = { showSettingsDialog = true },
                shape = RoundedCornerShape(14.dp),
                border = BorderStroke(1.dp, SgColors.Border),
                colors = ButtonDefaults.outlinedButtonColors(
                    containerColor = SgColors.Card,
                    contentColor = SgColors.InkPrimary
                )
            ) {
                Text("设置", fontSize = 16.sp, fontWeight = FontWeight.SemiBold)
            }
        }

        // In-App Family Voice Notice (with child's face photo + speaker icon)
        if (!familyNotice.isNullOrBlank()) {
            WarmCard(
                containerColor = SgColors.PineSoft,
                borderColor = SgColors.Pine
            ) {
                Row(
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.spacedBy(12.dp)
                ) {
                    Image(
                        bitmap = guardianAvatarBitmap.asImageBitmap(),
                        contentDescription = "家人头像",
                        contentScale = ContentScale.Crop,
                        modifier = Modifier.size(54.dp).clip(CircleShape)
                    )
                    Column {
                        Text(
                            text = "$guardianDisplayName 发来语音提醒",
                            fontSize = 18.sp,
                            fontWeight = FontWeight.Bold,
                            color = SgColors.PineDark
                        )
                        Text(
                            text = "点下方绿色喇叭按钮可再听一遍",
                            fontSize = 13.sp,
                            color = SgColors.InkSecondary
                        )
                    }
                }
                Spacer(modifier = Modifier.height(10.dp))
                Text(
                    text = familyNotice!!,
                    fontSize = 21.sp,
                    fontWeight = FontWeight.SemiBold,
                    color = SgColors.InkPrimary,
                    lineHeight = 30.sp
                )
                Spacer(modifier = Modifier.height(14.dp))
                Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                    Button(
                        modifier = Modifier.weight(1f).height(52.dp),
                        colors = ButtonDefaults.buttonColors(containerColor = SgColors.Pine),
                        onClick = { SpeechHelper.speak(context, "${guardianDisplayName}提醒您：${familyNotice!!}", force = true) }
                    ) {
                        Icon(
                            painter = painterResource(R.drawable.ic_volume_speaker),
                            contentDescription = "语音播报",
                            tint = Color.White,
                            modifier = Modifier.size(20.dp)
                        )
                        Spacer(modifier = Modifier.width(6.dp))
                        Text("再听一遍", fontSize = 17.sp, fontWeight = FontWeight.Bold)
                    }
                    OutlinedButton(
                        modifier = Modifier.weight(1f).height(52.dp),
                        onClick = {
                            SpeechHelper.stop()
                            RuntimeBus.showFamilyNotice(null)
                        }
                    ) {
                        Text("知道了", fontSize = 17.sp, color = SgColors.InkPrimary)
                    }
                }
            }
        }

        // Error or status banner
        if (!errorBanner.isNullOrBlank()) {
            WarmCard(containerColor = SgColors.DangerSoft, borderColor = SgColors.Danger) {
                Text(
                    text = errorBanner!!,
                    fontSize = 16.sp,
                    color = SgColors.Danger,
                    fontWeight = FontWeight.Medium,
                    lineHeight = 23.sp
                )
            }
        }

        // Hero Safety Score & Accessibility Protection Status Card
        WarmCard {
            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.SpaceBetween,
                verticalAlignment = Alignment.CenterVertically
            ) {
                Column(
                    modifier = Modifier.weight(1f),
                    verticalArrangement = Arrangement.spacedBy(6.dp)
                ) {
                    val hasRiskState = highRiskCount > 0 || healthScore < 80
                    Text(
                        text = when {
                            highRiskCount > 0 -> "发现 $highRiskCount 个风险软件"
                            healthScore < 80 -> "手机存在风险，请点下方体检"
                            else -> "手机目前状态安全"
                        },
                        fontSize = 22.sp,
                        fontWeight = FontWeight.Bold,
                        color = if (hasRiskState) SgColors.Danger else SgColors.InkPrimary
                    )
                    Text(
                        text = statusBanner ?: if (accActive) {
                            "实时防弹窗与防误点保护已开启"
                        } else {
                            "建议下方一键开启实时防弹窗保护"
                        },
                        fontSize = 15.sp,
                        color = SgColors.InkSecondary,
                        lineHeight = 22.sp
                    )
                }
                Spacer(modifier = Modifier.width(12.dp))
                Column(
                    modifier = Modifier
                        .clip(RoundedCornerShape(18.dp))
                        .background(if (healthScore >= 80) SgColors.PineSoft else SgColors.DangerSoft)
                        .padding(horizontal = 18.dp, vertical = 12.dp),
                    horizontalAlignment = Alignment.CenterHorizontally
                ) {
                    Text(
                        text = "$healthScore",
                        fontSize = 34.sp,
                        fontWeight = FontWeight.ExtraBold,
                        color = if (healthScore >= 80) SgColors.Pine else SgColors.Danger
                    )
                    Text(
                        text = "安全分",
                        fontSize = 13.sp,
                        color = if (healthScore >= 80) SgColors.PineDark else SgColors.Danger
                    )
                }
            }

            Spacer(modifier = Modifier.height(14.dp))

            // Illiterate-friendly 1-tap Voice Readout Bar with Crisp Speaker Icon
            Surface(
                modifier = Modifier
                    .fillMaxWidth()
                    .clickable {
                        val summarySpeech = when {
                            highRiskCount > 0 -> "${guardianDisplayName}提醒您：手机目前发现 $highRiskCount 个风险软件，请不要乱点陌生弹窗，已经告诉家人了。"
                            healthScore < 80 -> "手机安全分 $healthScore 分，请点下面绿色大按钮做一次体检。"
                            !accActive -> "手机实时防护还没打开，请点橙色按钮开启守护。"
                            else -> "您的手机目前很安全，${guardianDisplayName}正在守护您，请放心使用。"
                        }
                        SpeechHelper.speak(context, summarySpeech, force = true)
                    },
                shape = RoundedCornerShape(14.dp),
                color = SgColors.SurfaceSoft,
                border = BorderStroke(1.dp, SgColors.Pine.copy(alpha = 0.25f))
            ) {
                Row(
                    modifier = Modifier.padding(horizontal = 14.dp, vertical = 11.dp),
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.Center
                ) {
                    Icon(
                        painter = painterResource(R.drawable.ic_volume_speaker),
                        contentDescription = "语音播报",
                        tint = SgColors.PineDark,
                        modifier = Modifier.size(22.dp)
                    )
                    Spacer(modifier = Modifier.width(8.dp))
                    Text(
                        text = "点我语音播报当前手机安全状态",
                        fontSize = 16.sp,
                        fontWeight = FontWeight.Bold,
                        color = SgColors.PineDark
                    )
                }
            }

            Spacer(modifier = Modifier.height(12.dp))

            // Accessibility Guard Status Banner + 1-Tap Go To Settings
            if (!accActive) {
                Surface(
                    shape = RoundedCornerShape(14.dp),
                    color = SgColors.AmberSoft,
                    border = BorderStroke(1.dp, SgColors.Amber.copy(alpha = 0.35f))
                ) {
                    Column(
                        modifier = Modifier
                            .fillMaxWidth()
                            .padding(14.dp),
                        verticalArrangement = Arrangement.spacedBy(10.dp)
                    ) {
                        Text(
                            text = "实时防弹窗保护尚未开启",
                            fontSize = 17.sp,
                            fontWeight = FontWeight.Bold,
                            color = SgColors.Amber
                        )
                        Text(
                            text = "开启「无障碍 · 银龄守护盾」后，已被家人拉黑的风险软件将自动拦住打不开，遇到骗人弹窗或乱跳设置页也会自动退回桌面并语音提醒。",
                            fontSize = 15.sp,
                            color = SgColors.InkPrimary,
                            lineHeight = 22.sp
                        )
                        Button(
                            modifier = Modifier.fillMaxWidth().height(52.dp),
                            shape = RoundedCornerShape(12.dp),
                            colors = ButtonDefaults.buttonColors(containerColor = SgColors.Amber),
                            onClick = {
                                try {
                                    context.startActivity(Intent(Settings.ACTION_ACCESSIBILITY_SETTINGS))
                                } catch (_: Exception) {
                                }
                            }
                        ) {
                            Text("去开启实时防护", fontSize = 18.sp, fontWeight = FontWeight.Bold, color = Color.White)
                        }
                    }
                }
            } else {
                Surface(
                    shape = RoundedCornerShape(14.dp),
                    color = SgColors.PineSoft
                ) {
                    Row(
                        modifier = Modifier
                            .fillMaxWidth()
                            .padding(horizontal = 14.dp, vertical = 12.dp),
                        verticalAlignment = Alignment.CenterVertically,
                        horizontalArrangement = Arrangement.SpaceBetween
                    ) {
                        Text(
                            text = "实时防弹窗与防误点保护中",
                            fontSize = 16.sp,
                            fontWeight = FontWeight.SemiBold,
                            color = SgColors.PineDark
                        )
                        StatusPill("运行正常", SgColors.Pine, SgColors.Card, dotColor = SgColors.Pine, fontSize = 12.sp)
                    }
                }
            }
        }

        // Giant Action Buttons (>= 66dp height, >= 20sp bold)
        Button(
            modifier = Modifier
                .fillMaxWidth()
                .height(68.dp),
            shape = RoundedCornerShape(18.dp),
            enabled = !scanning && !registering,
            colors = ButtonDefaults.buttonColors(containerColor = SgColors.Pine),
            onClick = { triggerFullScan() }
        ) {
            if (scanning) {
                CircularProgressIndicator(
                    modifier = Modifier.size(22.dp),
                    color = Color.White,
                    strokeWidth = 2.5.dp
                )
                Spacer(modifier = Modifier.width(12.dp))
                Text("正在全面体检中…", fontSize = 21.sp, fontWeight = FontWeight.Bold)
            } else {
                Text("一键全盘体检", fontSize = 22.sp, fontWeight = FontWeight.Bold)
            }
        }

        if (!isBound) {
            OutlinedButton(
                modifier = Modifier
                    .fillMaxWidth()
                    .height(64.dp),
                shape = RoundedCornerShape(18.dp),
                enabled = !bindLoading && !registering,
                border = BorderStroke(1.5.dp, SgColors.Pine),
                colors = ButtonDefaults.outlinedButtonColors(
                    containerColor = SgColors.Card,
                    contentColor = SgColors.PineDark
                ),
                onClick = { requestBindCode(forceRefresh = false) }
            ) {
                Text(
                    text = if (bindLoading) "正在获取亲情绑定码…" else "生成 6 位亲情绑定码（给子女绑定）",
                    fontSize = 19.sp,
                    fontWeight = FontWeight.Bold
                )
            }
        }

        // Clean 2-Tab Selector: 风险提醒 / 守护记录 (zero technical clutter for elders)
        Row(
            modifier = Modifier
                .fillMaxWidth()
                .clip(RoundedCornerShape(14.dp))
                .background(SgColors.SurfaceSoft)
                .padding(4.dp),
            horizontalArrangement = Arrangement.spacedBy(6.dp)
        ) {
            listOf("风险软件提醒 (${riskyApps.size})", "守护记录 (${guardRecords.size})").forEachIndexed { idx, label ->
                val selected = activeTab == idx
                Box(
                    modifier = Modifier
                        .weight(1f)
                        .height(48.dp)
                        .clip(RoundedCornerShape(11.dp))
                        .background(if (selected) SgColors.Card else Color.Transparent)
                        .clickable { activeTab = idx },
                    contentAlignment = Alignment.Center
                ) {
                    Text(
                        text = label,
                        fontSize = 16.sp,
                        fontWeight = if (selected) FontWeight.Bold else FontWeight.Medium,
                        color = if (selected) SgColors.InkPrimary else SgColors.InkSecondary
                    )
                }
            }
        }

        if (activeTab == 0) {
            if (scannedApps.isEmpty()) {
                WarmCard {
                    Text(
                        text = "点一下「一键全盘体检」",
                        fontSize = 19.sp,
                        fontWeight = FontWeight.Bold,
                        color = SgColors.InkPrimary
                    )
                    Spacer(modifier = Modifier.height(6.dp))
                    Text(
                        text = "帮您看看手机里有没有乱弹广告或骗人的软件，有危险会自动提醒您和家人。",
                        fontSize = 16.sp,
                        color = SgColors.InkSecondary,
                        lineHeight = 24.sp
                    )
                }
            } else if (riskyApps.isEmpty()) {
                WarmCard(containerColor = SgColors.PineSoft, borderColor = SgColors.Pine.copy(alpha = 0.35f)) {
                    Text(
                        text = "手机里的软件都很安全",
                        fontSize = 21.sp,
                        fontWeight = FontWeight.Bold,
                        color = SgColors.PineDark
                    )
                    Spacer(modifier = Modifier.height(6.dp))
                    Text(
                        text = "已帮您检查了全部 ${scannedApps.size} 个软件，没有发现风险，请放心使用。",
                        fontSize = 16.sp,
                        color = SgColors.InkPrimary,
                        lineHeight = 24.sp
                    )
                }
            } else {
                riskyApps.forEach { app ->
                    ElderAppAuditCard(
                        app = app,
                        onSpeak = {
                            SpeechHelper.speak(context, buildElderFriendlyAdvice(app), force = true)
                        },
                        onUninstall = {
                            try {
                                val intent = Intent(Intent.ACTION_DELETE, Uri.parse("package:${app.packageName}")).apply {
                                    addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
                                }
                                context.startActivity(intent)
                            } catch (_: Exception) {
                                try {
                                    val fallback = Intent(
                                        Settings.ACTION_APPLICATION_DETAILS_SETTINGS,
                                        Uri.parse("package:${app.packageName}")
                                    ).apply {
                                        addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
                                    }
                                    context.startActivity(fallback)
                                } catch (_: Exception) {
                                }
                            }
                        }
                    )
                }
                if (safeAppCount > 0) {
                    Text(
                        text = "其余 $safeAppCount 个常用软件已检查，全部正常",
                        fontSize = 14.sp,
                        color = SgColors.InkSecondary,
                        textAlign = TextAlign.Center,
                        modifier = Modifier.fillMaxWidth().padding(vertical = 4.dp)
                    )
                }
            }
        } else {
            if (guardRecords.isEmpty()) {
                WarmCard {
                    Text(
                        text = "暂无拦截记录，手机很清净",
                        fontSize = 19.sp,
                        fontWeight = FontWeight.Bold,
                        color = SgColors.InkPrimary
                    )
                    Spacer(modifier = Modifier.height(6.dp))
                    Text(
                        text = "开启实时防护后，所有被拦下的虚假弹窗、异常跳转和家人语音提醒都会记在这里。",
                        fontSize = 16.sp,
                        color = SgColors.InkSecondary,
                        lineHeight = 24.sp
                    )
                }
            } else {
                guardRecords.forEach { rec ->
                    WarmCard(
                        borderColor = if (rec.isFamilyVoice) SgColors.Pine else if (rec.riskLevel in setOf("CRITICAL", "HIGH")) SgColors.Danger else SgColors.Border
                    ) {
                        Row(
                            modifier = Modifier.fillMaxWidth(),
                            horizontalArrangement = Arrangement.SpaceBetween,
                            verticalAlignment = Alignment.CenterVertically
                        ) {
                            Text(
                                text = rec.title,
                                fontSize = 18.sp,
                                fontWeight = FontWeight.Bold,
                                color = SgColors.InkPrimary,
                                modifier = Modifier.weight(1f)
                            )
                            Text(rec.timeText, fontSize = 14.sp, color = SgColors.InkMuted)
                        }
                        Spacer(modifier = Modifier.height(8.dp))
                        Text(
                            text = rec.message,
                            fontSize = 16.sp,
                            color = SgColors.InkSecondary,
                            lineHeight = 24.sp
                        )
                    }
                }
            }
        }

        Spacer(modifier = Modifier.height(16.dp))
    }

    // Extra-Large 6-Digit Bind Code Modal with Live Countdown
    if (showBindCodeDialog) {
        val mm = bindRemainSec / 60
        val ss = bindRemainSec % 60
        val formatted = if (bindCode.length == 6) {
            "${bindCode.substring(0, 3)}  ${bindCode.substring(3, 6)}"
        } else {
            bindCode
        }

        AlertDialog(
            onDismissRequest = { showBindCodeDialog = false },
            containerColor = SgColors.Card,
            title = {
                Text(
                    "亲情绑定码",
                    fontSize = 22.sp,
                    fontWeight = FontWeight.Bold,
                    color = SgColors.InkPrimary
                )
            },
            text = {
                Column(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalAlignment = Alignment.CenterHorizontally,
                    verticalArrangement = Arrangement.spacedBy(14.dp)
                ) {
                    Text(
                        text = "请把下面 6 位数字告诉子女，在子女手机或网页端输入即可绑定守护",
                        fontSize = 16.sp,
                        color = SgColors.InkSecondary,
                        textAlign = TextAlign.Center,
                        lineHeight = 23.sp
                    )
                    Box(
                        modifier = Modifier
                            .fillMaxWidth()
                            .clip(RoundedCornerShape(18.dp))
                            .background(SgColors.Canvas)
                            .padding(vertical = 22.dp),
                        contentAlignment = Alignment.Center
                    ) {
                        Text(
                            text = formatted.ifBlank { "------" },
                            fontSize = 42.sp,
                            fontWeight = FontWeight.ExtraBold,
                            fontFamily = FontFamily.Monospace,
                            letterSpacing = 4.sp,
                            color = if (bindRemainSec > 0) SgColors.PineDark else SgColors.InkMuted
                        )
                    }
                    Text(
                        text = if (bindRemainSec > 0) {
                            "有效倒计时 %02d:%02d · 绑定一次后自动作废".format(mm, ss)
                        } else {
                            "绑定码已过期，请点击下方重新生成"
                        },
                        fontSize = 15.sp,
                        fontWeight = FontWeight.SemiBold,
                        color = if (bindRemainSec > 0) SgColors.Pine else SgColors.Danger
                    )
                    OutlinedButton(
                        modifier = Modifier.fillMaxWidth().height(50.dp),
                        enabled = !bindLoading,
                        onClick = { requestBindCode(forceRefresh = true) }
                    ) {
                        Text("重新生成新绑定码", fontSize = 17.sp, fontWeight = FontWeight.SemiBold)
                    }
                }
            },
            confirmButton = {
                Button(
                    colors = ButtonDefaults.buttonColors(containerColor = SgColors.Pine),
                    onClick = { showBindCodeDialog = false }
                ) {
                    Text("关闭", fontSize = 17.sp)
                }
            }
        )
    }

    // Elder Settings Dialog (Nickname, Voice toggle, Server URL, Mode Switch)
    if (showSettingsDialog) {
        var nameInput by remember { mutableStateOf(elderNameState) }
        AlertDialog(
            onDismissRequest = { showSettingsDialog = false },
            containerColor = SgColors.Card,
            title = { Text("长辈端设置", fontSize = 20.sp, fontWeight = FontWeight.Bold) },
            text = {
                Column(verticalArrangement = Arrangement.spacedBy(14.dp)) {
                    OutlinedTextField(
                        value = nameInput,
                        onValueChange = { nameInput = it },
                        singleLine = true,
                        label = { Text("长辈称呼（方便家人识别）") },
                        modifier = Modifier.fillMaxWidth()
                    )
                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        horizontalArrangement = Arrangement.SpaceBetween,
                        verticalAlignment = Alignment.CenterVertically
                    ) {
                        Text("高危与家人提醒自动语音播报", fontSize = 16.sp, color = SgColors.InkPrimary)
                        Switch(
                            checked = ttsEnabledState,
                            onCheckedChange = {
                                ttsEnabledState = it
                                prefs.ttsEnabled = it
                            }
                        )
                    }
                    OutlinedButton(
                        modifier = Modifier.fillMaxWidth(),
                        onClick = {
                            showSettingsDialog = false
                            requestBindCode(forceRefresh = false)
                        }
                    ) {
                        Text(
                            text = if (isBound) "添加其他家人绑定（获取绑定码）" else "生成 6 位亲情绑定码",
                            fontSize = 15.sp,
                            color = SgColors.PineDark
                        )
                    }
                    OutlinedButton(
                        modifier = Modifier.fillMaxWidth(),
                        onClick = {
                            showSettingsDialog = false
                            showServerDialog = true
                        }
                    ) {
                        Text("服务器地址：${prefs.serverUrl}", fontSize = 14.sp)
                    }
                    OutlinedButton(
                        modifier = Modifier.fillMaxWidth(),
                        colors = ButtonDefaults.outlinedButtonColors(contentColor = SgColors.Danger),
                        border = BorderStroke(1.dp, SgColors.Danger.copy(alpha = 0.4f)),
                        onClick = {
                            showSettingsDialog = false
                            onSwitchMode()
                        }
                    ) {
                        Text("切换为子女监护模式", fontSize = 16.sp)
                    }
                }
            },
            confirmButton = {
                Button(
                    colors = ButtonDefaults.buttonColors(containerColor = SgColors.Pine),
                    onClick = {
                        prefs.elderName = nameInput
                        elderNameState = prefs.elderName
                        showSettingsDialog = false
                    }
                ) {
                    Text("保存", fontSize = 16.sp)
                }
            },
            dismissButton = {
                TextButton(onClick = { showSettingsDialog = false }) {
                    Text("取消", color = SgColors.InkSecondary)
                }
            }
        )
    }

    if (showServerDialog) {
        ServerConfigDialog(
            onDismiss = { showServerDialog = false },
            onSaved = {
                // Re-register cleanly if switching to a new backend server
                prefs.clearElderCredentials()
                scope.launch { ensureRegistered() }
            }
        )
    }
}

private fun buildElderFriendlyAdvice(app: AppAuditDto): String {
    val name = app.appName.ifBlank { "这个软件" }
    val raw = app.elderSpeech.trim()
    val hasTechTerms = raw.contains("阶段一") || raw.contains("Token", ignoreCase = true) ||
        raw.contains("LLM", ignoreCase = true) || raw.contains("random_forest", ignoreCase = true) ||
        raw.contains("gbdt", ignoreCase = true)
    if (raw.isNotBlank() && !hasTechTerms) {
        return raw
    }
    return when {
        app.controlStatus == "BLOCKED" -> "家人已帮您禁止打开「$name」，请放心不用管它。"
        app.riskLevel in setOf("CRITICAL", "HIGH") ->
            "请注意！软件「$name」不太安全，可能会乱弹广告或骗您误点，建议不要继续使用，已自动告知您的家人。"
        else -> "软件「$name」使用时请多留心，不要随意点击里面的广告或领奖按钮。"
    }
}

@Composable
private fun ElderAppAuditCard(
    app: AppAuditDto,
    onSpeak: () -> Unit,
    onUninstall: () -> Unit
) {
    val isHighRisk = app.controlStatus == "BLOCKED" || app.riskLevel in setOf("CRITICAL", "HIGH")
    val plainAdvice = buildElderFriendlyAdvice(app)

    WarmCard(
        borderColor = if (isHighRisk) SgColors.Danger.copy(alpha = 0.55f) else SgColors.Amber.copy(alpha = 0.45f)
    ) {
        Row(
            modifier = Modifier.fillMaxWidth(),
            horizontalArrangement = Arrangement.SpaceBetween,
            verticalAlignment = Alignment.CenterVertically
        ) {
            Text(
                text = app.appName.ifBlank { "可疑软件" },
                fontSize = 22.sp,
                fontWeight = FontWeight.Bold,
                color = SgColors.InkPrimary,
                modifier = Modifier.weight(1f)
            )
            val badgeText = when {
                app.controlStatus == "BLOCKED" -> "已锁死打不开"
                app.riskLevel in setOf("CRITICAL", "HIGH") -> "有风险 · 别点"
                else -> "多留心"
            }
            StatusPill(
                text = badgeText,
                textColor = if (isHighRisk) SgColors.Danger else SgColors.Amber,
                bgColor = if (isHighRisk) SgColors.DangerSoft else SgColors.AmberSoft,
                fontSize = 14.sp
            )
        }

        Spacer(modifier = Modifier.height(10.dp))

        Text(
            text = plainAdvice,
            fontSize = 17.sp,
            color = SgColors.InkSecondary,
            lineHeight = 25.sp
        )

        Spacer(modifier = Modifier.height(14.dp))
        Row(
            modifier = Modifier.fillMaxWidth(),
            horizontalArrangement = Arrangement.spacedBy(10.dp)
        ) {
            OutlinedButton(
                modifier = Modifier.weight(1f).height(52.dp),
                shape = RoundedCornerShape(14.dp),
                border = BorderStroke(1.2.dp, SgColors.Pine),
                onClick = onSpeak
            ) {
                Icon(
                    painter = painterResource(R.drawable.ic_volume_speaker),
                    contentDescription = "语音读给我听",
                    tint = SgColors.PineDark,
                    modifier = Modifier.size(20.dp)
                )
                Spacer(modifier = Modifier.width(6.dp))
                Text("语音读给我听", fontSize = 17.sp, fontWeight = FontWeight.Bold, color = SgColors.PineDark)
            }
            if (isHighRisk) {
                Button(
                    modifier = Modifier.height(52.dp),
                    shape = RoundedCornerShape(14.dp),
                    colors = ButtonDefaults.buttonColors(containerColor = SgColors.Danger),
                    onClick = onUninstall
                ) {
                    Text("卸载", fontSize = 17.sp, fontWeight = FontWeight.Bold, color = Color.White)
                }
            }
        }
    }
}
