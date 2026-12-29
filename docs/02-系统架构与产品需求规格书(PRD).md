# 02 · 系统架构与产品需求规格书（PRD）

> **产品名称**：银龄守护盾（SilverGuard）  
> **版本**：v3.1（社区可扩展架构：PostgreSQL 18 · 16 表 + 可插拔 TTL 缓存层 + 多平台 LLM 熔断转移池 + 后台动态策略 + 28 维专属特征库与 5 算法 ML 飞轮 + 多用户 RBAC）

---

## 一、 项目背景与社区推广定位

随着银发群体全面触网，面向老年人的伪装流氓软件（“免费领鸡蛋”“领红包”“手机清理”）已形成规模化黑产传播链路。本系统不仅满足《移动应用开发》课程高标准综合设计要求，更按照**未来可真实在社区/街道推广部署**的工程标准设计：
- **单家庭层**：保护每一位长辈免受流氓弹窗、非法跳转、设置劫持与越权窃密侵害，支持子女多设备监护与远程语音劝阻；
- **多用户隔离层**：社区内成百上千个家庭接入同一套云端服务，每个子女账号仅能查看和操控自己名下绑定的长辈手机，严格保障家庭隐私隔离；
- **社区治理层（全局管理员情报总览）**：社区反诈管理员可通过 Web 情报大屏实时掌握全社区正在爆发的流氓软件 Top 榜、高频诈骗诱饵话术、各设备防护覆盖率与两阶段特征树降本效益，实现从“个体防护”到“社区联防”的正能量跃升。

---

## 二、 生产级四端总体架构

```mermaid
flowchart TB
    subgraph ElderSide["1. 长辈端手机 (Android · Elder Mode)"]
        Mock["靶机 App: 天天免费领鸡蛋\n越权权限埋点 + 3类流氓行为模拟"]
        ElderApp["银龄守护盾 · 长辈守护模式\n(device_id + X-Device-Token 认证)"]
        Scanner["PackageManager 静态采集"]
        AccSvc["AccessibilityService + ForegroundService\n实时监测与适老拦截遮罩 + TTS"]
        Mock -.-> Scanner
        Mock -.-> AccSvc
        Scanner --> ElderApp
        AccSvc --> ElderApp
    end

    subgraph ServerSide["2. 云端/本地服务器 (Windows 原生 uv 或 Linux Nginx)"]
        Nginx["API / Web 入口\n静态托管 Web + 代理 /api 与 /ws"]
        WebFE["2b. Web 前端 (Vue 3 + ECharts)\n• 普通用户: 我的家庭守护台\n• 全局管理员: 社区反诈情报大屏 & ML 模型台"]

        subgraph Backend["2a. 后端服务 (FastAPI Async · uv)"]
            Auth["RBAC 鉴权中间件\nJWT/Refresh (USER/ADMIN) + DeviceToken"]
            REST["REST API 路由群\nauth / devices / bindings / admin / ml"]
            ML["阶段一: 28维特征提取 + 可插拔5算法ML\n(rule_tree / LR / RF / GBDT / MLP)"]
            Gate{"三区间双阈值闸门\nT_low=35 / T_high=85"}
            LLM["阶段二: LLM 语义二次确认\nDeepSeek/OpenAI + 语义兜底 + 样本回流"]
            Intel["社区威胁情报与专属样本库飞轮"]
            WSHub["WebSocket 权限路由推送中枢\n仅推给对应绑定用户 & 全局管理员"]
            Auth --> REST
            REST --> ML --> Gate
            Gate -->|"灰区/首次高危"| LLM
            LLM --> Intel
            REST --> Intel
            REST --> WSHub
        end

        TTL[("可插拔 TTL 缓存层\n(生产 Redis 7 / Windows MemoryTTLStore)\n• 绑定码 TTL 600s (用完即焚)\n• 在线心跳 TTL 45s\n• L1 LLM 热缓存 / 6s 事件防抖")]
        PG[("PostgreSQL 18\n16 张核心表 + JSONB 索引\n域A: communities / users / user_sessions / admin_audit_logs\n域B: elder_devices / device_bindings / device_binding_logs\n域C: app_audits / security_events / remote_commands\n域D: threat_intelligence / app_feature_samples / ml_model_versions / llm_providers / llm_cache / system_configs")]

        Nginx --> WebFE
        Nginx --> Auth
        Nginx --> WSHub
        Backend <--> TTL
        Backend <--> PG
    end

    subgraph ChildSide["3. 子女端手机 (Android · Child Mode)"]
        ChildApp["银龄守护盾 · 子女监护模式\n(账号登录 JWT · 仅见本人绑定设备)"]
        Notify["系统高优先级红标告警通知"]
        MultiDev["多长辈设备切换 / 两阶段审计 / 远程语音劝阻"]
        ChildApp --> Notify
        ChildApp --> MultiDev
    end

    ElderApp <-->|"HTTPS + WSS"| Nginx
    ChildApp <-->|"HTTPS + WSS"| Nginx
```

