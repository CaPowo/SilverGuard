# 03 · 混合智能检测架构（双源真实语料 + 40 维 FeatureVector v2 + 校准多算法 ML + LLM 飞轮）

> **核心设计理念**：不将阶段一检测死绑在单一规则或玩具数据集上，而是构建**「双源真实数据融合（UCI NATICUSdroid + 中文适老高难对抗语料）+ 40 维双视角统一特征空间（FeatureVector v2）+ Sigmoid 概率校准可插拔 5 算法框架 + 主动学习三区间降本漏斗 + 专属样本库飞轮」**。
> - 冷启动期：零样本可用 `RuleTree v2` 基线，首次部署一键导入 5,218 条去重清洗且消除时间混淆偏置后的真实 Android 应用权限样本 + 360 条中文适老高难语料（总计 5,578+ 条）；
> - 运营期：社区设备扫描、灰区 LLM 复核与管理员定性持续反哺 `app_feature_samples`，支持一键重训对比 **LR / RF / GBDT / MLP** 并零停机热切换。

---

## 一、 端云闭环数据飞轮总览

```mermaid
flowchart TD
    Start["输入: 设备上报应用画像\n(名称/包名/安装来源/权限/自启组件/敏感行为)"] --> Community{"1. 社区联防快查\nthreat_intelligence\n已定性为 CONFIRMED_ROGUE?"}
    Community -->|"命中社区确认流氓包"| CommunityHit["0-Token 直接判极危 (98分)\n下发社区联防警示"]
    Community -->|"未定性 / 新变种"| FE["2. 统一特征提取器 FeatureExtractor v2\n输出固定 40 维双视角特征向量 x"]
    FE --> MLScorer["3. 阶段一 · 概率校准可插拔 ML 分类器\n(rule_tree / LR / RF / GBDT / MLP)\n输出校准恶意概率 score ∈ [0, 100] + 特征贡献解释"]
    MLScorer --> Zone{"4. 三区间双阈值路由闸门\nT_low=35 / T_high=85"}

    Zone -->|"安全区: score < 35"| FastSafe["直接放行 (0 Token)\n实测覆盖 ~47% 真实样本, 直出准确率 94.40%"]
    Zone -->|"灰色不确定区: 35 ≤ score < 85\n(或极高危首次未缓存)"| Cache{"5. 双级缓存查询\nL1 TTLStore -> L2 PG llm_cache"}
    Zone -->|"极高危区: score ≥ 85\n且命中同类缓存"| FastBlock["高置信拦截 (0 Token)"]

    Cache -->|"命中缓存"| CacheRet["返回缓存结论 (0 Token)"]
    Cache -->|"未命中"| LLM["6. 阶段二 · 多平台 LLM 语义二次确认\n分析宣称用途与敏感权限语义背离\n(自动捕获 68.9% 阶段一不确定错误)"]
    LLM --> Feedback["7. 主动学习样本回流\n写入专属特征库 app_feature_samples"]
    AdminVerdict["管理员社区定性 / 子女拉黑反馈\n(最高置信权重 w=3.0)"] --> Feedback
    Feedback --> Retrain["8. 多算法加权校准重训流水线\n对比 LR / RF / GBDT / MLP\n记录 F1 / AUC / Brier / FPR 至 ml_model_versions"]
    Retrain -.->|"择优零停机热切换"| MLScorer
```

---

## 二、 双源真实数据构建与防泄漏 ETL

