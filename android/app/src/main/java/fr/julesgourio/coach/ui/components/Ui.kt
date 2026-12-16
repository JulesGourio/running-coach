package fr.julesgourio.coach.ui.components

import androidx.compose.material3.LocalTextStyle
import androidx.compose.ui.text.TextStyle
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ColumnScope
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.IntrinsicSize
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.RowScope
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.alpha
import androidx.compose.ui.draw.clip
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.graphics.StrokeJoin
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.selected
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.SpanStyle
import androidx.compose.ui.text.buildAnnotatedString
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.text.withStyle
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.em
import androidx.compose.ui.unit.sp
import fr.julesgourio.coach.ui.theme.LocalPalette
import fr.julesgourio.coach.ui.theme.Palette
import fr.julesgourio.coach.ui.theme.Pt
import org.json.JSONArray
import org.json.JSONObject
import kotlin.math.cos

// The building blocks of every screen: same shapes, sizes and wording as web/js/ui.js and web/css/app.css.

// ---- text -------------------------------------------------------------------------------------------------

@Composable
fun Lead(text: String, modifier: Modifier = Modifier) = Text(text, modifier, fontSize = 13.5.sp, lineHeight = 20.sp, color = Pt.sub)

@Composable
fun Note(text: String, modifier: Modifier = Modifier, color: Color = Pt.mute, align: TextAlign? = null) =
    Text(text, modifier, fontSize = 12.5.sp, lineHeight = 18.sp, color = color, textAlign = align)

@Composable
fun Eyebrow(text: String, modifier: Modifier = Modifier) = Text(text, modifier, fontSize = 12.sp, fontWeight = FontWeight.Medium, color = Pt.sub)

/** Tabular figures, for numbers that line up. Not for all text: in Inter they also widen the hyphen. */
val TNUM = TextStyle(fontFeatureSettings = "tnum")

/** A figure with its unit, small, after it. */
@Composable
fun Big(value: String, unit: String? = null, size: Int = 40, modifier: Modifier = Modifier, color: Color = Pt.ink) {
    val sub = Pt.sub
    Text(
        buildAnnotatedString {
            append(value)
            if (unit != null) withStyle(SpanStyle(fontSize = (size * 0.48).sp, fontWeight = FontWeight.SemiBold, color = sub, letterSpacing = 0.sp)) { append(" $unit") }
        },
        modifier, fontSize = size.sp, lineHeight = (size * 1.1).sp, fontWeight = FontWeight.Bold, letterSpacing = (-0.03).em, style = LocalTextStyle.current.merge(TNUM), color = color, maxLines = 1,
    )
}

@Composable
fun Bold(text: String, modifier: Modifier = Modifier, lines: Int = Int.MAX_VALUE) =
    Text(text, modifier, fontWeight = FontWeight.SemiBold, color = Pt.ink, maxLines = lines, overflow = TextOverflow.Ellipsis)

@Composable
fun Bullets(items: List<String>) {
    Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
        items.forEach {
            Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                Box(Modifier.padding(top = 7.dp).size(5.dp).clip(CircleShape).background(Pt.c[5]))
                Lead(it, Modifier.weight(1f))
            }
        }
    }
}

// ---- cards ------------------------------------------------------------------------------------------------

@Composable
fun Carte(modifier: Modifier = Modifier, onClick: (() -> Unit)? = null, content: @Composable ColumnScope.() -> Unit) {
    Column(
        modifier.fillMaxWidth().clip(RoundedCornerShape(20.dp)).background(Pt.card)
            .let { if (onClick != null) it.clickable(onClick = onClick) else it }.padding(16.dp),
        verticalArrangement = Arrangement.spacedBy(14.dp),
        content = content,
    )
}

/** A card with its title and, on the right, a note or a link. */
@Composable
fun Carte(title: String, aside: String? = null, link: Pair<String, () -> Unit>? = null, content: @Composable ColumnScope.() -> Unit) {
    Carte {
        Head(title, aside) { if (link != null) Link(link.first, link.second) }
        content()
    }
}

