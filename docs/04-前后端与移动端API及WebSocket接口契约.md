# 04 · 前后端与移动端 API 及 WebSocket 接口契约

> **文档地位**：`feat/server-backend`、`feat/server-frontend`、`feat/android-app` 唯一契约标准。  
> **鉴权体系**：
> 1. **子女 / 全局管理员（App 子女端 & Web 端）**：`Authorization: Bearer <access_token>`（JWT，载荷含 `sub=user_id`, `role=USER|ADMIN`）；
> 2. **长辈端设备（Android 长辈守护模式）**：`X-Device-Id: <device_uuid>` + `X-Device-Token: <device_token>`。

---

## 一、 统一枚举与错误码规范

| 枚举名 | 允许取值 |
| :--- | :--- |
| `user_role` | `USER`（普通子女/监护人） \| `ADMIN`（全局社区反诈管理员） |
| `bind_role` | `OWNER`（主绑定人） \| `MEMBER`（共享亲属） |
| `risk_level` | `SAFE` \| `MEDIUM` \| `HIGH` \| `CRITICAL` |
| `control_status` | `NORMAL` \| `BLOCKED` \| `TRUSTED` |
| `event_type` | `AD_POPUP` \| `ILLEGAL_JUMP` \| `SETTINGS_HIJACK` \| `BLOCKED_LAUNCH` |
| `command_type` | `VOICE_WARN` \| `BLOCK_APP` \| `TRUST_APP` \| `TRIGGER_SCAN` |
| `community_verdict` | `OBSERVING` \| `CONFIRMED_ROGUE` \| `FALSE_POSITIVE` |

**HTTP 状态码约定**：
- `200 / 201`：成功
- `400`：参数不合法或绑定码已过期/已使用
- `401`：未登录、JWT 失效或设备 Token 无效
- `403`：越权访问（例如普通用户访问他人设备或访问 `/api/admin/*`）
- `404`：目标资源不存在

---

## 二、 认证与账号接口（`/api/auth/*`）

### 1) `POST /api/auth/register`（普通子女用户注册）
- **Request**:
```json
{
  "username": "zhang_son",
  "password": "Password123!",
  "display_name": "张小明",
  "phone": "13800138000",
  "community_name": "示范社区"
}
```
- **Response `201`**: `{ "ok": true, "access_token": "<jwt>", "token_type": "bearer", "user": { "id": "uuid", "username": "zhang_son", "display_name": "张小明", "role": "USER", "community_name": "示范社区" } }`
> 注：公开注册接口**强制固定** `role = "USER"`，禁止客户端自传 `ADMIN` 提权；管理员由服务端初始化脚本或现有管理员创建。

### 2) `POST /api/auth/login`（普通用户 / 全局管理员登录）
- **Request**: `{ "username": "zhang_son", "password": "Password123!" }`
- **Response `200`**: `{ "ok": true, "access_token": "<jwt>", "token_type": "bearer", "user": { "id": "...", "username": "...", "display_name": "...", "role": "USER|ADMIN", "community_name": "..." } }`

### 3) `GET /api/auth/me`（需 JWT）
- **Response `200`**: `{ "ok": true, "user": { ... } }`

---

## 三、 长辈端设备接口（`/api/devices/*`，需 `X-Device-Id` + `X-Device-Token`）

### 4) `POST /api/devices/register`（无需 Token，首次启动注册或凭旧 `device_uid` 恢复）
- **Request**:
```json
{
  "device_uid": "android-id-or-uuid-per-install",
  "elder_name": "张阿姨",
  "device_model": "Pixel Emulator",
  "os_version": "Android 15",
  "community_name": "示范社区"
}
```
- **Response `200`**:
```json
{
  "ok": true,
  "device": {
    "id": "550e8400-e29b-41d4-a716-446655440000",
    "elder_name": "张阿姨",
    "device_model": "Pixel Emulator",
    "health_score": 100,
    "guard_enabled": false
  },
  "device_token": "sg_dev_live_xxxxxxxxx"
}
```

