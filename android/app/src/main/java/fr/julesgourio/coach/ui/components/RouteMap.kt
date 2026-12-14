package fr.julesgourio.coach.ui.components

import android.content.Context
import android.graphics.BitmapFactory
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.gestures.detectTransformGestures
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.BoxWithConstraints
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableFloatStateOf
import androidx.compose.runtime.mutableStateMapOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.ColorFilter
import androidx.compose.ui.graphics.ColorMatrix
import androidx.compose.ui.graphics.FilterQuality
import androidx.compose.ui.graphics.ImageBitmap
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.graphics.StrokeJoin
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.graphics.lerp
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.unit.IntOffset
import androidx.compose.ui.unit.IntSize
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.compose.ui.window.Dialog
import androidx.compose.ui.window.DialogProperties
import fr.julesgourio.coach.ui.theme.Pt
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.sync.Semaphore
import kotlinx.coroutines.sync.withPermit
import kotlinx.coroutines.withContext
import java.net.HttpURLConnection
import java.net.URL
import kotlin.math.PI
import kotlin.math.floor
import kotlin.math.ln
import kotlin.math.pow
import kotlin.math.roundToInt
import kotlin.math.sin

// Route map. The shape is drawn here, without asking anyone; the OpenStreetMap background is loaded only on request,
// since fetching its tiles tells their server where the run was.

class Route(val pts: List<DoubleArray?>, val color: Color, val values: List<Double?>? = null, val opacity: Float = 1f, val width: Float = 4f)

/** Slow (blue) to fast (red), through grey. */
fun ramp(lo: Double, hi: Double): (Double?) -> Color = { v ->
    if (v == null) Color(0xFF9AA3B5) else {
        val t = ((v - lo) / (hi - lo).let { if (it == 0.0) 1.0 else it }).coerceIn(0.0, 1.0).toFloat()
        if (t < 0.5f) lerp(Color(0xFF2A78D6), Color(0xFFA4AAB8), t * 2) else lerp(Color(0xFFA4AAB8), Color(0xFFD6453D), t * 2 - 1)
    }
}

private fun mx(lon: Double) = (lon + 180) / 360
private fun my(lat: Double): Double { val s = sin(lat * PI / 180); return 0.5 - ln((1 + s) / (1 - s)) / (4 * PI) }

private object TileServer {
    private val gate = Semaphore(4)
    private val cache = object : LinkedHashMap<String, ImageBitmap>(64, 0.75f, true) {
        override fun removeEldestEntry(e: MutableMap.MutableEntry<String, ImageBitmap>?) = size > 120
    }

    suspend fun get(z: Int, x: Int, y: Int): ImageBitmap? {
        val k = "$z/$x/$y"
        synchronized(cache) { cache[k] }?.let { return it }
        return withContext(Dispatchers.IO) {
            gate.withPermit {
                try {
                    val c = URL("https://tile.openstreetmap.org/$k.png").openConnection() as HttpURLConnection
                    c.setRequestProperty("User-Agent", "CarnetDeCourse/1.0 (Android)")
                    c.connectTimeout = 8000; c.readTimeout = 8000
                    c.inputStream.use { BitmapFactory.decodeStream(it) }?.asImageBitmap()?.also { b -> synchronized(cache) { cache[k] = b } }
                } catch (e: Exception) {
                    null
                }
            }
        }
    }
}

/** [here]: index of the point read on the charts. Touching the map opens it full screen, where it zooms and moves. */
@Composable
fun RouteMap(lines: List<Route>, height: Int = 260, scale: ((Double?) -> Color)? = null, here: Int = -1) {
    val context = LocalContext.current
    val prefs = remember { context.getSharedPreferences("coach", Context.MODE_PRIVATE) }
    var osm by remember { mutableStateOf(prefs.getBoolean("osm", false)) }
    var full by remember { mutableStateOf(false) }
    val toggle = { osm = !osm; prefs.edit().putBoolean("osm", osm).apply() }
    if (lines.none { l -> l.pts.any { it != null } }) return
    MapBox(lines, scale, here, osm, false, Modifier.fillMaxWidth().height(height.dp).clip(RoundedCornerShape(20.dp)), toggle) { full = true }
    if (full) Dialog({ full = false }, DialogProperties(usePlatformDefaultWidth = false, decorFitsSystemWindows = false)) {
        MapBox(lines, scale, here, osm, true, Modifier.fillMaxSize(), toggle) { full = false }
    }
}

