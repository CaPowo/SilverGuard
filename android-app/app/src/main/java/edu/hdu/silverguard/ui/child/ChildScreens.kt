package edu.hdu.silverguard.ui.child

import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.KeyboardOptions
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
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import edu.hdu.silverguard.SilverGuardApp
import edu.hdu.silverguard.data.RuntimeBus
import edu.hdu.silverguard.data.model.AppAuditDto
import edu.hdu.silverguard.data.model.DeviceOverviewData
import edu.hdu.silverguard.data.model.GuardianDeviceSummaryDto
import edu.hdu.silverguard.data.model.SecurityEventDto
import edu.hdu.silverguard.service.AvatarHelper
import edu.hdu.silverguard.service.ChildAlertForegroundService
import edu.hdu.silverguard.ui.components.*
import edu.hdu.silverguard.ui.theme.SgColors
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext

@Composable
fun ChildAuthScreen(
    onLoginSuccess: () -> Unit,
    onSwitchMode: () -> Unit
) {
    val context = LocalContext.current
    val prefs = SilverGuardApp.instance.prefs
    val api = SilverGuardApp.instance.api
    val scope = rememberCoroutineScope()

    var isRegister by remember { mutableStateOf(false) }
    var username by remember { mutableStateOf("") }
    var password by remember { mutableStateOf("") }
    var displayName by remember { mutableStateOf("") }
    var phone by remember { mutableStateOf("") }
    var loading by remember { mutableStateOf(false) }
    var errorMsg by remember { mutableStateOf<String?>(null) }
    var showServerDialog by remember { mutableStateOf(false) }
    var serverUrl by remember { mutableStateOf(prefs.serverUrl) }

    Column(
        modifier = Modifier
            .fillMaxSize()
            .background(SgColors.Canvas)
            .statusBarsPadding()
            .navigationBarsPadding()
            .verticalScroll(rememberScrollState())
            .padding(horizontal = 22.dp, vertical = 24.dp),
        verticalArrangement = Arrangement.spacedBy(18.dp)
    ) {
        Row(
            modifier = Modifier.fillMaxWidth(),
            horizontalArrangement = Arrangement.SpaceBetween,
            verticalAlignment = Alignment.CenterVertically
        ) {
            Text(
                text = "银龄守护盾 · 家人端",
                fontSize = 24.sp,
                fontWeight = FontWeight.Bold,
                color = SgColors.InkPrimary
            )
            TextButton(onClick = onSwitchMode) {
                Text("切换身份", color = SgColors.Pine, fontSize = 14.sp, fontWeight = FontWeight.SemiBold)
            }
        }

        WarmCard {
            // Mode Switch: Login / Register
            Row(
                modifier = Modifier
                    .fillMaxWidth()
                    .clip(RoundedCornerShape(12.dp))
                    .background(SgColors.SurfaceSoft)
                    .padding(4.dp),
                horizontalArrangement = Arrangement.spacedBy(4.dp)
            ) {
                listOf("账号登录" to false, "注册新账号" to true).forEach { (label, regFlag) ->
                    val selected = isRegister == regFlag
                    Box(
                        modifier = Modifier
                            .weight(1f)
                            .height(42.dp)
                            .clip(RoundedCornerShape(9.dp))
                            .background(if (selected) SgColors.Card else Color.Transparent)
                            .clickable {
                                isRegister = regFlag
                                errorMsg = null
                            },
                        contentAlignment = Alignment.Center
                    ) {
                        Text(
                            text = label,
                            fontSize = 15.sp,
                            fontWeight = if (selected) FontWeight.Bold else FontWeight.Medium,
                            color = if (selected) SgColors.InkPrimary else SgColors.InkSecondary
                        )
                    }
                }
            }

            Spacer(modifier = Modifier.height(16.dp))

            OutlinedTextField(
                value = username,
                onValueChange = { username = it },
                singleLine = true,
                label = { Text("用户名") },
                placeholder = { Text("请输入登录账号") },
                modifier = Modifier.fillMaxWidth()
            )
            Spacer(modifier = Modifier.height(12.dp))
            OutlinedTextField(
                value = password,
                onValueChange = { password = it },
                singleLine = true,
                label = { Text("密码") },
                visualTransformation = PasswordVisualTransformation(),
                modifier = Modifier.fillMaxWidth()
            )

            if (isRegister) {
                Spacer(modifier = Modifier.height(12.dp))
                OutlinedTextField(
                    value = displayName,
                    onValueChange = { displayName = it },
                    singleLine = true,
                    label = { Text("您的称呼") },
                    placeholder = { Text("例如：张小明") },
                    modifier = Modifier.fillMaxWidth()
                )
                Spacer(modifier = Modifier.height(12.dp))
                OutlinedTextField(
                    value = phone,
                    onValueChange = { phone = it },
                    singleLine = true,
                    label = { Text("手机号（可选）") },
                    keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Phone),
                    modifier = Modifier.fillMaxWidth()
                )
            }

            if (!errorMsg.isNullOrBlank()) {
                Spacer(modifier = Modifier.height(12.dp))
                Text(errorMsg!!, color = SgColors.Danger, fontSize = 14.sp)
            }

            Spacer(modifier = Modifier.height(18.dp))

            Button(
                modifier = Modifier.fillMaxWidth().height(52.dp),
                shape = RoundedCornerShape(14.dp),
                enabled = !loading,
                colors = ButtonDefaults.buttonColors(containerColor = SgColors.Pine),
                onClick = {
                    if (username.isBlank() || password.isBlank()) {
                        errorMsg = "请输入用户名和密码"
                        return@Button
                    }
                    if (isRegister && displayName.isBlank()) {
                        errorMsg = "请填写您的称呼"
                        return@Button
                    }
                    loading = true
                    errorMsg = null
                    scope.launch {
                        try {
                            val auth = if (isRegister) {
                                api.registerUser(username, password, displayName, phone)
                            } else {
                                api.login(username, password)
                            }
                            prefs.saveChildSession(
                                access = auth.accessToken,
                                refresh = auth.refreshToken,
                                uid = auth.user.id,
                                uname = auth.user.username,
                                dname = auth.user.displayName,
                                roleStr = auth.user.role
                            )
                            ChildAlertForegroundService.start(context)
                            onLoginSuccess()
                        } catch (e: Exception) {
                            errorMsg = e.message ?: "登录失败，请核对账号或服务器地址"
                        } finally {
                            loading = false
                        }
                    }
                }
            ) {
                Text(
                    text = if (loading) "请稍候…" else if (isRegister) "注册并进入守护台" else "登录家庭守护台",
                    fontSize = 16.sp,
                    fontWeight = FontWeight.Bold
                )
            }

            if (!isRegister) {
                Spacer(modifier = Modifier.height(10.dp))
                TextButton(
                    modifier = Modifier.fillMaxWidth(),
                    onClick = {
                        username = "demo_child_a"
                        password = "DemoPass123"
                    }
                ) {
                    Text("填入示范家庭账号（demo_child_a）", color = SgColors.InkSecondary, fontSize = 13.sp)
                }
            }
        }

        // Server config link
        Surface(
            modifier = Modifier
                .fillMaxWidth()
                .clickable { showServerDialog = true },
            shape = RoundedCornerShape(14.dp),
            color = SgColors.SurfaceSoft
        ) {
            Row(
                modifier = Modifier.padding(horizontal = 16.dp, vertical = 12.dp),
                horizontalArrangement = Arrangement.SpaceBetween,
                verticalAlignment = Alignment.CenterVertically
            ) {
                Text("服务器：$serverUrl", fontSize = 13.sp, color = SgColors.InkSecondary, modifier = Modifier.weight(1f))
                Text("修改", fontSize = 13.sp, color = SgColors.Pine, fontWeight = FontWeight.SemiBold)
            }
        }
    }

    if (showServerDialog) {
        ServerConfigDialog(
            onDismiss = { showServerDialog = false },
            onSaved = { serverUrl = it }
        )
    }
}

