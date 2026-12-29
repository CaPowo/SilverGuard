# 04 · 前后端与移动端 API 及 WebSocket 精确接口契约（v1）

> **文档定位**：`server-backend`、`server-frontend`、`android-app` 唯一权威接口契约（Single Source of Truth）。  
> **接口分层纪律**：全部 REST 接口统一加版本前缀 **`/api/v1`**，并按调用身份严格隔离为 **4 个互斥命名空间**：
> - `/api/v1/health`、`/api/v1/communities`、`/api/v1/auth/*`：公共系统与账号认证
> - `/api/v1/elder/*`：**专供长辈端设备调用**（除 `register` 外统一要求 `X-Device-Id` + `X-Device-Token`）
> - `/api/v1/guardian/*`：**专供普通子女用户调用**（统一 `Authorization: Bearer <JWT>` + `device_bindings` 行级归属校验）
> - `/api/v1/admin/*`：**专供全局管理员调用**（统一 `Authorization: Bearer <JWT>` + `role == ADMIN` 守卫）

---

## 一、 全局协议规范（响应信封、错误码字典、分页、枚举）

### 1.1 统一响应信封（All HTTP Endpoints）
- **成功响应（HTTP `200` / `201`）**：
```json
{
  "code": "OK",
  "message": "success",
  "data": { /* 具体业务载荷 */ },
  "request_id": "a1b2c3d4e5f6"
}
```
- **失败响应（HTTP `400 / 401 / 403 / 404 / 422 / 429 / 500`）**：
```json
{
  "code": "BIND_CODE_EXPIRED_OR_INVALID",
  "message": "绑定码无效、已被使用或已过期，请在长辈端重新生成",
  "data": null,
  "request_id": "a1b2c3d4e5f6"
}
```

### 1.2 统一分页入参与出参
所有分页列表接口统一接收查询参数：`page`（整数，默认 `1`，最小 `1`）、`page_size`（整数，默认 `20`，范围 `1~100`）；`data` 中统一包含：
```json
{
  "items": [ /* 当前页对象数组 */ ],
  "pagination": {
    "page": 1,
    "page_size": 20,
    "total": 128,
    "total_pages": 7
  }
}
```

### 1.3 标准化业务错误码字典（前端可编程处理）
| HTTP | `code` | 触发场景与前端建议行为 |
| :---: | :--- | :--- |
| `400` | `BAD_REQUEST` | 通用业务参数不合法（如用户名/手机号重复、高低阈值倒挂） |
| `400` | `ML_INSUFFICIENT_SAMPLES` | 专属特征库样本不足或缺少正/负样本、或指定了不支持的训练算法 |
| `400` | `BIND_CODE_EXPIRED_OR_INVALID` | 6 位绑定码不存在、已过 10 分钟或已被他人使用 → 提示长辈端刷新绑定码 |
| `401` | `AUTH_TOKEN_MISSING` | 未传 Bearer Token 或设备 Token → 跳转登录页 |
| `401` | `AUTH_TOKEN_EXPIRED` | Access Token 过期 → **前端拦截器自动调用 `/api/v1/auth/refresh` 无感续期** |
| `401` | `AUTH_TOKEN_INVALID` | Token 签名非法或类型错误 → 清空登录态跳登录页 |
| `401` | `AUTH_REFRESH_INVALID` | Refresh Token 过期或已吊销 → 强制重新登录 |
| `401` | `AUTH_INVALID_CREDENTIALS` | 账号或密码错误 |
| `401` | `DEVICE_AUTH_FAILED` | 长辈端 `X-Device-Id` / `X-Device-Token` 校验失败 → 重新注册设备 |
| `403` | `AUTH_USER_DISABLED` | 账号被停用 |
| `403` | `RBAC_ADMIN_REQUIRED` | 普通用户尝试访问 `/api/v1/admin/*` |
| `403` | `RBAC_DEVICE_FORBIDDEN` | 普通用户尝试访问或操作未绑定的长辈设备 |
| `404` | `RESOURCE_NOT_FOUND` | 目标设备/事件/指令/模型/供应商不存在 |
| `422` | `VALIDATION_ERROR` | Pydantic 请求字段格式/范围校验失败（`data` 含字段错误明细） |
| `429` | `AUTH_LOGIN_LOCKED` | 连续登录失败触发防爆破锁定（`data.retry_after_seconds`） |
| `429` | `BIND_RATE_LIMITED` | 绑定码尝试过于频繁触发防撞库限流 |
| `500` | `INTERNAL_SERVER_ERROR` | 服务端未捕获异常 |

