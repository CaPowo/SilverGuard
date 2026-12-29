# 09 · Web 前端架构与页面交互规格书（`feat/server-frontend`）

> **适用范围**：`server-frontend/`（部署于云端或本机的云端亲情守护台 + 全局管理员社区反诈情报大屏 & ML 治理台）  
> **接口对齐**：100% 严格遵循 `docs/04`（`/api/v1/*` 统一响应信封与业务错误码）与 `docs/08`（实时推送与状态机）。

---

## 一、 技术栈与工程目录规范

| 维度 | 选型 | 理由 |
| :--- | :--- | :--- |
| **核心框架** | **Vue 3.5（`<script setup lang="ts">`）+ TypeScript + Vite** | 响应式性能优异、单文件组件开发高效、类型严格对齐后端 Pydantic Schema |
| **状态与路由** | **Pinia** + **Vue Router 4** | 清晰管理认证态（JWT/Refresh）、WS 实时流、当前选中设备与全局通知 |
| **样式与组件** | **Tailwind CSS v4** + **Lucide Icons (`lucide-vue-next`)** | 轻量精致、无厚重后台模板油腻感，易做出高审美安全运营大屏与温情亲情端 |
| **可视化图表** | **ECharts 5** | 支撑两阶段降本漏斗/占比、事件类型分布、社区设备分布、4 算法 ML 指标对比柱状/雷达图 |
| **网络通信** | **Axios**（统一信封解包 + 401 Refresh 并发队列锁）+ 原生 **WebSocket**（指数退避重连 + 25s ping） | 完整接管 `/api/v1/*` 与 `/ws/v1/user` |

### 目录结构（`server-frontend/`）
```text
server-frontend/
├── index.html
├── package.json
├── vite.config.ts               # 开发代理: /api -> http://127.0.0.1:8000, /ws -> ws://127.0.0.1:8000
├── tsconfig.json
└── src/
    ├── main.ts
    ├── App.vue                  # 全局 Toast 容器 + 实时告警浮动通知条
    ├── style.css                # Tailwind 入口 + 设计系统变量
    ├── types/
    │   └── api.ts               # 严格对应 docs/04 的全部 TypeScript 接口与枚举
    ├── api/
    │   ├── http.ts              # Axios 实例 + 统一信封解包 + 401 AUTH_TOKEN_EXPIRED 无感续期队列
    │   ├── auth.ts              # /api/v1/auth/* & /api/v1/communities & /api/v1/health
    │   ├── guardian.ts          # /api/v1/guardian/*
    │   └── admin.ts             # /api/v1/admin/* & /api/v1/admin/ml/*
    ├── stores/
    │   ├── auth.ts              # 登录态、role、access/refresh token、自动恢复 /auth/me
    │   ├── realtime.ts          # /ws/v1/user 长连接状态、心跳、实时事件总线
    │   └── toast.ts             # 全局成功/警告/错误/实时告警弹窗队列
    ├── router/
    │   └── index.ts             # 路由表 + RBAC 导航守卫（未登录/USER/ADMIN 严格隔离）
    ├── layouts/
    │   ├── GuardianLayout.vue   # 普通子女端暖米白顶部导航栏布局 (#F5EEDC / #FDFBF5)
    │   └── AdminLayout.vue      # 全局管理员温润燕麦亚麻侧边栏布局 (#EFE5CE / #F5EEDC)
    ├── components/
    │   ├── EChartBox.vue        # 自适应 ResizeObserver 的 ECharts 封装组件
    │   ├── RiskBadge.vue        # SAFE / MEDIUM / HIGH / CRITICAL 统一语义徽章
    │   ├── PaginationBar.vue    # 对应后端 pagination {page, page_size, total, total_pages}
    │   └── BindDeviceModal.vue  # 6 位绑定码输入弹窗（含关系备注、429/400 错误码提示）
    └── views/
        ├── LoginView.vue        # 统一登录/注册页（双角色自动分流）
        ├── ForbiddenView.vue    # 403 无权访问页
        ├── guardian/
        │   └── GuardianDashboardView.vue   # 子女端多设备守护看板 + 事件流 + 应用抽屉 + 语音劝阻
        └── admin/
            ├── AdminOverviewView.vue       # 全局社区反诈情报大屏（KPI + 3张ECharts + Top威胁 + 脱敏实时流）
            ├── AdminThreatsView.vue        # 社区威胁情报库分页 + 一键定性（CONFIRMED_ROGUE/FALSE_POSITIVE）
            ├── AdminMlLabView.vue          # 专属特征库管理 + 批量导入 + 4算法训练对比 + 热切换 + 5算法沙箱
            ├── AdminLlmPoolView.vue        # 多平台 LLM 故障转移池（加密Key新增/优先级/额度/连通测试/解除熔断）
            ├── AdminConfigsView.vue        # 后台热配动态策略（双阈值滑块、TTL、防爆破、词库标签编辑、社区管理）
            └── AdminAuditLogsView.vue      # 管理员敏感操作审计日志（展开查看 before/after JSON）
```

