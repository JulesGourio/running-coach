package fr.julesgourio.coach.ui.components

import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.gestures.awaitEachGesture
import androidx.compose.foundation.gestures.awaitFirstDown
import androidx.compose.foundation.gestures.awaitHorizontalTouchSlopOrCancellation
import androidx.compose.foundation.gestures.horizontalDrag
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.BoxWithConstraints
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.offset
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberUpdatedState
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.draw.shadow
import androidx.compose.ui.geometry.CornerRadius
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Rect
import androidx.compose.ui.geometry.RoundRect
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.graphics.PathEffect
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.graphics.StrokeJoin
import androidx.compose.ui.graphics.drawscope.DrawScope
import androidx.compose.ui.graphics.drawscope.Fill
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.layout.onSizeChanged
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.material3.LocalTextStyle
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.TextMeasurer
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.drawText
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.rememberTextMeasurer
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.IntOffset
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import fr.julesgourio.coach.ui.theme.Pt
import org.json.JSONObject
import java.time.LocalDate
import kotlin.math.abs
import kotlin.math.ceil
import kotlin.math.floor
import kotlin.math.log10
import kotlin.math.max
import kotlin.math.min
import kotlin.math.pow
import kotlin.math.roundToInt

// Charts of every screen: one vertical axis, a finger to read a point, a table of the data (port of web/js/charts.js).

enum class Mark { LINE, AREA, BAR, DOTS, GHOST }

class Series(
    val name: String?, val mark: Mark, val color: Color, val y: List<Double?>, val fmt: ((Double) -> String)? = null,
    val colors: List<Color>? = null, val sizes: List<Float>? = null, val opacity: Float = 0.12f, val end: Boolean = true,
)

/** Coloured zone between two values; [fit]: the axis must show it whole. */
class Band(val lo: Double, val hi: Double, val color: Color, val label: String? = null, val opacity: Float = 0.14f, val fit: Boolean = true)

class Ref(val y: Double, val label: String, val below: Boolean = false)

val PACE_STEPS = listOf(5.0, 10.0, 15.0, 20.0, 30.0, 60.0, 120.0, 300.0)
val TIME_STEPS = listOf(10.0, 15.0, 30.0, 60.0, 120.0, 300.0, 600.0, 900.0, 1800.0, 3600.0)

fun niceTicks(lo: Double, hi: Double, n: Int = 4, steps: List<Double>? = null): List<Double> {
    val want = ((hi - lo) / n).takeIf { it > 0 } ?: 1.0
    val step = if (steps != null) steps.firstOrNull { it >= want } ?: steps.last() else {
        val p = 10.0.pow(floor(log10(want)))
        p * listOf(1.0, 2.0, 2.5, 5.0, 10.0).first { it * p >= want * 0.999 }
    }
    val out = mutableListOf<Double>()
    var v = ceil(lo / step - 1e-9) * step
    while (v <= hi + step * 1e-6 && out.size < 40) { out += if (abs(v) < 1e-9) 0.0 else v; v += step }
    return out
}

/** Horizontal scale of a chart: dates, numbers (kilometres) or names. */
sealed interface Axis {
    val n: Int

    class Dates(val iso: List<String>) : Axis { override val n get() = iso.size; val days = iso.map { date(it)?.toEpochDay()?.toDouble() ?: 0.0 } }
    class Numbers(val v: List<Double>, val fmt: (Double) -> String) : Axis { override val n get() = v.size }
    class Names(val v: List<String>) : Axis { override val n get() = v.size }
}

private class Frame(
    val left: Float, val right: Float, val top: Float, val bottom: Float, val lo: Double, val hi: Double, val invert: Boolean,
    val pos: List<Double>?, val n: Int,
) {
    val w get() = right - left
    val band get() = w / n
    private val p0 = pos?.min() ?: 0.0
    private val p1 = pos?.max() ?: 1.0
    fun at(p: Double): Float = left + (if (p1 > p0) (p - p0) / (p1 - p0) else 0.5).toFloat() * w
    fun x(i: Int): Float = if (pos != null) at(pos[i]) else left + (i + 0.5f) * band
    fun y(v: Double): Float {
        val c = v.coerceIn(lo, hi)
        return if (invert) top + ((c - lo) / (hi - lo)).toFloat() * (bottom - top) else top + ((hi - c) / (hi - lo)).toFloat() * (bottom - top)
    }
    fun pick(x: Float): Int = if (pos == null) ((x - left) / band).toInt().coerceIn(0, n - 1) else {
        val p = p0 + (x - left) / w * (p1 - p0)
        pos.indices.minBy { abs(pos[it] - p) }
    }
}