### 5) `POST /api/devices/bind-code`（生成 10 分钟过期的 6 位绑定码，存 Redis）
- **Header**: `X-Device-Id`, `X-Device-Token`
- **Request**: `{ "force_refresh": false }`
- **Response `200`**:
```json
{
  "ok": true,
  "bind_code": "492817",
  "expires_in": 600,
  "expires_at": 1798527000
}
```
> 后端存入 Redis `sg:bind_code:492817`（`TTL = 600s`）。若 `force_refresh=false` 且该设备已有未过期绑定码，则返回现存码及剩余 `expires_in` 秒数；若 `force_refresh=true` 则作废旧码并生成新码。

### 6) `POST /api/devices/heartbeat`（设备心跳，写 Redis 45s TTL）
- **Request**: `{ "guard_enabled": true, "device_model": "Medium_Phone", "elder_name": "张阿姨" }`
- **Response `200`**: `{ "ok": true, "online": true, "guard_enabled": true, "health_score": 72, "blocked_packages": ["edu.hdu.demo.freeeggs"] }`

### 7) `POST /api/devices/apps/scan`（上报静态画像，执行两阶段特征树 + LLM 检测）
- **Request**: `{ "apps": [ { "package_name": "...", "app_name": "...", "version_name": "...", "installer_source": "...", "is_sideloaded": true, "permissions": [...], "sensitive_behaviors": [...], "blacklist_hit": false } ] }`
- **Response `200`**:
```json
{
  "ok": true,
  "health_score": 72,
  "high_risk_count": 1,
  "cost_metrics": {
    "total_apps": 10,
    "tree_fast_pass_count": 9,
    "llm_verified_count": 1,
    "cache_hit_count": 0,
    "token_saved_percent": 90.0,
    "tree_threshold": 45
  },
  "apps": [ /* AppAuditItem[] */ ]
}
```

### 8) `POST /api/devices/events/report`（上报动态拦截事件，经 Redis 6s 防抖）
- **Request**: `{ "package_name": "edu.hdu.demo.freeeggs", "app_name": "免费领鸡蛋", "event_type": "SETTINGS_HIJACK", "captured_text": "...", "jump_chain": "edu.hdu.demo.freeeggs -> com.android.settings" }`
- **Response `200`**: `{ "ok": true, "throttled": false, "event": { ... }, "health_score": 66 }`

### 9) `GET /api/devices/commands/pending` & `POST /api/devices/commands/{command_id}/ack`
- 老人端轮询待执行指令并在弹出语音劝阻/更新黑名单后回执 `ACKED`。

---

## 四、 子女用户业务接口（需 `Bearer <JWT>`，严格校验绑定归属）

### 10) `POST /api/bindings/bind`（输入 6 位 Redis 时效绑定码完成永久绑定）
- **Request**: `{ "bind_code": "492817", "relation_label": "妈妈的手机" }`
- **业务逻辑**：读取 Redis `sg:bind_code:492817` → 若不存在或过期返回 `400("绑定码无效或已过期，请在长辈端重新生成")` → 写入 PostgreSQL `device_bindings` → **立即删除 Redis 绑定码（一次性消费）**。
- **Response `200`**: `{ "ok": true, "binding": { "device_id": "...", "relation_label": "妈妈的手机", "elder_name": "张阿姨", "device_model": "..." } }`

### 11) `GET /api/bindings/devices`（仅返回当前登录用户已绑定的全部长辈设备列表）
- **Response `200`**: `{ "ok": true, "devices": [ { "device_id": "...", "relation_label": "妈妈的手机", "elder_name": "张阿姨", "device_model": "...", "elder_online": true, "guard_enabled": true, "health_score": 72, "high_risk_count": 1, "today_event_count": 2 } ] }`

### 12) `DELETE /api/bindings/{device_id}`（解绑长辈设备）