@Composable
private fun MapBox(lines: List<Route>, scale: ((Double?) -> Color)?, here: Int, osm: Boolean, full: Boolean, modifier: Modifier, onOsm: () -> Unit, onTap: () -> Unit) {
    val p = Pt
    val tiles = remember { mutableStateMapOf<String, ImageBitmap>() }
    var zoom by remember { mutableFloatStateOf(1f) }
    var pan by remember { mutableStateOf(Offset.Zero) }
    val density = LocalDensity.current.density
    BoxWithConstraints(modifier.background(p.chip).let { if (full) it else it.clickable(onClickLabel = "Agrandir", onClick = onTap) }) {
        val w = constraints.maxWidth.toFloat(); val h = constraints.maxHeight.toFloat()
        // world size in pixels that shows the routes; centred on where most of them are: one trip abroad must not shrink everything
        val view = remember(lines, w, h) {
            val all = lines.flatMap { it.pts.filterNotNull() }
            val xs = all.map { mx(it[1]) }.sorted(); val ys = all.map { my(it[0]) }.sorted()
            val f = if (lines.size > 3) 0.04 else 0.0
            fun q(a: List<Double>, t: Double) = a[(t * (a.size - 1)).toInt()]
            val x0 = q(xs, f); val x1 = q(xs, 1 - f); val y0 = q(ys, f); val y1 = q(ys, 1 - f)
            val m = 28 * density
            Triple((x0 + x1) / 2, (y0 + y1) / 2, minOf((w - 2 * m) / (x1 - x0).coerceAtLeast(1e-7), (h - 2 * m) / (y1 - y0).coerceAtLeast(1e-7), 256.0 * density * 2.0.pow(17)))
        }
        val world = view.third * zoom
        fun at(pt: DoubleArray) = Offset(((mx(pt[1]) - view.first) * world + w / 2 + pan.x).toFloat(), ((my(pt[0]) - view.second) * world + h / 2 + pan.y).toFloat())
        // tiles drawn at 256 dp at most
        val z = floor(ln(world / (256 * density)) / ln(2.0) + 0.5).toInt().coerceIn(1, 18)
        val n = 1 shl z
        val side = world / n
        val left = view.first * world - w / 2 - pan.x; val top = view.second * world - h / 2 - pan.y
        val wanted = if (!osm) emptyList() else buildList {
            for (x in floor(left / side).toInt()..floor((left + w) / side).toInt()) for (y in floor(top / side).toInt()..floor((top + h) / side).toInt()) if (y in 0 until n) add(x to y)
        }
        LaunchedEffect(osm, z, wanted) { wanted.forEach { (x, y) -> val k = "$z/$x/$y"; if (k !in tiles) launch { TileServer.get(z, x.mod(n), y)?.let { if (tiles.size > 150) tiles.clear(); tiles[k] = it } } } }
        val filter = if (p.dark) ColorFilter.colorMatrix(ColorMatrix(floatArrayOf(-0.35f, -0.35f, -0.12f, 0f, 235f, -0.35f, -0.35f, -0.12f, 0f, 238f, -0.35f, -0.35f, -0.12f, 0f, 245f, 0f, 0f, 0f, 1f, 0f))) else null
        Canvas(
            Modifier.fillMaxSize().semantics { contentDescription = "Tracé GPS" }.let { m ->
                if (!full) m else m.pointerInput(Unit) {
                    detectTransformGestures { c, move, by, _ ->
                        val k = (zoom * by).coerceIn(0.5f, 40f) / zoom
                        val centre = Offset(size.width / 2f, size.height / 2f)
                        pan = (pan - (c - centre)) * k + (c - centre) + move
                        zoom *= k
                    }
                }
            },
        ) {
            for ((x, y) in wanted) tiles["$z/$x/$y"]?.let {
                val s = side.roundToInt() + 1
                drawImage(it, dstOffset = IntOffset((x * side - left).roundToInt(), (y * side - top).roundToInt()), dstSize = IntSize(s, s), colorFilter = filter, filterQuality = FilterQuality.Medium)
            }
            for (l in lines) {
                val pts = l.pts.mapIndexedNotNull { i, q -> q?.let { i to at(it) } }
                if (pts.size < 2) continue
                val path = Path().apply { pts.forEachIndexed { i, (_, o) -> if (i == 0) moveTo(o.x, o.y) else lineTo(o.x, o.y) } }
                val round = { width: Float -> Stroke(width.dp.toPx(), cap = StrokeCap.Round, join = StrokeJoin.Round) }
                if (l.values != null && scale != null) {
                    drawPath(path, p.card, style = round(7f))
                    for (i in 1 until pts.size) drawLine(scale(l.values.getOrNull(pts[i].first)), pts[i - 1].second, pts[i].second, 4.dp.toPx(), StrokeCap.Round)
                } else drawPath(path, l.color, alpha = l.opacity, style = round(l.width))
                if (lines.size == 1) listOf(pts.first().second to p.c[2], pts.last().second to p.c[1]).forEach { (o, c) -> drawCircle(p.card, 8.dp.toPx(), o); drawCircle(c, 5.5.dp.toPx(), o) }
            }
            lines.singleOrNull()?.pts?.getOrNull(here)?.let { val o = at(it); drawCircle(Color(0xFF0E1320), 8.dp.toPx(), o); drawCircle(Color.White, 5.dp.toPx(), o) }
        }
        Row(Modifier.align(Alignment.TopEnd).padding(top = if (full) 44.dp else 10.dp, end = 10.dp), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            MapButton(if (osm) "Sans fond" else "Fond de carte", onOsm)
            if (full) MapButton("Fermer", onTap)
        }
        if (osm) Text("© OpenStreetMap", Modifier.align(Alignment.BottomEnd).padding(bottom = if (full) 28.dp else 0.dp).background(Color(0xCCFFFFFF)).padding(horizontal = 6.dp, vertical = 1.dp), fontSize = 10.sp, color = Color(0xFF333333))
    }
}

@Composable
private fun MapButton(text: String, onClick: () -> Unit) =
    Text(text, Modifier.clip(RoundedCornerShape(10.dp)).background(Pt.card).clickable(onClick = onClick).padding(horizontal = 12.dp, vertical = 8.dp), fontSize = 12.5.sp, color = Pt.ink,
        fontWeight = androidx.compose.ui.text.font.FontWeight.SemiBold)