/**
 * [head]: first line of the reading bubble; [tip]: its last line; [onPick]: opens a point (at once with [direct],
 * otherwise by touching it twice); [onHover]: index under the finger, -1 when none.
 */
@Composable
fun Plot(
    axis: Axis, series: List<Series>, yfmt: (Double) -> String, modifier: Modifier = Modifier, height: Int = 200,
    min: Double? = null, max: Double? = null, invert: Boolean = false, stacked: Boolean = false, steps: List<Double>? = null,
    bands: List<Band> = emptyList(), refs: List<Ref> = emptyList(), spans: List<Pair<Double, Double>> = emptyList(), mark: Int = -1,
    labels: ((Int) -> String)? = null, showX: Boolean = true, table: Boolean = true, legend: Boolean = true, label: String? = null,
    head: ((Int) -> String)? = null, tip: ((Int) -> String?)? = null, onPick: ((Int) -> Unit)? = null, direct: Boolean = false, onHover: ((Int) -> Unit)? = null,
) {
    val named = series.filter { it.name != null }
    if (axis.n == 0 || series.all { s -> s.y.all { it == null } }) {
        Note("Pas encore assez de données.")
        return
    }
    var current by remember(axis.n) { mutableIntStateOf(-1) }
    var asTable by remember { mutableStateOf(false) }
    val hover by rememberUpdatedState(onHover)
    LaunchedEffect(current) { hover?.invoke(current) }
    val name: (Int) -> String = head ?: labels ?: { i ->
        when (axis) { is Axis.Dates -> dayw(axis.iso[i]); is Axis.Numbers -> axis.fmt(axis.v[i]); is Axis.Names -> axis.v[i] }
    }
    Column(modifier.fillMaxWidth(), verticalArrangement = Arrangement.spacedBy(8.dp)) {
        if (asTable) DataTable(axis.n, name, named, yfmt, height)
        else Drawing(axis, series, yfmt, height, min, max, invert, stacked, steps, bands, refs, spans, mark, labels, showX, label ?: named.joinToString { it.name!! }, name, tip, current, { current = it }, onPick, direct)
        if (legend && (named.size > 1 || table)) Legend(if (named.size > 1) named else emptyList(), if (!table) null else if (asTable) "Graphique" else "Tableau") { asTable = !asTable; current = -1 }
    }
}

@OptIn(ExperimentalLayoutApi::class)
@Composable
private fun Legend(named: List<Series>, button: String?, onButton: () -> Unit) {
    val mute = Pt.mute
    Row(verticalAlignment = Alignment.CenterVertically) {
        FlowRow(Modifier.weight(1f), horizontalArrangement = Arrangement.spacedBy(14.dp), verticalArrangement = Arrangement.spacedBy(4.dp)) {
            named.forEach { s ->
                Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                    Canvas(Modifier.size(if (s.mark == Mark.LINE || s.mark == Mark.AREA) 12.dp else 9.dp, if (s.mark == Mark.LINE || s.mark == Mark.AREA) 3.dp else 9.dp)) {
                        val r = CornerRadius(3.dp.toPx())
                        if (s.mark == Mark.GHOST) drawRoundRect(mute, cornerRadius = r, style = Stroke(1.5.dp.toPx(), pathEffect = PathEffect.dashPathEffect(floatArrayOf(6f, 5f))))
                        else drawRoundRect(s.color, cornerRadius = r)
                    }
                    Text(s.name!!, fontSize = 12.sp, color = Pt.sub)
                }
            }
        }
        if (button != null) Text(button, Modifier.clip(RoundedCornerShape(6.dp)).clickable(onClick = onButton).padding(horizontal = 4.dp, vertical = 4.dp), fontSize = 12.sp, fontWeight = FontWeight.Medium, color = mute)
    }
}

