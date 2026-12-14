package fr.julesgourio.coach.ui.theme

import android.content.Context
import androidx.compose.foundation.isSystemInDarkTheme
import androidx.compose.material3.LocalTextStyle
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Typography
import androidx.compose.material3.darkColorScheme
import androidx.compose.material3.lightColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.runtime.Immutable
import androidx.compose.runtime.ReadOnlyComposable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import androidx.compose.runtime.staticCompositionLocalOf
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.Font
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontVariation
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.sp
import fr.julesgourio.coach.R

/** The colours of `web/css/app.css`: c1…c6 are the series and the session families, z1…z5 the heart-rate zones. */
@Immutable
data class Palette(
    val dark: Boolean,
    val bg: Color, val card: Color, val ink: Color, val sub: Color, val mute: Color, val line: Color, val chip: Color,
    val up: Color, val down: Color, val warn: Color, val upBg: Color, val downBg: Color, val warnBg: Color,
    val c: List<Color>, val z: List<Color>, val accent: Color, val link: Color, val seg: Color,
    val night: Color, val night2: Color, val nightLine: Color,
) {
    /** The same colours on the dark block at the top of a screen. */
    fun hero() = copy(
        card = night, ink = Color.White, sub = NightSub, mute = NightSub, line = nightLine, chip = night2,
        up = Color(0xFF4ADE9A), down = Color(0xFFFF8D83), warn = Color(0xFFFFC56B),
        upBg = Color(0x244ADE9A), downBg = Color(0x24FF8D83), warnBg = Color(0x24FFC56B),
        c = listOf(Color(0xFF4A9BF2), Color(0xFFF27B45), Color(0xFF22C08A), Color(0xFFEDA100), Color(0xFFA394F5), Color(0xFF9AA3B5)),
        link = Color(0xFF6AABF1), seg = Color.White,
    )
}

private val NightSub = Color(0xFF9CA5B8)

val Light = Palette(
    dark = false,
    bg = Color(0xFFF3F4F7), card = Color.White, ink = Color(0xFF0E1320), sub = Color(0xFF5A6272), mute = Color(0xFF6F7787),
    line = Color(0xFFE9EBF0), chip = Color(0xFFECEEF2),
    up = Color(0xFF087F54), down = Color(0xFFC7382F), warn = Color(0xFF9A5B00),
    upBg = Color(0xFFE3F4EC), downBg = Color(0xFFFBE9E7), warnBg = Color(0xFFFDF1DC),
    c = listOf(Color(0xFF2A78D6), Color(0xFFEB6834), Color(0xFF1BAF7A), Color(0xFFEDA100), Color(0xFF6250D6), Color(0xFF9AA3B5)),
    z = listOf(Color(0xFF9AA3B5), Color(0xFF2A78D6), Color(0xFF1BAF7A), Color(0xFFEDA100), Color(0xFFD6453D)),
    accent = Color(0xFF2A78D6), link = Color(0xFF1F66BC), seg = Color.White,
    night = Color(0xFF0E1320), night2 = Color(0xFF1A2132), nightLine = Color(0xFF252D40),
)

val Dark = Palette(
    dark = true,
    bg = Color(0xFF0A0D15), card = Color(0xFF131826), ink = Color(0xFFEEF1F6), sub = Color(0xFFAAB2C3), mute = Color(0xFF8C95A8),
    line = Color(0xFF232A3B), chip = Color(0xFF1E2536),
    up = Color(0xFF4ADE9A), down = Color(0xFFFF8D83), warn = Color(0xFFFFC56B),
    upBg = Color(0xFF15332B), downBg = Color(0xFF3A2028), warnBg = Color(0xFF362B18),
    c = listOf(Color(0xFF338CED), Color(0xFFE76624), Color(0xFF00A888), Color(0xFFD28E05), Color(0xFF9887EF), Color(0xFF7C869A)),
    z = listOf(Color(0xFF7C869A), Color(0xFF338CED), Color(0xFF00A888), Color(0xFFD28E05), Color(0xFFEB6263)),
    accent = Color(0xFF338CED), link = Color(0xFF6AABF1), seg = Color(0xFF34405E),
    night = Color(0xFF161D2E), night2 = Color(0xFF232C42), nightLine = Color(0xFF2C3650),
)