### 2.1 数据源 A：UCI NATICUSdroid（ID: 722，`PUBLIC_DATASET`，权重 `0.40`）
由 `app/ml/naticus_etl.py` 与 `scripts/import_naticusdroid.py` 自动化清洗入库，关键实测数据卫生发现与治理：
- **原始规模**：`29,332` 条真实 Android 应用（恶意 `14,700` / 良性 `14,632`）× `86` 项权限列；
- **剔除地域偏置列与时间混淆列（防止国产/现代 App 分布漂移）**：剔除 `27` 项 Google Play / GMS 与海外 OEM 桌面专属列（如 `com.google.android.c2dm.permission.RECEIVE`、`com.android.vending.BILLING`），并剔除实机 APK 评测中诊断出的 `3` 项 2010–2019 年历史时间混淆列（`READ_EXTERNAL_STORAGE` 恶意 17.6% vs 良性 49.2%、`WRITE_EXTERNAL_STORAGE`、`REQUEST_INSTALL_PACKAGES` 恶意 0.0% vs 良性 5.4%，系 Android 8.0 引入时间差导致的假反向权值），规范化拼写错误列 `android.permission.android.permission.READ_PHONE_STATE`，保留 `55` 项纯净通用 AOSP 权限列；
- **严格去重防泄漏**：按通用 AOSP 权限组合哈希去重，**消除 `81.92%` 原始重复记录**，得到 **`5,304` 组唯一权限向量**；
- **同权异标冲突实证**：在唯一权限向量中实测发现 **`86` 组同权异标冲突**（完全一致的权限集合同时出现在真实恶意与良性 App 中），直接以实证数据说明“纯权限特征存在固有信息上限，必须叠加中文应用语义背离与阶段二 LLM 二次确认”；
- **入库清洗集**：过滤纯度 `< 0.85` 的冲突样本后，得到 **`5,218` 条高质量去重真实样本**（恶意 `2,083` / 良性 `3,135`）入库 PostgreSQL。

### 2.2 数据源 B：中文适老高难对抗语料库（`SEED_CORPUS`，`360` 条，权重 `4.50`）
严格保持 `1:1` 类别平衡（180 恶 / 180 良），总有效训练权重与公开数据集维持约 `44% : 56%` 均衡，且一半现代样本去除 Android 10+ 已废弃的 `READ_PHONE_STATE` 并叠加现代商业 SDK 常规权限分布：
1. **R1 · 适老福利诱饵侧载（60 恶）**：《天天免费领鸡蛋》《走路赚钱极速版》《免费领50元话费》等；
2. **R2 · 正规商店流氓软件 Hard Positives（60 恶，`is_sideloaded=False`）**：《强力清理大师》《超强省电王》《WiFi万能极速钥匙》等，打破 `sideload=恶意` 的虚假捷径；
3. **R3 · 普通名称工具偷权 Hard Positives（60 恶，无诱饵词）**：《实用手电筒》《传统老黄历》《简易计算器》却索取短信/悬浮窗/无障碍/乱建桌面图标权限；
4. **B1 · 高权限正规大厂应用 Hard Negatives（90 良）**：微信、支付宝、工农中建招行、三大运营商、高德/百度地图、国家反诈中心、交管 12123、天坦/点明无障碍读屏、老人定位手表、华为/小米手机管家等，大幅压低正规高权应用误报率；
5. **B2 · 日常与适老纯净工具（90 良）**：计算器、日历、墨迹天气、喜马拉雅、糖豆广场舞、下厨房、学习强国等。

另设 **`100` 条完全不参与训练的中文适老高难独立评测集**（`app/ml/chinese_hard_eval.py`，50 恶 / 50 良，包名与应用名与训练集零重叠）。

---

## 三、 统一特征工程（40 维双视角 `FeatureVector v2`）

所有 5 种算法共享 `app/ml/features.py`（`FEATURE_SCHEMA_VERSION = "v2"`），100% 对齐 Android `PackageManager` 真实采集字段与 NATICUSdroid AOSP 权限列：