@Composable
private fun DataTable(n: Int, name: (Int) -> String, named: List<Series>, yfmt: (Double) -> String, height: Int) {
    Column(Modifier.height(height.dp)) {
        Row(Modifier.padding(bottom = 6.dp)) {
            Text("", Modifier.weight(1.2f))
            named.forEach { Text(it.name!!, Modifier.weight(1f), fontSize = 12.sp, lineHeight = 14.sp, fontWeight = FontWeight.Medium, color = Pt.mute, textAlign = TextAlign.End) }
        }
        LazyColumn {
            items(n) { k ->
                val i = n - 1 - k
                Line()
                Row(Modifier.padding(vertical = 7.dp)) {
                    Text(name(i), Modifier.weight(1.2f), fontSize = 13.sp, color = Pt.ink)
                    named.forEach { s -> Text(s.y.getOrNull(i)?.let { (s.fmt ?: yfmt)(it) } ?: NONE, Modifier.weight(1f), fontSize = 13.sp, color = Pt.ink, textAlign = TextAlign.End) }
                }
            }
        }
    }
}

@Composable
private fun Drawing(
    axis: Axis, series: List<Series>, yfmt: (Double) -> String, height: Int, min: Double?, max: Double?, invert: Boolean, stacked: Boolean, steps: List<Double>?,
    bands: List<Band>, refs: List<Ref>, spans: List<Pair<Double, Double>>, mark: Int, labels: ((Int) -> String)?, showX: Boolean, label: String,
    name: (Int) -> String, tip: ((Int) -> String?)?, current: Int, onCurrent: (Int) -> Unit, onPick: ((Int) -> Unit)?, direct: Boolean,
) {
    val p = Pt
    val measurer = rememberTextMeasurer(cacheSize = 64)
    val small = LocalTextStyle.current.merge(TextStyle(fontSize = 11.sp, lineHeight = 14.sp, fontWeight = FontWeight.Medium, color = p.mute))
    val strong = small.copy(color = p.sub, fontWeight = FontWeight.SemiBold)
    val bars = series.filter { it.mark == Mark.BAR }
    val ghosts = series.filter { it.mark == Mark.GHOST }
    val hasBars = bars.isNotEmpty() || ghosts.isNotEmpty()
    val piled = stacked && bars.size > 1
    val density = LocalDensity.current
    val pick by rememberUpdatedState(onPick)
    val now by rememberUpdatedState(current)

    BoxWithConstraints(Modifier.fillMaxWidth().height(height.dp)) {
        val width = constraints.maxWidth.toFloat()
        val frame = remember(axis, series, bands, refs, width, height, min, max, invert, density) {
            // range of the values
            val vals = series.filterNot { piled && it.mark == Mark.BAR }.flatMap { it.y }.filterNotNull().toMutableList()
            if (piled) vals += (0 until axis.n).map { i -> bars.sumOf { it.y.getOrNull(i) ?: 0.0 } }
            bands.filter { it.fit }.forEach { vals += it.lo; vals += it.hi }
            vals += refs.map { it.y }
            var lo = min ?: vals.min()
            var hi = max ?: vals.max()
            if (hasBars && min == null) lo = min(0.0, lo)
            if (hi <= lo) { hi = lo + 1; if (!hasBars) lo -= 1 }
            val pad = (hi - lo) * 0.07
            if (max == null) hi += pad
            if (min == null && !(hasBars && lo == 0.0)) lo -= pad
            val ticks = niceTicks(lo, hi, if (height < 150) 2 else 4, steps)
            val left = with(density) { (ticks.maxOfOrNull { measurer.measure(yfmt(it), small).size.width } ?: 0) + 8.dp.toPx() }
            val pos = when { hasBars || axis is Axis.Names -> null; axis is Axis.Dates -> axis.days; else -> (axis as Axis.Numbers).v }
            with(density) { Frame(left, width - 8.dp.toPx(), 12.dp.toPx(), height.dp.toPx() - (if (showX) 24.dp else 8.dp).toPx(), lo, hi, invert, pos, axis.n) to ticks }
        }
        val (f, ticks) = frame
        Canvas(
            Modifier.fillMaxWidth().height(height.dp).semantics { contentDescription = label }
                .pointerInput(f) {
                    // a tap reads a point, a horizontal slide follows the finger; a vertical one scrolls the screen
                    awaitEachGesture {
                        val down = awaitFirstDown()
                        val slide = awaitHorizontalTouchSlopOrCancellation(down.id) { change, _ -> change.consume() }
                        if (slide != null) {
                            onCurrent(f.pick(slide.position.x))
                            horizontalDrag(slide.id) { onCurrent(f.pick(it.position.x)); it.consume() }
                        } else {
                            val up = currentEvent.changes.firstOrNull { it.id == down.id }
                            if (up != null && !up.pressed && !up.isConsumed && (up.position - down.position).getDistance() < viewConfiguration.touchSlop * 2) {
                                val i = f.pick(up.position.x)
                                when {
                                    pick != null && (direct || i == now) -> pick!!(i)
                                    i == now -> onCurrent(-1)
                                    else -> onCurrent(i)
                                }
                            }
                        }
                    }
                },
        ) {
            for (b in bands) {
                val a = f.y(b.lo); val c = f.y(b.hi)
                drawRect(b.color, Offset(f.left, min(a, c)), Size(f.w, abs(a - c)), alpha = b.opacity)
            }
            if (hasBars && mark in 0 until f.n) drawRoundRect(p.ink, Offset(f.x(mark) - f.band / 2, f.top), Size(f.band, f.bottom - f.top), CornerRadius(6.dp.toPx()), alpha = 0.06f)
            for ((a, b) in spans) drawRect(p.c[1], Offset(f.at(a), f.top), Size(max(1f, f.at(b) - f.at(a)), f.bottom - f.top), alpha = 0.13f)
            for (t in ticks) {
                drawLine(p.line, Offset(f.left, f.y(t)), Offset(f.right, f.y(t)), 1.dp.toPx())
                val m = measurer.measure(yfmt(t), small)
                drawText(m, topLeft = Offset(f.left - 8.dp.toPx() - m.size.width, f.y(t) - m.size.height / 2))
            }
            if (showX) xLabels(axis, f, measurer, small, strong, labels, mark)
            drawBars(f, bars, ghosts, piled, p.mute)
            for (r in refs) drawLine(p.sub, Offset(f.left, f.y(r.y)), Offset(f.right, f.y(r.y)), 1.5.dp.toPx(), pathEffect = PathEffect.dashPathEffect(floatArrayOf(6.dp.toPx(), 4.dp.toPx())))
            for (s in series) if (s.mark != Mark.BAR && s.mark != Mark.GHOST) drawSeries(f, s, p.card)
            for (b in bands) if (b.label != null && abs(f.y(b.lo) - f.y(b.hi)) > 13.dp.toPx()) halo(measurer, b.label, small, p.card, f.right - 4.dp.toPx(), min(f.y(b.lo), f.y(b.hi)) + 1.dp.toPx())
            for (r in refs) halo(measurer, r.label, strong, p.card, f.right - 2.dp.toPx(), f.y(r.y) + if (r.below || f.y(r.y) < f.top + 16.dp.toPx()) 2.dp.toPx() else -17.dp.toPx())
            if (current in 0 until f.n) {
                if (hasBars) drawRect(p.ink, Offset(f.x(current) - f.band / 2, f.top), Size(f.band, f.bottom - f.top), alpha = 0.07f)
                else drawLine(p.mute, Offset(f.x(current), f.top), Offset(f.x(current), f.bottom), 1.dp.toPx())
                for (s in series) if (s.mark != Mark.BAR && s.mark != Mark.GHOST) s.y.getOrNull(current)?.let {
                    drawCircle(p.card, 7.dp.toPx(), Offset(f.x(current), f.y(it)))
                    drawCircle(s.colors?.getOrNull(current) ?: s.color, 5.dp.toPx(), Offset(f.x(current), f.y(it)))
                }
            }
        }
        if (current in 0 until f.n) {
            val shown = series.filter { s -> s.name != null && s.y.getOrNull(current) != null && (s.mark != Mark.BAR || !piled || (s.y[current] ?: 0.0) > 0) }
            Bubble(name(current), shown.map { s -> Triple(s.colors?.getOrNull(current) ?: if (s.mark == Mark.GHOST) p.c[5] else s.color, s.name!!, (s.fmt ?: yfmt)(s.y[current]!!)) },
                listOfNotNull(tip?.invoke(current)?.takeIf { it.isNotEmpty() }, if (onPick != null && !direct) "Touche encore pour l'ouvrir" else null), f.x(current), width)
        }
    }
}

