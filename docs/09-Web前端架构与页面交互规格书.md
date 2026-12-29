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
- **视觉**：左右分栏精致卡片（面向家庭用户的温润适老反诈文案，不暴露内部算法/双阈值/RBAC 等研发术语）；
- **交互**：
  - 注册页自动拉取 `GET /api/v1/communities` 选择所属社区，调用 `POST /api/v1/auth/register`；
  - 登录页调用 `POST /api/v1/auth/login`（`client_type: "web"`），若触发 `429 AUTH_LOGIN_LOCKED` 展示友好等待倒计时；
  - 底部提供便捷的示范家庭账号快速填充（`demo_child_a` / `demo_child_b`，绝不预置管理员口令）。

### 4.2 普通子女端 · 我的亲情守护台（`/guardian`，严格去技术化 C 端视角）
> **信息分层纪律**：普通用户页面**不展示** ML 算法名、阶段一/二引擎路径、双阈值、Token 降本率、RBAC 等内部技术细节，全部收敛至全局管理员后台。
- **双栏舒展布局（左主工作区 + 右侧设备列表栏）**：
  - **顶栏**：极简展示品牌名、守护在线灯、用户昵称、修改密码与退出（不放冗余角色标签）；
  - **右侧栏**：干净的「我的家人设备」切换卡（显示在线点、亲情称呼、健康分与高危数 +「绑定长辈手机」按钮）+「当前设备信息」卡（称呼、型号、系统、最近同步及改备注/绑定记录/解绑入口）；
  - **左侧主区顶部 · 单一状态汇总卡**：大号健康分 + 一句话直观安全结论 + 4 项轻量内联数字（高危应用、已拉黑、近 24 小时拦截、实时防护状态）+ 单一主操作按钮「远程体检」；
  - **左侧主区下方 · 简洁三页签卡**：
    1. **应用安全体检**：按风险从高到低置顶排序，支持「全部 / 仅看风险 / 已拉黑」筛选，点击打开右侧简洁抽屉查看安全结论、涉及敏感权限、建议语音话术及「远程拉黑 / 设为信任 / 发语音提醒」；
    2. **异常拦截记录**：按时间倒序展示弹窗/跳转/设置劫持/强启阻断，未处理条目以细红竖线醒目提示，支持「标记已知晓」与「一键发语音劝阻」；
    3. **发送语音劝阻**：常用反诈话术点选 + 自定义播报内容 + 发送按钮。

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

## 五、 视觉审美与设计系统约定（90/8/2 克制 `#F5EEDC` 暖米白色系）

- **全站统一色板与低噪层级（拒绝多彩杂乱，一眼锁定风险重点）**：
  - **90% 中性底色与文字**：主画布暖米白 `#F5EEDC` ｜ 侧边栏温润燕麦 `#EFE6D2` ｜ 内容卡片象牙白 `#FDFBF5` + 柔和描边 `#E5DCC7` ｜ 正文炭黑 `#26221C` ｜ 次级暖灰 `#6E6558` ｜ 弱提示 `#968C7C`
  - **8% 单一主强调色**：松柏绿 `#2D6A4F`（仅用于主按钮与当前选中态，安全状态与次级按钮全部沉底为中性灰）
  - **2% 真实告警色**：朱砂红 `#B91C1C` / 浅粉底 `#FBECEB`（仅用于高危/极危应用与未处理告警，确保视觉焦点唯一）
  - **ECharts 图表统一色板**：`['#2D6A4F', '#C2A373', '#8D8170', '#B91C1C']`，数字全面启用 `tabular-nums` 等宽对齐。
- **空态与加载态**：所有异步列表配备清晰空态引导（如普通用户尚未绑定设备时展示简洁的「绑定长辈手机」引导卡片）。