### 1.4 统一核心枚举
| 枚举 | 允许值 |
| :--- | :--- |
| `user_role` | `USER` \| `ADMIN` |
| `bind_role` | `OWNER` \| `MEMBER` |
| `risk_level` | `SAFE` \| `MEDIUM` \| `HIGH` \| `CRITICAL` |
| `control_status` | `NORMAL` \| `BLOCKED` \| `TRUSTED` |
| `event_type` | `AD_POPUP` \| `ILLEGAL_JUMP` \| `SETTINGS_HIJACK` \| `BLOCKED_LAUNCH` |
| `command_type` | `VOICE_WARN` \| `BLOCK_APP` \| `TRUST_APP` \| `TRIGGER_SCAN` |
| `command_status` | `PENDING` \| `DELIVERED` \| `ACKED` \| `EXPIRED` |
| `community_verdict` | `OBSERVING` \| `CONFIRMED_ROGUE` \| `FALSE_POSITIVE` |
| `directive_action` | `NOOP` \| `SHOW_WARNING_OVERLAY` \| `FORCE_HOME_AND_WARN` \| `SHOW_FAMILY_MESSAGE` \| `TRIGGER_APP_SCAN` |
| `ml_algorithm` | `rule_tree` \| `logistic_regression` \| `random_forest` \| `gbdt` \| `mlp` |
| `sample_source` | `PUBLIC_DATASET` \| `SEED_CORPUS` \| `LLM_VERIFIED` \| `ADMIN_CONFIRMED` \| `USER_FEEDBACK` |

---

## 二、 公共与认证模块（`/api/v1/health`, `/api/v1/communities`, `/api/v1/auth/*`）

### 2.1 `GET /api/v1/health`（无需鉴权）
- **Output `data`**:
```json
{
  "status": "ok",
  "service": "SilverGuard Backend",
  "database_ok": true,
  "cache_backend": "memory",
  "cache_ok": true,
  "active_algorithm": "random_forest",
  "active_model_version": "random_forest-20261229160000-2",
  "threshold_low": 35,
  "threshold_high": 85,
  "active_llm_provider_count": 2,
  "timestamp": 1798531200.0
}
```

### 2.2 `GET /api/v1/communities`（无需鉴权）
- **Output `data`**: `{ "items": [ { "id": 1, "code": "DEMO_001", "name": "示范社区", "city": "杭州市", "district": "钱塘区" } ] }`

### 2.3 `POST /api/v1/auth/register`（普通用户注册，强制 `role=USER`）
- **Input JSON**:
  - `username` (`string`, 必填, 3~64 字符)
  - `password` (`string`, 必填, 6~128 字符)
  - `display_name` (`string`, 必填, 1~64 字符)
  - `phone` (`string | null`, 可选, 最多 32 字符, 全局唯一)
  - `community_id` (`int | null`, 可选, 默认归入首个社区)
- **Output `201 data`**:
```json
{
  "access_token": "eyJhbGciOi...",
  "refresh_token": "sg_rt_xxxx",
  "token_type": "bearer",
  "expires_in": 7200,
  "user": {
    "id": "550e8400-e29b-41d4-a716-446655440000",
    "username": "son_alice",
    "phone": "13800138000",
    "display_name": "张小丽",
    "role": "USER",
    "community_id": 1,
    "is_active": true,
    "created_at": "2026-12-29T08:00:00+00:00"
  }
}
```

### 2.4 `POST /api/v1/auth/login`（防爆破限流：默认连续错 5 次锁 300s）
- **Input JSON**: `{ "username": "string(必填)", "password": "string(必填)", "client_type": "web|android(默认web)" }`
- **Output `200 data`**: 同 `register` 返回结构。

### 2.5 `POST /api/v1/auth/refresh`
- **Input JSON**: `{ "refresh_token": "string(必填, >=16字符)" }`
- **Output `200 data`**: 轮换后的新 `{ access_token, refresh_token, token_type, expires_in, user }`（旧 `refresh_token` 立即吊销）。

### 2.6 `POST /api/v1/auth/logout`（需 `Bearer JWT`）
- **Input JSON**: `{ "refresh_token": "string(必填)" }`
- **Output `200 data`**: `{ "revoked": true }`