---

## 二、 路由表与 RBAC 导航守卫矩阵

| 路由路径 | 视图组件 | 访问权限 | 未授权处理 |
| :--- | :--- | :---: | :--- |
| `/login` | `LoginView.vue` | 公开 | 已登录时按角色自动跳转 `/admin/intelligence` 或 `/guardian` |
| `/guardian` | `GuardianDashboardView.vue` | `USER` \| `ADMIN` | 未登录跳 `/login` |
| `/admin/intelligence` | `AdminOverviewView.vue` | **仅 `ADMIN`** | `USER` 访问重定向 `/403` |
| `/admin/threats` | `AdminThreatsView.vue` | **仅 `ADMIN`** | `USER` 访问重定向 `/403` |
| `/admin/ml-lab` | `AdminMlLabView.vue` | **仅 `ADMIN`** | `USER` 访问重定向 `/403` |
| `/admin/llm-pool` | `AdminLlmPoolView.vue` | **仅 `ADMIN`** | `USER` 访问重定向 `/403` |
| `/admin/configs` | `AdminConfigsView.vue` | **仅 `ADMIN`** | `USER` 访问重定向 `/403` |
| `/admin/audit-logs` | `AdminAuditLogsView.vue` | **仅 `ADMIN`** | `USER` 访问重定向 `/403` |
| `/403` | `ForbiddenView.vue` | 登录态可见 | 提供返回本人主页按钮 |

---

## 三、 HTTP 客户端与 WebSocket 容错契约

### 3.1 Axios 响应拦截器（`src/api/http.ts`）
1. **自动附带认证**：请求拦截器从 `useAuthStore()` 读取 `access_token`，注入 `Authorization: Bearer <token>`；
2. **统一信封解包**：当 `res.data.code === "OK"` 时直接返回 `res.data.data`，业务代码无需重复写 `res.data.data`；
3. **401 无感续期（并发队列防雪崩）**：
   - 当捕获 `HTTP 401` 且 `code === "AUTH_TOKEN_EXPIRED"` 且存在 `refresh_token`：
   - 第一个触发的请求设置 `isRefreshing = true`，调用 `POST /api/v1/auth/refresh` 获取新令牌，其余并发 401 请求进入等待队列，刷新成功后全部用新 Token 自动重放；
   - 若刷新失败（`AUTH_REFRESH_INVALID`），清空登录态并跳转 `/login`；
4. **错误码友好映射**：自动将 `AUTH_LOGIN_LOCKED`（带 `retry_after_seconds`）、`BIND_RATE_LIMITED`、`BIND_CODE_EXPIRED_OR_INVALID`、`RBAC_DEVICE_FORBIDDEN`、`ML_INSUFFICIENT_SAMPLES` 转为清晰中文 Toast 提示。

### 3.2 WebSocket 实时连接管理（`src/stores/realtime.ts`）
- 认证成功后连接 `ws(s)://<host>/ws/v1/user?token=<access_token>`（开发态走 Vite `/ws` 代理）；
- 心跳：每 `25s` 发送 `"ping"`，收到 `PONG` 更新在线灯；
- 断线重连：指数退避 `1s → 2s → 4s → 8s → 最大 15s`，退出登录时主动关闭不重连；
- 事件分发：
  - `NEW_EVENT`：右上角弹出红色告警卡片（显示长辈设备行为标题 + 快速跳转），并通知当前守护看板即时刷新；
  - `SCAN_COMPLETED` / `STATUS_UPDATE` / `COMMAND_ACKED`：通知当前守护看板刷新状态与指令回执；
  - `ADMIN_THREAT_UPDATE`：全局管理员情报大屏顶部实时流插入最新一条脱敏高危告警并刷新 KPI。

---

## 四、 核心页面功能与接口精确映射

