package edu.hdu.silverguard.ui.role

import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import edu.hdu.silverguard.SilverGuardApp
import edu.hdu.silverguard.data.AppRole
import edu.hdu.silverguard.ui.components.ServerConfigDialog
import edu.hdu.silverguard.ui.components.StatusPill
import edu.hdu.silverguard.ui.theme.SgColors

@Composable
fun RoleSelectScreen(
    onSelectRole: (AppRole) -> Unit
) {
    val prefs = SilverGuardApp.instance.prefs
    var serverUrl by remember { mutableStateOf(prefs.serverUrl) }
    var showServerDialog by remember { mutableStateOf(false) }

    Column(
        modifier = Modifier
            .fillMaxSize()
            .background(SgColors.Canvas)
            .statusBarsPadding()
            .navigationBarsPadding()
            .verticalScroll(rememberScrollState())
            .padding(horizontal = 22.dp, vertical = 28.dp),
        verticalArrangement = Arrangement.spacedBy(20.dp)
    ) {
        Spacer(modifier = Modifier.height(10.dp))

        // Brand Header
        Row(
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.spacedBy(14.dp)
        ) {
            Box(
                modifier = Modifier
                    .size(54.dp)
                    .clip(RoundedCornerShape(16.dp))
                    .background(SgColors.Pine),
                contentAlignment = Alignment.Center
            ) {
                Text(
                    text = "盾",
                    color = SgColors.Canvas,
                    fontSize = 26.sp,
                    fontWeight = FontWeight.Bold
                )
            }
            Column(verticalArrangement = Arrangement.spacedBy(4.dp)) {
                Text(
                    text = "银龄守护盾",
                    fontSize = 28.sp,
                    fontWeight = FontWeight.Bold,
                    color = SgColors.InkPrimary
                )
                Text(
                    text = "为家中长辈守住手机安全，让家人更安心",
                    fontSize = 14.sp,
                    color = SgColors.InkSecondary
                )
            }
        }

        Spacer(modifier = Modifier.height(4.dp))

        Text(
            text = "请选择本机使用身份",
            fontSize = 16.sp,
            fontWeight = FontWeight.SemiBold,
            color = SgColors.InkSecondary
        )

        // Card 1: Elder Mode (Primary, extra-readable)
        Surface(
            modifier = Modifier
                .fillMaxWidth()
                .clickable { onSelectRole(AppRole.ELDER) },
            shape = RoundedCornerShape(22.dp),
            color = SgColors.Card,
            border = BorderStroke(2.dp, SgColors.Pine)
        ) {
            Column(
                modifier = Modifier.padding(22.dp),
                verticalArrangement = Arrangement.spacedBy(12.dp)
            ) {
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.SpaceBetween,
                    verticalAlignment = Alignment.CenterVertically
                ) {
                    StatusPill("长辈本机安装", SgColors.Pine, SgColors.PineSoft, fontSize = 13.sp)
                    Text(
                        text = "免注册 · 大字版",
                        fontSize = 13.sp,
                        color = SgColors.Pine,
                        fontWeight = FontWeight.Medium
                    )
                }
                Text(
                    text = "我是长辈 · 开启手机守护",
                    fontSize = 23.sp,
                    fontWeight = FontWeight.Bold,
                    color = SgColors.InkPrimary
                )
                Text(
                    text = "无需记密码，一键体检手机软件，自动拦截虚假领奖弹窗与防误点，并可接收家人语音提醒。",
                    fontSize = 16.sp,
                    color = SgColors.InkSecondary,
                    lineHeight = 24.sp
                )
                Spacer(modifier = Modifier.height(2.dp))
                Box(
                    modifier = Modifier
                        .fillMaxWidth()
                        .height(54.dp)
                        .clip(RoundedCornerShape(14.dp))
                        .background(SgColors.Pine),
                    contentAlignment = Alignment.Center
                ) {
                    Text(
                        text = "进入长辈守护模式",
                        color = Color.White,
                        fontSize = 18.sp,
                        fontWeight = FontWeight.Bold
                    )
                }
            }
        }

        // Card 2: Child Guardian Mode
        Surface(
            modifier = Modifier
                .fillMaxWidth()
                .clickable { onSelectRole(AppRole.CHILD) },
            shape = RoundedCornerShape(22.dp),
            color = SgColors.Card,
            border = BorderStroke(1.dp, SgColors.Border)
        ) {
            Column(
                modifier = Modifier.padding(22.dp),
                verticalArrangement = Arrangement.spacedBy(12.dp)
            ) {
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.SpaceBetween,
                    verticalAlignment = Alignment.CenterVertically
                ) {
                    StatusPill("子女远程陪伴", SgColors.InkPrimary, SgColors.SurfaceSoft, fontSize = 13.sp)
                    Text(
                        text = "支持绑定多位家人",
                        fontSize = 13.sp,
                        color = SgColors.InkSecondary
                    )
                }
                Text(
                    text = "我是子女 · 远程守护家人",
                    fontSize = 21.sp,
                    fontWeight = FontWeight.Bold,
                    color = SgColors.InkPrimary
                )
                Text(
                    text = "登录家庭账号，输入长辈端 6 位绑定码即可查看手机安全体检、实时接收拦截提醒、远程发送大字语音劝阻。",
                    fontSize = 15.sp,
                    color = SgColors.InkSecondary,
                    lineHeight = 22.sp
                )
                Spacer(modifier = Modifier.height(2.dp))
                Box(
                    modifier = Modifier
                        .fillMaxWidth()
                        .height(50.dp)
                        .clip(RoundedCornerShape(14.dp))
                        .background(SgColors.SurfaceSoft),
                    contentAlignment = Alignment.Center
                ) {
                    Text(
                        text = "进入子女监护模式",
                        color = SgColors.InkPrimary,
                        fontSize = 17.sp,
                        fontWeight = FontWeight.Bold
                    )
                }
            }
        }

        Spacer(modifier = Modifier.weight(1f))

        // Subtle Server Config Footer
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
                Column(modifier = Modifier.weight(1f)) {
                    Text("服务器地址", fontSize = 12.sp, color = SgColors.InkMuted)
                    Text(
                        text = serverUrl,
                        fontSize = 14.sp,
                        color = SgColors.InkPrimary,
                        fontWeight = FontWeight.Medium
                    )
                }
                Text(
                    text = "修改 / 测速",
                    fontSize = 14.sp,
                    color = SgColors.Pine,
                    fontWeight = FontWeight.SemiBold
                )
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