### 13) `GET /api/devices/{device_id}/overview`（单设备守护全量快照，非绑定人返回 `403`）
- **Response `200`**: `{ "ok": true, "device": {...}, "stats": { "total_apps": 10, "high_risk_count": 1, "blocked_count": 0, "today_event_count": 2, "tree_fast_pass_count": 9, "llm_verified_count": 1, "token_saved_percent": 90.0, "tree_threshold": 45 }, "blocked_packages": [...], "apps": [...], "events": [...] }`

### 14) `POST /api/devices/{device_id}/commands`（向已绑定长辈端下发远程指令，非绑定人返回 `403`）
- **Request**: `{ "command_type": "VOICE_WARN|BLOCK_APP|TRUST_APP|TRIGGER_SCAN", "target_package": "...", "target_app_name": "...", "message": "..." }`
- **Response `200`**: `{ "ok": true, "command": {...}, "delivered_live": true }`

### 15) `POST /api/events/{event_id}/handle`（将所属设备的某条告警标记为已处置，非绑定人返回 `403`）

---

## 五、 全局管理员社区情报接口（`/api/admin/*`，严格要求 `role == ADMIN`）

普通 `USER` 访问以下任意接口一律返回 `403 Forbidden`：

### 16) `GET /api/admin/intelligence/overview`（全局综合情报汇总大屏指标）
- **Response `200`**:
```json
{
  "ok": true,
  "platform_metrics": {
    "total_users": 42,
    "total_devices": 38,
    "online_devices": 29,
    "guard_enabled_devices": 27,
    "avg_health_score": 84.5,
    "today_events_total": 19,
    "critical_events_today": 6
  },
  "cost_funnel_metrics": {
    "total_app_audits": 412,
    "tree_fast_pass_count": 374,
    "llm_triggered_count": 38,
    "cache_saved_count": 21,
    "effective_token_saved_percent": 95.9,
    "tree_threshold": 45
  },
  "event_type_breakdown": {
    "AD_POPUP": 9,
    "SETTINGS_HIJACK": 5,
    "ILLEGAL_JUMP": 3,
    "BLOCKED_LAUNCH": 2
  },
  "top_threats": [ /* ThreatIntelligenceItem[] Top 10 */ ],
  "recent_high_risk_events": [ /* 脱敏全局高危事件流 */ ]
}
```

### 17) `GET /api/admin/intelligence/threats`（全社区流氓软件威胁情报库列表，支持筛选排序）
### 18) `PATCH /api/admin/intelligence/threats/{package_name}`（管理员社区定性：`CONFIRMED_ROGUE` / `OBSERVING` / `FALSE_POSITIVE`）
- 一旦定性为 `CONFIRMED_ROGUE`，全社区所有设备后续扫描到该包名均可 **0-Token 秒级命中社区联防预警**！

### 19) `GET /api/admin/devices` & `GET /api/admin/events`（分页浏览全平台设备态势与告警日志）
### 20) `GET /api/admin/config/llm` & `POST /api/admin/config/llm`（查询/热更新全局特征树阈值与 LLM API 配置，严禁回传明文 Key）

---

## 六、 WebSocket 认证与隔离推送协议

1. **长辈端连接**：`ws://<host>/ws/device/{device_id}?device_token=<token>`
   - 连接成功立即校验 `device_token` 哈希，并推送该设备 `PENDING` 指令；接收 `REMOTE_COMMAND` 与心跳 `PONG`。
2. **子女 / 全局管理员连接**：`ws://<host>/ws/user?token=<jwt>`
   - **当 `role == USER`**：后端仅将其加入所绑定的 `device_id` 订阅集合；只有名下设备产生 `STATUS_UPDATE` / `SCAN_COMPLETED` / `NEW_EVENT` / `COMMAND_ACKED` 时才收到推送，**绝对收不到他人家庭数据**！
   - **当 `role == ADMIN`**：自动订阅 `global_admin` 情报广播频道，实时接收 `ADMIN_THREAT_UPDATE`、`NEW_EVENT`（脱敏摘要）与 `STATUS_UPDATE`，实现 Web 情报大屏秒级无刷新跳动。