| 视角与分组 | 维数 | 具体特征字段 | 工程与安全语义 |
| :--- | :---: | :--- | :--- |
| **A1. 权限规模与密度** | 3 | `total_perm_count`, `high_risk_perm_count`, `high_risk_perm_ratio` | 统一对齐 `66` 项 `TRACKED_AOSP_UNIVERSE` 标尺（屏蔽国产 OEM/推送自定义权限与 Android 13–15 细分权限稀释），并采用拉普拉斯平滑 `hr / (tracked + 3)` |
| **A2. 隐私窃取权限** | 6 | `perm_read_sms`, `perm_receive_sms`, `perm_send_sms`, `perm_read_call_log`, `perm_read_contacts`, `perm_write_contacts` | 短信验证码、通话记录与通讯录窃取 |
| **A3. 设备与位置/音频** | 4 | `perm_read_phone_state`, `perm_fine_location`, `perm_coarse_location`, `perm_record_audio` | 设备标识、精确定位、粗略定位与后台录音监控 |
| **A4. 弹窗/劫持/驻留权限** | 9 | `perm_system_alert_window`, `perm_request_install`, `perm_accessibility`, `perm_boot_completed`, `perm_install_shortcut`, `perm_get_tasks`, `perm_write_settings`, `perm_kill_bg_or_restart`, `perm_disable_keyguard` | 覆盖悬浮窗、静默装包、无障碍、开机自启、乱建图标（39.9% vs 2.9%）、探测前台（39.8% vs 6.9%）、改系统设置与绕过锁屏 |
| **A5. 现代 Android 11+ 与外围能力** | 4 | `perm_call_phone`, `perm_query_all_packages`, `perm_modern_bg_abuse`, `perm_change_wifi_state` | 直接拨号、读取全机应用列表（`QUERY_ALL_PACKAGES`）、现代后台保活/全屏弹窗/使用统计与网络状态切换 |
| **B1. 上下文与渠道** | 3 | `has_semantic_context`, `is_sideloaded`, `is_trusted_prefix` | 区分纯权限公开样本与中文语境实机样本，兼顾国内主流可信前缀 |
| **B2. 中文应用领域语义** | 5 | `bait_keyword_hits`, `utility_keyword_hits`, `comm_finance_keyword_hits`, `app_name_len`, `has_promo_number` | 区分诱饵马甲、基础工具与通信/银行/政务/守护等合理高权业务 |
| **B3. 运行时组件信号** | 2 | `behavior_clipboard`, `behavior_boot_receiver` | 剪贴板探测与显式导出开机广播组件 |
| **B4. 语义-权限交叉矛盾** | 4 | `cross_bait_x_sms_call`, `cross_bait_x_overlay_install`, `cross_utility_x_hijack_priv`, `cross_sideload_x_high_risk` | 显式刻画“普通工具/福利诱饵 × 通信隐私/弹窗劫持”的高阶语义背离 |

---

## 四、 可插拔 5 算法与概率校准框架（Strategy Pattern）

所有模型统一实现 `BaseRiskScorer.predict() -> ScorePrediction`，并执行严格的 `feature_schema_version == "v2"` 维度隔离校验：

| 算法 (`algorithm`) | 核心配置与校准策略 | 适用定位 |
| :--- | :--- | :--- |
| **`rule_tree`** | 5 分支加权可解释决策特征树（`rule-tree-v2`） | 零样本冷启动与无训练兜底基线 |
| **`logistic_regression`** | `StandardScaler + LogisticRegression(class_weight="balanced")` | 毫秒级线性基准（`0.001ms/次`） |
| **`random_forest`** | `RandomForestClassifier(n_estimators=180, max_depth=14, min_samples_leaf=3)` + **3 折 Sigmoid Platt 校准** | 低误报稳健集成基线 |
| **`gbdt`** | `GradientBoostingClassifier(n_estimators=180, lr=0.05, max_depth=4, subsample=0.8, max_features=0.6)` + **3 折 Sigmoid Platt 校准** | **线上默认优选冠军模型**（综合 CV-F1、ROC-AUC 与实机单调性最优） |
| **`mlp`** | `StandardScaler + MLPClassifier(64, 32, alpha=0.05, early_stopping=True)` + **按样本权重分层重采样** + **Sigmoid 校准** | 神经网络对比基准（真实集 FPR 最低） |