---

## 三、 多用户角色与权限隔离矩阵（RBAC）

| 角色 | 登录终端 | 数据可见范围 | 允许的核心操作 | 严禁越权边界 |
| :--- | :--- | :--- | :--- | :--- |
| **长辈端设备**<br>(`DeviceToken`) | Android App（长辈守护模式） | 仅自身设备数据 | 设备注册、生成 10 分钟过期 6 位绑定码、上传体检与动态拦截事件、心跳续期、接收并回执远程指令 | 无法查看其他设备、无法查询用户表或管理接口 |
| **普通子女用户**<br>(`role = USER`) | Android App（子女模式） + Web 普通端 | **仅限 `device_bindings` 中与本人有效绑定的长辈设备**（支持 1 人绑多台设备、多人共绑 1 台设备） | 注册/登录、输入 6 位有效绑定码绑定长辈手机、解绑设备、查看所绑设备健康分/应用审计/告警流、远程发大字语音劝阻/拉黑/信任/发起体检 | **访问未绑定 `device_id` 或任何 `/api/v1/admin/*` 接口一律 `403 Forbidden`** |
| **全局管理员**<br>(`role = ADMIN`) | Web 管理员情报大屏（亦可兼容移动端） | **全平台脱敏汇总情报** + 全社区设备态势 + 全局威胁情报库 | 查看社区综合反诈情报大屏（设备总数/在线率/流氓软件爆发 Top 榜/全平台特征树节省 Token 比例/最新高危事件流）、对社区高危软件进行定性（确认流氓/误报）、调整全局特征树阈值与 LLM 配置 | 敏感操作留痕，默认对普通家庭私密劝阻内容做隐私保护 |

---

## 四、 功能需求清单（P0 必做 / P1 增强）

### 4.1 手机端主 App（`feat/android-app`）
| 编号 | 端/角色 | 功能模块 | 详细需求描述 | 优先级 |
| :--- | :--- | :--- | :--- | :--- |
| M-00 | 子女端 | 账号注册与登录 | 支持用户名/手机号注册与登录（JWT 持久化），登录后拉取本人已绑定的长辈设备列表；支持切换账号/退出登录。 | P0 |
| M-01 | 通用 | 双模式入口与服务器配置 | 启动选择「长辈守护模式」或「子女监护模式」；支持配置后端服务地址（模拟器默认 `http://10.0.2.2:8000`，部署后可填云服务器域名/IP）。 | P0 |
| M-02 | 长辈端 | 设备注册与 **10 分钟时效绑定码** | 首次进入自动注册长辈设备获得持久化 `device_id` + `device_token`；点击「生成亲情绑定码」向后端申请 **Redis 10 分钟过期（600s 倒计时显示）、一次性消费**的 6 位绑定码，过期可一键重新生成。 | P0 |
| M-03 | 长辈端 | 一键全盘体检（静态画像） | `PackageManager` 扫描第三方应用名、包名、版本、是否侧载、敏感权限及自启广播，上报后端完成两阶段检测，适老化大字展示结果与语音播报。 | P0 |
| M-04 | 长辈端 | 无障碍实时防护与遮罩 | `AccessibilityService` + `ForegroundService` 监测拦截**恶意诱导弹窗、非法跨应用跳转、系统设置劫持、黑名单应用重启**，弹出 `TYPE_ACCESSIBILITY_OVERLAY` 高对比遮罩 + TTS 朗读 + 一键返回安全桌面。 | P0 |
| M-05 | 长辈端 | 远程指令接收与回执 | 通过认证 WebSocket + 轮询兜底接收子女发来的 `VOICE_WARN`（大字暖心弹窗+语音播报）、`BLOCK_APP`、`TRUST_APP`、`TRIGGER_SCAN` 并上报 `ACK`。 | P0 |
| M-06 | 子女端 | 绑定码添加设备与多设备切换 | 输入长辈端 10 分钟内有效的 6 位绑定码，填写称呼（如“妈妈的手机”），完成绑定；顶部支持在名下多台长辈设备间一键切换。 | P0 |
| M-07 | 子女端 | 专属守护看板与系统告警 | 展示当前所选长辈设备的在线态（来自 Redis 心跳）、无障碍开关态、健康分、实时告警时间线；后台前台服务经 WebSocket 接收仅属于自己绑定设备的告警并弹出高优先级系统通知。 | P0 |
| M-08 | 子女端 | 两阶段应用审计与远程处置 | 展示该设备「特征树本地放行 vs LLM 复核」降本卡片、应用特征树命中路径与 LLM 报告对比；一键远程发语音劝阻、拉黑、信任或发起远端体检。 | P0 |