@Composable
fun Head(title: String, aside: String? = null, right: @Composable () -> Unit = {}) {
    Row(Modifier.fillMaxWidth().heightIn(min = 24.dp), verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(10.dp)) {
        Text(title, Modifier.weight(1f), fontSize = 15.sp, fontWeight = FontWeight.SemiBold, color = Pt.ink)
        if (!aside.isNullOrEmpty()) Text(aside, Modifier.widthIn(max = 190.dp), fontSize = 12.sp, fontWeight = FontWeight.Medium, color = Pt.mute, textAlign = TextAlign.End, lineHeight = 15.sp)
        right()
    }
}

/** The dark block at the top of a screen; everything inside uses the night colours. */
@Composable
fun Hero(modifier: Modifier = Modifier, content: @Composable ColumnScope.() -> Unit) {
    CompositionLocalProvider(LocalPalette provides Pt.hero()) {
        Column(
            modifier.fillMaxWidth().clip(RoundedCornerShape(24.dp)).background(Pt.card).padding(18.dp),
            verticalArrangement = Arrangement.spacedBy(16.dp), content = content,
        )
    }
}

enum class Tone { NONE, UP, WARN, DOWN }

@Composable
fun Tone.color(neutral: Color = Pt.mute): Color = when (this) {
    Tone.UP -> Pt.up
    Tone.WARN -> Pt.warn
    Tone.DOWN -> Pt.down
    Tone.NONE -> neutral
}

class Tile(val label: String, val value: String, val under: String? = null, val tone: Tone = Tone.NONE, val help: String? = null, val onClick: (() -> Unit)? = null)

/** Figures split by hairlines, two by row; « ? » opens the explanation. */
@Composable
fun Tiles(vararg items: Tile?, columns: Int = 2) {
    var help by remember { mutableStateOf<Tile?>(null) }
    val line = Pt.line
    Column(Modifier.fillMaxWidth()) {
        items.filterNotNull().chunked(columns).forEachIndexed { r, row ->
            if (r > 0) Line()
            Row(Modifier.fillMaxWidth().height(IntrinsicSize.Min)) {
                row.forEachIndexed { i, t ->
                    if (i > 0) Box(Modifier.width(1.dp).fillMaxHeight().background(line))
                    Column(
                        Modifier.weight(1f).let { m -> (t.onClick ?: t.help?.let { { help = t } })?.let { m.clickable(onClick = it) } ?: m }
                            .padding(start = if (i > 0) 14.dp else 0.dp, top = 11.dp, bottom = 11.dp, end = 8.dp),
                        verticalArrangement = Arrangement.spacedBy(2.dp),
                    ) {
                        Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(5.dp)) {
                            Text(t.label, Modifier.weight(1f, fill = false), fontSize = 12.sp, lineHeight = 15.sp, fontWeight = FontWeight.Medium, color = Pt.mute)
                            if (t.help != null) Text("?", Modifier.size(15.dp).clip(CircleShape).background(Pt.chip), fontSize = 10.sp, lineHeight = 15.sp,
                                fontWeight = FontWeight.Bold, color = Pt.mute, textAlign = TextAlign.Center)
                        }
                        Text(t.value, fontSize = 17.sp, lineHeight = 22.sp, fontWeight = FontWeight.SemiBold, style = LocalTextStyle.current.merge(TNUM), color = if (t.onClick != null) Pt.link else Pt.ink)
                        if (!t.under.isNullOrEmpty()) Text(t.under, fontSize = 12.sp, lineHeight = 15.sp, fontWeight = FontWeight.Medium, color = t.tone.color())
                    }
                }
                repeat(columns - row.size) { Spacer(Modifier.weight(1f)) }
            }
        }
    }
    help?.let { t -> Info(t.label, t.help!!) { help = null } }
}

/** Two or three figures side by side under a headline. */
@Composable
fun Trio(vararg items: Triple<String, String, String?>?) {
    val line = Pt.line
    Row(Modifier.fillMaxWidth().height(IntrinsicSize.Min)) {
        items.filterNotNull().forEachIndexed { i, (label, value, under) ->
            if (i > 0) Box(Modifier.width(1.dp).fillMaxHeight().background(line))
            Column(Modifier.weight(1f).padding(start = if (i > 0) 12.dp else 0.dp, end = 6.dp), verticalArrangement = Arrangement.spacedBy(2.dp)) {
                Text(label, fontSize = 12.sp, lineHeight = 15.sp, fontWeight = FontWeight.Medium, color = Pt.mute)
                Text(value, fontSize = 19.sp, lineHeight = 24.sp, fontWeight = FontWeight.Bold, style = LocalTextStyle.current.merge(TNUM), color = Pt.ink, maxLines = 1)
                if (!under.isNullOrEmpty()) Text(under, fontSize = 12.sp, lineHeight = 15.sp, fontWeight = FontWeight.Medium, color = Pt.sub)
            }
        }
    }
}

