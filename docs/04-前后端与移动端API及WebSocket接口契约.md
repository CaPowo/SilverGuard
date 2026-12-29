# 04 · 前后端与移动端 API 及 WebSocket 接口契约

> **文档地位**：`feat/server-backend`、`feat/server-frontend`、`feat/android-app` 唯一接口契约标准（v3.0，支持 15 表结构、Refresh Token 会话管理、专属特征样本库与多算法 ML 模型训练/热切换）。  
> **鉴权体系**：
> 1. **子女 / 全局管理员（App 子女端 & Web 端）**：`Authorization: Bearer <access_token>`（JWT）；支持 `refresh_token` 续期与退出吊销；
> 2. **长辈端设备（Android 长辈守护模式）**：`X-Device-Id: <device_uuid>` + `X-Device-Token: <device_token>`。

---

## 一、 统一枚举与错误码规范

| 枚举名 | 允许取值 |
| :--- | :--- |
| `user_role` | `USER`（普通子女/监护人） \| `ADMIN`（全局社区反诈管理员） |
| `risk_level` | `SAFE` \| `MEDIUM` \| `HIGH` \| `CRITICAL` |
| `control_status` | `NORMAL` \| `BLOCKED` \| `TRUSTED` |
| `event_type` | `AD_POPUP` \| `ILLEGAL_JUMP` \| `SETTINGS_HIJACK` \| `BLOCKED_LAUNCH` |
| `command_type` | `VOICE_WARN` \| `BLOCK_APP` \| `TRUST_APP` \| `TRIGGER_SCAN` |
| `community_verdict` | `OBSERVING` \| `CONFIRMED_ROGUE` \| `FALSE_POSITIVE` |
| `ml_algorithm` | `rule_tree` \| `logistic_regression` \| `random_forest` \| `gbdt` \| `mlp` |
| `sample_source` | `SEED_CORPUS` \| `LLM_VERIFIED` \| `ADMIN_CONFIRMED` \| `USER_FEEDBACK` |

---

## 二、 系统健康、社区与认证接口

### 1) `GET /api/health`
返回数据库连接状态、TTL 缓存后端类型（`redis` / `memory`）、当前激活 ML 模型算法与版本、阈值配置及 LLM 状态。

### 2) `GET /api/communities`（公开/登录后可选）
列出社区字典列表，供注册与长辈端选择所属社区。

### 3) `POST /api/auth/register`（普通用户注册，强制 `role = USER`）
- **Request**: `{ "username", "password", "display_name", "phone?", "community_id?" }`
- **Response `201`**: `{ "ok": true, "access_token", "refresh_token", "token_type": "bearer", "user": {...} }`

### 4) `POST /api/auth/login`（普通用户 / 全局管理员登录，创建 `user_sessions` 记录）
- **Request**: `{ "username", "password", "client_type": "web|android" }`
- **Response `200`**: `{ "ok": true, "access_token", "refresh_token", "token_type": "bearer", "user": {...} }`

### 5) `POST /api/auth/refresh` & `POST /api/auth/logout`
- 刷新 Access Token（校验 `user_sessions` 未吊销且未过期）或注销当前会话吊销令牌。

### 6) `GET /api/auth/me`（需 JWT）

---

## 三、 长辈端设备接口（`/api/devices/*`，需 `X-Device-Id` + `X-Device-Token`）

### 7) `POST /api/devices/register`（免 Token 首次注册或凭 `device_uid` 恢复）
- **Request**: `{ "device_uid", "elder_name", "device_model", "os_version", "community_id?" }`
- **Response `200`**: `{ "ok": true, "device": {...}, "device_token": "..." }`

### 8) `POST /api/devices/bind-code`（生成 10 分钟过期的 6 位绑定码，写 TTL Store + 写绑定审计日志）
- **Request**: `{ "force_refresh": false }`
- **Response `200`**: `{ "ok": true, "bind_code": "492817", "expires_in": 600, "expires_at": 1798527000 }`

### 9) `POST /api/devices/heartbeat`（写 45s TTL 在线态，返回最新拉黑包名清单）
- **Request**: `{ "guard_enabled": true, "device_model?", "elder_name?" }`
- **Response `200`**: `{ "ok": true, "online": true, "guard_enabled": true, "health_score": 72, "blocked_packages": [...] }`