### 2.7 `GET /api/v1/auth/me`（需 `Bearer JWT`）& `PATCH /api/v1/auth/password`（需 `Bearer JWT`）
- `GET /me` **Output `data`**: `{ "user": UserOut }`
- `PATCH /password` **Input JSON**: `{ "old_password": "string(必填)", "new_password": "string(必填, 6~128字符)" }` → **Output `data`**: `{ "updated": true }`（同时吊销该用户其他旧会话）。

---

## 三、 长辈端设备模块（`/api/v1/elder/*`）

> 除 `POST /register` 外，所有 `/api/v1/elder/*` 接口**必须携带请求头**：
> `X-Device-Id: <uuid>`、`X-Device-Token: <raw_token>`

### 3.1 `POST /api/v1/elder/register`（免 Token，首次注册或按 `device_uid` 恢复并轮换凭证）
- **Input JSON**:
  - `device_uid` (`string`, 必填, 4~128 字符，每台设备安装唯一标识)
  - `elder_name` (`string`, 可选, 默认 `"家中长辈"`, 最多 64 字符)
  - `device_model` (`string`, 可选, 默认 `"Android 手机"`, 最多 128 字符)
  - `os_version` (`string`, 可选, 最多 64 字符)
  - `community_id` (`int | null`, 可选)
- **Output `200 data`**:
```json
{
  "device": {
    "id": "uuid",
    "elder_name": "张阿姨",
    "device_model": "Pixel 8",
    "os_version": "Android 15",
    "community_id": 1,
    "guard_enabled": false,
    "health_score": 100,
    "online": true,
    "last_seen_at": "2026-12-29T08:00:00+00:00"
  },
  "device_token": "sg_dev_xxxxxxxx"
}
```

### 3.2 `POST /api/v1/elder/bind-code`
- **Input JSON**: `{ "force_refresh": false }`（`bool`, 可选）
- **Output `200 data`**: `{ "bind_code": "492817", "expires_in": 600, "expires_at": 1798531800 }`

### 3.3 `POST /api/v1/elder/heartbeat`
- **Input JSON**: `{ "guard_enabled": true, "device_model": "string?", "elder_name": "string?" }`
- **Output `200 data`**: `{ "online": true, "guard_enabled": true, "health_score": 72, "blocked_packages": ["edu.hdu.demo.freeeggs"] }`

### 3.4 `POST /api/v1/elder/apps/scan`
- **Input JSON**:
```json
{
  "apps": [
    {
      "package_name": "edu.hdu.demo.freeeggs",
      "app_name": "免费领鸡蛋",
      "version_name": "1.0.8",
      "installer_source": "未知来源侧载",
      "is_sideloaded": true,
      "permissions": ["android.permission.READ_SMS", "android.permission.SYSTEM_ALERT_WINDOW"],
      "sensitive_behaviors": ["CLIPBOARD_ACCESS", "开机自启广播"],
      "blacklist_hit": false
    }
  ]
}
```
- **Output `200 data`**:
```json
{
  "health_score": 72,
  "high_risk_count": 1,
  "cost_metrics": {
    "total_apps": 10,
    "ml_fast_pass_count": 9,
    "cache_hit_count": 0,
    "llm_verified_count": 1,
    "token_saved_percent": 90.0,
    "active_algorithm": "gbdt",
    "active_model_version": "gbdt-20261229-1",
    "threshold_low": 35,
    "threshold_high": 85
  },
  "apps": [
    {
      "id": 1,
      "device_id": "uuid",
      "package_name": "edu.hdu.demo.freeeggs",
      "app_name": "免费领鸡蛋",
      "version_name": "1.0.8",
      "installer_source": "未知来源侧载",
      "is_sideloaded": true,
      "permissions": ["android.permission.READ_SMS"],
      "high_risk_perms": ["读取短信验证码", "全局悬浮窗弹窗", "读取手机剪贴板"],
      "sensitive_behaviors": ["CLIPBOARD_ACCESS"],
      "blacklist_hit": false,
      "ml_score": 96,
      "ml_algorithm": "gbdt",
      "ml_model_version": "gbdt-20261229-1",
      "feature_explanations": ["[模型特征 · gbdt] 【交叉矛盾】福利诱饵外衣 × 短信/通话隐私 ..."],
      "llm_triggered": true,
      "cache_hit": false,
      "risk_score": 96,
      "risk_level": "CRITICAL",
      "analysis_engine": "gbdt+llm:deepseek-chat",
      "summary": "一句话风险结论",
      "mismatch_reason": "详细语义背离报告",
      "elder_speech": "给老人听的清晰语音提醒",
      "child_advice": "给子女的处置建议",
      "control_status": "NORMAL",
      "updated_at": "2026-12-29T08:05:00+00:00"
    }
  ]
}
```