### 4.1 统一登录 / 注册页（`/login`）
- **视觉**：左右分栏或居中精致卡片（左侧展示“银龄守护盾 · 科技适老反诈”品牌与核心亮点，右侧登录/注册 Tab 切换）；
- **交互**：
  - 注册页自动拉取 `GET /api/v1/communities` 选择所属社区，调用 `POST /api/v1/auth/register`；
  - 登录页调用 `POST /api/v1/auth/login`（`client_type: "web"`），若触发 `429 AUTH_LOGIN_LOCKED` 展示醒目锁定倒计时；
  - 底部提供便捷的**示范体验填充提示**（说明示范普通账号 `demo_child_a` / `demo_child_b`，不硬编码管理员密码，保证安全规范）。

### 4.2 普通子女端 · 我的亲情守护台（`/guardian`）
- **顶栏多设备控制区**：
  - 设备切换胶囊列表（来自 `GET /api/v1/guardian/devices`）：每个胶囊显示 `relation_label`、在线绿/灰点、健康分；
  - 「+ 绑定长辈设备」按钮 → 弹窗输入 6 位时效绑定码与称呼备注（`POST /api/v1/guardian/bindings`）；
  - 当前设备操作：修改备注（`PATCH /api/v1/guardian/bindings/{id}`）、查看绑定审计日志抽屉（`GET /api/v1/guardian/devices/{id}/binding-logs`）、解绑设备（`DELETE /api/v1/guardian/bindings/{id}`）；
  - 顶栏右侧：WS 实时连接灯 + 当前用户名 + 修改密码弹窗（`PATCH /api/v1/auth/password`）+ 退出登录（`POST /api/v1/auth/logout`）。
- **核心 KPI 四卡（来自 `GET /api/v1/guardian/devices/{id}/overview`）**：
  1. 安全健康分（大字 + 颜色动态切换：≥80 翠绿 / 60~79 琥珀 / <60 警示红）+ 在线与无障碍守护态；
  2. 高危应用数 & 已远程拉黑数；
  3. 近 24 小时动态拦截次数；
  4. **两阶段 ML 成本节省卡**：`token_saved_percent%`（展示 `激活算法`、`ML直出数 / 缓存复用数 / LLM复核数`）。
- **三块业务主体**：
  1. **远程大字语音劝阻卡**：快捷反诈话术芯片（如“妈，领鸡蛋软件是骗人的，千万别点允许！”）+ 自定义输入框 + 一键发送（`POST /api/v1/guardian/devices/{id}/commands` `VOICE_WARN`）+ 远程发起体检按钮（`TRIGGER_SCAN`）；
  2. **实时安全事件时间线**：按时间倒序展示 `AD_POPUP / SETTINGS_HIJACK / ILLEGAL_JUMP / BLOCKED_LAUNCH`，可展开查看捕获文案、跳转链与 AI 研判，提供「标记已处置」（`POST /api/v1/guardian/events/{event_id}/handle`）与「一键语音劝阻」；
  3. **应用静态体检审计表 + 侧边溯源抽屉**：展示风险分、阶段一算法得分、高危权限标签与拉黑/信任态；点击任意应用打开抽屉，同屏对比**「传统指纹黑名单」vs「阶段一 ML 特征贡献因子」vs「阶段二 LLM 语义背离报告」**，并提供「远程拉黑拦截（`BLOCK_APP`）」「标记信任（`TRUST_APP`）」按钮。

### 4.3 全局管理员 · 6 大治理页面（`/admin/*`，温润米白编辑级运营风）
1. **`/admin/intelligence` 社区反诈情报总览大屏**（`GET /api/v1/admin/intelligence/overview`）：
   - 顶排 5 张宏观 KPI（总用户 / 接入与在线设备 / 守护开启率 / 今日拦截与极危数 / 样本库与模型数）；
   - 中排 3 张 **ECharts 图表**：① 全平台两阶段 Token 降本构成图（ML 直出 vs 缓存复用 vs LLM 触发）；② 4 类流氓行为事件分布柱状/环形图；③ 按社区设备分布柱状图；
   - 底排左栏：社区高危流氓软件 Top 10 排行（点击直达定性）；底排右栏：WebSocket 实时滚动的脱敏高危告警流。
2. **`/admin/threats` 社区威胁情报库**（`GET/PATCH /api/v1/admin/intelligence/threats`）：
   - 状态筛选（全部 / 观察中 / 确证流氓 / 误报）+ 分页列表 + 一键定性弹窗（带定性说明，确认后立即生效全社区 0-Token 联防并回流黄金训练样本）。
