# 03 · 两阶段混合检测算法设计（决策特征树 + 阈值触发 LLM）

> **核心目标**：在保障面向老年人换皮马甲流氓软件高检出率的同时，通过「**决策特征树初筛（0 Token） + 阈值闸门 + Redis/PostgreSQL 双级缓存 + LLM 二次确认**」将大模型推理成本压低 **85%~95%**，并联动社区级威胁情报库实现群体联防。

---

## 一、 总体两阶段漏斗与双级缓存流程

```mermaid
flowchart TD
    Start["输入: 设备上报应用静态画像\n(名称/包名/渠道/权限/自启组件/行为特征)"] --> Community{"社区情报库快查\nthreat_intelligence\n已被管理员定性为 CONFIRMED_ROGUE?"}
    Community -->|"已确认社区流氓包"| CommunityHit["直接标为极危 (0 Token)\n同步附加社区情报预警说明"]
    Community -->|"未定性 / 新变种"| Root{"阶段一 · 决策特征树根节点\n命中官方/系统核心白名单?"}
    Root -->|"命中白名单"| FastSafe["直接放行: tree_score = 0~8\nllm_triggered = false (0 Token)"]
    Root -->|"第三方应用"| SubA["分支 A: 来源与诱饵命名子树\n侧载(+14) / 适老诱饵词(+22)"]
    SubA --> SubB["分支 B: 隐私窃取权限子树\n短信(+18~24) / 通话通讯录(+10~16) / 剪贴板(+14)"]
    SubB --> SubC["分支 C: 劫持与保活能力子树\n无障碍(+24) / 未知安装(+18) / 悬浮窗(+16) / 自启(+10)"]
    SubC --> SubD["分支 D: 跨维组合语义矛盾叶节点\n福利/工具类+通信隐私(+16) | 福利诱饵+弹窗安装(+12)"]
    SubD --> Calc["计算 tree_score (0~98) 并生成完整 tree_paths"]
    Calc --> Gate{"阈值闸门判定\ntree_score >= TREE_LLM_THRESHOLD (默认45)?"}
    Gate -->|"否 (约 85%~95% 常规应用)"| FastPass["阶段一本地直出放行\nllm_triggered = false\n节省 100% LLM 成本"]
    Gate -->|"是 (高可疑应用)"| L1Cache{"查 Redis L1 热缓存\nsg:llm_cache:{sha256}"}
    L1Cache -->|"命中"| HitReturn["毫秒级返回缓存 (0 Token)"]
    L1Cache -->|"未命中"| L2Cache{"查 PostgreSQL L2 持久缓存\nllm_cache 表"}
    L2Cache -->|"命中"| WarmL1["回写 Redis L1 并返回 (0 Token)"]
    L2Cache -->|"未命中"| LLM["阶段二: 调用云端 LLM 语义二次确认\n(未配 Key 或超时自动降级语义兜底)"]
    LLM --> SaveAll["写入 PG L2 + Redis L1\n若为 HIGH/CRITICAL 则异步更新社区威胁情报表"]
```

---

## 二、 阶段一：四分支显式决策特征树（0 Token、毫秒级）

### 2.1 应用宣称领域初判（Domain Classifier）
- **福利诱惑/广告马甲类**：`领鸡蛋、免费鸡蛋、免费领、领红包、走路赚钱、看视频赚钱、天天领、强力清理、极速清理、手机降温、病毒查杀、省电大师、WiFi万能、福利、大奖、抽奖、提现、红包、免费送、领现金`
- **基础生活工具类**：`日历、万年历、手电筒、天气、计算器、计步、广场舞、戏曲、养生、壁纸、铃声、放大镜、时钟、闹钟`
- **通信或守护类**：`微信、电话、短信、通讯、拨号、联系人、钉钉、QQ、守护`
- **普通第三方应用**：其余应用

### 2.2 四条子树节点权重表