### 3.5 `POST /api/v1/elder/telemetry/window`（纯瘦端窗口遥测上报 → 后端动态大脑统一研判并返回动作指令）
- **Input JSON**（手机端不做任何风险判断，仅上报原始窗口数据）：
  - `package_name` (`string`, 必填, 当前前台包名)
  - `app_name` (`string`, 可选, 应用显示名)
  - `class_name` (`string`, 可选, 窗口/Activity 类名)
  - `visible_text` (`string`, 可选, 最多 1500 字符, 无障碍节点提取的原始文本)
  - `jump_chain` (`string`, 可选, 最多 500 字符, 端侧附带的近期包名切换链；后端同时维护服务端 `12s` 滑动跳转窗口)
- **Output `200 data`**：
```json
{
  "throttled": false,
  "detected_event_type": "SETTINGS_HIJACK",
  "health_score": 66,
  "directive": {
    "action": "FORCE_HOME_AND_WARN",
    "risk_level": "CRITICAL",
    "title": "拦截设置劫持诱导：免费领鸡蛋 引导进入系统敏感设置",
    "message": "检测到免费领鸡蛋正在诱骗开启无障碍或未知来源安装权限，已为您强制阻断。",
    "elder_speech": "危险！免费领鸡蛋正在诱骗您修改手机重要设置，千万不要点开启，守护盾已帮您返回安全桌面！",
    "event_id": 12
  },
  "event": { /* SecurityEventOut | null (当 action == NOOP 或 throttled 时为 null) */ }
}
```

### 3.6 `GET /api/v1/elder/commands/pending` & `POST /api/v1/elder/commands/{command_id}/ack`
- `GET /pending` **Output `data`**: `{ "items": [ RemoteCommandOut ] }`
- `POST /{command_id}/ack` **Output `data`**: `{ "command": RemoteCommandOut }`（`status` 变为 `ACKED`）

---

## 四、 普通子女用户模块（`/api/v1/guardian/*`，需 `Bearer JWT` + 行级隔离）

### 4.1 `POST /api/v1/guardian/bindings`（消费 6 位绑定码，防撞库限流每分钟 5 次）
- **Input JSON**: `{ "bind_code": "492817(6位数字必填)", "relation_label": "妈妈的手机(1~64字符必填)" }`
- **Output `200 data`**: `{ "binding": { "id": 1, "device_id": "uuid", "relation_label": "妈妈的手机", "bind_role": "OWNER", "elder_name": "张阿姨", "device_model": "Pixel 8" } }`

### 4.2 `GET /api/v1/guardian/devices`（仅返回本人名下已绑定设备）
- **Output `200 data`**:
```json
{
  "items": [
    {
      "binding_id": 1,
      "device_id": "uuid",
      "relation_label": "妈妈的手机",
      "bind_role": "OWNER",
      "elder_name": "张阿姨",
      "device_model": "Pixel 8",
      "elder_online": true,
      "guard_enabled": true,
      "health_score": 72,
      "high_risk_count": 1,
      "today_event_count": 2,
      "last_seen_at": "2026-12-29T08:06:00+00:00"
    }
  ]
}
```

### 4.3 `PATCH /api/v1/guardian/bindings/{device_id}` & `DELETE /api/v1/guardian/bindings/{device_id}`
- `PATCH` **Input JSON**: `{ "relation_label": "外婆的华为(1~64字符必填)" }` → **Output `data`**: `{ "binding_id": 1, "device_id": "uuid", "relation_label": "外婆的华为" }`
- `DELETE` → 解除绑定并写 `device_binding_logs` → **Output `data`**: `{ "unbound": true }`

### 4.4 `GET /api/v1/guardian/devices/{device_id}/overview`（非绑定人返回 `403 RBAC_DEVICE_FORBIDDEN`）
- **Output `200 data`**: `{ "device": DeviceOut, "stats": { "total_apps", "high_risk_count", "blocked_count", "today_event_count", ...cost_metrics }, "blocked_packages": ["..."], "apps": [AppAuditOut], "events": [SecurityEventOut] }`

