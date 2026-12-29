# 03 · 混合智能检测架构（专属恶意特征库 + 可插拔多算法 ML + 主动学习 LLM 飞轮）

> **核心设计理念**：不将阶段一检测死绑在单一规则或单一决策树上，而是构建**「统一特征工程 + 可插拔多算法机器学习框架 + 主动学习三区间漏斗 + 专属恶意样本特征库数据飞轮」**。
> - 冷启动期：零样本即可用（可解释规则特征树基线 + 内置精选种子特征语料）；
> - 运营期：社区设备扫描与管理员定性持续反哺专属样本库 `app_feature_samples`，一键重训对比 **逻辑回归（LR）/ 随机森林（RF）/ 梯度提升树（GBDT）/ 多层感知机（MLP）** 等多种主流算法并热切换激活，实现**模型越用越准、灰色不确定区越来越窄、LLM Token 成本随时间持续收敛**！

---

## 一、 端云闭环数据飞轮总览

```mermaid
flowchart TD
    Start["输入: 设备上报应用画像\n(名称/包名/安装来源/权限/自启组件/敏感行为)"] --> Community{"1. 社区联防快查\nthreat_intelligence\n已定性为 CONFIRMED_ROGUE?"}
    Community -->|"命中社区确认流氓包"| CommunityHit["0-Token 直接判极危 (98分)\n下发社区联防警示"]
    Community -->|"未定性 / 新变种"| FE["2. 统一特征提取器 FeatureExtractor\n输出固定 28 维数值特征向量 x"]
    FE --> MLScorer["3. 阶段一 · 可插拔 ML 分类器\n(当前激活模型: rule_tree / LR / RF / GBDT / MLP)\n输出恶意概率 score ∈ [0, 100] + 特征贡献解释"]
    MLScorer --> Zone{"4. 三区间双阈值路由闸门\nT_low=35 / T_high=85"}

    Zone -->|"安全区: score < 35"| FastSafe["直接放行 (0 Token)\n约 80%~92% 常规应用"]
    Zone -->|"灰色不确定区: 35 ≤ score < 85\n(或高危首次未缓存样本)"| Cache{"5. 双级缓存查询\nL1 TTLStore -> L2 PG llm_cache"}
    Zone -->|"极高危区: score ≥ 85\n且命中同类缓存"| FastBlock["高置信拦截 (0 Token)"]

    Cache -->|"命中缓存"| CacheRet["返回缓存结论 (0 Token)"]
    Cache -->|"未命中"| LLM["6. 阶段二 · LLM 语义二次确认\n分析宣称用途与敏感权限语义背离\n(无 Key/超时自动降级语义兜底)"]
    LLM --> Feedback["7. 主动学习样本回流\n写入专属特征库 app_feature_samples\n(label + feature_vector + confidence)"]
    AdminVerdict["管理员社区定性 / 子女拉黑反馈\n(最高置信权重)"] --> Feedback
    Feedback --> Retrain["8. 离线/一键增量重训流水线\n横向评估 LR / RF / GBDT / MLP\n记录 F1 / AUC 到 ml_model_versions"]
    Retrain -.->|"择优热切换激活新模型版本"| MLScorer
```

---

## 二、 统一特征工程（28 维结构化特征向量 `FeatureVector v1`）

所有机器学习算法共享同一套确定性特征提取器 `FeatureExtractor`（版本标记 `v1`，保障训练与在线推理特征严格对齐）：

