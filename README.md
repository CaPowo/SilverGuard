# 银龄守护盾（SilverGuard）

> **面向老年人的手机流氓软件行为监测、两阶段混合 AI 研判、多用户亲情协同与社区反诈情报系统**  
> 《移动应用开发》课程期末综合设计与开发项目（按社区实际推广标准设计）

---

## 一、 项目简介

针对老年人使用智能手机时频遭“免费领鸡蛋 / 走路领红包 / 强力清理”等伪装流氓软件诱导安装、恶意弹广告、非法跨应用跳转、劫持系统无障碍/安装权限以及窃取短信验证码和剪贴板隐私等痛点，**银龄守护盾（SilverGuard）** 构建了覆盖**端—云—多用户亲情端—社区情报管理台**的完整生产级闭环：

1. **两阶段分级漏斗与专属 ML 特征库飞轮（低成本 + 越用越准）**：
   - **阶段一 · 28 维特征工程 + 5 算法可插拔 ML 初筛（0 Token、毫秒级）**：支持 `rule_tree` / `logistic_regression` / `random_forest` / `gbdt` / `mlp` 五种算法一键训练对比与零停机热切换，约 80%~92% 常规应用在安全区（`< T_low=35`）本地直接放行；
   - **阶段二 · 三区间双阈值（后台动态可配，默认 `T_low=35 / T_high=85`）+ 多平台 LLM 熔断转移池**：仅对灰区或首次极高危未缓存样本，经 **L1 TTLStore + L2 PostgreSQL 双级缓存**后按优先级轮询 `llm_providers` 多平台池（DeepSeek / Qwen / GLM / Ollama 自动熔断转移，无可用平台优雅降级语义兜底），并将高置信裁决回流 `app_feature_samples` 专属特征库反哺重训。
2. **Android 底层实时行为防护**：基于 `AccessibilityService`（无障碍服务）+ `ForegroundService`（前台保活），实时监测拦截**恶意诱导弹窗、非法跨应用跳转、系统设置劫持与黑名单应用重启**，配合**适老化高对比遮罩 + TTS 语音播报 + 一键返回安全桌面**。
3. **生产级存储与多用户 RBAC 权限体系（PostgreSQL 18 · 16 表 + 可插拔 TTL 缓存层）**：
   - **可插拔 TTL 缓存层（生产 Redis 7 / 纯 Windows 零依赖内存 TTL）** 治理 **动态 TTL（默认 10 分钟）过期、用完即焚的 6 位亲情绑定码**、设备在线心跳、L1 热点缓存、事件防抖与防爆破限流；
   - **PostgreSQL 18（16 张核心表 + `JSONB` 索引 + Alembic 迁移）** 承载社区级高并发数据持久化、多平台加密 LLM 供应商池、动态策略配置、多端会话审计与专属特征样本库；
   - **双角色权限隔离**：普通子女用户（`USER`）登录后仅可见、可管控自己名下已绑定的长辈设备（支持多设备/多子女共管）；全局管理员（`ADMIN`）拥有**社区级综合反诈情报汇总大屏与 ML 模型治理台**，实时聚合全平台流氓软件传播排行、Token 节省大盘与社区联防定性。
4. **可控无害答辩靶机**：配套自研演示靶机 App《天天免费领鸡蛋》，内置静态越权埋点与 3 类动态流氓行为一键触发台。

---

## 二、 仓库模块与分支规划

| 分支名称 | 对应目录 | 负责子系统 | 核心技术栈 |
| :--- | :--- | :--- | :--- |
| **`main`** | `docs/`, `README.md` | 全局工程规范、ER/API 文档基线与稳定发布主干 | Markdown + Mermaid |
| **`feat/server-backend`** | `server-backend/` | 服务器后端（`/api/v1` + WS + 16表 PG + TTL 缓存 + 多平台 LLM 转移池 + 5算法 ML 飞轮 + RBAC） | Python 3.13 (`uv`) + FastAPI + **PostgreSQL 18** + Redis/TTLStore + SQLAlchemy 2.0 + Alembic + scikit-learn |
| **`feat/server-frontend`** | `server-frontend/`, `deploy/` | 服务器 Web 前端（普通子女亲情监控台 + 全局管理员社区情报大屏） | Vue 3 + Vite + TypeScript + Tailwind CSS + ECharts |
| **`feat/android-app`** | `android-app/` | 手机端主 App 本体（长辈守护模式 + 子女多设备登录监护模式） | Kotlin + Jetpack Compose + Material 3 + OkHttp + AccessibilityService + TTS |
| **`feat/mock-rogue-app`** | `mock-rogue-app/` | 演示靶机 App（《天天免费领鸡蛋》） | Kotlin + Jetpack Compose（静态权限埋点 + 动态行为触发台） |

---

## 三、 工程规范与设计文档索引

| 序号 | 文档名称 | 核心内容 |
| :--- | :--- | :--- |
| 01 | [01-工程规范与Git分支管理.md](docs/01-工程规范与Git分支管理.md) | 目录规范、分支策略、Commit 规范、各端代码规范、安全与纯净源码包红线 |
| 02 | [02-系统架构与产品需求规格书(PRD).md](docs/02-系统架构与产品需求规格书(PRD).md) | 四端生产架构、多用户 RBAC（普通用户/全局管理员）与 P0/P1 需求矩阵 |
| 03 | [03-两阶段混合检测算法设计(特征树+LLM).md](docs/03-两阶段混合检测算法设计(特征树+LLM).md) | 28 维专属恶意特征库、可插拔 5 算法 ML 框架（rule_tree/LR/RF/GBDT/MLP）、主动学习三区间漏斗与数据飞轮 |
| 04 | [04-前后端与移动端API及WebSocket接口契约.md](docs/04-前后端与移动端API及WebSocket接口契约.md) | `/api/v1/{auth\|elder\|guardian\|admin}` 统一信封、错误码字典、分页、多平台 LLM 池与全量逐字段出入参契约 |
| 05 | [05-数据库设计与服务器部署方案.md](docs/05-数据库设计与服务器部署方案.md) | **PostgreSQL 18 完整 16 表 ER 图**、`.env` 与 `system_configs/llm_providers` 配置边界及纯 Windows `uv` 指南 |
| 06 | [06-UI交互设计规范与靶机测试方案.md](docs/06-UI交互设计规范与靶机测试方案.md) | 长辈端/子女端/Web（普通用户+管理员大屏）交互设计、靶机埋点与含 RBAC/TTL/ML 的验收用例 |
| 07 | [07-开发里程碑与期末交付清单.md](docs/07-开发里程碑与期末交付清单.md) | 分支推进排期、验收门槛、期末报告章节与纯净源码打包清单 |
| 08 | [08-后端核心业务流程与状态机设计.md](docs/08-后端核心业务流程与状态机设计.md) | 6 条核心业务完整时序图（含防爆破/多供应商熔断/样本回流）与 4 大核心状态机 |
| 09 | [09-Web前端架构与页面交互规格书.md](docs/09-Web前端架构与页面交互规格书.md) | Vue 3 + Vite + ECharts 工程目录、RBAC 路由守卫、Axios 无感续期、WS 同步与 8 大页面接口映射 |