val LocalPalette = staticCompositionLocalOf { Light }

/** The colours in force here. */
val Pt: Palette
    @Composable @ReadOnlyComposable get() = LocalPalette.current

/** « Automatique », « Clair » or « Sombre », kept on the phone. */
object Look {
    var mode by mutableStateOf("auto")
        private set

    fun load(context: Context) {
        mode = context.getSharedPreferences("coach", Context.MODE_PRIVATE).getString("theme", "auto") ?: "auto"
    }

    fun choose(context: Context, value: String) {
        mode = value
        context.getSharedPreferences("coach", Context.MODE_PRIVATE).edit().putString("theme", value).apply()
    }

    val dark: Boolean
        @Composable get() = when (mode) {
            "light" -> false
            "dark" -> true
            else -> isSystemInDarkTheme()
        }
}

@OptIn(androidx.compose.ui.text.ExperimentalTextApi::class)
private val Inter = FontFamily(
    listOf(400, 500, 600, 700).map { w ->
        Font(R.font.inter, FontWeight(w), variationSettings = FontVariation.Settings(FontVariation.weight(w)))
    },
)

private fun TextStyle.inter(weight: FontWeight? = null) = copy(
    fontFamily = Inter, fontFeatureSettings = "tnum", fontWeight = weight ?: fontWeight, letterSpacing = 0.sp,
)

private val Type = Typography().let { d ->
    Typography(
        displayLarge = d.displayLarge.inter(), displayMedium = d.displayMedium.inter(), displaySmall = d.displaySmall.inter(FontWeight.Bold),
        headlineLarge = d.headlineLarge.inter(FontWeight.Bold), headlineMedium = d.headlineMedium.inter(FontWeight.Bold),
        headlineSmall = d.headlineSmall.inter(FontWeight.Bold),
        titleLarge = d.titleLarge.inter(FontWeight.SemiBold), titleMedium = d.titleMedium.inter(FontWeight.SemiBold),
        titleSmall = d.titleSmall.inter(FontWeight.SemiBold),
        bodyLarge = d.bodyLarge.copy(fontSize = 14.sp, lineHeight = 19.sp).inter(),
        bodyMedium = d.bodyMedium.copy(fontSize = 14.sp, lineHeight = 19.sp).inter(),
        bodySmall = d.bodySmall.copy(fontSize = 12.sp, lineHeight = 16.sp).inter(FontWeight.Medium),
        labelLarge = d.labelLarge.inter(FontWeight.SemiBold), labelMedium = d.labelMedium.inter(FontWeight.SemiBold),
        labelSmall = d.labelSmall.inter(FontWeight.Medium),
    )
}

private fun scheme(p: Palette) = (if (p.dark) darkColorScheme() else lightColorScheme()).copy(
    primary = p.ink, onPrimary = p.bg, secondary = p.accent, onSecondary = Color.White,
    primaryContainer = p.chip, onPrimaryContainer = p.ink, secondaryContainer = p.chip, onSecondaryContainer = p.ink,
    background = p.bg, onBackground = p.ink, surface = p.card, onSurface = p.ink, onSurfaceVariant = p.sub,
    surfaceVariant = p.chip, outline = p.mute, outlineVariant = p.line,
    surfaceContainerLowest = p.card, surfaceContainerLow = p.card, surfaceContainer = p.card,
    surfaceContainerHigh = p.card, surfaceContainerHighest = p.chip, surfaceTint = Color.Transparent, error = p.down,
)

@Composable
fun CoachTheme(dark: Boolean = Look.dark, content: @Composable () -> Unit) {
    val p = if (dark) Dark else Light
    MaterialTheme(colorScheme = scheme(p), typography = Type) {
        CompositionLocalProvider(LocalPalette provides p, LocalTextStyle provides Type.bodyMedium, content = content)
    }
}