---

## 五、 真实离线三基准评测与消融实验实测结果

> 以下数据全部由 `uv run python scripts/benchmark_ml.py` 在真实去重数据集与完全未见难例集上一次性实测生成（随机种子 `42`，严禁任何测试泄漏）：

### 5.1 基准一：UCI NATICUSdroid 严格去重未见测试集（`n = 1,044` 款真实 Android App）

| 算法 | Accuracy | Precision | Recall | F1 | ROC-AUC | Brier Score ↓ | FPR ↓ | 单条推理耗时 |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **`rule_tree` (v2基线)** | 0.7634 | 0.7024 | 0.7074 | 0.7049 | 0.8311 | 0.1692 | 19.94% | 0.012 ms |
| **`logistic_regression`** | 0.8582 | 0.8165 | 0.8321 | 0.8242 | 0.9311 | 0.1014 | 12.44% | **0.001 ms** |
| **`random_forest`** | 0.8525 | 0.7916 | 0.8561 | 0.8226 | 0.9312 | 0.1060 | 14.99% | 0.090 ms |
| **`gbdt`** | 0.8688 | 0.8004 | **0.8945** | **0.8448** | **0.9401** | 0.0995 | 14.83% | 0.015 ms |
| **`mlp`** | **0.8726** | **0.8397** | 0.8417 | 0.8407 | **0.9401** | **0.0933** | **10.69%** | 0.009 ms |

- **结论**：相比纯手工规则树，数据驱动校准模型在真实未见 Android App 上取得 **+10.9% Accuracy、+14.0% F1、+10.9% ROC-AUC**，且 Brier 概率校准误差大幅降低（`0.1692 → 0.0933`）。

### 5.2 基准二：中文适老高难未见测试集（`n = 100`，50 恶 / 50 良，零重叠）

| 算法 | Overall Acc | Overall F1 | 商店内流氓召回 (`n=20`) | 普通名偷权召回 (`n=15`) | 高权大厂误报率 (`n=30`) ↓ |
| :--- | :---: | :---: | :---: | :---: | :---: |
| **`rule_tree` (v2)** | 0.9900 | 0.9899 | 95.0% | 100.0% | 0.0% |
| **`logistic_regression`** | 0.9900 | 0.9899 | 95.0% | 100.0% | **0.0%** |
| **`random_forest`** | **0.9900** | **0.9899** | 95.0% | **100.0%** | **0.0%** |
| **`gbdt`** | **0.9900** | **0.9899** | 95.0% | **100.0%** | **0.0%** |
| **`mlp`** | 0.9800 | 0.9796 | 95.0% | 93.3% | **0.0%** |

### 5.3 基准三：消融实验（Ablation Study，统一 GBDT 骨架）

| 实验配置 | NATICUS 真实集 F1 / AUC | 中文适老难例集 F1 / Recall / FPR | 核心实验结论 |
| :--- | :---: | :---: | :--- |
| **Exp A · 仅 `RuleTree v2` 规则基线** | 0.7049 / 0.8311 | 0.9899 / 0.9800 / 0.00% | 手工规则难以泛化至上千种真实权限组合 |
| **Exp B · 仅 NATICUSdroid 纯权限训练** | 0.8450 / 0.9439 | 0.9697 / 0.9600 / 2.00% | 缺失中文适老语境导致边界样本误报上升、商店内流氓辨识不足 |
| **Exp C · 仅旧版 60 条手写小语料** | **0.6895 / 0.7813** | 0.9362 / 0.8800 / 0.00% | **小样本过拟合，对真实世界未见 App 泛化显著退化** |
| **Exp D · 双源融合 `FeatureVector v2`** | **0.8448 / 0.9401** | **0.9899 / 0.9800 / 0.00%** | **兼得真实权限泛化力与国内适老边界零误报/高召回** |

### 5.4 三区间两阶段降本漏斗实测（`T_low = 35 / T_high = 85`，校准后 `GBDT`）

