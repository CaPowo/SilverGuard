package edu.hdu.silverguard.ui.theme

import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.lightColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.ui.graphics.Color

// Restrained 90/8/2 Warm Parchment Palette (matching SilverGuard Web Console)
object SgColors {
    val Canvas = Color(0xFFF5EEDC)
    val Card = Color(0xFFFDFBF5)
    val SurfaceSoft = Color(0xFFEFE7D3)
    val Border = Color(0xFFDDD2BC)
    val InkPrimary = Color(0xFF26221C)
    val InkSecondary = Color(0xFF6E6558)
    val InkMuted = Color(0xFF8C8273)

    val Pine = Color(0xFF2D6A4F)
    val PineDark = Color(0xFF1E4D38)
    val PineSoft = Color(0xFFE5F0EA)

    val Danger = Color(0xFFB91C1C)
    val DangerSoft = Color(0xFFFBEAE8)

    val Amber = Color(0xFFB45309)
    val AmberSoft = Color(0xFFFEF3DC)
}

private val LightColors = lightColorScheme(
    primary = SgColors.Pine,
    onPrimary = Color.White,
    primaryContainer = SgColors.PineSoft,
    onPrimaryContainer = SgColors.PineDark,
    secondary = SgColors.InkSecondary,
    onSecondary = Color.White,
    background = SgColors.Canvas,
    onBackground = SgColors.InkPrimary,
    surface = SgColors.Card,
    onSurface = SgColors.InkPrimary,
    surfaceVariant = SgColors.SurfaceSoft,
    onSurfaceVariant = SgColors.InkSecondary,
    outline = SgColors.Border,
    error = SgColors.Danger,
    onError = Color.White,
    errorContainer = SgColors.DangerSoft,
    onErrorContainer = SgColors.Danger
)

@Composable
fun SilverGuardTheme(content: @Composable () -> Unit) {
    MaterialTheme(
        colorScheme = LightColors,
        content = content
    )
}