@Composable
fun Line() = Box(Modifier.fillMaxWidth().height(1.dp).background(Pt.line))

// ---- controls ---------------------------------------------------------------------------------------------

@Composable
fun Pill(text: String, tone: Tone = Tone.NONE) {
    val bg = when (tone) { Tone.UP -> Pt.upBg; Tone.WARN -> Pt.warnBg; Tone.DOWN -> Pt.downBg; Tone.NONE -> Pt.chip }
    Text(text, Modifier.clip(RoundedCornerShape(8.dp)).background(bg).padding(horizontal = 9.dp, vertical = 4.dp), fontSize = 12.5.sp, lineHeight = 16.sp,
        fontWeight = FontWeight.SemiBold, color = tone.color(Pt.sub), maxLines = 1)
}

@Composable
fun Link(text: String, onClick: () -> Unit) =
    Text(text, Modifier.clip(RoundedCornerShape(8.dp)).clickable(role = Role.Button, onClick = onClick).padding(vertical = 6.dp, horizontal = 2.dp),
        fontSize = 13.sp, fontWeight = FontWeight.SemiBold, color = Pt.link)

enum class Kind { NORMAL, MAIN, DANGER }

@Composable
fun Btn(text: String, kind: Kind = Kind.NORMAL, modifier: Modifier = Modifier, small: Boolean = false, enabled: Boolean = true, busy: Boolean = false, icon: ImageVector? = null, onClick: () -> Unit) {
    val hero = Pt.card == Pt.night && Pt.ink == Color.White
    val bg = if (kind == Kind.MAIN) (if (hero) Color.White else Pt.ink) else Pt.chip
    val fg = when (kind) { Kind.MAIN -> if (hero) Color(0xFF0E1320) else Pt.bg; Kind.DANGER -> Pt.down; Kind.NORMAL -> Pt.ink }
    val on = enabled && !busy
    Row(
        modifier.alpha(if (on) 1f else 0.5f).clip(RoundedCornerShape(if (small) 10.dp else 13.dp)).background(bg).clickable(enabled = on, role = Role.Button, onClick = onClick)
            .heightIn(min = if (small) 34.dp else 44.dp).padding(horizontal = if (small) 12.dp else 16.dp, vertical = 6.dp),
        verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp, Alignment.CenterHorizontally),
    ) {
        if (busy) CircularProgressIndicator(Modifier.size(16.dp), color = fg, strokeWidth = 2.dp)
        else if (icon != null) androidx.compose.material3.Icon(icon, null, Modifier.size(17.dp), tint = fg)
        Text(text, fontSize = if (small) 12.5.sp else 14.sp, fontWeight = FontWeight.SemiBold, color = fg, textAlign = TextAlign.Center, lineHeight = 17.sp)
    }
}

/** Segmented choice; scrolls when it is too wide. */
@Composable
fun <T> Seg(options: List<Pair<T, String>>, current: T, modifier: Modifier = Modifier, fill: Boolean = false, onPick: (T) -> Unit) {
    val hero = Pt.seg == Color.White && Pt.ink == Color.White
    Row(
        modifier.let { if (fill) it.fillMaxWidth() else it }.clip(RoundedCornerShape(11.dp)).background(Pt.chip)
            .let { if (fill) it else it.horizontalScroll(rememberScrollState()) }.padding(3.dp),
        horizontalArrangement = Arrangement.spacedBy(2.dp),
    ) {
        options.forEach { (v, label) ->
            val on = v == current
            Box(
                Modifier.let { if (fill) it.weight(1f) else it }.height(32.dp).clip(RoundedCornerShape(8.dp)).background(if (on) Pt.seg else Color.Transparent)
                    .clickable(role = Role.Tab) { onPick(v) }.semantics { selected = on }.padding(horizontal = if (fill) 4.dp else 12.dp),
                contentAlignment = Alignment.Center,
            ) {
                Text(label, fontSize = 12.5.sp, fontWeight = FontWeight.SemiBold, maxLines = 1, color = if (on) (if (hero) Color(0xFF0E1320) else Pt.ink) else Pt.sub)
            }
        }
    }
}

