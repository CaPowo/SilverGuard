package edu.hdu.silverguard.service

import android.content.Context
import android.content.pm.ApplicationInfo
import android.content.pm.PackageInfo
import android.content.pm.PackageManager
import android.os.Build
import edu.hdu.silverguard.data.model.AppScanItemReq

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

    fun scanInstalledThirdPartyApps(context: Context): List<AppScanItemReq> {
        val pm = context.packageManager
        val selfPkg = context.packageName
        val flags = PackageManager.GET_PERMISSIONS or PackageManager.GET_RECEIVERS or PackageManager.GET_SERVICES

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
        val flags = PackageManager.GET_PERMISSIONS or PackageManager.GET_RECEIVERS or PackageManager.GET_SERVICES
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
        // Exclude preinstalled ROM / Google / OEM system apps (e.g. Play Store, Google Maps,
        // Chrome, Gboard, SystemUI updates) so scans focus cleanly on user-installed apps.
        if (isSystem) return null

        val appName = try {
            pm.getApplicationLabel(appInfo)?.toString()?.trim().orEmpty().ifBlank { pkgName }
        } catch (_: Exception) {
            pkgName
        }
        val versionName = pkgInfo.versionName ?: "1.0"
        val perms = pkgInfo.requestedPermissions?.filter { !it.isNullOrBlank() }?.distinct().orEmpty()

        val installerPkg = resolveInstallerPackage(pm, pkgName)
        val isSideloaded = installerPkg.isNullOrBlank() || installerPkg !in OFFICIAL_INSTALLERS
        val installerSource = when {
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
            blacklistHit = false
        )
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