### 4.5 `GET /api/v1/guardian/devices/{device_id}/binding-logs`（查询该设备绑定/解绑审计日志，分页）
- **Query**: `page`, `page_size`
- **Output `200 data`**: `{ "items": [ { "id": 1, "action": "BOUND", "actor_user_id": "uuid|null", "code_masked": "49**17", "detail": "...", "created_at": "..." } ], "pagination": { ... } }`

### 4.6 `POST /api/v1/guardian/devices/{device_id}/commands`（远程下发指令）
- **Input JSON**: `{ "command_type": "VOICE_WARN|BLOCK_APP|TRUST_APP|TRIGGER_SCAN", "target_package": "string?", "target_app_name": "string?", "message": "string?" }`
- **Output `200 data`**: `{ "command": RemoteCommandOut, "delivered_live": true }`

### 4.7 `POST /api/v1/guardian/events/{event_id}/handle`（标记所属设备告警已处置）
- **Output `200 data`**: `{ "event": SecurityEventOut }`

---

## 五、 全局管理员模块（`/api/v1/admin/*`，严格要求 `role == ADMIN`）

### 5.1 社区字典管理：`POST /api/v1/admin/communities`
- **Input JSON**: `{ "code": "HZ_QT_002", "name": "白杨街道银龄社区", "city": "杭州市", "district": "钱塘区" }`
- **Output `201 data`**: `{ "community": CommunityOut }`

### 5.2 全局综合情报大屏：`GET /api/v1/admin/intelligence/overview`
- **Output `200 data`**:
```json
{
  "platform_metrics": {
    "total_users": 42,
    "total_devices": 38,
    "online_devices": 29,
    "guard_enabled_devices": 27,
    "avg_health_score": 84.5,
    "today_events_total": 19,
    "critical_events_today": 6,
    "feature_sample_count": 78,
    "registered_model_count": 5,
    "community_device_distribution": { "示范社区": 28, "白杨街道银龄社区": 10 }
  },
  "cost_funnel_metrics": {
    "total_app_audits": 412,
    "ml_fast_pass_count": 374,
    "llm_triggered_count": 17,
    "cache_saved_count": 21,
    "llm_cache_reuse_hits": 45,
    "effective_token_saved_percent": 95.9,
    "active_algorithm": "gbdt",
    "active_model_version": "gbdt-20261229-1",
    "threshold_low": 35,
    "threshold_high": 85
  },
  "event_type_breakdown": { "AD_POPUP": 9, "SETTINGS_HIJACK": 5, "ILLEGAL_JUMP": 3, "BLOCKED_LAUNCH": 2 },
  "top_threats": [ /* ThreatIntelligenceOut[] */ ],
  "recent_high_risk_events": [ /* SecurityEventOut[] */ ]
}
```

### 5.3 社区威胁情报库：`GET /api/v1/admin/intelligence/threats` & `PATCH /api/v1/admin/intelligence/threats/{package_name}`
- `GET` Query: `verdict?`, `page`, `page_size` → **Output `data`**: `{ "items": [ ThreatIntelligenceOut ], "pagination": {...} }`
- `PATCH` **Input JSON**: `{ "community_verdict": "OBSERVING|CONFIRMED_ROGUE|FALSE_POSITIVE", "note": "string?" }` → **Output `data`**: `{ "threat": ThreatIntelligenceOut }`（同步回流黄金样本至 `app_feature_samples` + 记 `admin_audit_logs`）

### 5.4 多供应商 LLM 故障转移池（🆕 动态管理，告别 `.env` 硬编码）
- **`GET /api/v1/admin/llm-providers`**：列出全部大模型供应商（`api_key_masked` 永远脱敏如 `sk-****3a9f`，含 `priority`、`daily_token_limit`、`daily_tokens_used`、`cooldown_until`、`last_error`、`is_enabled`）
- **`POST /api/v1/admin/llm-providers`**：新增供应商
  - **Input JSON**: `{ "name": "DeepSeek 主通道", "provider_type": "openai_compatible", "base_url": "https://api.deepseek.com/v1", "model_name": "deepseek-chat", "api_key": "sk-xxx", "priority": 1, "timeout_seconds": 18, "daily_token_limit": 500000, "is_enabled": true }`
  - **Output `201 data`**: `{ "provider": LlmProviderOut }`（Key 经 `APP_MASTER_KEY` 加密落库）