@Composable
fun ChildHomeScreen(
    onLoggedOut: () -> Unit,
    onSwitchMode: () -> Unit
) {
    val context = LocalContext.current
    val prefs = SilverGuardApp.instance.prefs
    val api = SilverGuardApp.instance.api
    val scope = rememberCoroutineScope()

    val wsConnected by RuntimeBus.childWsConnected.collectAsState()

    var devices by remember { mutableStateOf<List<GuardianDeviceSummaryDto>>(emptyList()) }
    var selectedDeviceId by remember { mutableStateOf(prefs.selectedChildDeviceId) }
    var overview by remember { mutableStateOf<DeviceOverviewData?>(null) }
    var loading by remember { mutableStateOf(true) }
    var actionFeedback by remember { mutableStateOf<String?>(null) }
    var errorMsg by remember { mutableStateOf<String?>(null) }

    var activeTab by remember { mutableIntStateOf(0) } // 0=概览, 1=应用体检, 2=亲情守护
    var showBindDialog by remember { mutableStateOf(false) }
    var showServerDialog by remember { mutableStateOf(false) }
    var selectedAppDetail by remember { mutableStateOf<AppAuditDto?>(null) }
    var onlyRiskApps by remember { mutableStateOf(false) }
    var myAvatarData by remember { mutableStateOf(prefs.childAvatarData) }
    var uploadingAvatar by remember { mutableStateOf(false) }

    val avatarPicker = rememberLauncherForActivityResult(ActivityResultContracts.GetContent()) { uri ->
        if (uri != null) {
            scope.launch {
                uploadingAvatar = true
                errorMsg = null
                try {
                    val encoded = withContext(Dispatchers.IO) {
                        AvatarHelper.encodeUriToAvatarDataUri(context, uri)
                    }
                    if (encoded.isNullOrBlank()) {
                        errorMsg = "无法读取所选照片，请换一张图片"
                    } else {
                        val updated = api.updateMyAvatar(encoded)
                        myAvatarData = updated.user.avatarData
                        prefs.childAvatarData = myAvatarData
                        actionFeedback = "亲情头像已同步至长辈端，弹窗拦截将显示您的照片"
                    }
                } catch (e: Exception) {
                    errorMsg = e.message ?: "上传头像失败"
                } finally {
                    uploadingAvatar = false
                }
            }
        }
    }
    val myAvatarBitmap = remember(myAvatarData, prefs.displayName) {
        AvatarHelper.decodeCircularBitmap(myAvatarData, 96)
            ?: AvatarHelper.createFallbackPortraitBitmap(prefs.displayName.ifBlank { prefs.username }, 96)
    }

    suspend fun loadOverview(deviceId: String) {
        try {
            overview = api.fetchDeviceOverview(deviceId)
        } catch (e: Exception) {
            errorMsg = e.message
        }
    }

    suspend fun loadAll(silent: Boolean = false) {
        if (!silent) loading = true
        errorMsg = null
        try {
            val res = api.fetchGuardianDevices()
            devices = res.items
            val targetId = when {
                selectedDeviceId != null && devices.any { it.deviceId == selectedDeviceId } -> selectedDeviceId
                devices.isNotEmpty() -> devices.first().deviceId
                else -> null
            }
            selectedDeviceId = targetId
            prefs.selectedChildDeviceId = targetId
            if (targetId != null) {
                loadOverview(targetId)
            } else {
                overview = null
            }
        } catch (e: Exception) {
            errorMsg = e.message ?: "加载设备列表失败"
        } finally {
            loading = false
        }
    }

    LaunchedEffect(Unit) {
        ChildAlertForegroundService.start(context)
        loadAll()
        try {
            val me = api.getMe()
            myAvatarData = me.user.avatarData
            prefs.childAvatarData = me.user.avatarData
        } catch (_: Exception) {
        }
    }

    // Live WebSocket auto-refresh whenever bound elder triggers event / finishes scan / changes online state
    LaunchedEffect(Unit) {
        RuntimeBus.childRefreshSignals.collect {
            loadAll(silent = true)
        }
    }

    val currentDeviceSummary = devices.firstOrNull { it.deviceId == selectedDeviceId }

    Scaffold(
        containerColor = SgColors.Canvas,
        bottomBar = {
            NavigationBar(
                containerColor = SgColors.Card,
                tonalElevation = 0.dp
            ) {
                val tabs = listOf("守护概览", "应用体检", "亲情守护")
                tabs.forEachIndexed { idx, label ->
                    val selected = activeTab == idx
                    NavigationBarItem(
                        selected = selected,
                        onClick = { activeTab = idx },
                        icon = {
                            Box(
                                modifier = Modifier
                                    .size(if (selected) 10.dp else 7.dp)
                                    .clip(CircleShape)
                                    .background(if (selected) SgColors.Pine else SgColors.Border)
                            )
                        },
                        label = {
                            Text(
                                text = label,
                                fontSize = 13.sp,
                                fontWeight = if (selected) FontWeight.Bold else FontWeight.Medium
                            )
                        },
                        colors = NavigationBarItemDefaults.colors(
                            selectedTextColor = SgColors.Pine,
                            unselectedTextColor = SgColors.InkSecondary,
                            indicatorColor = SgColors.PineSoft
                        )
                    )
                }
            }
        }
    ) { innerPadding ->
        Column(
            modifier = Modifier
                .fillMaxSize()
                .padding(innerPadding)
                .statusBarsPadding()
                .verticalScroll(rememberScrollState())
                .padding(horizontal = 16.dp, vertical = 14.dp),
            verticalArrangement = Arrangement.spacedBy(14.dp)
        ) {
            // Top Bar
            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.SpaceBetween,
                verticalAlignment = Alignment.CenterVertically
            ) {
                Row(
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.spacedBy(10.dp)
                ) {
                    Box(
                        modifier = Modifier
                            .size(44.dp)
                            .clip(CircleShape)
                            .clickable(enabled = !uploadingAvatar) { avatarPicker.launch("image/*") }
                    ) {
                        Image(
                            bitmap = myAvatarBitmap.asImageBitmap(),
                            contentDescription = "点击更换亲情头像",
                            contentScale = ContentScale.Crop,
                            modifier = Modifier.fillMaxSize()
                        )
                    }
                    Column {
                        Text(
                            text = "家庭守护台",
                            fontSize = 22.sp,
                            fontWeight = FontWeight.Bold,
                            color = SgColors.InkPrimary
                        )
                        Row(
                            horizontalArrangement = Arrangement.spacedBy(8.dp),
                            verticalAlignment = Alignment.CenterVertically
                        ) {
                            Text(
                                text = if (uploadingAvatar) "正在同步头像…" else "${prefs.displayName.ifBlank { prefs.username }} · 点头像可换照",
                                fontSize = 12.sp,
                                color = SgColors.InkSecondary
                            )
                            StatusPill(
                                text = if (wsConnected) "在线" else "重连中",
                                textColor = if (wsConnected) SgColors.Pine else SgColors.Amber,
                                bgColor = if (wsConnected) SgColors.PineSoft else SgColors.AmberSoft,
                                dotColor = if (wsConnected) SgColors.Pine else SgColors.Amber,
                                fontSize = 11.sp
                            )
                        }
                    }
                }
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    OutlinedButton(
                        onClick = { scope.launch { loadAll() } },
                        contentPadding = PaddingValues(horizontal = 12.dp, vertical = 6.dp),
                        shape = RoundedCornerShape(12.dp),
                        border = BorderStroke(1.dp, SgColors.Border)
                    ) {
                        Text("刷新", fontSize = 13.sp, color = SgColors.InkPrimary)
                    }
                    Button(
                        onClick = { showBindDialog = true },
                        contentPadding = PaddingValues(horizontal = 12.dp, vertical = 6.dp),
                        shape = RoundedCornerShape(12.dp),
                        colors = ButtonDefaults.buttonColors(containerColor = SgColors.Pine)
                    ) {
                        Text("+ 绑定家人", fontSize = 13.sp, fontWeight = FontWeight.SemiBold)
                    }
                }
            }

            // Multi-Device Switcher Strip
            if (devices.isNotEmpty()) {
                Row(
                    modifier = Modifier
                        .fillMaxWidth()
                        .horizontalScroll(rememberScrollState()),
                    horizontalArrangement = Arrangement.spacedBy(8.dp)
                ) {
                    devices.forEach { dev ->
                        val isSel = dev.deviceId == selectedDeviceId
                        Surface(
                            modifier = Modifier.clickable {
                                selectedDeviceId = dev.deviceId
                                prefs.selectedChildDeviceId = dev.deviceId
                                scope.launch { loadOverview(dev.deviceId) }
                            },
                            shape = RoundedCornerShape(14.dp),
                            color = if (isSel) SgColors.Pine else SgColors.Card,
                            border = BorderStroke(1.dp, if (isSel) SgColors.Pine else SgColors.Border)
                        ) {
                            Row(
                                modifier = Modifier.padding(horizontal = 14.dp, vertical = 9.dp),
                                verticalAlignment = Alignment.CenterVertically,
                                horizontalArrangement = Arrangement.spacedBy(7.dp)
                            ) {
                                Box(
                                    modifier = Modifier
                                        .size(8.dp)
                                        .clip(CircleShape)
                                        .background(
                                            when {
                                                dev.elderOnline && isSel -> Color(0xFF86EFAC)
                                                dev.elderOnline -> SgColors.Pine
                                                else -> SgColors.InkMuted
                                            }
                                        )
                                )
                                Text(
                                    text = dev.relationLabel.ifBlank { dev.elderName },
                                    color = if (isSel) Color.White else SgColors.InkPrimary,
                                    fontSize = 14.sp,
                                    fontWeight = FontWeight.SemiBold
                                )
                            }
                        }
                    }
                }
            }

            if (!actionFeedback.isNullOrBlank()) {
                Surface(
                    shape = RoundedCornerShape(12.dp),
                    color = SgColors.PineSoft,
                    border = BorderStroke(1.dp, SgColors.Pine.copy(alpha = 0.35f))
                ) {
                    Row(
                        modifier = Modifier
                            .fillMaxWidth()
                            .padding(horizontal = 14.dp, vertical = 10.dp),
                        horizontalArrangement = Arrangement.SpaceBetween,
                        verticalAlignment = Alignment.CenterVertically
                    ) {
                        Text(actionFeedback!!, color = SgColors.PineDark, fontSize = 13.sp, modifier = Modifier.weight(1f))
                        Text(
                            "关闭",
                            color = SgColors.Pine,
                            fontSize = 13.sp,
                            fontWeight = FontWeight.SemiBold,
                            modifier = Modifier.clickable { actionFeedback = null }
                        )
                    }
                }
            }

            if (!errorMsg.isNullOrBlank()) {
                WarmCard(containerColor = SgColors.DangerSoft, borderColor = SgColors.Danger) {
                    Text(errorMsg!!, color = SgColors.Danger, fontSize = 14.sp)
                }
            }

            // Empty State if no elder device bound yet
            if (!loading && devices.isEmpty()) {
                WarmCard {
                    Text(
                        text = "尚未绑定长辈手机",
                        fontSize = 20.sp,
                        fontWeight = FontWeight.Bold,
                        color = SgColors.InkPrimary
                    )
                    Spacer(modifier = Modifier.height(8.dp))
                    Text(
                        text = "请先在长辈手机上打开「银龄守护盾 → 长辈守护模式」，点击「生成 6 位亲情绑定码」，再回到这里输入即可开始远程守护。",
                        fontSize = 14.sp,
                        color = SgColors.InkSecondary,
                        lineHeight = 21.sp
                    )
                    Spacer(modifier = Modifier.height(16.dp))
                    Button(
                        modifier = Modifier.fillMaxWidth().height(48.dp),
                        colors = ButtonDefaults.buttonColors(containerColor = SgColors.Pine),
                        onClick = { showBindDialog = true }
                    ) {
                        Text("立即输入 6 位绑定码", fontSize = 16.sp, fontWeight = FontWeight.Bold)
                    }
                }
            } else if (loading && overview == null) {
                Box(
                    modifier = Modifier.fillMaxWidth().padding(vertical = 48.dp),
                    contentAlignment = Alignment.Center
                ) {
                    CircularProgressIndicator(color = SgColors.Pine)
                }
            } else if (overview != null && currentDeviceSummary != null) {
                val ov = overview!!
                when (activeTab) {
                    0 -> ChildOverviewTab(
                        summary = currentDeviceSummary,
                        overview = ov,
                        onRemoteScan = {
                            scope.launch {
                                try {
                                    val r = api.dispatchCommand(currentDeviceSummary.deviceId, "TRIGGER_SCAN")
                                    actionFeedback = if (r.deliveredLive) "已实时通知长辈手机开始体检" else "已下发远程体检指令，长辈手机上线后自动执行"
                                } catch (e: Exception) {
                                    errorMsg = e.message
                                }
                            }
                        },
                        onHandleEvent = { ev ->
                            scope.launch {
                                try {
                                    api.markEventHandled(ev.id)
                                    actionFeedback = "已标记为已处理"
                                    loadOverview(currentDeviceSummary.deviceId)
                                } catch (e: Exception) {
                                    errorMsg = e.message
                                }
                            }
                        }
                    )
                    1 -> ChildAppsTab(
                        apps = ov.apps,
                        onlyRisk = onlyRiskApps,
                        onToggleOnlyRisk = { onlyRiskApps = it },
                        onSelectApp = { selectedAppDetail = it }
                    )
                    2 -> ChildCareTab(
                        summary = currentDeviceSummary,
                        onSendVoice = { text ->
                            scope.launch {
                                try {
                                    val r = api.dispatchCommand(
                                        deviceId = currentDeviceSummary.deviceId,
                                        commandType = "VOICE_WARN",
                                        message = text
                                    )
                                    actionFeedback = if (r.deliveredLive) {
                                        "大字语音劝阻已实时送达长辈手机！"
                                    } else {
                                        "劝阻提醒已暂存，长辈手机恢复在线后将立即播报"
                                    }
                                } catch (e: Exception) {
                                    errorMsg = e.message
                                }
                            }
                        },
                        onRenameLabel = { newLabel ->
                            scope.launch {
                                try {
                                    api.updateBindingLabel(currentDeviceSummary.deviceId, newLabel)
                                    actionFeedback = "已修改设备称呼为「$newLabel」"
                                    loadAll(silent = true)
                                } catch (e: Exception) {
                                    errorMsg = e.message
                                }
                            }
                        },
                        onUnbind = {
                            scope.launch {
                                try {
                                    api.unbindDevice(currentDeviceSummary.deviceId)
                                    actionFeedback = "已解除该设备绑定"
                                    selectedDeviceId = null
                                    loadAll()
                                } catch (e: Exception) {
                                    errorMsg = e.message
                                }
                            }
                        },
                        onOpenServer = { showServerDialog = true },
                        onSwitchMode = onSwitchMode,
                        onLogout = {
                            scope.launch {
                                ChildAlertForegroundService.stop(context)
                                api.logout()
                                onLoggedOut()
                            }
                        }
                    )
                }
            }

            Spacer(modifier = Modifier.height(12.dp))
        }
    }

    // Bind Elder Device Dialog
    if (showBindDialog) {
        BindElderModal(
            onDismiss = { showBindDialog = false },
            onSubmit = { code, label, onResult ->
                scope.launch {
                    try {
                        val res = api.bindDevice(code, label)
                        selectedDeviceId = res.binding.deviceId
                        prefs.selectedChildDeviceId = res.binding.deviceId
                        actionFeedback = "已成功绑定「${res.binding.relationLabel}」"
                        onResult(null)
                        showBindDialog = false
                        loadAll()
                    } catch (e: Exception) {
                        onResult(e.message ?: "绑定失败，请核对 6 位绑定码是否过期")
                    }
                }
            }
        )
    }

    // App Detail & Remote Block/Trust Modal
    val appDetail = selectedAppDetail
    if (appDetail != null && currentDeviceSummary != null) {
        AlertDialog(
            onDismissRequest = { selectedAppDetail = null },
            containerColor = SgColors.Card,
            title = {
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.SpaceBetween,
                    verticalAlignment = Alignment.CenterVertically
                ) {
                    Text(
                        text = appDetail.appName.ifBlank { appDetail.packageName },
                        fontSize = 18.sp,
                        fontWeight = FontWeight.Bold,
                        modifier = Modifier.weight(1f)
                    )
                    RiskBadge(appDetail.riskLevel, appDetail.controlStatus)
                }
            },
            text = {
                Column(
                    modifier = Modifier.verticalScroll(rememberScrollState()),
                    verticalArrangement = Arrangement.spacedBy(10.dp)
                ) {
                    Text(
                        text = "${appDetail.packageName} · ${if (appDetail.isSideloaded) "非官方商店安装" else "官方商店安装"}",
                        fontSize = 12.sp,
                        color = SgColors.InkMuted
                    )
                    if (appDetail.highRiskPerms.isNotEmpty()) {
                        Text(
                            text = "涉及敏感权限：${appDetail.highRiskPerms.joinToString("、")}",
                            fontSize = 13.sp,
                            color = SgColors.Danger,
                            lineHeight = 19.sp
                        )
                    }
                    if (appDetail.summary.isNotBlank()) {
                        val cleanSummary = if (
                            appDetail.summary.contains("阶段一") ||
                            appDetail.summary.contains("Token", ignoreCase = true) ||
                            appDetail.summary.contains("LLM", ignoreCase = true)
                        ) {
                            when (appDetail.riskLevel.uppercase()) {
                                "CRITICAL", "HIGH" -> "检测到明显高风险越权或诱导行为，建议尽快协助长辈清理。"
                                "MEDIUM" -> "申请了部分敏感权限，建议留意使用情况。"
                                else -> "检测正常，未发现明显风险。"
                            }
                        } else {
                            appDetail.summary
                        }
                        Text(
                            text = cleanSummary,
                            fontSize = 14.sp,
                            fontWeight = FontWeight.SemiBold,
                            color = SgColors.InkPrimary
                        )
                    }
                    if (appDetail.childAdvice.isNotBlank()) {
                        Surface(
                            shape = RoundedCornerShape(12.dp),
                            color = SgColors.SurfaceSoft
                        ) {
                            Text(
                                text = "处置建议：${appDetail.childAdvice}",
                                fontSize = 13.sp,
                                color = SgColors.InkPrimary,
                                lineHeight = 19.sp,
                                modifier = Modifier.padding(12.dp)
                            )
                        }
                    }
                }
            },
            confirmButton = {
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    if (appDetail.controlStatus != "TRUSTED") {
                        OutlinedButton(
                            onClick = {
                                scope.launch {
                                    try {
                                        api.dispatchCommand(
                                            deviceId = currentDeviceSummary.deviceId,
                                            commandType = "TRUST_APP",
                                            targetPackage = appDetail.packageName,
                                            targetAppName = appDetail.appName
                                        )
                                        actionFeedback = "已将《${appDetail.appName}》设为信任"
                                        selectedAppDetail = null
                                        loadOverview(currentDeviceSummary.deviceId)
                                    } catch (e: Exception) {
                                        errorMsg = e.message
                                    }
                                }
                            }
                        ) {
                            Text("设为信任", color = SgColors.Pine)
                        }
                    }
                    if (appDetail.controlStatus != "BLOCKED") {
                        Button(
                            colors = ButtonDefaults.buttonColors(containerColor = SgColors.Danger),
                            onClick = {
                                scope.launch {
                                    try {
                                        api.dispatchCommand(
                                            deviceId = currentDeviceSummary.deviceId,
                                            commandType = "BLOCK_APP",
                                            targetPackage = appDetail.packageName,
                                            targetAppName = appDetail.appName
                                        )
                                        actionFeedback = "已远程拉黑《${appDetail.appName}》，长辈再打开将自动关闭"
                                        selectedAppDetail = null
                                        loadOverview(currentDeviceSummary.deviceId)
                                    } catch (e: Exception) {
                                        errorMsg = e.message
                                    }
                                }
                            }
                        ) {
                            Text("远程拉黑")
                        }
                    }
                }
            },
            dismissButton = {
                TextButton(onClick = { selectedAppDetail = null }) {
                    Text("关闭", color = SgColors.InkSecondary)
                }
            }
        )
    }

    if (showServerDialog) {
        ServerConfigDialog(
            onDismiss = { showServerDialog = false },
            onSaved = { scope.launch { loadAll() } }
        )
    }
}