@Composable
fun Chip(text: String, on: Boolean = false, dot: Color? = null, onCard: Boolean = true, onClick: () -> Unit) {
    Row(
        Modifier.height(36.dp).clip(RoundedCornerShape(18.dp)).background(if (on) Pt.ink else if (onCard) Pt.chip else Pt.card)
            .clickable(role = Role.Button, onClick = onClick).semantics { selected = on }.padding(horizontal = 13.dp),
        verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(7.dp),
    ) {
        if (dot != null) Dot(dot)
        Text(text, fontSize = 13.sp, fontWeight = FontWeight.SemiBold, color = if (on) Pt.bg else Pt.sub, maxLines = 1)
    }
}

@OptIn(ExperimentalLayoutApi::class)
@Composable
fun Chips(content: @Composable () -> Unit) =
    FlowRow(horizontalArrangement = Arrangement.spacedBy(6.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) { content() }

/** Buttons side by side, going to the next line when needed. */
@OptIn(ExperimentalLayoutApi::class)
@Composable
fun Acts(end: Boolean = false, content: @Composable () -> Unit) =
    FlowRow(Modifier.let { if (end) it.fillMaxWidth() else it }, horizontalArrangement = Arrangement.spacedBy(8.dp, if (end) Alignment.End else Alignment.Start),
        verticalArrangement = Arrangement.spacedBy(8.dp)) { content() }

@Composable
fun Dot(color: Color, size: Dp = 8.dp) = Box(Modifier.size(size).clip(RoundedCornerShape(3.dp)).background(color))

// ---- lists ------------------------------------------------------------------------------------------------

/** One line of a list: something on the left, a title and its detail, something on the right. */
@Composable
fun Item(
    title: String, under: String? = null, first: Boolean = false, wrap: Boolean = false, onClick: (() -> Unit)? = null,
    left: (@Composable () -> Unit)? = null, right: (@Composable RowScope.() -> Unit)? = null,
) {
    Column(Modifier.fillMaxWidth().let { if (onClick != null) it.clickable(onClick = onClick) else it }) {
        if (!first) Line()
        Row(Modifier.fillMaxWidth().padding(vertical = 10.dp), verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(12.dp)) {
            left?.invoke()
            Column(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(1.dp)) {
                Bold(title, lines = if (wrap) 4 else 1)
                if (!under.isNullOrEmpty()) Text(under, fontSize = 12.5.sp, lineHeight = 17.sp, color = Pt.mute, maxLines = if (wrap) 6 else 1, overflow = TextOverflow.Ellipsis)
            }
            right?.invoke(this)
        }
    }
}

/** A share of a whole: name, details, percentage and its bar. */
@Composable
fun Share(color: Color, name: String, detail: String?, middle: String?, value: String, share: Double) {
    Column(verticalArrangement = Arrangement.spacedBy(6.dp)) {
        Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            Dot(color)
            val mute = Pt.mute
            Text(buildAnnotatedString { append(name); if (detail != null) withStyle(SpanStyle(color = mute)) { append(" $detail") } },
                Modifier.weight(1f), fontSize = 13.sp, lineHeight = 17.sp, fontWeight = FontWeight.Medium, color = Pt.ink)
            if (middle != null) Text(middle, fontSize = 13.sp, fontWeight = FontWeight.Medium, color = Pt.mute)
            Text(value, Modifier.widthIn(min = 40.dp), fontSize = 13.sp, fontWeight = FontWeight.SemiBold, color = Pt.ink, textAlign = TextAlign.End)
        }
        Bar(share, color)
    }
}

@Composable
fun Bar(share: Double, color: Color, height: Dp = 6.dp) {
    Box(Modifier.fillMaxWidth().height(height).clip(RoundedCornerShape(height / 2)).background(Pt.chip)) {
        Box(Modifier.fillMaxWidth(share.coerceIn(0.0, 1.0).toFloat()).fillMaxHeight().clip(RoundedCornerShape(height / 2)).background(color))
    }
}