| 特征分组 | 维数 | 具体特征字段（`feature_vector` JSONB 键名） | 安全语义 |
| :--- | :---: | :--- | :--- |
| **1. 来源与安装渠道** | 2 | `is_sideloaded`, `is_trusted_prefix` | 侧载 APK 是老年人中招最主要入口 |
| **2. 命名语义特征** | 5 | `bait_keyword_hits`, `utility_keyword_hits`, `comm_keyword_hits`, `app_name_len`, `has_promo_number` | 刻画“领鸡蛋/领红包/清理大师/送30枚”等适老诈骗命名模式 |
| **3. 权限总量特征** | 3 | `total_perm_count`, `high_risk_perm_count`, `high_risk_perm_ratio` | 权限申请规模与高危权限占比 |
| **4. 敏感权限二值向量** | 12 | `perm_read_sms`, `perm_receive_sms`, `perm_send_sms`, `perm_read_call_log`, `perm_read_contacts`, `perm_system_alert_window`, `perm_request_install`, `perm_accessibility`, `perm_boot_completed`, `perm_fine_location`, `perm_record_audio`, `perm_read_phone_state` | 细粒度刻画短信验证码窃取、通讯录窃取、弹窗与静默安装能力 |
| **5. 运行时/行为信号** | 2 | `behavior_clipboard`, `behavior_boot_receiver` | 剪贴板探测、显式导出开机广播组件 |
| **6. 跨维交叉矛盾特征** | 4 | `cross_bait_x_sms_call`, `cross_bait_x_overlay_install`, `cross_utility_x_comm_priv`, `cross_sideload_x_high_risk` | **最核心判别特征**：显式捕捉“福利/工具外衣 × 通信隐私/劫持能力”的语义矛盾 |

---

## 三、 可插拔多算法机器学习框架（Strategy Pattern）

后端通过抽象基类 `BaseRiskScorer` 统一封装所有阶段一模型，输入 28 维向量 `x`，统一返回 `ScorePrediction(score: int, probability: float, algorithm: str, model_version: str, explanations: list[str], domain: str)`：

| 算法标识 (`algorithm`) | 底层实现 | 适用阶段与核心优势 | 可解释性输出 |
| :--- | :--- | :--- | :--- |
| **`rule_tree`** | 4 分支显式加权决策特征树 | **冷启动零样本基线**；确定性强、零训练依赖、永远可作为兜底 | 输出每条命中的子树决策路径（`tree_paths`） |
| **`logistic_regression`** | `sklearn.linear_model.LogisticRegression` (L2 + StandardScaler) | **线性基准模型**；训练毫秒级、防过拟合，适合报告算法对比基线 | 输出权重贡献 Top-5 正/负特征系数 |
| **`random_forest`** | `sklearn.ensemble.RandomForestClassifier` | **小样本主力推荐**；对几十~数百条特征样本鲁棒性极高，非线性表达强 | 输出全局 `feature_importances_` 与样本命中高危特征 |
| **`gbdt`** | `sklearn.ensemble.GradientBoostingClassifier` | **高精度主力模型**；梯度提升树最擅长挖掘“名称 × 权限”高阶交叉特征 | 输出提升树特征重要度与命中因子 |
| **`mlp`** | `sklearn.neural_network.MLPClassifier` (StandardScaler + 2 层隐层) | **神经网络对比维度**；展示浅层深度学习在表格特征上的表现对比 | 输出输入特征显著性贡献与校准概率 |

### 专属恶意样本特征库（`app_feature_samples`）与自动化重训闭环
1. **样本来源与权重分级**：
   - `ADMIN_CONFIRMED`（全局管理员定性流氓/误报）：置信权重 `1.0`（黄金真值）；
   - `LLM_VERIFIED`（阶段二 LLM 高置信裁决，如 `risk_score >= 80` 标 `1`、`<= 20` 标 `0`）：置信权重 `0.85`；
   - `USER_FEEDBACK`（子女端拉黑/标记信任）：置信权重 `0.7`；
   - `SEED_CORPUS`（内置 60+ 条涵盖中国适老场景典型流氓软件与正规应用的初始化种子样本，保证系统首次启动即可直接跑通所有 5 种 ML 算法训练与对比！）：权重 `0.6`。
