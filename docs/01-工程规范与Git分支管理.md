# 01 · 工程规范与 Git 分支管理规范

> **适用范围**：`SilverGuard` 仓库全部子系统（手机端主 App、服务器后端、服务器 Web 前端、演示靶机 App、数据库与部署配置）。  
> **核心原则**：文档先行、ER 与接口契约驱动、分支隔离、严格 RBAC 权限隔离、零密钥入库、可平滑扩展至社区级真实部署。

---

## 一、 仓库整体目录规范

```text
SilverGuard/
├── README.md                     # 项目总览与文档索引
├── .gitignore                    # 全局忽略规则（Android / Python / Node / 密钥）
├── docs/                         # 全局工程规范、架构、算法、API 契约、ER 与部署文档
│   ├── 01-工程规范与Git分支管理.md
│   ├── 02-系统架构与产品需求规格书(PRD).md
│   ├── 03-两阶段混合检测算法设计(特征树+LLM).md
│   ├── 04-前后端与移动端API及WebSocket接口契约.md
│   ├── 05-数据库设计与服务器部署方案.md
│   ├── 06-UI交互设计规范与靶机测试方案.md
│   ├── 07-开发里程碑与期末交付清单.md
│   ├── 08-后端核心业务流程与状态机设计.md
│   └── 09-Web前端架构与页面交互规格书.md
├── server-backend/               # [分支 feat/server-backend] FastAPI + PostgreSQL 18 (16表) + TTL缓存层 + 多平台LLM转移池 + 5算法ML引擎
├── server-frontend/              # [分支 feat/server-frontend] Vue 3 + Vite + ECharts（普通用户端 + 全局管理员情报大屏）
├── android-app/                  # [分支 feat/android-app] 《银龄守护盾》Android 主应用（长辈端 / 子女多设备登录端）
├── mock-rogue-app/               # [分支 feat/mock-rogue-app] 《天天免费领鸡蛋》演示靶机 App
└── deploy/                       # [可选服务器上线编排] Nginx 反向代理 / Linux 服务部署脚本
```

---

## 二、 Git 分支治理策略

### 2.1 分支清单与职责边界

| 分支名 | 基线来源 | 职责与允许修改范围 | 合并门槛 |
| :--- | :--- | :--- | :--- |
| `main` | 初始提交 | 稳定主干与文档权威基线；**禁止直接向 `main` 提交未验收业务代码** | 仅通过验收后的 `--no-ff` Merge 合入 |
| `feat/server-backend` | `main` | 仅修改 `server-backend/`（纯 Windows `uv` + 原生 PostgreSQL 18 运行，支持配置切换 Redis 7） | 通过 Alembic 16 表迁移、RBAC 隔离、TTL 绑定码、多平台 LLM 熔断转移、5 算法 ML 训练切换与全量 `pytest` 测试 |
| `feat/server-frontend` | `main` | 仅修改 `server-frontend/` 与 `deploy/nginx*` | 通过 `npm run build` 且完成普通用户视图与全局管理员情报大屏联调 |
| `feat/android-app` | `main` | 仅修改 `android-app/` | 通过 Gradle 编译、双角色认证/绑定/无障碍拦截与模拟器端到端验收 |
| `feat/mock-rogue-app` | `main` | 仅修改 `mock-rogue-app/` | 通过 APK 编译安装及 3 项动态流氓行为触发验证 |

> **契约变更纪律**：
> - 凡涉及数据表字段、Redis Key 或 REST/WS 契约变更，必须先修订 `docs/04` 与 `docs/05` 并合入/同步各分支，严禁前后端与移动端各自私改字段。

### 2.2 Git Commit 提交规范（Conventional Commits）

统一遵循 `<type>(<scope>): <subject>`：
- `docs(spec)`: 架构、ER、API 契约与规范文档变更
- `feat(backend|frontend|android|mock)`: 新功能实现
- `fix(...)`: 缺陷修复与兼容性修复
- `refactor(...)`: 重构与性能优化
- `chore(deploy)`: Docker Compose、Nginx、Alembic 迁移配置
- `test(e2e)`: 单元测试与端到端联调验证

---

## 三、 各子系统工程规范