/** A small table: the first column on the left, the others aligned right. [bold]: the column that matters. */
@Composable
fun Table(heads: List<String>, rows: List<List<String>>, bold: Int = -1, weights: List<Float>? = null, marked: (Int) -> Boolean = { false }, tone: (Int, Int) -> Color? = { _, _ -> null }) {
    Column(Modifier.fillMaxWidth()) {
        val w = weights ?: heads.map { 1f }
        Row(Modifier.padding(bottom = 6.dp)) {
            heads.forEachIndexed { i, h -> Text(h, Modifier.weight(w[i]), fontSize = 12.sp, fontWeight = FontWeight.Medium, color = Pt.mute, textAlign = if (i == 0) TextAlign.Start else TextAlign.End) }
        }
        rows.forEachIndexed { r, row ->
            Line()
            Row(Modifier.padding(vertical = 8.dp), verticalAlignment = Alignment.CenterVertically) {
                row.forEachIndexed { i, c ->
                    Text(c, Modifier.weight(w[i]).padding(start = if (i > 0) 4.dp else 0.dp), fontSize = 13.sp, lineHeight = 17.sp, style = if (i > 0) LocalTextStyle.current.merge(TNUM) else LocalTextStyle.current,
                        fontWeight = if (i == bold || marked(r)) FontWeight.SemiBold else FontWeight.Normal,
                        color = tone(r, i) ?: Pt.ink, textAlign = if (i == 0) TextAlign.Start else TextAlign.End)
                }
            }
        }
    }
}

// ---- sessions ---------------------------------------------------------------------------------------------

/** Session families: the colour says what kind of work it was, everywhere. Name and index in [Palette.c]. */
val FAMILIES = listOf(Triple("easy", "Facile", 0), Triple("vma", "VMA, côtes", 1), Triple("long", "Sortie longue", 2), Triple("thr", "Seuil, tempo", 3),
    Triple("race", "Allure, course", 4), Triple("other", "Autre", 5))

fun family(kind: String?): String {
    val k = kind ?: ""
    return when {
        Regex("^(VMA|Côtes|Fartlek)").containsMatchIn(k) -> "vma"
        k.startsWith("Sortie longue") -> "long"
        Regex("^(Seuil|Tempo)").containsMatchIn(k) -> "thr"
        Regex("^(Allure|Course /|Course$)").containsMatchIn(k) -> "race"
        Regex("^(Footing|Récup|Reprise)").containsMatchIn(k) -> "easy"
        else -> "other"
    }
}

fun Palette.family(kind: String?): Color = c[FAMILIES.first { it.first == fr.julesgourio.coach.ui.components.family(kind) }.third]

@Composable
fun Tag(kind: String?, label: String? = null) {
    Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(6.dp)) {
        Dot(Pt.family(kind))
        Text(label ?: kind ?: "Séance", fontSize = 12.sp, fontWeight = FontWeight.SemiBold, color = Pt.sub, maxLines = 1)
    }
}

/** A planned session: its kind, its name and what to do. */
@Composable
fun Session(c: JSONObject) {
    Column(verticalArrangement = Arrangement.spacedBy(3.dp)) {
        Tag(c.str("kind"))
        Bold(c.str("name") ?: "Séance")
        if (c.str("text") != null) Note(c.str("text")!!)
    }
}

/** [[lat, lon, …], …] */
fun points(a: JSONArray?): List<DoubleArray?> = if (a == null) emptyList() else (0 until a.length()).map { i ->
    a.optJSONArray(i)?.takeIf { it.length() >= 2 && !it.isNull(0) && !it.isNull(1) }?.let { doubleArrayOf(it.optDouble(0), it.optDouble(1)) }
}