### 10) `POST /api/devices/apps/scan`（上传静态画像 → 特征提取 → 激活 ML 模型打分 → 双阈值路由 LLM 复核 → 自动沉淀特征样本与社区情报）
- **Response `200`**:
```json
{
  "ok": true,
  "health_score": 72,
  "high_risk_count": 1,
  "cost_metrics": {
    "total_apps": 10,
    "ml_fast_pass_count": 9,
    "llm_verified_count": 1,
    "cache_hit_count": 0,
    "token_saved_percent": 90.0,
    "active_algorithm": "random_forest",
    "active_model_version": "rf-v1",
    "threshold_low": 35,
    "threshold_high": 85
  },
  "apps": [ /* AppAuditItem[]，含 ml_score / ml_algorithm / tree_paths / llm_triggered / mismatch_reason */ ]
}
```

### 11) `POST /api/devices/events/report`（上报动态拦截事件，6s 防抖 + 情报聚合 + 权限路由推送）
### 12) `GET /api/devices/commands/pending` & `POST /api/devices/commands/{command_id}/ack`

---

## 四、 子女用户业务接口（需 `Bearer <JWT>`，严格校验 `device_bindings` 行级隔离）

### 13) `POST /api/bindings/bind`（校验 6 位 TTL 绑定码 → 原子消费销毁 → 写入 `device_bindings` + `device_binding_logs`）
### 14) `GET /api/bindings/devices`（仅返回本人名下有效绑定的长辈设备列表）
### 15) `DELETE /api/bindings/{device_id}`（解绑并写 `device_binding_logs`）
### 16) `GET /api/devices/{device_id}/overview`（单设备完整守护快照；非绑定人返回 `403`）
### 17) `POST /api/devices/{device_id}/commands`（发送语音劝阻/拉黑/信任/远程体检；拉黑或信任自动反馈至专属样本库；非绑定人返回 `403`）
### 18) `POST /api/events/{event_id}/handle`（标记告警已处置；非绑定人返回 `403`）

---

## 五、 全局管理员社区情报与 ML 模型治理接口（`/api/admin/*`，严格要求 `role == ADMIN`）

### 19) `GET /api/admin/intelligence/overview`
返回全社区宏观 KPI（用户数、设备数、在线数、守护开启率、今日告警、按社区分布）、两阶段全平台降本大盘（ML 直出 vs 缓存 vs LLM 调用）、事件类型分布、社区威胁情报 Top 10、脱敏高危事件流及当前激活模型状态。

### 20) `GET /api/admin/intelligence/threats` & `PATCH /api/admin/intelligence/threats/{package_name}`
- 管理员定性 `CONFIRMED_ROGUE` / `FALSE_POSITIVE` / `OBSERVING`：
  - 写入 `admin_audit_logs` 留痕；
  - **自动向 `app_feature_samples` 写入权重 `1.0` 的黄金标注样本**，直接反哺下一轮 ML 训练！

### 21) `GET /api/admin/ml/samples` & `POST /api/admin/ml/samples`
- 查看专属恶意/良性特征样本库统计（总数、正负样本分布、来源分布）及分页列表；支持管理员手动录入已知恶意应用样本（输入应用名 + 权限列表自动提取 28 维特征向量入库）。

### 22) `POST /api/admin/ml/train`（一键训练/多算法横向对比）
- **Request**:
```json
{
  "algorithms": ["logistic_regression", "random_forest", "gbdt", "mlp"],
  "auto_activate_best": true
}
```
- **Response `200`**:
```json
{
  "ok": true,
  "sample_count": 68,
  "trained_models": [
    {
      "id": 2,
      "algorithm": "random_forest",
      "version": "rf-20261229-153500",
      "metrics": { "accuracy": 0.96, "precision": 0.95, "recall": 0.97, "f1": 0.96, "roc_auc": 0.99 },
      "is_active": true
    }
  ],
  "best_model_id": 2
}
```

### 23) `GET /api/admin/ml/models` & `POST /api/admin/ml/models/{model_id}/activate`
- 查询历史训练的各版本模型与评估指标对比表，并支持**一键零停机热切换激活任意算法版本**（包含切回 `rule_tree` 规则基线）。

### 24) `GET /api/admin/devices`、`GET /api/admin/events`、`GET /api/admin/audit-logs`
### 25) `GET /api/admin/config` & `POST /api/admin/config`（查询/持久化更新灰区高低阈值 `threshold_low`/`threshold_high` 与 LLM 模型配置，记录审计日志）

---

## 六、 WebSocket 实时推送协议

- **长辈端**：`ws://<host>/ws/device/{device_id}?device_token=<token>`
- **用户/管理员**：`ws://<host>/ws/user?token=<jwt>`（`USER` 仅订阅自己名下 `device_id`；`ADMIN` 订阅全平台脱敏情报更新）