### 4.2 服务器后端（`feat/server-backend`）
| 编号 | 模块 | 详细需求描述 | 优先级 |
| :--- | :--- | :--- | :--- |
| B-00 | 多用户认证与 RBAC | 实现 JWT 登录注册（`USER`/`ADMIN`）、内置种子管理员账号初始化、设备 `device_token` 认证、设备归属行级鉴权依赖。 | P0 |
| B-01 | TTL 绑定码与在线态 | 生成 6 位绑定码写入 TTL 缓存层（生产 Redis 7 / 本地 MemoryTTLStore，`TTL=600s`），支持倒计时查询、一次性原子绑定落库 `device_bindings` 并写审计表 `device_binding_logs`；心跳写入 `TTL=45s` 减轻 PG 压力。 | P0 |
| B-02 | 两阶段混合检测、多 LLM 转移与 ML 飞轮 | 28 维特征提取 + 5 算法可插拔阶段一模型 + 后台动态可配双阈值（默认 `T_low=35 / T_high=85`）+ L1/L2 双级缓存 + `llm_providers` 多平台优先级熔断转移池（单平台额度耗尽自动无缝切备用通道，全失败降级语义兜底）+ 专属样本库自动回流与热切换。 | P0 |
| B-03 | 动态事件防抖与推送 | TTL Store `6s` 防抖限流 → 丰富 AI 研判写入 PG `security_events` → WebSocket 精准推送给**绑定了该设备的在线子女**及**在线全局管理员**。 | P0 |
| B-04 | 全局威胁情报聚合 | 每次高危应用扫描或动态事件触发时，实时增量聚合更新 PG `threat_intelligence` 表，支撑管理员社区反诈态势大屏与流氓软件定性。 | P0 |
| B-05 | 远程指令可靠投递 | 校验发送者对目标设备的控制权 → 落库 `remote_commands` → WebSocket 推送长辈端 + pending 拉取 + ACK 回执并回推发送者。 | P0 |

### 4.3 服务器 Web 前端（`feat/server-frontend`）
| 编号 | 视图/角色 | 详细需求描述 | 优先级 |
| :--- | :--- | :--- | :--- |
| W-00 | 登录/注册页 | 统一的 Web 登录与子女账号注册入口，登录后按 `role` 自动分流至「我的亲情守护台（`USER`）」或「全局社区反诈情报大屏（`ADMIN`）」。 | P0 |
| W-01 | 普通用户视图 | **仅展示当前用户绑定的长辈设备**：多设备切换器、输入 6 位绑定码新增绑定、设备实时健康分、两阶段降本漏斗图表、实时告警流、应用特征树溯源抽屉与一键语音劝阻/拉黑。 | P0 |
| W-02 | **全局管理员情报大屏** | 面向社区推广运营的综合态势总览：① 全平台接入设备数/在线数/无障碍守护开启率/累计拦截数；② **全社区两阶段特征树节省 Token 宏观统计图**；③ **社区流氓软件威胁情报 Top 排行榜**（影响设备数、触发事件数、高危权限共性、一键定性“已确认流氓/误报”）；④ 全平台最新高危拦截动态监控流（脱敏展示）与全局阈值/LLM 策略调节面板。 | P0 |

### 4.4 演示靶机 App（`feat/mock-rogue-app`）
- 维持《天天免费领鸡蛋》静态 10 项越权埋点 + 3 合 1 动态行为触发台（诱导弹窗、非法跨应用跳转、设置劫持），确保在任意设备上稳定可复现。