@Composable
private fun ChildOverviewTab(
    summary: GuardianDeviceSummaryDto,
    overview: DeviceOverviewData,
    onRemoteScan: () -> Unit,
    onHandleEvent: (SecurityEventDto) -> Unit
) {
    val dev = overview.device
    val stats = overview.stats

    // Unified Calm Hero Card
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
                Text(
                    text = summary.relationLabel.ifBlank { dev.elderName },
                    fontSize = 20.sp,
                    fontWeight = FontWeight.Bold,
                    color = SgColors.InkPrimary
                )
                Text(
                    text = "${dev.deviceModel.ifBlank { "Android 手机" }} · ${dev.osVersion}",
                    fontSize = 13.sp,
                    color = SgColors.InkSecondary
                )
                Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                    StatusPill(
                        text = if (dev.online) "设备在线" else "当前离线",
                        textColor = if (dev.online) SgColors.Pine else SgColors.InkSecondary,
                        bgColor = if (dev.online) SgColors.PineSoft else SgColors.SurfaceSoft,
                        dotColor = if (dev.online) SgColors.Pine else SgColors.InkMuted,
                        fontSize = 12.sp
                    )
                    StatusPill(
                        text = if (dev.guardEnabled) "防弹窗守护中" else "未开实时防护",
                        textColor = if (dev.guardEnabled) SgColors.Pine else SgColors.Amber,
                        bgColor = if (dev.guardEnabled) SgColors.PineSoft else SgColors.AmberSoft,
                        fontSize = 12.sp
                    )
                }
            }
            Column(
                modifier = Modifier
                    .clip(RoundedCornerShape(16.dp))
                    .background(if (dev.healthScore >= 80) SgColors.PineSoft else SgColors.DangerSoft)
                    .padding(horizontal = 16.dp, vertical = 10.dp),
                horizontalAlignment = Alignment.CenterHorizontally
            ) {
                Text(
                    text = "${dev.healthScore}",
                    fontSize = 30.sp,
                    fontWeight = FontWeight.ExtraBold,
                    color = if (dev.healthScore >= 80) SgColors.Pine else SgColors.Danger
                )
                Text("安全分", fontSize = 12.sp, color = SgColors.InkSecondary)
            }
        }

        Spacer(modifier = Modifier.height(14.dp))
        HorizontalDivider(color = SgColors.Border)
        Spacer(modifier = Modifier.height(12.dp))

        Row(
            modifier = Modifier.fillMaxWidth(),
            horizontalArrangement = Arrangement.SpaceAround
        ) {
            StatMini("已体检应用", "${stats.totalApps}", SgColors.InkPrimary)
            StatMini(
                "高风险应用",
                "${stats.highRiskCount}",
                if (stats.highRiskCount > 0) SgColors.Danger else SgColors.Pine
            )
            StatMini(
                "24h 拦截",
                "${stats.todayEventCount}",
                if (stats.todayEventCount > 0) SgColors.Danger else SgColors.InkPrimary
            )
            StatMini("已拉黑", "${stats.blockedCount}", SgColors.InkPrimary)
        }

        Spacer(modifier = Modifier.height(14.dp))
        OutlinedButton(
            modifier = Modifier.fillMaxWidth().height(46.dp),
            shape = RoundedCornerShape(12.dp),
            border = BorderStroke(1.dp, SgColors.Pine),
            onClick = onRemoteScan
        ) {
            Text("远程通知长辈手机重新体检", fontSize = 15.sp, fontWeight = FontWeight.SemiBold, color = SgColors.PineDark)
        }
    }

    // Recent Security Alerts
    Text(
        text = "近期异常拦截记录 (${overview.events.size})",
        fontSize = 15.sp,
        fontWeight = FontWeight.Bold,
        color = SgColors.InkPrimary
    )

    if (overview.events.isEmpty()) {
        WarmCard {
            Text("近期未发生异常弹窗或诱导跳转拦截，状态良好。", fontSize = 14.sp, color = SgColors.InkSecondary)
        }
    } else {
        overview.events.take(15).forEach { ev ->
            WarmCard(
                borderColor = if (!ev.handled && ev.riskLevel in setOf("CRITICAL", "HIGH")) SgColors.Danger.copy(alpha = 0.45f) else SgColors.Border
            ) {
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.SpaceBetween,
                    verticalAlignment = Alignment.CenterVertically
                ) {
                    Text(
                        text = "${formatEventTypePlain(ev.eventType)} · ${ev.appName.ifBlank { ev.packageName }}",
                        fontSize = 15.sp,
                        fontWeight = FontWeight.Bold,
                        color = SgColors.InkPrimary,
                        modifier = Modifier.weight(1f)
                    )
                    RiskBadge(ev.riskLevel, fontSize = 12.sp)
                }
                Spacer(modifier = Modifier.height(6.dp))
                Text(
                    text = ev.aiAnalysis?.takeIf { it.isNotBlank() } ?: ev.evidenceText.orEmpty().ifBlank { "已自动拦截风险页面" },
                    fontSize = 14.sp,
                    color = SgColors.InkSecondary,
                    lineHeight = 20.sp
                )
                Spacer(modifier = Modifier.height(10.dp))
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.SpaceBetween,
                    verticalAlignment = Alignment.CenterVertically
                ) {
                    Text(formatShortTime(ev.createdAt), fontSize = 12.sp, color = SgColors.InkMuted)
                    if (ev.handled) {
                        Text("已处理", fontSize = 13.sp, color = SgColors.Pine, fontWeight = FontWeight.SemiBold)
                    } else {
                        OutlinedButton(
                            onClick = { onHandleEvent(ev) },
                            contentPadding = PaddingValues(horizontal = 12.dp, vertical = 4.dp),
                            shape = RoundedCornerShape(10.dp)
                        ) {
                            Text("标记已处理", fontSize = 13.sp, color = SgColors.Pine)
                        }
                    }
                }
            }
        }
    }
}