/** The reading bubble, on the side of the finger that has room. */
@Composable
internal fun Bubble(head: String, lines: List<Triple<Color, String, String>>, foot: List<String>, x: Float, width: Float) {
    var w by remember { mutableIntStateOf(0) }
    val gap = with(LocalDensity.current) { 14.dp.toPx() }
    Column(
        Modifier.offset { IntOffset((if (x + gap + w > width) x - w - gap else x + gap).coerceIn(0f, max(0f, width - w)).roundToInt(), 4.dp.roundToPx()) }
            .onSizeChanged { w = it.width }.shadow(8.dp, RoundedCornerShape(10.dp)).background(Color.White, RoundedCornerShape(10.dp)).widthIn(max = 230.dp).padding(horizontal = 11.dp, vertical = 8.dp),
        verticalArrangement = Arrangement.spacedBy(2.dp),
    ) {
        val grey = Color(0xFF5A6272)
        Text(head, fontSize = 12.sp, lineHeight = 16.sp, fontWeight = FontWeight.Medium, color = grey)
        lines.forEach { (c, n, v) ->
            Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(7.dp)) {
                Dot(c)
                Text(n, fontSize = 12.sp, lineHeight = 16.sp, color = Color(0xFF0E1320))
                Text(v, Modifier.padding(start = 8.dp), fontSize = 12.sp, lineHeight = 16.sp, fontWeight = FontWeight.SemiBold, color = Color(0xFF0E1320))
            }
        }
        foot.forEach { Text(it, fontSize = 12.sp, lineHeight = 16.sp, color = grey) }
    }
}