### 3.1 服务器后端（`server-backend/`）
- **核心技术栈**：Python 3.11+（本机 3.13.9，使用 **`uv`** + `pyproject.toml` + `uv.lock` 管理环境）+ FastAPI + Uvicorn + **PostgreSQL 18**（`SQLAlchemy 2.0 Async` + `asyncpg` + `Alembic`）+ 可插拔 TTL 缓存层（生产 **Redis 7** / 纯 Windows 零依赖内存 TTL 兜底）+ **`scikit-learn` + `joblib`**（专属恶意特征库与多算法可插拔 ML 框架）+ `PyJWT` + `bcrypt` + `httpx`。
- **分层目录规范**：
  - `app/core/`: 配置（`config.py`）、JWT/Refresh/bcrypt/DeviceToken 鉴权依赖（`security.py`）、PostgreSQL 连接池（`db.py`）、TTL 缓存抽象与 Redis/Memory 双实现（`ttl_store.py`）、统一异常处理与请求链路日志（`exceptions.py`）
  - `app/models/`: SQLAlchemy 2.0 ORM 模型（严格对应 `docs/05` 的 16 张表，含 `llm_providers`）
  - `app/schemas/`: Pydantic v2 请求/响应契约模型（严格对应 `docs/04` 统一响应信封与分页规范）
  - `app/ml/`: 28 维特征工程（`features.py`）、5 种可插拔评分器策略（`scorers.py`）、专属样本库训练/交叉验证/模型注册与热切换中心（`registry.py`）、60 条适老种子语料（`seed_corpus.py`）
  - `app/services/`: 双阈值混合检测与多供应商 LLM 熔断转移池（`llm_gateway.py` + `detection_pipeline.py`）、动态策略读取（`policy_store.py`）、威胁情报聚合（`intelligence.py`）、权限路由 WebSocket（`ws_manager.py`）、启动种子初始化（`bootstrap.py`）
  - `app/api/`: 严格按 `/api/v1/{auth|elder|guardian|admin}` 分角色隔离路由
  - `alembic/`: PostgreSQL 18（16 表）版本化迁移脚本
- **安全与权限红线**：
  1. 密码必须采用 `bcrypt` 加盐哈希入库；设备凭证 `device_token` 入库必须存 SHA-256 哈希；
  2. 所有普通用户接口必须通过 `verify_device_access(current_user, device_id, db)` 校验 `device_bindings` 有效绑定记录，否则强制返回 `403 Forbidden`；
  3. 所有 `/api/v1/admin/*` 接口必须通过 `require_admin(current_user)` 校验 `role == 'ADMIN'`，普通用户访问一律 `403 Forbidden`；
  4. 6 位亲情绑定码严格存 TTL 缓存层（生产 Redis 7 / 纯 Windows 内存 TTL）并强制设置 `TTL = 600s`（10 分钟过期），成功绑定后立即消费删除。

### 3.2 服务器 Web 前端（`server-frontend/`）
- **核心技术栈**：Vue 3（`<script setup>` + TypeScript）+ Vue Router + Pinia + Vite + Tailwind CSS + ECharts。
- **权限路由守卫**：未登录跳转 `/login`；`USER` 登录默认进入 `/guardian`（仅展示自己名下的长辈设备列表与监控看板），禁止访问 `/admin/*`；`ADMIN` 登录可进入 `/admin/intelligence`（全局社区反诈情报总览大屏）并可切换监管视图。

### 3.3 Android 客户端（`android-app/` & `mock-rogue-app/`）
- **核心技术栈**：Kotlin + Jetpack Compose + Material 3 + Coroutines + OkHttp（REST + WebSocket），`minSdk = 24`，`compileSdk = 37`（`targetSdk = 37`）。
- **认证与安全存储**：
  - 长辈端首次启动自动调用 `/api/v1/elder/register` 获取永久 `device_id` + `device_token` 并安全存入 `SharedPreferences`；每次需要绑定子女时再点击生成 10 分钟有效的 6 位绑定码（界面带倒计时显示！）；
  - 子女端必须登录账号获取 JWT Token，支持在顶部切换名下绑定的多台长辈设备，也可随时输入新的 6 位绑定码添加新设备。
- **Android 13~16 兼容红线**：`network_security_config.xml`、`FOREGROUND_SERVICE_DATA_SYNC`、`QUERY_ALL_PACKAGES`、无障碍 `TYPE_ACCESSIBILITY_OVERLAY` 优先弹窗 + `ElderAlertActivity` 兜底。

---

## 四、 零密钥入库与期末纯净源码打包红线

1. **零密钥入库与配置分层**：`.env` 仅存放基础设施启动凭证（`DATABASE_URL`、`JWT_SECRET`、`APP_MASTER_KEY` 等，严禁提交 Git）；业务策略阈值与多平台大模型 API Key 统一由 PostgreSQL `system_configs` 与加密表 `llm_providers` 后台动态管理，严禁将业务阈值或单一 LLM 供应商硬编码在 `.env`。
2. **靶机无害承诺**：`mock-rogue-app` 仅声明演示权限并触发本地弹窗/跳转模拟，绝不采集或上传任何真实个人敏感数据。
3. **纯净源码打包**：最终提交课程平台的 `<学号>+<姓名>.zip` 严格排除 `.gradle/`、`build/`、`node_modules/`、`dist/`、`.venv/`、`server-backend/artifacts/`、`__pycache__/`、`.jar`、`.so`、`*.joblib`、`*.db`、`.env`、`.git/`。