@Composable
private fun StatMini(label: String, value: String, valueColor: Color) {
    Column(horizontalAlignment = Alignment.CenterHorizontally) {
        Text(value, fontSize = 20.sp, fontWeight = FontWeight.Bold, color = valueColor)
        Text(label, fontSize = 12.sp, color = SgColors.InkSecondary)
    }
}

@Composable
private fun ChildAppsTab(
    apps: List<AppAuditDto>,
    onlyRisk: Boolean,
    onToggleOnlyRisk: (Boolean) -> Unit,
    onSelectApp: (AppAuditDto) -> Unit
) {
    val shown = if (onlyRisk) {
        apps.filter { it.riskLevel in setOf("CRITICAL", "HIGH", "MEDIUM") }
    } else {
        apps
    }

    Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
        FilterChip(
            selected = !onlyRisk,
            onClick = { onToggleOnlyRisk(false) },
            label = { Text("全部应用 (${apps.size})") }
        )
        FilterChip(
            selected = onlyRisk,
            onClick = { onToggleOnlyRisk(true) },
            label = { Text("仅看风险 (${apps.count { it.riskLevel in setOf("CRITICAL", "HIGH", "MEDIUM") }})") }
        )
    }

    if (shown.isEmpty()) {
        WarmCard {
            Text(
                text = if (onlyRisk) "太好了，未发现风险应用。" else "长辈手机尚未上传应用体检数据，可在「守护概览」发起一次远程体检。",
                fontSize = 14.sp,
                color = SgColors.InkSecondary
            )
        }
    } else {
        shown.forEach { app ->
            val isRisk = app.riskLevel in setOf("CRITICAL", "HIGH") && app.controlStatus != "TRUSTED"
            WarmCard(
                modifier = Modifier.clickable { onSelectApp(app) },
                borderColor = if (isRisk) SgColors.Danger.copy(alpha = 0.45f) else SgColors.Border
            ) {
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.SpaceBetween,
                    verticalAlignment = Alignment.CenterVertically
                ) {
                    Column(modifier = Modifier.weight(1f)) {
                        Text(
                            text = app.appName.ifBlank { app.packageName },
                            fontSize = 16.sp,
                            fontWeight = FontWeight.Bold,
                            color = SgColors.InkPrimary
                        )
                        Text(
                            text = if (app.isSideloaded) "非官方渠道安装" else "常规渠道安装",
                            fontSize = 12.sp,
                            color = if (app.isSideloaded) SgColors.Amber else SgColors.InkMuted
                        )
                    }
                    RiskBadge(app.riskLevel, app.controlStatus)
                }
                if (app.highRiskPerms.isNotEmpty() && isRisk) {
                    Spacer(modifier = Modifier.height(6.dp))
                    Text(
                        text = "敏感权限：${app.highRiskPerms.take(4).joinToString("、")}",
                        fontSize = 13.sp,
                        color = SgColors.Danger
                    )
                }
                Spacer(modifier = Modifier.height(6.dp))
                Text(
                    text = "点击查看风险说明与远程拉黑/信任操作 ›",
                    fontSize = 12.sp,
                    color = SgColors.Pine
                )
            }
        }
    }
}