/** Text ending at [right], outlined with the card's colour so a curve under it stays readable. */
private fun DrawScope.halo(m: TextMeasurer, text: String, style: TextStyle, bg: Color, right: Float, top: Float) {
    val t = m.measure(text, style)
    val at = Offset(right - t.size.width, top)
    drawText(t, bg, at, drawStyle = Stroke(4.dp.toPx(), join = StrokeJoin.Round))
    // Fill said again: the stroke otherwise stays on the text paint and the text comes out as a blob
    drawText(t, topLeft = at, drawStyle = Fill)
}

private fun DrawScope.xLabels(axis: Axis, f: Frame, m: TextMeasurer, small: TextStyle, strong: TextStyle, labels: ((Int) -> String)?, mark: Int) {
    val y = f.bottom + 6.dp.toPx()
    fun put(text: String, x: Float, align: Float, style: TextStyle = small) {
        val t = m.measure(text, style)
        drawText(t, topLeft = Offset((x - t.size.width * align).coerceIn(0f, max(0f, size.width - t.size.width)), y))
    }
    if (f.pos != null && axis is Axis.Numbers) {
        for (t in niceTicks(axis.v.min(), axis.v.max(), max(2, (f.w / 60.dp.toPx()).toInt()))) put(axis.fmt(t), f.at(t), 0.5f)
        return
    }
    if (f.pos != null && axis is Axis.Dates) {
        val text = { p: Double -> labels?.invoke(axis.days.indexOf(p).coerceAtLeast(0)) ?: day(LocalDate.ofEpochDay(p.toLong()).toString()) }
        val room = max(m.measure(text(axis.days.first()), small).size.width, m.measure(text(axis.days.last()), small).size.width) + 16.dp.toPx()
        val k = min(f.n - 1, (f.w / room).toInt() - 1).coerceAtLeast(1)
        val a = axis.days.min(); val b = axis.days.max()
        if (a == b) return put(text(a), f.at(a), 0.5f)
        for (j in 0..k) { val p = (a + (b - a) * j / k).roundToInt().toDouble(); put(day(LocalDate.ofEpochDay(p.toLong()).toString()), f.at(p), if (j == 0) 0f else if (j == k) 1f else 0.5f) }
        return
    }
    val texts = (0 until f.n).map { i -> labels?.invoke(i) ?: when (axis) { is Axis.Dates -> day(axis.iso[i]); is Axis.Names -> axis.v[i]; is Axis.Numbers -> axis.fmt(axis.v[i]) } }
    val room = texts.maxOf { m.measure(it, small).size.width } + 8.dp.toPx()
    val every = max(1, ceil(room / f.band).toInt())
    var i = (f.n - 1) % every
    while (i < f.n) { put(texts[i], f.x(i), 0.5f, if (i == mark) strong else small); i += every }
}

