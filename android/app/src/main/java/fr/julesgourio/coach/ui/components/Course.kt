package fr.julesgourio.coach.ui.components

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.lerp
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import fr.julesgourio.coach.ui.theme.Pt
import org.json.JSONObject
import kotlin.math.max
import kotlin.math.roundToInt

// A planned session as the web app draws it: its profile (bars as long as each part, as high as its effort), its
// figures and its steps.

/** Bars: one per part of the session, the hard ones in the full colour of the family. */
@Composable
fun Profile(c: JSONObject, height: Int = 44) {
    val steps = c.list("steps")
    if (steps.isEmpty()) return
    val fc = Pt.family(c.str("kind"))
    val soft = lerp(Pt.card, fc, 0.34f)
    Row(Modifier.fillMaxWidth().height(height.dp), verticalAlignment = Alignment.Bottom, horizontalArrangement = Arrangement.spacedBy(1.dp)) {
        steps.forEach { s ->
            val e = (s.num("e") ?: 0.3).coerceIn(0.05, 1.0)
            val hard = s.str("k") == "work" && e > 0.55
            Box(Modifier.weight(max(s.num("s") ?: 15.0, 15.0).toFloat()).fillMaxHeight(e.toFloat())
                .clip(RoundedCornerShape(topStart = 2.dp, topEnd = 2.dp)).background(if (hard) fc else soft))
        }
    }
}

/** « 11,3 km · environ 1 h 02 · 96–100 % de VMA » */
@Composable
fun Facts(c: JSONObject) {
    val bits = listOfNotNull(
        c.num("km")?.let { km(it) },
        c.num("minutes")?.let { "environ " + mins(it) },
        pctText(c.nums("vma_pct")),
    )
    Text(bits.joinToString("  ·  "), fontSize = 13.5.sp, fontWeight = FontWeight.SemiBold, color = Pt.ink)
}

fun mins(m: Double): String = if (m < 60) "${m.roundToInt()} min" else hm(m)

/** The steps, the hard ones marked. */
@Composable
fun Steps(c: JSONObject) {
    val fc = Pt.family(c.str("kind"))
    val soft = lerp(Pt.card, fc, 0.34f)
    Column(verticalArrangement = Arrangement.spacedBy(6.dp)) {
        c.strings("lines").forEach { line ->
            val hard = Regex("^\\d+ ×|@").containsMatchIn(line) && !Regex("^(échauff|retour|Foot)").containsMatchIn(line)
            Row(verticalAlignment = Alignment.Top, horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                Box(Modifier.padding(top = 6.dp).size(7.dp).clip(CircleShape).background(if (hard) fc else soft))
                Text(line, Modifier.weight(1f), fontSize = 13.5.sp, lineHeight = 19.sp, fontWeight = if (hard) FontWeight.SemiBold else FontWeight.Normal, color = Pt.ink)
            }
        }
    }
}

/** Kind, name, figures, profile and steps. [badge]: « Hors plan », « Fait »… */
@Composable
fun CourseCard(c: JSONObject, label: String? = null, badge: String? = null, profile: Int = 80, onClick: (() -> Unit)? = null, below: @Composable () -> Unit = {}) {
    Carte(onClick = onClick) {
        Column(verticalArrangement = Arrangement.spacedBy(4.dp)) {
            Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                Tag(c.str("kind"))
                if (badge != null) Pill(badge)
                if (label != null) Note(label)
            }
            Text(c.str("name") ?: "Séance", fontSize = 19.sp, lineHeight = 24.sp, fontWeight = FontWeight.Bold, color = Pt.ink)
        }
        Facts(c)
        Profile(c, profile)
        Steps(c)
        c.str("description")?.takeIf { it.isNotBlank() }?.let { Lead(it) }
        below()
    }
}
