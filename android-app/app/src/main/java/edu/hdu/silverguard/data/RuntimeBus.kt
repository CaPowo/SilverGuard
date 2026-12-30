package edu.hdu.silverguard.data

import edu.hdu.silverguard.data.model.AppAuditDto
import edu.hdu.silverguard.data.model.DirectiveDto
import kotlinx.coroutines.flow.MutableSharedFlow
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.asSharedFlow
import kotlinx.coroutines.flow.asStateFlow
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale

data class ElderGuardRecord(
    val timeText: String,
    val title: String,
    val message: String,
    val riskLevel: String,
    val isFamilyVoice: Boolean = false
)

object RuntimeBus {
    // ---------- Elder Live State ----------
    private val _elderWsConnected = MutableStateFlow(false)
    val elderWsConnected = _elderWsConnected.asStateFlow()

    private val _accessibilityActive = MutableStateFlow(false)
    val accessibilityActive = _accessibilityActive.asStateFlow()

    private val _elderHealthScore = MutableStateFlow(100)
    val elderHealthScore = _elderHealthScore.asStateFlow()

    private val _boundGuardians = MutableStateFlow<List<String>>(emptyList())
    val boundGuardians = _boundGuardians.asStateFlow()

    private val _primaryGuardianName = MutableStateFlow("")
    val primaryGuardianName = _primaryGuardianName.asStateFlow()

    private val _primaryGuardianAvatar = MutableStateFlow("")
    val primaryGuardianAvatar = _primaryGuardianAvatar.asStateFlow()

    private val _overlayAutoActionSeconds = MutableStateFlow(10)
    val overlayAutoActionSeconds = _overlayAutoActionSeconds.asStateFlow()

    // Authoritative server-synced blocklist (populated by heartbeat + BLOCK_APP/TRUST_APP commands)
    private val _blockedPackages = MutableStateFlow<Set<String>>(emptySet())
    val blockedPackages = _blockedPackages.asStateFlow()

    private val _elderApps = MutableStateFlow<List<AppAuditDto>>(emptyList())
    val elderApps = _elderApps.asStateFlow()

    private val _elderRecords = MutableStateFlow<List<ElderGuardRecord>>(emptyList())
    val elderRecords = _elderRecords.asStateFlow()

    private val _activeFamilyNotice = MutableStateFlow<String?>(null)
    val activeFamilyNotice = _activeFamilyNotice.asStateFlow()

    private val _remoteScanRequests = MutableSharedFlow<Unit>(extraBufferCapacity = 4)
    val remoteScanRequests = _remoteScanRequests.asSharedFlow()

    // Live directive channel delivered from WS/HTTP -> AccessibilityService Overlay Executor
    private val _cloudDirectives = MutableSharedFlow<DirectiveDto>(extraBufferCapacity = 16)
    val cloudDirectives = _cloudDirectives.asSharedFlow()

    // ---------- Child Live State ----------
    private val _childWsConnected = MutableStateFlow(false)
    val childWsConnected = _childWsConnected.asStateFlow()

    private val _childRefreshSignals = MutableSharedFlow<String>(extraBufferCapacity = 16)
    val childRefreshSignals = _childRefreshSignals.asSharedFlow()

    fun setElderWsConnected(connected: Boolean) {
        _elderWsConnected.value = connected
    }

    fun setAccessibilityActive(active: Boolean) {
        _accessibilityActive.value = active
    }

    // Track recently scanned packages (dedupes ForegroundService + AccessibilityService install scans & first-open audit)
    private val recentSingleScanAt = java.util.concurrent.ConcurrentHashMap<String, Long>()
    private val sessionAuditedPackages = java.util.Collections.synchronizedSet(mutableSetOf<String>())

    fun tryAcquireSingleScanSlot(pkg: String, cooldownMs: Long = 10_000L): Boolean {
        val clean = pkg.trim()
        if (clean.isBlank()) return false
        val now = System.currentTimeMillis()
        val prev = recentSingleScanAt[clean] ?: 0L
        if (now - prev < cooldownMs) return false
        recentSingleScanAt[clean] = now
        return true
    }

    fun isPackageAuditedInSession(pkg: String): Boolean {
        val clean = pkg.trim()
        return clean in sessionAuditedPackages || _elderApps.value.any { it.packageName == clean }
    }