private fun DrawScope.drawBars(f: Frame, bars: List<Series>, ghosts: List<Series>, piled: Boolean, mute: Color) {
    val g = if (piled || bars.isEmpty()) 1 else bars.size
    val bw = (f.band * 0.66f / g).coerceIn(2.dp.toPx(), 24.dp.toPx())
    val base = f.y(0.0)
    val gap = 2.dp.toPx()
    fun bar(x: Float, top: Float, h: Float, r: Float, down: Boolean): Path {
        val c = CornerRadius(min(r, min(bw / 2, h)))
        return Path().apply {
            addRoundRect(if (down) RoundRect(Rect(x, top, x + bw, top + h), bottomLeft = c, bottomRight = c) else RoundRect(Rect(x, top, x + bw, top + h), topLeft = c, topRight = c))
        }
    }
    for (q in ghosts) q.y.forEachIndexed { i, v ->
        if (v != null && v > 0) drawRoundRect(mute, Offset(f.x(i) - bw / 2 - gap, f.y(v)), Size(bw + 2 * gap, base - f.y(v)), CornerRadius(5.dp.toPx()),
            style = Stroke(1.5.dp.toPx(), pathEffect = PathEffect.dashPathEffect(floatArrayOf(4.dp.toPx(), 3.dp.toPx()))))
    }
    if (piled) for (i in 0 until f.n) {
        var acc = 0.0
        val live = bars.filter { (it.y.getOrNull(i) ?: 0.0) > 0 }
        live.forEachIndexed { k, q ->
            val y1 = f.y(acc + q.y[i]!!)
            val y0 = f.y(acc) - if (k > 0) gap else 0f
            acc += q.y[i]!!
            if (y0 - y1 > 0.5f) drawPath(bar(f.x(i) - bw / 2, y1, y0 - y1, if (k == live.lastIndex) 4.dp.toPx() else 0f, false), q.color)
        }
    } else bars.forEachIndexed { k, q ->
        q.y.forEachIndexed { i, v ->
            if (v != null && v != 0.0) {
                val x = f.x(i) - (bw * g + gap * (g - 1)) / 2 + k * (bw + gap)
                drawPath(bar(x, if (v < 0) base else f.y(v), abs(f.y(v) - base), 4.dp.toPx(), v < 0), q.colors?.getOrNull(i) ?: q.color)
            }
        }
    }
}

private fun DrawScope.drawSeries(f: Frame, s: Series, card: Color) {
    if (s.mark == Mark.DOTS) {
        s.y.forEachIndexed { i, v ->
            if (v != null) {
                val at = Offset(f.x(i), f.y(v))
                val r = (s.sizes?.getOrNull(i) ?: 4f).dp.toPx()
                drawCircle(card, r + 1.dp.toPx(), at)
                drawCircle(s.colors?.getOrNull(i) ?: s.color, r, at)
            }
        }
        return
    }
    val path = Path()
    var pen = false
    s.y.forEachIndexed { i, v -> if (v == null) pen = false else { if (pen) path.lineTo(f.x(i), f.y(v)) else path.moveTo(f.x(i), f.y(v)); pen = true } }
    if (s.mark == Mark.AREA) {
        val known = s.y.indices.filter { s.y[it] != null }
        if (known.size > 1) drawPath(Path().apply {
            moveTo(f.x(known.first()), f.bottom)
            known.forEach { lineTo(f.x(it), f.y(s.y[it]!!)) }
            lineTo(f.x(known.last()), f.bottom)
            close()
        }, s.color, alpha = s.opacity)
    }
    drawPath(path, s.color, style = Stroke(2.dp.toPx(), cap = StrokeCap.Round, join = StrokeJoin.Round))
    if (s.end) s.y.indexOfLast { it != null }.takeIf { it >= 0 }?.let {
        drawCircle(card, 6.dp.toPx(), Offset(f.x(it), f.y(s.y[it]!!)))
        drawCircle(s.color, 4.dp.toPx(), Offset(f.x(it), f.y(s.y[it]!!)))
    }
}