/** Outline of the route, or the first letters of the sport. */
@Composable
fun Avatar(a: JSONObject) {
    val run = a.bool("run")
    val color = if (run) Pt.family(a.str("kind_fr")) else Pt.c[5]
    val track = remember(a) { points(a.optJSONArray("track")).filterNotNull() }
    if (track.size < 5) {
        Box(Modifier.size(40.dp).clip(RoundedCornerShape(12.dp)).background(color), contentAlignment = Alignment.Center) {
            Text(((if (run) a.str("kind_fr") else a.str("type")) ?: "C").take(2), fontSize = 12.sp, fontWeight = FontWeight.Bold, color = Color.White)
        }
        return
    }
    Canvas(Modifier.size(40.dp).clip(RoundedCornerShape(12.dp)).background(Pt.chip)) {
        val k = cos(Math.toRadians(track[0][0]))
        val x0 = track.minOf { it[1] }; val x1 = track.maxOf { it[1] }
        val y0 = track.minOf { it[0] }; val y1 = track.maxOf { it[0] }
        val span = maxOf((x1 - x0) * k, y1 - y0).takeIf { it > 0 } ?: 1e-6
        val m = 6.dp.toPx()
        val s = size.width - 2 * m
        val path = Path()
        track.forEachIndexed { i, p ->
            val x = m + (((p[1] - x0) * k + (span - (x1 - x0) * k) / 2) / span * s).toFloat()
            val y = m + ((y1 - p[0] + (span - (y1 - y0)) / 2) / span * s).toFloat()
            if (i == 0) path.moveTo(x, y) else path.lineTo(x, y)
        }
        drawPath(path, color, style = Stroke(2.dp.toPx(), cap = StrokeCap.Round, join = StrokeJoin.Round))
    }
}

@Composable
fun ActivityItem(a: JSONObject, first: Boolean = false, onClick: () -> Unit) {
    val run = a.bool("run")
    val km = a.num("distance_km")?.takeIf { it > 0 }
    val title = (if (run) a.str("headline") ?: a.str("name") else a.str("name") ?: a.str("type")) ?: "Séance"
    val name = a.str("name").takeIf { run && it != title }
    Item(title, dayw(a.str("date")) + (name?.let { " · $it" } ?: ""), first, onClick = onClick, left = { Avatar(a) }, right = {
        Column(horizontalAlignment = Alignment.End) {
            Bold(if (km != null) km(km) else dur(a.num("duration_s")))
            val under = when {
                run && a.num("avg_pace") != null -> paceKm(a.num("avg_pace"))
                km != null -> dur(a.num("duration_s"))
                a.num("avg_hr") != null -> num(a.num("avg_hr")) + " bpm"
                else -> null
            }
            if (under != null) Text(under, fontSize = 12.5.sp, color = Pt.mute)
        }
    })
}

// ---- small drawings ---------------------------------------------------------------------------------------

/** Half circle for a score out of 100. */
@Composable
fun Gauge(value: Double?, color: Color, width: Dp = 132.dp, text: Int = 27) {
    val track = Pt.chip
    Box(Modifier.width(width).height(width / 2 + 8.dp).semantics { contentDescription = "Note : ${num(value)} sur 100" }, contentAlignment = Alignment.BottomCenter) {
        Canvas(Modifier.fillMaxWidth().fillMaxHeight()) {
            val s = 10.dp.toPx()
            val r = size.width / 2 - 8.dp.toPx()
            val at = Offset(size.width / 2 - r, size.width / 2 - r)
            val box = Size(2 * r, 2 * r)
            drawArc(track, 180f, 180f, false, at, box, style = Stroke(s, cap = StrokeCap.Round))
            val p = ((value ?: 0.0) / 100).coerceIn(0.0, 1.0).toFloat()
            if (p > 0) drawArc(color, 180f, 180f * p, false, at, box, style = Stroke(s, cap = StrokeCap.Round))
        }
        Big(if (value == null) NONE else num(value), size = text)
    }
}

@Composable
fun Spark(y: List<Double?>, color: Color, width: Dp = 110.dp, height: Dp = 40.dp) {
    val v = y.filterNotNull()
    if (v.size < 2) return
    Canvas(Modifier.size(width, height)) {
        val lo = v.min(); val hi = v.max()
        val m = 4.dp.toPx()
        fun at(i: Int, t: Double) = Offset(m + i * (size.width - 2 * m) / (y.size - 1), (m + (hi - t) / (if (hi > lo) hi - lo else 1.0) * (size.height - 2 * m)).toFloat())
        val path = Path()
        var pen = false
        y.forEachIndexed { i, t ->
            if (t == null) pen = false
            else at(i, t).let { if (pen) path.lineTo(it.x, it.y) else path.moveTo(it.x, it.y); pen = true }
        }
        drawPath(path, color, style = Stroke(2.dp.toPx(), cap = StrokeCap.Round, join = StrokeJoin.Round))
        val last = y.indexOfLast { it != null }
        drawCircle(color, 3.dp.toPx(), at(last, y[last]!!))
    }
}
