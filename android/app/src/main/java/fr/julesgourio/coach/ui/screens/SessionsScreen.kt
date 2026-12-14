package fr.julesgourio.coach.ui.screens

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import fr.julesgourio.coach.ui.Routes
import fr.julesgourio.coach.ui.components.*
import fr.julesgourio.coach.ui.theme.Pt
import org.json.JSONObject
import kotlin.math.abs
import kotlin.math.roundToInt

private val PERIODS = listOf(30 to "1 mois", 91 to "3 mois", 182 to "6 mois", 365 to "1 an", 20000 to "Tout")

/** Every session, by week: is my training what I think it is. */
@Composable
fun SessionsScreen() {
    var days by rememberSaveable { mutableIntStateOf(91) }
    var sport by rememberSaveable { mutableStateOf("run") }
    var fam by rememberSaveable { mutableStateOf("") }
    var shown by rememberSaveable { mutableIntStateOf(40) }
    val call = rememberCall("activities", "days" to days, "sport" to sport)
    val n = nav
    Page("Séances", right = { TopActions() }) {
        Seg(PERIODS, days, fill = true) { days = it; shown = 40 }
        Chips {
            Chip("Course", on = sport == "run", onCard = false) { sport = "run"; fam = "" }
            Chip("Tous les sports", on = sport == "all", onCard = false) { sport = "all"; fam = "" }
        }
        Loaded(call) { d ->
            val rows = d.list("rows")
            if (sport == "run") {
                val fams = FAMILIES.filter { f -> rows.any { family(it.str("kind_fr")) == f.first } }
                if (fams.size > 1) Chips {
                    Chip("Toutes", on = fam.isEmpty(), onCard = false) { fam = "" }
                    fams.forEach { f -> Chip(f.second, on = fam == f.first, dot = Pt.c[f.third], onCard = false) { fam = f.first } }
                }
            }
            val xs = rows.filter { fam.isEmpty() || family(it.str("kind_fr")) == fam }
            if (xs.isEmpty()) {
                Empty("Aucune séance ici", if (rows.isEmpty() && days >= 20000) "Connecte ton compte COROS ou importe les fichiers de ta montre dans les réglages." else "Élargis la période ou retire un filtre.") {
                    if (rows.isEmpty() && days >= 20000) Btn("Réglages", Kind.MAIN) { n.navigate(Routes.SETTINGS) }
                }
                return@Loaded
            }
            val runs = xs.filter { it.bool("run") && it.num("avg_pace") != null }
            val rk = runs.sumOf { it.num("distance_km") ?: 0.0 }
            Carte {
                Tiles(
                    Tile("Séances", num(xs.size)), Tile("Distance", km(xs.sumOf { it.num("distance_km") ?: 0.0 }, 0)),
                    Tile("Temps", hm(xs.sumOf { it.num("duration_s") ?: 0.0 } / 60)),
                    if (rk > 0) Tile("Allure moyenne", paceKm(runs.sumOf { (it.num("distance_km") ?: 0.0) * (it.num("avg_pace") ?: 0.0) } / rk)) else null,
                )
            }
            xs.take(shown).groupBy { monday(it.str("date") ?: "") }.forEach { (k, g) ->
                Carte("Semaine du ${day(k)}", "${km(g.sumOf { it.num("distance_km") ?: 0.0 })} · ${hm(g.sumOf { it.num("duration_s") ?: 0.0 } / 60)}") {
                    g.forEachIndexed { i, a -> ActivityItem(a, first = i == 0) { n.navigate(Routes.activity(a.str("label_id") ?: "")) } }
                }
            }
            if (xs.size > shown) Btn("Afficher plus (${xs.size - shown})", modifier = Modifier.fillMaxWidth()) { shown += 60 }
        }
    }
}

private val STATUS = mapOf("dans la cible" to ("✓ dans la cible" to Tone.UP), "trop rapide" to ("↑ trop rapide" to Tone.WARN),
    "trop lente" to ("↓ trop lente" to Tone.DOWN), "non trouvée" to ("non trouvée" to Tone.NONE))