/** A year of days, darker when the day was longer. [unit]: "km" or "h". */
@Composable
fun YearGrid(start: String, days: JSONObject, unit: String) {
    val p = Pt
    val key = if (unit == "h") "h" else "km"
    val first = date(start) ?: return
    val now = LocalDate.now()
    val sorted = remember(days, key) { days.keys().asSequence().mapNotNull { days.optJSONObject(it)?.num(key) }.filter { it > 0 }.sorted().toList() }
    val cuts = listOf(0.25, 0.5, 0.8).map { q -> sorted.getOrElse((q * sorted.size).toInt()) { 0.0 } }
    var chosen by remember(days) { mutableStateOf<LocalDate?>(null) }
    val measurer = rememberTextMeasurer()
    val small = LocalTextStyle.current.merge(TextStyle(fontSize = 11.sp, fontWeight = FontWeight.Medium, color = p.mute))
    val scroll = rememberScrollState(Int.MAX_VALUE)
    Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
        Row {
            Column(Modifier.padding(top = 18.dp, end = 6.dp)) { listOf("lun.", "", "mer.", "", "ven.", "", "dim.").forEach { Text(it, Modifier.height(16.dp), fontSize = 11.sp, lineHeight = 14.sp, color = p.mute) } }
            Box(Modifier.horizontalScroll(scroll)) {
                Canvas(Modifier.width((53 * 16).dp).height((18 + 7 * 16).dp).pointerInput(days) {
                    awaitEachGesture {
                        val d = awaitFirstDown()
                        val c = 16.dp.toPx()
                        val w = (d.position.x / c).toInt(); val r = ((d.position.y - 18.dp.toPx()) / c).toInt()
                        chosen = if (r in 0..6) first.plusDays(w * 7L + r).takeIf { !it.isAfter(now) } else null
                    }
                }) {
                    val c = 16.dp.toPx(); val s = 14.dp.toPx(); val top = 18.dp.toPx()
                    var lastMonth = -1
                    for (w in 0 until 53) for (r in 0 until 7) {
                        val d = first.plusDays(w * 7L + r)
                        if (d.isAfter(now)) continue
                        if (r == 0 && d.monthValue != lastMonth && d.dayOfMonth <= 7) { lastMonth = d.monthValue; drawText(measurer.measure(MONTHS[d.monthValue - 1], small), topLeft = Offset(w * c, 0f)) }
                        val v = days.optJSONObject(d.toString())?.num(key) ?: 0.0
                        val level = if (days.has(d.toString())) max(1, if (v <= 0) 1 else 1 + cuts.count { v > it }) else 0
                        drawRoundRect(if (level > 0) p.c[0] else p.chip, Offset(w * c, top + r * c), Size(s, s), CornerRadius(4.dp.toPx()), alpha = listOf(1f, 0.3f, 0.52f, 0.76f, 1f)[level])
                        if (d == chosen) drawRoundRect(p.ink, Offset(w * c, top + r * c), Size(s, s), CornerRadius(4.dp.toPx()), style = Stroke(2.dp.toPx()))
                    }
                }
            }
        }
        Note(chosen?.let { d ->
            val x = days.optJSONObject(d.toString())
            dayw(d.toString()) + " : " + if (x == null) "repos" else (if (unit == "h") hm((x.num("h") ?: 0.0) * 60) else km(x.num("km"))) + ((x.int("n") ?: 1).takeIf { it > 1 }?.let { " · $it séances" } ?: "")
        } ?: "Touche un jour pour le lire.")
    }
}