@Composable
private fun ChildCareTab(
    summary: GuardianDeviceSummaryDto,
    onSendVoice: (String) -> Unit,
    onRenameLabel: (String) -> Unit,
    onUnbind: () -> Unit,
    onOpenServer: () -> Unit,
    onSwitchMode: () -> Unit,
    onLogout: () -> Unit
) {
    var voiceText by remember { mutableStateOf("") }
    var renameText by remember(summary.deviceId) { mutableStateOf(summary.relationLabel) }
    var confirmUnbind by remember { mutableStateOf(false) }

    val presets = listOf(
        "妈，这个领鸡蛋软件是骗人的，千万别点允许，等我回去帮您删掉！",
        "爸，手机上弹出来的领红包和中奖都是广告，别点也别输密码！",
        "这个软件在乱弹广告，守护盾已经帮您关掉了，放心用手机就好。"
    )

    WarmCard {
        Text(
            text = "发送大字语音劝阻提醒",
            fontSize = 17.sp,
            fontWeight = FontWeight.Bold,
            color = SgColors.InkPrimary
        )
        Spacer(modifier = Modifier.height(4.dp))
        Text(
            text = "发送后，长辈手机屏幕将弹出超大字卡片并自动大声朗读您的留言。",
            fontSize = 13.sp,
            color = SgColors.InkSecondary
        )
        Spacer(modifier = Modifier.height(12.dp))

        presets.forEach { preset ->
            Surface(
                modifier = Modifier
                    .fillMaxWidth()
                    .padding(bottom = 8.dp)
                    .clickable { voiceText = preset },
                shape = RoundedCornerShape(12.dp),
                color = SgColors.SurfaceSoft
            ) {
                Text(
                    text = preset,
                    fontSize = 13.sp,
                    color = SgColors.InkPrimary,
                    lineHeight = 19.sp,
                    modifier = Modifier.padding(11.dp)
                )
            }
        }

        OutlinedTextField(
            value = voiceText,
            onValueChange = { voiceText = it },
            minLines = 2,
            maxLines = 4,
            label = { Text("要对家人说的话") },
            placeholder = { Text("点上方快捷话术，或输入您想对长辈说的话") },
            modifier = Modifier.fillMaxWidth()
        )
        Spacer(modifier = Modifier.height(12.dp))
        Button(
            modifier = Modifier.fillMaxWidth().height(50.dp),
            shape = RoundedCornerShape(14.dp),
            enabled = voiceText.isNotBlank(),
            colors = ButtonDefaults.buttonColors(containerColor = SgColors.Pine),
            onClick = {
                val msg = voiceText.trim()
                if (msg.isNotBlank()) {
                    onSendVoice(msg)
                    voiceText = ""
                }
            }
        ) {
            Text("立即发送语音大字提醒", fontSize = 16.sp, fontWeight = FontWeight.Bold)
        }
    }

    WarmCard {
        Text("设备称呼与绑定管理", fontSize = 16.sp, fontWeight = FontWeight.Bold, color = SgColors.InkPrimary)
        Spacer(modifier = Modifier.height(10.dp))
        Row(
            modifier = Modifier.fillMaxWidth(),
            horizontalArrangement = Arrangement.spacedBy(8.dp),
            verticalAlignment = Alignment.CenterVertically
        ) {
            OutlinedTextField(
                value = renameText,
                onValueChange = { renameText = it },
                singleLine = true,
                label = { Text("设备称呼") },
                modifier = Modifier.weight(1f)
            )
            Button(
                colors = ButtonDefaults.buttonColors(containerColor = SgColors.Pine),
                onClick = { if (renameText.isNotBlank()) onRenameLabel(renameText.trim()) }
            ) {
                Text("保存")
            }
        }
        Spacer(modifier = Modifier.height(12.dp))
        OutlinedButton(
            modifier = Modifier.fillMaxWidth(),
            border = BorderStroke(1.dp, SgColors.Danger.copy(alpha = 0.45f)),
            colors = ButtonDefaults.outlinedButtonColors(contentColor = SgColors.Danger),
            onClick = { confirmUnbind = true }
        ) {
            Text("解除与「${summary.relationLabel}」的绑定")
        }
    }

    WarmCard {
        Text("账号与连接设置", fontSize = 16.sp, fontWeight = FontWeight.Bold, color = SgColors.InkPrimary)
        Spacer(modifier = Modifier.height(10.dp))
        OutlinedButton(modifier = Modifier.fillMaxWidth(), onClick = onOpenServer) {
            Text("修改服务器地址", color = SgColors.InkPrimary)
        }
        Spacer(modifier = Modifier.height(8.dp))
        OutlinedButton(modifier = Modifier.fillMaxWidth(), onClick = onSwitchMode) {
            Text("切换为长辈守护模式", color = SgColors.InkPrimary)
        }
        Spacer(modifier = Modifier.height(8.dp))
        OutlinedButton(
            modifier = Modifier.fillMaxWidth(),
            border = BorderStroke(1.dp, SgColors.Danger.copy(alpha = 0.4f)),
            colors = ButtonDefaults.outlinedButtonColors(contentColor = SgColors.Danger),
            onClick = onLogout
        ) {
            Text("退出当前账号")
        }
    }

    if (confirmUnbind) {
        AlertDialog(
            onDismissRequest = { confirmUnbind = false },
            containerColor = SgColors.Card,
            title = { Text("确认解除绑定？", fontWeight = FontWeight.Bold) },
            text = { Text("解除后将不再收到「${summary.relationLabel}」的安全拦截提醒，后续可随时用新绑定码重新绑定。") },
            confirmButton = {
                Button(
                    colors = ButtonDefaults.buttonColors(containerColor = SgColors.Danger),
                    onClick = {
                        confirmUnbind = false
                        onUnbind()
                    }
                ) {
                    Text("确认解绑")
                }
            },
            dismissButton = {
                TextButton(onClick = { confirmUnbind = false }) {
                    Text("取消", color = SgColors.InkSecondary)
                }
            }
        )
    }
}