/** One session: what was run, how it compares with the plan and with the usual, what to do next time. */
@Composable
fun ActivityScreen(id: String, back: () -> Unit) {
    val call = rememberCall("activity", "label_id" to id)
    val d = call.data
    val a = d?.obj("activity") ?: JSONObject()
    val v = d?.obj("verdict") ?: JSONObject()
    Page(if (d == null) "Séance" else if (d.bool("run")) v.str("headline") ?: a.str("name") ?: "Séance" else a.str("name") ?: a.str("type") ?: "Séance", back) {
        Loaded(call) { Activity(it) }
    }
}

@Composable
private fun Activity(d: JSONObject) {
    val a = d.obj("activity")
    val m = d.obj("metrics")
    val v = d.obj("verdict")
    val s = d.objOrNull("streams")
    val u = d.objOrNull("usual")
    val cv = d.objOrNull("coach_verdict")
    val dist = a.num("distance_km") ?: ((m.num("distance_m") ?: 0.0) / 1000)
    val time = a.num("duration_s") ?: m.num("moving_s")
    val pace = a.num("avg_pace") ?: m.num("avg_pace")
    val hr = a.num("avg_hr") ?: m.num("avg_hr")
    val score = cv?.num("score") ?: v.num("score")
    val run = d.bool("run")
    val hilly = dist > 0 && (m.num("ascent_m") ?: 0.0) / dist > 15
    val compared = v.objOrNull("planned")?.str("name")
    Note(dayw(a.str("date")) + (a.str("name")?.takeIf { it != v.str("headline") }?.let { " · $it" } ?: "") +
        when { compared != null -> " · comparée à : $compared"; d.str("plan_off") != null -> " · " + cap(d.str("plan_off")!!); else -> "" })
    Hero {
        Row(verticalAlignment = Alignment.Top) {
            Column(Modifier.weight(1f)) {
                Eyebrow(if (dist > 0) "Distance" else "Durée")
                if (dist > 0) Big(num(dist, 2), "km") else Big(hm((time ?: 0.0) / 60))
            }
            if (score != null) Column(horizontalAlignment = Alignment.End) {
                Eyebrow("Respect du plan")
                Big(num(score, if (score % 1 != 0.0) 1 else 0), "/ 10", size = 32)
            }
        }
        Trio(
            Triple("Temps", dur(time), ((m.num("elapsed_s") ?: 0.0) - (time ?: 0.0)).takeIf { it > 60 }?.let { dur(it) + " d'arrêt" }),
            pace?.let { if (run) Triple("Allure", pace(it), "/km") else Triple("Vitesse", num(a.num("avg_speed_kmh") ?: (3600 / it), 1), "km/h") },
            hr?.let { Triple("FC moyenne", num(it), "bpm") },
        )
    }
    if (d.has("metrics") && !d.isNull("metrics")) Tiles(
        Tile("Charge", num(m.num("load")), help = "Effort total : durée × intensité. 100 ≈ une heure à ton allure seuil."),
        Tile("Intensité", pct(m.num("intensity_factor")), "du seuil"),
        if (hilly) Tile("Allure d'effort", paceKm(m.num("effort_pace")), "équivalent plat", help = "L'allure que tu aurais tenue sur le plat pour le même effort.")
        else Tile("Cadence", m.num("cadence")?.let { num(it) } ?: "—", "pas/min"),
        m.objOrNull("decoupling")?.num("decoupling_pct")?.let { Tile("Dérive cardiaque", num(it, 1) + " %", if (it < 5) "bonne endurance" else "à surveiller", if (it < 5) Tone.UP else Tone.WARN,
            help = "Hausse de la FC entre la 1re et la 2de moitié à allure égale. Sous 5 % : l'endurance tient.") },
    )
    val latlon = s?.optJSONArray("latlon")?.let { points(it) } ?: points(d.optJSONArray("track"))
    if (latlon.count { it != null } > 1) {
        val speed = s?.nums("speed")
        val ok = speed?.filterNotNull()?.sorted().orEmpty()
        RouteMap(listOf(Route(latlon, Pt.family(v.str("type_fr")), speed?.takeIf { ok.isNotEmpty() && it.size == latlon.size })), 240,
            if (ok.size > 20) ramp(ok[ok.size / 20], ok[ok.size * 19 / 20]) else null)
    }
    v.strings("findings").takeIf { it.isNotEmpty() }?.let { Carte("Analyse") { Bullets(it) } }
    Coach(d.obj("activity").str("label_id") ?: "", cv)
    if (s != null) {
        val kmx = s.nums("km").map { it ?: 0.0 }
        if (kmx.size > 2) Carte("Déroulé") {
            val axis = Axis.Numbers(kmx) { num(it, if (kmx.last() < 4) 1 else 0) + " km" }
            s.nums("speed").takeIf { l -> l.any { it != null } }?.let { sp ->
                val p = sp.map { x -> x?.takeIf { it > 0 }?.let { 1000 / it } }
                val o = p.filterNotNull().sorted()
                Note("Allure (min/km)")
                Plot(axis, listOf(Series("Allure", Mark.AREA, Pt.c[1], p, { paceKm(it) }, end = false)), { pace(it) }, height = 170, invert = true, steps = PACE_STEPS,
                    min = o.getOrNull(o.size / 100)?.minus(10), max = o.getOrNull(o.size * 97 / 100)?.plus(10), legend = false,
                    refs = listOfNotNull(d.num("threshold_pace")?.let { Ref(it, "seuil") }))
            }
            s.nums("hr").takeIf { l -> l.any { it != null } }?.let { h ->
                Note("Fréquence cardiaque (bpm)")
                Plot(axis, listOf(Series("FC", Mark.LINE, Pt.c[2], h, { "${it.roundToInt()} bpm" }, end = false)), { num(it) }, height = 140, legend = false)
            }
            s.nums("alt").takeIf { l -> l.any { it != null } }?.let { al ->
                Note("Altitude (m)")
                Plot(axis, listOf(Series("Altitude", Mark.AREA, Pt.c[5], al, { "${it.roundToInt()} m" }, opacity = 0.25f, end = false)), { num(it) }, height = 110, legend = false)
            }
        }
    }
    v.objOrNull("reps")?.let { r ->
        val reps = r.list("reps")
        val ink = Pt.ink
        val tones = Tone.entries.associateWith { it.color(ink) }
        if (reps.isNotEmpty()) Carte("Répétitions contre la cible", "${r.int("n_on_target")} sur ${r.int("n_planned")} dans la cible") {
            Table(listOf("#", "Cible", "Réalisé", "Écart"), reps.mapIndexed { i, x ->
                val st = x.obj("step")
                listOf("${i + 1}", "${pace(st.num("pace_lo"))}–${pace(st.num("pace_hi"))}", pace(x.objOrNull("done")?.num("pace")), x.num("delta_s")?.let { signed(it) + " s" } ?: (STATUS[x.str("status")]?.first ?: ""))
            }, tone = { row, col -> if (col == 3) STATUS[reps[row].str("status")]?.second?.let { tones[it] } else null })
        }
    }
    val segs = v.list("segments")
    if (segs.isNotEmpty()) Carte("Parties rapides") {
        Table(listOf("#", "Distance", "Temps", "Allure"), segs.map { x -> listOf("${x.int("n")}", num(x.num("distance_m")) + " m", dur(x.num("duration_s")), paceKm(x.num("pace"))) })
    }
    val splits = m.list("splits")
    if (splits.size > 1) Carte("Kilomètre par kilomètre", if (hilly) "allure d'effort entre parenthèses" else null) {
        val lo = splits.mapNotNull { it.num("pace") }.minOrNull() ?: 0.0
        val hi = splits.mapNotNull { it.num("pace") }.maxOrNull() ?: 1.0
        splits.forEach { x ->
            Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                Text(if ((x.num("length") ?: 1000.0) < 950) num((x.num("length") ?: 0.0) / 1000, 1) else "${x.int("km")}", Modifier.width(28.dp), fontSize = 12.sp, color = Pt.mute)
                val share = if (hi > lo) 0.3 + 0.7 * (hi - (x.num("pace") ?: hi)) / (hi - lo) else 1.0
                Box(Modifier.weight(1f)) { Bar(share, Pt.c[1], 12.dp) }
                Text(pace(x.num("pace")) + if (hilly) " (${pace(x.num("effort_pace"))})" else "", fontSize = 13.sp, fontWeight = FontWeight.SemiBold, color = Pt.ink)
                Text(x.num("hr")?.let { num(it) } ?: "", Modifier.width(32.dp), fontSize = 12.sp, color = Pt.mute)
            }
        }
    }
    val z = m.objOrNull("zones_hr")
    val zt = d.list("hr_zones").filter { z?.has(it.str("name")) == true }
    if (zt.isNotEmpty() && z != null) Carte("Zones de fréquence cardiaque") {
        zt.forEachIndexed { i, x ->
            val share = z.optDouble(x.str("name"), 0.0)
            val hiZ = x.num("hi") ?: 999.0
            Share(Pt.c[listOf(0, 1, 3, 4, 2)[i % 5]], x.str("name") ?: "", if (hiZ < 900) "${num(x.num("lo"))}–${num(hiZ)}" else "> ${num(x.num("lo"))}",
                dur(share * (m.num("moving_s") ?: 0.0)), pct(share), share)
        }
    }
    if (u != null) Carte("Par rapport à d'habitude", "${u.int("n")} séances du même type") {
        val easy = v.str("type") in listOf("footing", "longue")
        Tiles(
            Tile("Allure", paceKm(pace), pace?.let { p -> u.num("pace")?.let { signed(p - it) + " s/km" } },
                tone = if (easy || pace == null || u.num("pace") == null || abs(pace - u.num("pace")!!) < 3) Tone.NONE else if (pace < u.num("pace")!!) Tone.UP else Tone.DOWN),
            Tile("FC", hr?.let { num(it) + " bpm" } ?: "—", hr?.let { h -> u.num("hr")?.let { if (abs(h - it) < 0.5) "identique" else signed(h - it) + " bpm" } }),
            Tile("Distance", km(dist), u.num("km")?.let { "d'habitude " + km(it) }),
        )
    }
    if (v.objOrNull("planned") != null) d.list("planned").takeIf { it.isNotEmpty() }?.let { pl ->
        Carte("Ce qui était prévu") {
            Bold(pl.joinToString(" + ") { it.str("name") ?: "" })
            pl.forEach { Note(it.str("summary") ?: "") }
        }
    }
    val laps = d.list("laps")
    val autolap = laps.dropLast(1).all { abs((it.num("distance_m") ?: 0.0) - 1000) < 40 || abs((it.num("distance_m") ?: 0.0) - 1609) < 60 }
    if (laps.size > 1 && !autolap) Carte("Tours de la montre", plural(laps.size, "tour")) {
        Table(listOf("#", "Distance", "Temps", "Allure"), laps.mapIndexed { i, l ->
            val dm = l.num("distance_m") ?: 0.0
            listOf("${i + 1}", num(dm) + " m", dur(l.num("time_s")), if (dm > 20) paceKm((l.num("time_s") ?: 0.0) / dm * 1000) else "—")
        })
    }
}