    fun markPackageAuditedInSession(pkg: String) {
        val clean = pkg.trim()
        if (clean.isNotBlank()) sessionAuditedPackages.add(clean)
    }

    fun updateElderScan(score: Int, apps: List<AppAuditDto>) {
        _elderHealthScore.value = score
        _elderApps.value = apps
        apps.forEach { if (it.packageName.isNotBlank()) sessionAuditedPackages.add(it.packageName) }
    }

    fun mergeSingleElderAudit(score: Int, audit: AppAuditDto) {
        _elderHealthScore.value = score
        if (audit.packageName.isNotBlank()) sessionAuditedPackages.add(audit.packageName)
        val merged = _elderApps.value.filterNot { it.packageName == audit.packageName } + audit
        _elderApps.value = merged.sortedByDescending { it.riskScore }
    }

    fun removeElderApp(packageName: String) {
        val clean = packageName.trim()
        if (clean.isBlank()) return
        sessionAuditedPackages.remove(clean)
        recentSingleScanAt.remove(clean)
        _elderApps.value = _elderApps.value.filterNot { it.packageName == clean }
        _blockedPackages.value = _blockedPackages.value - clean
    }

    fun updateAppControlStatus(packageName: String, controlStatus: String) {
        val clean = packageName.trim()
        if (clean.isBlank()) return
        _elderApps.value = _elderApps.value.map { app ->
            if (app.packageName == clean) app.copy(controlStatus = controlStatus) else app
        }
    }

    fun syncControlListsFromHeartbeat(blocked: Set<String>, trusted: Set<String>) {
        if (_elderApps.value.isEmpty()) return
        _elderApps.value = _elderApps.value.map { app ->
            when {
                app.packageName in blocked && app.controlStatus != "BLOCKED" -> app.copy(controlStatus = "BLOCKED")
                app.packageName in trusted && app.controlStatus != "TRUSTED" -> app.copy(controlStatus = "TRUSTED")
                else -> app
            }
        }
    }

    fun updateElderHealthScore(score: Int) {
        _elderHealthScore.value = score
    }

    fun updateBoundGuardians(names: List<String>) {
        _boundGuardians.value = names
    }

    fun updatePrimaryGuardian(name: String, avatarData: String) {
        _primaryGuardianName.value = name.trim()
        _primaryGuardianAvatar.value = avatarData.trim()
    }

    fun updateOverlayAutoActionSeconds(seconds: Int) {
        _overlayAutoActionSeconds.value = seconds.coerceIn(3, 30)
    }

    fun updateBlockedPackages(packages: Collection<String>) {
        _blockedPackages.value = packages.map { it.trim() }.filter { it.isNotBlank() }.toSet()
    }

    fun addBlockedPackage(pkg: String) {
        val clean = pkg.trim()
        if (clean.isNotBlank()) _blockedPackages.value = _blockedPackages.value + clean
    }

    fun removeBlockedPackage(pkg: String) {
        val clean = pkg.trim()
        if (clean.isNotBlank()) _blockedPackages.value = _blockedPackages.value - clean
    }

    @Volatile
    private var lastRecordKey: String = ""
    @Volatile
    private var lastRecordAtMs: Long = 0L

    fun addElderRecord(title: String, message: String, riskLevel: String, isFamilyVoice: Boolean = false) {
        val nowMs = System.currentTimeMillis()
        val dedupKey = "$title|$riskLevel"
        if (dedupKey == lastRecordKey && (nowMs - lastRecordAtMs) < 3_000L) return
        lastRecordKey = dedupKey
        lastRecordAtMs = nowMs
        val now = SimpleDateFormat("HH:mm:ss", Locale.getDefault()).format(Date(nowMs))
        val item = ElderGuardRecord(now, title, message, riskLevel, isFamilyVoice)
        _elderRecords.value = (listOf(item) + _elderRecords.value).take(30)
    }

    fun showFamilyNotice(message: String?) {
        _activeFamilyNotice.value = message
    }

    fun emitCloudDirective(directive: DirectiveDto) {
        _cloudDirectives.tryEmit(directive)
    }

    fun emitRemoteScanRequest() {
        _remoteScanRequests.tryEmit(Unit)
    }

    fun setChildWsConnected(connected: Boolean) {
        _childWsConnected.value = connected
    }

    fun emitChildRefresh(reason: String) {
        _childRefreshSignals.tryEmit(reason)
    }
}