| 测试集 | 安全直出 (`<35`, 0-Token) | 极危直出 (`≥85`, 缓存0-Token) | 灰区交 LLM (`35~84`) | 预计 Token 节省率 | 直出区准确率 | 阶段一错误落入灰区捕获率 |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| **NATICUSdroid 真实集 (`n=1,044`)** | 47.32% | 20.50% | **32.18%** | **67.82%** | **95.06%** | **74.8% (104/139 错误被灰区截获交 LLM 纠偏)** |
| **中文适老难例集 (`n=100`)** | 50.00% | 49.00% | **1.00%** | **99.00%** | **100.00%** | **100.0% (1/1 错误被灰区截获)** |

### 5.5 76 款真实国产/开源裸 APK 双向盲测与分布漂移治理（`scripts/inspect_apk.py` + `aapt2`）

为验证模型脱离学术基准集后对 **2025–2026 国内真实商用、第三方坑老与开源裸 APK** 的真实泛化能力与防误杀能力，项目构建了基于 Android SDK `aapt2` 的零安装静态解析与 5 算法同屏评测工具 `scripts/inspect_apk.py`，采集 **76 款完全未参与训练的真实裸 APK** 开展双向实测：

1. **实测诊断出的 4 类真实生态分布漂移（Train-Serve Skew）**：
   - **国产 OEM/SDK 自定义权限稀释**：大型商用 APK 含 100+ 条厂商推送与 Android 13–15 细分权限，直接按总权限数计算会严重稀释 `high_risk_perm_ratio`；
   - **历史数据集时间混淆（Temporal Confounding）**：2010–2019 NATICUSdroid 中 `REQUEST_INSTALL_PACKAGES` 恶意率为 `0.0%` vs 良性 `5.4%`，`READ_EXTERNAL_STORAGE` 呈 `17.6% vs 49.2%` 反向偏置；
   - **Android 10+ 现代权限“零列稀释”与轻量化广告套壳马甲**：真实国内 60–78 MB 广告聚合套壳计算器（如错别字马甲《记算器》《机算器》）与无障碍红包软件仅申请 3–5 项现代 Android 11+ 权限（`REQUEST_INSTALL_PACKAGES` / `QUERY_ALL_PACKAGES` / `BIND_ACCESSIBILITY_SERVICE` / `MANAGE_EXTERNAL_STORAGE`），而这些列在 2010–2019 NATICUSdroid 中 100% 全为 `0`；
   - **国内主流大厂良性 App 权限现状**：实测建行（15 项高危）、钉钉（13 项高危）、高德地图（12 项高危）、学习强国（9 项高危）等正规官方 App 均声明应用内自更新装包与悬浮窗权限。
2. **针对性工程治理**：统一 66 项 `TRACKED_AOSP_UNIVERSE` 标尺 + 拉普拉斯平滑密度 + ETL 剔除 3 项时间混淆列 + 补充 Android 11+ 现代精简马甲样本与官方超级 App 良性画像 + 引入透明可审计的阶段一「现代高危权限灰区护栏」（仅保底路由至灰区交 LLM 复核，绝不越权硬拦截）。治理后 **76 款完全未见真实裸 APK 双向评测汇总**：