2. **一键多算法对比训练（`POST /api/v1/admin/ml/train`）**：
   - 管理员可在后台指定单个算法或一键跑全量对比（`["logistic_regression", "random_forest", "gbdt", "mlp"]`）；
   - 后端使用分层交叉验证 / 留出验证集计算 `accuracy`、`precision`、`recall`、`f1`、`roc_auc` 与混淆矩阵，将模型序列化为 `.joblib` 存入 `server-backend/artifacts/models/`，元数据写入 `ml_model_versions`；
   - 管理员调用 `POST /api/v1/admin/ml/models/{id}/activate` 即可**零停机热切换线上激活的阶段一判断模型**！

---

## 四、 三区间双阈值主动学习路由 + 多平台 LLM 熔断转移池

- **全部策略参数后台实时热配（落库 `system_configs`，不写死 `.env`）**：
  - 低阈值 `ml_threshold_low`（默认 `35`）：`ml_score < T_low` 直接放行（0 Token）；
  - 高阈值 `ml_threshold_high`（默认 `85`）：
    - `T_low <= ml_score < T_high`（灰色不确定区）→ 进入 **Stage 2 LLM 语义二次确认**，既消除误报，又将高置信裁决自动沉淀为新训练样本；
    - `ml_score >= T_high`（极高危区）→ 立即定性高危；首次未命中缓存时调用一次 LLM 生成适老语音劝阻与语义背离拆解并写入跨社区共享缓存。
- **多供应商故障转移与熔断机制（`llm_providers` 表）**：
  - 后台可配置多个 OpenAI 兼容平台（DeepSeek / 阿里百炼 Qwen / 智谱 GLM / 本地 Ollama），按 `priority ASC` 自动轮询，单平台返回 `402`（额度耗尽）/ `429`（限流）/ `5xx` 或超日限额时自动进入熔断冷却并毫秒级无缝切换下一个通道；
  - 仅当未配置任何启用通道或所有通道同时不可用时，优雅降级至结构化语义兜底模板引擎，保证全链路零中断。

---

## 五、 后端动态行为监测大脑（纯瘦端遥测采集 + 云端统一研判与指令下发）

手机长辈端 **不内置任何风险判定逻辑或硬编码词库**，`AccessibilityService` 仅作轻量传感器将前台原始窗口遥测 `{package_name, app_name, class_name, visible_text, jump_chain}`（经基础 800ms 变化节流）通过 `POST /api/v1/elder/telemetry/window` 或 WebSocket `TELEMETRY_WINDOW` 上报后端；**全部动态识别与动作裁决 100% 在后端 `dynamic_brain` 完成**，并结合 TTL Store `6s` 防抖后向手机下发标准 `directive` 指令：

| 后端识别类型 | 后端统一判定条件（关键词与阈值支持后台热配） | 下发给长辈端的指令 (`directive.action`) |
| :--- | :--- | :--- |
| **`BLOCKED_LAUNCH`** | 上报 `package_name` 命中该设备拉黑列表（`app_audits.control_status = BLOCKED`） | **`FORCE_HOME_AND_WARN`**（0-Token 秒退安全桌面 + 红卡 + TTS） |
| **`SETTINGS_HIJACK`** | 目标进入 `com.android.settings` / 安装器且 `visible_text` 含敏感设置词（无障碍/未知来源/悬浮窗/设备管理），且后端 12s 跳转窗口内上一应用为非白名单第三方 App | **`FORCE_HOME_AND_WARN`**（极危强阻断 + 退桌面 + 语音劝阻） |
| **`AD_POPUP`** | 非白名单第三方 App 窗口 `visible_text` 命中 ≥ 2 个后台可配诈骗/领奖诱导特征词 | **`SHOW_WARNING_OVERLAY`**（高危遮罩 + 语音提醒 + 一键回桌面） |
| **`ILLEGAL_JUMP`** | 后端 `12s` 滑动跳转历史中捕获 `4s` 内连续 3 跳非桌面跨包切换，或非白名单 App 强跳伪装下载页/安装器/外部下载页 | **`SHOW_WARNING_OVERLAY`**（警示遮罩 + 链路存证） |
| **正常界面** | 未命中任何风险规则 | **`NOOP`**（无打扰、不入库） |