@Composable
private fun BindElderModal(
    onDismiss: () -> Unit,
    onSubmit: (code: String, label: String, onDone: (String?) -> Unit) -> Unit
) {
    var code by remember { mutableStateOf("") }
    var label by remember { mutableStateOf("妈妈的手机") }
    var busy by remember { mutableStateOf(false) }
    var err by remember { mutableStateOf<String?>(null) }

    AlertDialog(
        onDismissRequest = onDismiss,
        containerColor = SgColors.Card,
        title = { Text("绑定家中长辈手机", fontSize = 19.sp, fontWeight = FontWeight.Bold) },
        text = {
            Column(verticalArrangement = Arrangement.spacedBy(12.dp)) {
                Text(
                    "请输入长辈端 10 分钟内生成的 6 位数字亲情绑定码。",
                    fontSize = 14.sp,
                    color = SgColors.InkSecondary
                )
                OutlinedTextField(
                    value = code,
                    onValueChange = { if (it.length <= 6 && it.all(Char::isDigit)) code = it },
                    singleLine = true,
                    label = { Text("6 位亲情绑定码") },
                    placeholder = { Text("例如 492817") },
                    keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Number),
                    modifier = Modifier.fillMaxWidth()
                )
                OutlinedTextField(
                    value = label,
                    onValueChange = { label = it },
                    singleLine = true,
                    label = { Text("家人设备称呼") },
                    modifier = Modifier.fillMaxWidth()
                )
                Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                    listOf("妈妈的手机", "爸爸的手机", "奶奶的手机").forEach { quick ->
                        AssistChip(onClick = { label = quick }, label = { Text(quick, fontSize = 12.sp) })
                    }
                }
                if (!err.isNullOrBlank()) {
                    Text(err!!, color = SgColors.Danger, fontSize = 13.sp)
                }
            }
        },
        confirmButton = {
            Button(
                enabled = !busy && code.length == 6 && label.isNotBlank(),
                colors = ButtonDefaults.buttonColors(containerColor = SgColors.Pine),
                onClick = {
                    busy = true
                    err = null
                    onSubmit(code, label) { errorText ->
                        busy = false
                        err = errorText
                    }
                }
            ) {
                Text(if (busy) "绑定中…" else "确认绑定")
            }
        },
        dismissButton = {
            TextButton(onClick = onDismiss) {
                Text("取消", color = SgColors.InkSecondary)
            }
        }
    )
}