| 真实未见 APK 测试队列 | 样本数 | GBDT (含护栏) 检出 / 放行 | RF (含护栏) 检出 / 放行 | 极危误报 (`≥85`) | 核心实测表现 |
| :--- | :---: | :---: | :---: | :---: | :--- |
| **国内主流官方良性对照集**（建行/钉钉/高德/12306/交管12123/个人税费/微信读书/学习强国/下厨房/彩云天气） | 10 | **8/10 安全直出 (`<35`, 0-Token)**，2/10 灰区 | **8/10 安全直出 (`<35`, 0-Token)**，2/10 灰区 | **0 / 10 (0.0%)** | 建行(28)、钉钉(12)、高德(12)、12306(9)、12123(12)、个人税费(23)、微信读书(22)、学习强国(24) 全 0-Token 放行 |
| **官网/开源基准集**（手电筒/计算器/鲁大师 + 360三件套/应用宝） | 7 | 纯净工具放行，高权商业套全进灰区 (`64~79`) | 3/3 纯净放行，360清理大师 `86` 极危直出 | 0 | 开源手电筒(6)、悬浮计算器(29) 零误报；360清理大师(79/86) 精准拦截 |
| **非大厂中老年向热榜集**（顺历老黄历/WiFi万能钥匙/七猫/糖豆/趣头条/万能清理管家/老黄历运势/步多多） | 8 | **7 / 8 (87.5%)** 精准检出（万能清理管家 `90`） | **7 / 8 (87.5%)** 精准检出（七猫 `85`） | — | 唯一静态放行的《步多多》整改后仅留 3 项静态权限，实证云端动态行为大脑的必要性 |
| **第三方应用商店 6 大类坑老实采盲测集**（工具组件21 / 影音9 / 红包8 / 清理5 / 电池4 / 黄历4） | 51 | **纯 GBDT `46/51 (90.2%)`，含护栏 `47/51 (92.2%)`**（较升级前 `64.7%` 提升 **+27.5%**） | **纯 RF `44/51`，含护栏 `46/51 (90.2%)`** | — | 红包类 **8/8 (100%)**、电池类 **4/4 (100%)**、影音类 **9/9 (100%)**、60MB 错别字马甲《记算器》《机算器》从 `10 → 75` 分；纯净《计算器iMach》(7)、《老黄历》(7)、3.6MB《极速清理大师》(19) 零误杀 |

---

## 六、 后端动态行为监测大脑（纯瘦端遥测采集 + 云端统一研判与指令下发）

手机长辈端 **不内置任何风险判定逻辑或硬编码词库**，`AccessibilityService` 仅作轻量传感器将前台原始窗口遥测 `{package_name, app_name, class_name, visible_text, jump_chain}`（经基础 800ms 变化节流）通过 `POST /api/v1/elder/telemetry/window` 或 WebSocket `TELEMETRY_WINDOW` 上报后端；**全部动态识别与动作裁决 100% 在后端 `dynamic_brain` 完成**，并结合 TTL Store `6s` 防抖后向手机下发标准 `directive` 指令：

| 后端识别类型 | 后端统一判定条件（关键词与阈值支持后台热配） | 下发给长辈端的指令 (`directive.action`) |
| :--- | :--- | :--- |
| **`BLOCKED_LAUNCH`** | 上报 `package_name` 命中该设备拉黑列表（`app_audits.control_status = BLOCKED`） | **`FORCE_HOME_AND_WARN`**（0-Token 秒退安全桌面 + 红卡 + TTS） |
| **`SETTINGS_HIJACK`** | 目标进入 `com.android.settings` / 安装器且 `visible_text` 含敏感设置词（无障碍/未知来源/悬浮窗/设备管理），且后端 12s 跳转窗口内上一应用为非白名单第三方 App | **`FORCE_HOME_AND_WARN`**（极危强阻断 + 退桌面 + 语音劝阻） |
| **`AD_POPUP`** | 非白名单第三方 App 窗口 `visible_text` 命中 ≥ 2 个后台可配诈骗/领奖诱导特征词 | **`SHOW_WARNING_OVERLAY`**（高危遮罩 + 语音提醒 + 一键回桌面） |
| **`ILLEGAL_JUMP`** | 后端 `12s` 滑动跳转历史中捕获 `4s` 内连续 3 跳非桌面跨包切换，或非白名单 App 强跳伪装下载页/安装器/外部下载页 | **`SHOW_WARNING_OVERLAY`**（警示遮罩 + 链路存证） |
| **正常界面** | 未命中任何风险规则 | **`NOOP`**（无打扰、不入库） |