3. **`/admin/ml-lab` 专属特征库与 5 算法沙箱实验室**（`/api/v1/admin/ml/*`）：
   - **板块 A · 5 算法同屏沙箱预测器（`POST /predict-preview`）**：提供 3 个预设一键填充案例（《免费领鸡蛋》/《伪装清理大师》/《正规计算器》）及自定义应用名、侧载开关、12 项权限勾选 → 点击运行立即展示 `rule_tree / LR / RF / GBDT / MLP` 五个模型的横向评分条、恶意概率与各自 Top 特征贡献因子；
   - **板块 B · 多算法训练与模型版本注册中心（`GET /models` + `POST /train` + `POST /models/{id}/activate`）**：勾选参与训练的算法一键训练，用 **ECharts 分组柱状图**对比 4 算法 `Accuracy / Precision / Recall / F1 / CV-F1 / ROC-AUC`，列表中点击「激活上线」实现零停机热切换；
   - **板块 C · 专属特征样本库（`GET/POST /samples` + `POST /samples/bulk`）**：按标签/来源筛选分页浏览 28 维样本，支持单条录入或粘贴 JSON 批量导入。
4. **`/admin/llm-pool` 多平台 LLM 故障转移池**（`/api/v1/admin/llm-providers/*`）：
   - 展示全部已配置供应商（按优先级排序）：模型名、脱敏 Key（`sk-****`）、今日 Token 进度条、状态徽章（健康 / 熔断冷却中 / 已停用）、最近报错 `last_error`；
   - 支持「新增供应商」「编辑（改优先级/额度/换 Key）」「启停切换」「测试连通（实时展示 latency ms）」「解除熔断」「删除」。
5. **`/admin/configs` 系统动态策略与社区管理**（`GET/PUT /api/v1/admin/configs` + `GET/POST /communities`）：
   - 表单分区实时热配：主动学习双阈值（`ml_threshold_low` / `ml_threshold_high`）、样本回流高低分、绑定码/心跳/防抖 TTL、防爆破登录与绑定码限流、Stage-2 LLM 总开关与 `llm_fallback_on_all_failed` 开关、动态诱导/设置敏感词标签增删；
   - 下方社区管理卡片：查看已有社区并新增社区（`POST /api/v1/admin/communities`）。
6. **`/admin/audit-logs` 全平台设备与操作审计**（`GET /api/v1/admin/devices` + `GET /api/v1/admin/events` + `GET /api/v1/admin/audit-logs`）：
   - Tab 切换查看「管理员操作审计日志（展开看 `before_state / after_state`）」「全平台设备态势分页表」「全平台告警事件分页检索」。

---

## 五、 视觉审美与设计系统约定（统一 `#F5EEDC` 温润米白色系）

- **全站统一色板（告别沉重深蓝网管风，呈现温润、克制、护眼、高级的适老守护质感）**：
  - **主画布底色**：暖米白 `#F5EEDC`
  - **侧边栏 / 顶栏 / 次级容器**：燕麦亚麻 `#EFE5CE` / `#EAE0C8`
  - **内容卡片表面**：亮象牙白 `#FDFBF5` + 暖沙描边 `#E2D5B8` / 悬停 `#D4C39E`
  - **文字层级**：主正文深胡桃炭黑 `#2C261F` ｜ 次级暖灰 `#6E6455` ｜ 弱提示 `#8F8472`
  - **品牌与语义点缀**：松柏守护绿 `#2D6A4F`（主按钮 / 安全状态）｜ 暖赭石金 `#B07D3C`（管理与模型高亮）｜ 鼠尾草青 `#4D8B86`（图表辅色）｜ 暖琥珀 `#B45309`（中危）｜ 陶土橘红 `#C2410C`（高危）｜ 朱砂暗红 `#B91C1C`（极危）
  - **ECharts 图表统一色板**：`['#2D6A4F', '#B07D3C', '#4D8B86', '#C86D44', '#B91C1C']`，数字全面启用 `tabular-nums` 等宽对齐。
- **空态与加载态**：所有异步表格/图表配备柔和暖米白骨架屏或加载指示器，无数据时展示清晰引导（如普通子女尚未绑定设备时展示醒目的“输入长辈 6 位绑定码开始守护”卡片）。