| 所属子树 | 特征判定条件 | 权重分 | 安全含义 |
| :--- | :--- | :---: | :--- |
| **根节点** | `edu.hdu.silverguard*` 官方应用 | 直接 `0` | 自身守护软件，跳过 LLM |
| **根节点** | 系统核心/主流可信包名前缀（`com.android.*`、`com.tencent.mm` 等） | 直接 `8` | 高可信正规应用，低危直出 |
| **A. 来源子树** | 非官方商店侧载安装（`is_sideloaded == true`） | `+14` | 网页/微信群诱导侧载高危信号 |
| **A. 命名子树** | 领域判定为 `福利诱惑/广告马甲类` | `+22` | 适老诈骗典型外衣 |
| **B. 隐私子树** | 短信权限（`READ_SMS` / `RECEIVE_SMS` / `SEND_SMS`） | `1项 +18` / `≥2项 +24` | 窃取银行/支付短信验证码 |
| **B. 隐私子树** | 通话/通讯录（`READ_CALL_LOG` / `READ_CONTACTS` / `PROCESS_OUTGOING_CALLS`） | `1项 +10` / `≥2项 +16` | 窃取亲友通讯链实施仿冒诈骗 |
| **B. 隐私子树** | 剪贴板探测特征（`CLIPBOARD_ACCESS`） | `+14` | 窃取复制密码、口令或卡号 |
| **C. 劫持子树** | 无障碍服务（`BIND_ACCESSIBILITY_SERVICE`） | `+24` | 接管屏幕点击与自动授权 |
| **C. 劫持子树** | 安装未知应用（`REQUEST_INSTALL_PACKAGES`） | `+18` | 诱导静默安装“全家桶” |
| **C. 劫持子树** | 全局悬浮窗（`SYSTEM_ALERT_WINDOW`） | `+16` | 强弹全屏无法关闭的伪装弹窗 |
| **C. 保活子树** | 注册 `BOOT_COMPLETED` 开机自启组件 | `+10` | 重启手机后隐蔽保活弹广告 |
| **D. 交叉矛盾叶 1** | `(福利诱惑类 OR 基础工具类)` **AND** `(短信 OR 通话 OR 剪贴板)` | `+16` | 宣称用途与通信隐私强烈背离 |
| **D. 交叉矛盾叶 2** | `福利诱惑类` **AND** `(悬浮窗 OR 未知安装)` | `+12` | 福利诱饵叠加弹窗/拉活劫持 |
| **常规叶** | 上述未命中，仅含定位/相机/设备态等基础权限 | 每项 `+4` | 常规权限低分放行 |

$$
\text{tree\_score} = \min\Big(98,\ \sum_{i \in \text{HitNodes}} w_i\Big)
$$

### 2.3 阈值闸门与社区级降本收益
- **默认阈值**：`TREE_LLM_THRESHOLD = 45`（支持管理员在 Web 情报台动态调整 `10~90`）。
- **降本公式**：

$$
\text{TokenSavedRatio} = \frac{N_{\text{total}} - N_{\text{actual\_llm\_calls}}}{N_{\text{total}}} \times 100\%
$$

- **社区推广规模效应**：当社区里第 1 位老人手机上扫描出《免费领鸡蛋》并经 LLM 确认后，结果写入 Redis L1 + PostgreSQL L2 缓存及 `threat_intelligence` 表；当社区内第 2 位、第 100 位老人遇到同款软件时，**直接命中缓存/社区情报库（0 Token、10ms 响应）**，大幅支撑千人级社区低成本运营！

---

## 三、 阶段二：LLM 语义二次确认 Prompt 契约

仅对 `tree_score >= threshold` 且未命中缓存的样本发起调用，严格要求输出标准 JSON：
```json
{
  "risk_score": 98,
  "risk_level": "CRITICAL",
  "summary": "一句话风险结论(<=32字)",
  "mismatch_reason": "结合特征树命中路径与语义矛盾的二次确认报告(80-150字)",
  "elder_speech": "给老年人语音播报的大白话提醒(<=60字，温和清晰)",
  "child_advice": "给子女的具体处置建议(<=70字)"
}
```
若未配置 `LLM_API_KEY` 或网络超时，自动降级至结构化语义兜底引擎（`feature-tree+semantic-fallback`），返回完全同构的字段。

---

## 四、 动态流氓行为监测引擎（端侧规则树 + 服务端防抖 + 情报聚合）

运行于长辈端 `SilverGuardAccessibilityService`，服务端结合 Redis `sg:rate:event:{device_id}:{pkg}:{event_type}`（`TTL = 6s`）做二次防抖：

| 事件类型 | 端侧触发条件 | 老人端即时防护 | 云端处理与情报联动 |
| :--- | :--- | :--- | :--- |
| **`BLOCKED_LAUNCH`** | 打开子女已拉黑包名 | 0-Token 立即 `GLOBAL_ACTION_HOME` 强制退回桌面 + 语音提醒 | 写 `security_events` → 推给绑定子女与管理员 |
| **`SETTINGS_HIJACK`** | 非白名单 App 12s 内引导跳入系统设置敏感页（无障碍/未知安装/悬浮窗/设备管理） | 极危红标 `TYPE_ACCESSIBILITY_OVERLAY` 遮罩 + TTS + 一键返回桌面 | 写事件 + 递增社区情报表 + 推强告警给绑定子女与管理员 |
| **`AD_POPUP`** | 前台窗口文本命中 ≥ 2 个高危诱导特征词（免费领鸡蛋/恭喜中大奖/88元现金/跳过( 等） | 高危遮罩 + 劝阻语音 + 一键返回桌面 | 写事件 + 云端二次定性 + 推告警 |
| **`ILLEGAL_JUMP`** | 10s 状态机捕获连续 3 跳跨应用切换，或高危 App 强跳 `PackageInstaller`/外部浏览器 | 警告遮罩 + 劝阻语音 + 一键返回桌面 | 写事件 + 链路存证 + 推告警 |
