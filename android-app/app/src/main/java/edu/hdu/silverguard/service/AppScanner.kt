package edu.hdu.silverguard.service

import android.content.Context
import android.content.pm.ApplicationInfo
import android.content.pm.PackageInfo
import android.content.pm.PackageManager
import android.os.Build
import edu.hdu.silverguard.data.model.AppScanItemReq
import java.security.MessageDigest

/**
 * Pure Thin-Client Static App Sensor.
 * Collects raw installed third-party app metadata, declared permissions, and manifest component facts.
 * Contains ZERO local risk scoring or heuristic judgement — 100% analysis runs in the cloud backend.
 */
object AppScanner {

    private val OFFICIAL_INSTALLERS = setOf(
        "com.android.vending",
        "com.huawei.appmarket",
        "com.hihonor.appmarket",
        "com.xiaomi.market",
        "com.heytap.market",
        "com.oppo.market",
        "com.bbk.appstore",
        "com.sec.android.app.samsungapps",
        "com.meizu.mstore",
        "com.lenovo.leos.appstore",
        "com.tencent.android.qqdownloader",
        "com.wandoujia.phoenix2"
    )

    private fun packageQueryFlags(): Int {
        val base = PackageManager.GET_PERMISSIONS or PackageManager.GET_RECEIVERS or PackageManager.GET_SERVICES
        return if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.P) {
            base or PackageManager.GET_SIGNING_CERTIFICATES
        } else {
            @Suppress("DEPRECATION")
            base or PackageManager.GET_SIGNATURES
        }
    }

    fun scanInstalledThirdPartyApps(context: Context): List<AppScanItemReq> {
        val pm = context.packageManager
        val selfPkg = context.packageName
        val flags = packageQueryFlags()

        val packages: List<PackageInfo> = try {
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
                pm.getInstalledPackages(PackageManager.PackageInfoFlags.of(flags.toLong()))
            } else {
                @Suppress("DEPRECATION")
                pm.getInstalledPackages(flags)
            }
        } catch (_: Exception) {
            emptyList()
        }

        val items = mutableListOf<AppScanItemReq>()
        for (pkgInfo in packages) {
            extractSinglePackageInfo(pm, selfPkg, pkgInfo)?.let { items.add(it) }
        }
        return items.sortedBy { it.appName }
    }

    /**
     * Scans a single newly installed/updated package immediately upon ACTION_PACKAGE_ADDED.
     * Pure thin-client fact extraction (zero local risk logic).
     */
    fun scanSinglePackage(context: Context, packageName: String): AppScanItemReq? {
        val selfPkg = context.packageName
        if (packageName.isBlank() || packageName == selfPkg) return null
        val pm = context.packageManager
        val flags = packageQueryFlags()
        val pkgInfo = try {
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
                pm.getPackageInfo(packageName, PackageManager.PackageInfoFlags.of(flags.toLong()))
            } else {
                @Suppress("DEPRECATION")
                pm.getPackageInfo(packageName, flags)
            }
        } catch (_: Exception) {
            return null
        }
        return extractSinglePackageInfo(pm, selfPkg, pkgInfo)
    }

    private fun extractSinglePackageInfo(
        pm: PackageManager,
        selfPkg: String,
        pkgInfo: PackageInfo
    ): AppScanItemReq? {
        val appInfo = pkgInfo.applicationInfo ?: return null
        val pkgName = pkgInfo.packageName ?: return null
        if (pkgName == selfPkg) return null

        val isSystem = (appInfo.flags and ApplicationInfo.FLAG_SYSTEM) != 0
        if (isSystem) {
            // Keep launchable third-party preinstalled bloatware (common on budget elder phones)
            // while skipping headless background OS daemons & OS platform-key core components.
            val hasLauncherIcon = pm.getLaunchIntentForPackage(pkgName) != null
            if (!hasLauncherIcon) return null
            val isPlatformSigned = try {
                @Suppress("DEPRECATION")
                pm.checkSignatures("android", pkgName) == PackageManager.SIGNATURE_MATCH
            } catch (_: Exception) {
                false
            }
            if (isPlatformSigned) return null
        }

        val certSha256 = extractSigningCertSha256(pkgInfo)

        val appName = try {
            pm.getApplicationLabel(appInfo)?.toString()?.trim().orEmpty().ifBlank { pkgName }
        } catch (_: Exception) {
            pkgName
        }
        val versionName = pkgInfo.versionName ?: "1.0"
        val perms = pkgInfo.requestedPermissions?.filter { !it.isNullOrBlank() }?.distinct().orEmpty()

        val installerPkg = resolveInstallerPackage(pm, pkgName)
        val isSideloaded = !isSystem && (installerPkg.isNullOrBlank() || installerPkg !in OFFICIAL_INSTALLERS)
        val installerSource = when {
            isSystem -> "系统分区预装"
            installerPkg.isNullOrBlank() -> "未知来源侧载"
            installerPkg in OFFICIAL_INSTALLERS -> "官方应用商店 ($installerPkg)"
            else -> "第三方渠道侧载 ($installerPkg)"
        }

        val rawBehaviors = mutableListOf<String>()
        if ("android.permission.RECEIVE_BOOT_COMPLETED" in perms && !pkgInfo.receivers.isNullOrEmpty()) {
            rawBehaviors.add("开机自启广播")
        }
        val hasAccessibilitySvc = pkgInfo.services?.any { svc ->
            svc.permission == "android.permission.BIND_ACCESSIBILITY_SERVICE"
        } == true
        if (hasAccessibilitySvc) {
            rawBehaviors.add("声明无障碍服务组件")
        }

        return AppScanItemReq(
            packageName = pkgName,
            appName = appName,
            versionName = versionName,
            installerSource = installerSource,
            isSideloaded = isSideloaded,
            permissions = perms,
            sensitiveBehaviors = rawBehaviors,
            blacklistHit = false,
            signingCertSha256 = certSha256,
            isSystemApp = isSystem
        )
    }

    private fun extractSigningCertSha256(pkgInfo: PackageInfo): String {
        return try {
            val rawBytes: ByteArray? = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.P) {
                val si = pkgInfo.signingInfo
                val sigs = if (si == null) null else if (si.hasMultipleSigners()) si.apkContentsSigners else si.signingCertificateHistory
                sigs?.firstOrNull()?.toByteArray()
            } else {
                @Suppress("DEPRECATION")
                pkgInfo.signatures?.firstOrNull()?.toByteArray()
            }
            if (rawBytes == null) return ""
            val digest = MessageDigest.getInstance("SHA-256").digest(rawBytes)
            digest.joinToString("") { "%02x".format(it) }
        } catch (_: Exception) {
            ""
        }
    }

    private fun resolveInstallerPackage(pm: PackageManager, packageName: String): String? {
        return try {
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.R) {
                pm.getInstallSourceInfo(packageName).installingPackageName
            } else {
                @Suppress("DEPRECATION")
                pm.getInstallerPackageName(packageName)
            }
        } catch (_: Exception) {
            null
        }
    }
}
