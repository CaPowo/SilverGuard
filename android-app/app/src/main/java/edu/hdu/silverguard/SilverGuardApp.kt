package edu.hdu.silverguard

import android.app.Application
import android.app.NotificationChannel
import android.app.NotificationManager
import android.os.Build
import edu.hdu.silverguard.data.ApiClient
import edu.hdu.silverguard.data.PrefsStore
import edu.hdu.silverguard.data.RuntimeBus

class SilverGuardApp : Application() {
    lateinit var prefs: PrefsStore
        private set
    lateinit var api: ApiClient
        private set

    override fun onCreate() {
        super.onCreate()
        instance = this
        prefs = PrefsStore(this)
        api = ApiClient(prefs)
        RuntimeBus.updateBoundGuardians(prefs.boundGuardians)
        RuntimeBus.updatePrimaryGuardian(prefs.primaryGuardianName, prefs.primaryGuardianAvatar)
        RuntimeBus.updateOverlayAutoActionSeconds(prefs.overlayAutoActionSeconds)
        RuntimeBus.updateBlockedPackages(prefs.blockedPackages)
        createNotificationChannels()
    }

    private fun createNotificationChannels() {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            val nm = getSystemService(NotificationManager::class.java)
            val guardChannel = NotificationChannel(
                CHANNEL_GUARD_SERVICE,
                "银龄守护后台服务",
                NotificationManager.IMPORTANCE_LOW
            ).apply {
                description = "保持守护连接与实时安全防护运行"
                setShowBadge(false)
            }
            val alertChannel = NotificationChannel(
                CHANNEL_URGENT_ALERT,
                "安全风险与家人提醒",
                NotificationManager.IMPORTANCE_HIGH
            ).apply {
                description = "长辈手机异常拦截告警与家人语音劝阻提醒"
                enableVibration(true)
            }
            nm.createNotificationChannel(guardChannel)
            nm.createNotificationChannel(alertChannel)
        }
    }

    companion object {
        const val CHANNEL_GUARD_SERVICE = "silverguard_service"
        const val CHANNEL_URGENT_ALERT = "silverguard_urgent_alert"

        lateinit var instance: SilverGuardApp
            private set
    }
}