- **`PATCH /api/v1/admin/llm-providers/{provider_id}`**：动态修改优先级、额度、模型名、启用态或轮换 Key
- **`DELETE /api/v1/admin/llm-providers/{provider_id}`**：删除供应商
- **`POST /api/v1/admin/llm-providers/{provider_id}/test`**：实时发送轻量探测请求，返回 `{ "reachable": true, "latency_ms": 412, "error": null }`
- **`POST /api/v1/admin/llm-providers/{provider_id}/reset-cooldown`**：手动清除熔断冷却（例如平台充值后立即恢复）

### 5.5 动态系统策略配置（🆕 全部落库 `system_configs`，后台实时热生效）
- **`GET /api/v1/admin/configs`**：返回全部动态业务参数：
```json
{
  "ml_threshold_low": 35,
  "ml_threshold_high": 85,
  "auto_feedback_high_score": 80,
  "auto_feedback_low_score": 20,
  "bind_code_ttl_seconds": 600,
  "device_heartbeat_ttl_seconds": 45,
  "event_rate_limit_seconds": 6,
  "login_max_attempts": 5,
  "login_lock_seconds": 300,
  "bind_max_attempts_per_min": 5,
  "llm_enable_stage2": true,
  "llm_fallback_on_all_failed": true
}
```
- **`PUT /api/v1/admin/configs`**：局部或全量更新以上任意参数（自动校验 `ml_threshold_low < ml_threshold_high` 等约束、持久化 PG 并记 `admin_audit_logs`）。

### 5.6 专属 ML 特征样本库 & 多算法训练热切换（`/api/v1/admin/ml/*`）
- **`GET /api/v1/admin/ml/samples`**（Query: `label?`, `label_source?`, `page`, `page_size`）→ `{ "summary": {...}, "items": [...], "pagination": {...} }`
- **`POST /api/v1/admin/ml/samples`**（单条录入）& **`POST /api/v1/admin/ml/samples/bulk`**（批量导入 `{"samples": [...]}`）
- **`POST /api/v1/admin/ml/train`**：`{ "algorithms": ["logistic_regression", "random_forest", "gbdt", "mlp"], "auto_activate_best": true }` → 返回 4 种模型 `accuracy/precision/recall/f1/cv_f1/roc_auc/confusion_matrix` 对比结果
- **`GET /api/v1/admin/ml/models`** & **`POST /api/v1/admin/ml/models/{model_id}/activate`**（零停机热切换线上模型）
- **`POST /api/v1/admin/ml/predict-preview`（🆕 5 算法同屏沙箱对比）**：
  - **Input JSON**: `{ "package_name": "edu.hdu.demo.freeeggs", "app_name": "免费领鸡蛋", "permissions": [...], "behaviors": [...], "is_sideloaded": true }`
  - **Output `200 data`**: 返回 28 维特征向量 + 当前所有已注册算法（`rule_tree / LR / RF / GBDT / MLP`）各自的预测分、概率与 Top 贡献因子，供 Web 模型实验室同屏对比！

### 5.7 全局分页查询接口
- `GET /api/v1/admin/devices`（Query: `community_id?`, `page`, `page_size`）
- `GET /api/v1/admin/events`（Query: `event_type?`, `risk_level?`, `page`, `page_size`）
- `GET /api/v1/admin/audit-logs`（Query: `action?`, `page`, `page_size`）

---

## 六、 WebSocket 认证与隔离推送协议

- **长辈端**：`ws://<host>/ws/v1/device/{device_id}?device_token=<token>`
  - 上行：`"ping"`、或实时窗口遥测 JSON `{"type":"TELEMETRY_WINDOW","package_name":"...","app_name":"...","class_name":"...","visible_text":"...","jump_chain":"..."}`
  - 下行：`DIRECTIVE`（后端动态大脑裁决的即时动作指令）、`REMOTE_COMMAND`（子女远程劝阻/拉黑/体检指令）、`PONG`
- **普通子女 / 全局管理员**：`ws://<host>/ws/v1/user?token=<access_token>`
  - `USER` 下行（仅本人绑定设备）：`STATUS_UPDATE`、`SCAN_COMPLETED`、`NEW_EVENT`、`COMMAND_ACKED`、`PONG`
  - `ADMIN` 下行（全局社区情报频道）：`ADMIN_THREAT_UPDATE`、`STATUS_UPDATE`、`SCAN_COMPLETED`、`PONG`
