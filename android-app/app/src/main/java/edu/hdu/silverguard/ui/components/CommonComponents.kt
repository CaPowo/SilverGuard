package edu.hdu.silverguard.ui.components

import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.TextUnit
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import edu.hdu.silverguard.SilverGuardApp
import edu.hdu.silverguard.ui.theme.SgColors
import kotlinx.coroutines.launch

@Composable
fun WarmCard(
    modifier: Modifier = Modifier,
    containerColor: Color = SgColors.Card,
    borderColor: Color = SgColors.Border,
    cornerRadius: Dp = 18.dp,
    contentPadding: PaddingValues = PaddingValues(18.dp),
    content: @Composable ColumnScope.() -> Unit
) {
    Surface(
        modifier = modifier.fillMaxWidth(),
        shape = RoundedCornerShape(cornerRadius),
        color = containerColor,
        border = BorderStroke(1.dp, borderColor),
        shadowElevation = 0.dp
    ) {
        Column(modifier = Modifier.padding(contentPadding), content = content)
    }
}

@Composable
fun StatusPill(
    text: String,
    textColor: Color,
    bgColor: Color,
    dotColor: Color? = null,
    fontSize: TextUnit = 13.sp
) {
    Row(
        modifier = Modifier
            .clip(RoundedCornerShape(99.dp))
            .background(bgColor)
            .padding(horizontal = 11.dp, vertical = 5.dp),
        verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.spacedBy(6.dp)
    ) {
        if (dotColor != null) {
            Box(
                modifier = Modifier
                    .size(7.dp)
                    .clip(CircleShape)
                    .background(dotColor)
            )
        }
        Text(
            text = text,
            color = textColor,
            fontSize = fontSize,
            fontWeight = FontWeight.SemiBold
        )
    }
}

@Composable
fun RiskBadge(riskLevel: String, controlStatus: String = "NORMAL", fontSize: TextUnit = 13.sp) {
    if (controlStatus == "BLOCKED") {
        StatusPill("已拦截拉黑", SgColors.Danger, SgColors.DangerSoft, fontSize = fontSize)
        return
    }
    if (controlStatus == "TRUSTED") {
        StatusPill("已信任", SgColors.Pine, SgColors.PineSoft, fontSize = fontSize)
        return
    }
    when (riskLevel.uppercase()) {
        "CRITICAL" -> StatusPill("极高风险", SgColors.Danger, SgColors.DangerSoft, fontSize = fontSize)
        "HIGH" -> StatusPill("高风险", SgColors.Danger, SgColors.DangerSoft, fontSize = fontSize)
        "MEDIUM" -> StatusPill("需留意", SgColors.Amber, SgColors.AmberSoft, fontSize = fontSize)
        else -> StatusPill("安全", SgColors.Pine, SgColors.PineSoft, fontSize = fontSize)
    }
}

fun formatEventTypePlain(eventType: String): String = when (eventType.uppercase()) {
    "AD_POPUP" -> "可疑诱导弹窗"
    "ILLEGAL_JUMP" -> "异常跳转拦截"
    "SETTINGS_HIJACK" -> "诱导修改系统设置"
    "BLOCKED_LAUNCH" -> "已拉黑应用拦截"
    "INSTALL_BLOCKED" -> "已阻止安装高危软件"
    else -> "安全防护拦截"
}

fun formatShortTime(iso: String?): String {
    if (iso.isNullOrBlank()) return "刚刚"
    val clean = iso.replace("T", " ")
    return if (clean.length >= 16) clean.substring(5, 16) else clean
}

@Composable
fun ServerConfigDialog(
    onDismiss: () -> Unit,
    onSaved: (String) -> Unit
) {
    val prefs = SilverGuardApp.instance.prefs
    val api = SilverGuardApp.instance.api
    val scope = rememberCoroutineScope()

    var urlText by remember { mutableStateOf(prefs.serverUrl) }
    var testStatus by remember { mutableStateOf<String?>(null) }
    var testOk by remember { mutableStateOf<Boolean?>(null) }
    var testing by remember { mutableStateOf(false) }

    AlertDialog(
        onDismissRequest = onDismiss,
        containerColor = SgColors.Card,
        title = {
            Text(
                "连接服务器设置",
                fontSize = 19.sp,
                fontWeight = FontWeight.Bold,
                color = SgColors.InkPrimary
            )
        },
        text = {
            Column(verticalArrangement = Arrangement.spacedBy(12.dp)) {
                Text(
                    "模拟器默认连接本机电脑地址 http://10.0.2.2:8000；真机或局域网测试可填写电脑局域网 IP。",
                    fontSize = 14.sp,
                    color = SgColors.InkSecondary,
                    lineHeight = 20.sp
                )
                OutlinedTextField(
                    value = urlText,
                    onValueChange = { urlText = it },
                    singleLine = true,
                    label = { Text("服务器地址") },
                    placeholder = { Text("http://10.0.2.2:8000") },
                    modifier = Modifier.fillMaxWidth()
                )
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    OutlinedButton(
                        onClick = { urlText = "http://10.0.2.2:8000" },
                        contentPadding = PaddingValues(horizontal = 12.dp, vertical = 6.dp)
                    ) {
                        Text("恢复默认", fontSize = 13.sp)
                    }
                    OutlinedButton(
                        enabled = !testing,
                        onClick = {
                            prefs.serverUrl = urlText
                            testing = true
                            testStatus = "正在检查连通性…"
                            testOk = null
                            scope.launch {
                                try {
                                    val h = api.checkHealth()
                                    testOk = h.status == "ok"
                                    testStatus = if (h.status == "ok") "连接正常，守护服务在线" else "服务状态异常"
                                } catch (e: Exception) {
                                    testOk = false
                                    testStatus = e.message ?: "连接失败，请核对地址"
                                } finally {
                                    testing = false
                                }
                            }
                        },
                        contentPadding = PaddingValues(horizontal = 12.dp, vertical = 6.dp)
                    ) {
                        Text(if (testing) "测试中…" else "测试连接", fontSize = 13.sp)
                    }
                }
                if (testStatus != null) {
                    Text(
                        text = testStatus!!,
                        fontSize = 13.sp,
                        fontWeight = FontWeight.Medium,
                        color = when (testOk) {
                            true -> SgColors.Pine
                            false -> SgColors.Danger
                            null -> SgColors.InkSecondary
                        }
                    )
                }
            }
        },
        confirmButton = {
            Button(
                colors = ButtonDefaults.buttonColors(containerColor = SgColors.Pine),
                onClick = {
                    prefs.serverUrl = urlText
                    onSaved(prefs.serverUrl)
                    onDismiss()
                }
            ) {
                Text("保存地址")
            }
        },
        dismissButton = {
            TextButton(onClick = onDismiss) {
                Text("取消", color = SgColors.InkSecondary)
            }
        }
    )
}