/** The coach's word: written by Claude after an analysis, or by the athlete. */
@Composable
private fun Coach(id: String, cv: JSONObject?) {
    val act = actor
    var edit by remember { mutableStateOf(false) }
    var text by remember(cv) { mutableStateOf(cv?.str("text") ?: "") }
    var score by remember(cv) { mutableStateOf(cv?.num("score")?.let { num(it, 1) } ?: "") }
    Carte("Mot du coach", link = (if (cv?.str("text").isNullOrEmpty()) "Écrire" else "Modifier") to { edit = !edit }) {
        if (!edit) {
            val t = cv?.str("text")
            if (t.isNullOrEmpty()) Note("Pas encore de commentaire. Claude peut l'écrire en analysant la séance, ou tu peux noter tes sensations.")
            else Lead(t)
        } else {
            OutlinedTextField(text, { text = it }, Modifier.fillMaxWidth().heightIn(min = 120.dp), placeholder = { Text("Sensations, météo, ce qui a marché…") }, shape = RoundedCornerShape(12.dp))
            Field("Note sur 10 (facultatif)", score, number = true) { score = it }
            Acts {
                Btn("Enregistrer", Kind.MAIN) {
                    val sc = score.replace(',', '.').toDoubleOrNull()
                    if (score.isNotBlank() && (sc == null || sc < 0 || sc > 10)) { act.say("La note va de 0 à 10.", true); return@Btn }
                    act.act("save_verdict", args("label_id" to id, "text" to text, "score" to sc), "Commentaire enregistré.") { edit = false }
                }
                Btn("Annuler") { edit = false }
            }
        }
    }
}
