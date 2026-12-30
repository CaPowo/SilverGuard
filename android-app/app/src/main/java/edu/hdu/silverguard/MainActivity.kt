package edu.hdu.silverguard

import android.Manifest
import android.content.pm.PackageManager
import android.os.Build
import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.runtime.*
import androidx.core.content.ContextCompat
import edu.hdu.silverguard.data.AppRole
import edu.hdu.silverguard.service.ChildAlertForegroundService
import edu.hdu.silverguard.service.ElderGuardForegroundService
import edu.hdu.silverguard.ui.child.ChildAuthScreen
import edu.hdu.silverguard.ui.child.ChildHomeScreen
import edu.hdu.silverguard.ui.elder.ElderHomeScreen
import edu.hdu.silverguard.ui.role.RoleSelectScreen
import edu.hdu.silverguard.ui.theme.SilverGuardTheme

class MainActivity : ComponentActivity() {

    private val requestNotificationPermission =
        registerForActivityResult(ActivityResultContracts.RequestPermission()) { _ -> }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        enableEdgeToEdge()
        ensureNotificationPermission()

        setContent {
            SilverGuardTheme {
                val prefs = SilverGuardApp.instance.prefs
                var role by remember { mutableStateOf(prefs.role) }
                var childLoggedIn by remember { mutableStateOf(prefs.hasChildSession()) }

                when (role) {
                    AppRole.UNSET -> RoleSelectScreen(
                        onSelectRole = { chosen ->
                            prefs.role = chosen
                            role = chosen
                            if (chosen == AppRole.ELDER) {
                                ChildAlertForegroundService.stop(this@MainActivity)
                            } else {
                                ElderGuardForegroundService.stop(this@MainActivity)
                                childLoggedIn = prefs.hasChildSession()
                            }
                        }
                    )

                    AppRole.ELDER -> ElderHomeScreen(
                        onSwitchMode = {
                            ElderGuardForegroundService.stop(this@MainActivity)
                            prefs.role = AppRole.UNSET
                            role = AppRole.UNSET
                        }
                    )

                    AppRole.CHILD -> {
                        if (!childLoggedIn) {
                            ChildAuthScreen(
                                onLoginSuccess = { childLoggedIn = true },
                                onSwitchMode = {
                                    ChildAlertForegroundService.stop(this@MainActivity)
                                    prefs.role = AppRole.UNSET
                                    role = AppRole.UNSET
                                }
                            )
                        } else {
                            ChildHomeScreen(
                                onLoggedOut = { childLoggedIn = false },
                                onSwitchMode = {
                                    ChildAlertForegroundService.stop(this@MainActivity)
                                    prefs.role = AppRole.UNSET
                                    role = AppRole.UNSET
                                }
                            )
                        }
                    }
                }
            }
        }
    }

    private fun ensureNotificationPermission() {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
            if (ContextCompat.checkSelfPermission(this, Manifest.permission.POST_NOTIFICATIONS)
                != PackageManager.PERMISSION_GRANTED
            ) {
                requestNotificationPermission.launch(Manifest.permission.POST_NOTIFICATIONS)
            }
        }
    }
}
