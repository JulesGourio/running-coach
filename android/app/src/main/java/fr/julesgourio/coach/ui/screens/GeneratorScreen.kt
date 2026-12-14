package fr.julesgourio.coach.ui.screens

import androidx.compose.foundation.layout.*
import androidx.compose.material3.Text
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import fr.julesgourio.coach.ui.Routes
import fr.julesgourio.coach.ui.components.*
import fr.julesgourio.coach.ui.theme.Pt
import kotlinx.coroutines.delay
import org.json.JSONArray
import org.json.JSONObject
import kotlin.math.abs
import kotlin.math.max
import kotlin.math.min
import kotlin.math.roundToInt

// ---- runs a week and their days: written once, for a new plan and for the plan in progress ---------------------

/** The same choice as the app makes (plan_builder.SPREAD), to fill the days when more runs are asked for than days chosen. */
private val SPREAD = mapOf(2 to listOf(3, 6), 3 to listOf(1, 3, 6), 4 to listOf(1, 2, 4, 6), 5 to listOf(1, 2, 3, 5, 6), 6 to listOf(1, 2, 3, 4, 5, 6), 7 to (0..6).toList())

class Runs(start: Int, end: Int, any: Boolean, days: Collection<Int>, long: Int) {
    var start by mutableIntStateOf(start.coerceIn(2, 7))
    var end by mutableIntStateOf(end.coerceIn(2, 7))
    var any by mutableStateOf(any)
    var days by mutableStateOf(days.toSortedSet().toList())
    var long by mutableIntStateOf(long)

    /** More runs than days chosen: days are added; the long run stays on a day where one runs. */
    fun fix() {
        val need = max(start, end)
        if (!any && days.size < need) {
            val out = days.toMutableSet()
            SPREAD.getValue(need).map { (it + long - 6 + 7) % 7 }.forEach { if (out.size < need) out.add(it) }
            days = out.sorted()
        }
        val room = if (any) (0..6).toList() else days
        if (long !in room) long = if (6 in room) 6 else room.lastOrNull() ?: 6
    }

    fun json(): JSONObject = args("run_days" to JSONArray(if (any) emptyList() else days), "long_day" to long, "any_days" to any)
}

@Composable
fun RunsForm(r: Runs, startLabel: String = "Au début", endLabel: String = "En fin de préparation", free: Boolean = true, change: () -> Unit = {}) {
    val act = actor
    val need = max(r.start, r.end)
    Stepper(startLabel, r.start, 2, 7, "séances par semaine") { r.start = it; if (!free && r.end < it) r.end = it; r.fix(); change() }
    Stepper(endLabel, r.end, 2, 7, if (r.end == r.start) "le même nombre" else if (r.end > r.start) "montée progressive" else "en baisse") { r.end = it; r.fix(); change() }
    Seg(listOf(true to "Peu importe les jours", false to "Je choisis mes jours"), r.any, fill = true) { r.any = it; r.fix(); change() }
    if (r.any) Note("L'app place les séances : les séances dures espacées, la sortie longue le jour choisi, le repos après elle.")
    else {
        Chips {
            (0..6).forEach { i ->
                Chip(DAYS[i], on = i in r.days) {
                    if (i in r.days && r.days.size <= need) act.say("Garde au moins $need jours, ou demande moins de séances.")
                    else { r.days = if (i in r.days) r.days - i else (r.days + i).sorted(); r.fix(); change() }
                }
            }
        }
        if (r.days.size > need) Note("Les jours en trop servent de réserve : l'app y met une séance quand elle en a besoin, sinon c'est du repos.")
    }
    Note("Sortie longue le")
    Chips { (if (r.any) (0..6).toList() else r.days).forEach { i -> Chip(DAYS_LONG[i], on = i == r.long) { r.long = i; change() } } }
}

// ---- a new plan ------------------------------------------------------------------------------------------

private val PROGRAMS = mapOf("course" to "Une course", "trail" to "Un trail", "foncier" to "Mon endurance", "vma" to "Ma vitesse", "maintien" to "Garder la forme", "reprise" to "Reprendre")
private val HELP = mapOf("foncier" to "Surtout des footings et une sortie longue, pour une base solide.", "vma" to "Deux séances rapides par semaine sur fond de footings.",
    "maintien" to "Un volume stable, sans pression.", "reprise" to "Alternance marche et course, puis footings de plus en plus longs.")
private val DIST = listOf(5000.0 to "5 km", 10000.0 to "10 km", 21097.0 to "Semi", 42195.0 to "Marathon")

/** A new plan, in one page: what for, in what time, on which days; the weeks below follow each choice. */
@Composable
fun GeneratorScreen(back: () -> Unit) {
    val call = rememberCall("generator")
    val plan = rememberCall("plan")
    Page("Nouveau plan", back) {
        Loaded(call) { g -> Maker(g, plan.data, back) }
    }
}

@Composable
private fun Maker(g: JSONObject, plan: JSONObject?, back: () -> Unit) {
    val act = actor
    val n = nav
    val coros = plan?.bool("coros") == true
    var prog by remember { mutableStateOf(g.str("program") ?: "course") }
    var meters by remember { mutableDoubleStateOf(g.num("distance_m") ?: 10000.0) }
    var other by remember { mutableStateOf(DIST.none { abs(it.first - (g.num("distance_m") ?: 0.0)) < 150 }) }
    var kmText by remember { mutableStateOf(plain(meters / 1000)) }
    var raceDay by remember { mutableStateOf(g.str("date") ?: addDays(today(), 70)) }
    var name by remember { mutableStateOf(g.str("goal") ?: "") }
    var ascent by remember { mutableStateOf(num(g.num("ascent_m")?.takeIf { it > 0 } ?: 800.0)) }
    var aim by remember { mutableStateOf(g.num("goal_time")) }
    var aimOk by remember { mutableStateOf(true) }
    var weeks by remember { mutableIntStateOf(g.int("weeks") ?: 10) }
    var startKm by remember { mutableIntStateOf(g.int("start_km") ?: 20) }
    var peakKm by remember { mutableIntStateOf(g.int("peak_km") ?: 30) }
    var quality by remember { mutableIntStateOf(g.int("quality") ?: 1) }
    var vma by remember { mutableStateOf(num(g.num("vma_kmh"), 1)) }
    var advanced by remember { mutableStateOf(false) }
    val touched = remember { mutableStateListOf<String>() }
    val runs = remember { Runs(g.int("sessions_start") ?: 3, g.int("sessions_end") ?: 3, g.bool("any_days"), g.ints("run_days"), g.int("long_day") ?: 6) }
    var est by remember { mutableStateOf<JSONObject?>(null) }
    var view by remember { mutableStateOf<JSONObject?>(null) }
    var err by remember { mutableStateOf<String?>(null) }
    var tick by remember { mutableIntStateOf(0) }
    var replace by remember { mutableStateOf<String?>(null) }
    var busy by remember { mutableStateOf(false) }
    val race = prog == "course" || prog == "trail"
    val grow = prog !in listOf("maintien", "reprise")
    val running = plan?.objOrNull("plan")?.let { !it.bool("over") } == true

    // with more runs, the plan can carry more (plan_ops.peak_km); what the athlete typed is kept
    fun refit() {
        val most = max(runs.start, runs.end)
        if ("peak" !in touched) peakKm = min(startKm * min(1.7, 1 + 0.045 * weeks), max(startKm * 1.2, 9.0 * most)).roundToInt()
        if ("quality" !in touched) quality = if (most >= 4) 2 else 1
    }
    fun params(): JSONObject = args("program" to prog, "date" to raceDay, "weeks" to weeks, "distance_m" to if (race) meters else g.num("distance_m"),
        "ascent_m" to if (prog == "trail") (ascent.toDoubleOrNull() ?: 0.0) else 0, "goal" to name, "goal_time" to if (race) aim else null,
        "sessions_start" to runs.start, "sessions_end" to runs.end, "quality" to quality, "start_km" to startKm, "peak_km" to if (grow) peakKm else null,
        "vma_kmh" to vma.replace(',', '.').toDoubleOrNull()).also { p -> runs.json().let { r -> r.keys().forEach { k -> p.put(k, r.get(k)) } } }
    val changed = { tick++ }

    LaunchedEffect(meters, raceDay, ascent, prog) {
        if (!race) return@LaunchedEffect
        delay(250)
        act.ask("estimate", args("distance_m" to meters, "ascent_m" to if (prog == "trail") (ascent.toDoubleOrNull() ?: 0.0) else 0.0, "day" to raceDay), onError = { est = null }) { est = it }
    }
    LaunchedEffect(tick, prog, meters, raceDay, aim, aimOk, weeks, startKm, peakKm, quality, name) {
        delay(400)
        if (race && !aimOk) { err = "Écris le temps comme 45:00 ou 1:42:00."; return@LaunchedEffect }
        act.ask("draft_preview", args("params" to params()), onError = { err = it; view = null }) { err = null; view = it }
    }
    fun launch(where: String) {
        busy = true
        act.ask("draft_preview", args("params" to params(), "keep" to true), onError = { busy = false; act.say(it, true) }) { r ->
            val id = r.optString("id")
            act.act("draft_start", args("draft_id" to id, "where" to where), if (where == "coros") "Plan créé sur COROS." else "C'est parti. Bon entraînement !",
                onBusy = { busy = it }) { n.navigate(Routes.PLAN) { popUpTo(Routes.TODAY) } }
        }
    }

    Carte {
        Text("Ce que tu prépares", fontSize = 16.sp, fontWeight = FontWeight.Bold, color = Pt.ink)
        Chips { g.obj("programs").keys().forEach { k -> Chip(PROGRAMS[k] ?: g.obj("programs").optString(k), on = k == prog) { prog = k } } }
        HELP[prog]?.let { Note(it) }
        if (race) {
            Chips {
                DIST.forEach { (m, l) ->
                    Chip(l, on = !other && abs(m - meters) < 150) {
                        other = false; meters = m; kmText = plain(m / 1000)
                        aim = if (abs(m - (g.num("distance_m") ?: 0.0)) < 150) g.num("goal_time") else null
                        if (name.isEmpty() || DIST.any { it.second == name } || Regex("^(Semi-marathon|Marathon|\\d+ km)$").matches(name)) name = if (m == 21097.0) "Semi-marathon" else l
                    }
                }
                Chip("Autre", on = other) { other = true }
            }
            if (other) Field("Distance (km)", kmText, number = true) { kmText = it; it.replace(',', '.').toDoubleOrNull()?.let { k -> meters = k * 1000; aim = null } }
            if (prog == "trail") Field("Dénivelé + (m)", ascent, number = true) { ascent = it }
            Field("Nom", name) { name = it }
        }
        Note(if (race) "Date de la course" else "Jusqu'au")
        DatePick(raceDay, addDays(today(), 14)) { d ->
            raceDay = d
            if ("weeks" !in touched) weeks = ((weeksBetween(monday(today()), monday(d))) + 1).coerceIn(3, if (race) 16 else 12)
            refit()
        }
    }
    if (race) Carte("Ton temps visé") {
        Aim(meters, est ?: JSONObject(), aim) { t, ok -> aim = t; aimOk = ok }
    }
    Carte("Tes séances par semaine") {
        g.num("usual_sessions")?.let { Note("Tu cours ${num(it)} fois par semaine en ce moment.") }
        RunsForm(runs) { refit(); changed() }
    }
    Carte("Ton volume") {
        Note(g.num("usual_km")?.let { "Tu cours environ ${num(it)} km par semaine en ce moment." } ?: "Pars de ce que tu cours vraiment en ce moment.")
        Stepper("Au départ", startKm, 5, 200, "km par semaine") { startKm = it; refit() }
        if (grow) Stepper("Au plus fort", peakKm, 5, 250, "km par semaine") { peakKm = it; touched.add("peak") }
    }
    Carte(onClick = { advanced = !advanced }) { Bold("Réglages avancés" + if (advanced) "" else "  ›") }
    if (advanced) Carte {
        Stepper("Semaines", weeks, 3, 30) { weeks = it; touched.add("weeks"); refit() }
        Stepper("Séances rapides par semaine", quality, 0, 3) { quality = it; touched.add("quality") }
        Field("VMA (km/h)", vma, number = true, hint = "ta VMA d'entraînement, d'après tes séances ou ton test") { vma = it; changed() }
    }
    err?.let { Carte { Text(it, color = Pt.down, fontSize = 14.sp) } }
    view?.let { v ->
        Carte {
            Text(v.str("name") ?: "Ton plan", fontSize = 19.sp, fontWeight = FontWeight.Bold, color = Pt.ink)
            Lead(v.str("overview") ?: "")
            Acts {
                Btn("Commencer ce plan", Kind.MAIN, busy = busy) { if (running) replace = "app" else launch("app") }
                if (coros) Btn("Sur ma montre COROS", busy = busy) { replace = "coros" }
            }
            if (!coros) Note("Le plan se suit dans l'app. Connecte COROS dans les réglages pour l'envoyer sur ta montre.")
        }
        Carte("Semaine par semaine") {
            v.list("weeks").forEachIndexed { i, w ->
                val cs = w.list("days").flatMap { it.list("courses") }
                Item("S${i + 1} · ${day(w.str("start"))}", cs.joinToString(" · ") { shortName(it.str("name")) }, i == 0, wrap = true, right = {
                    Bold(km(cs.filter { !it.bool("race") }.sumOf { it.num("km") ?: 0.0 }, 0))
                })
            }
        }
    }
    replace?.let { where ->
        Confirm(if (where == "coros") "Créer ce plan sur COROS ?" else "Remplacer ton plan en cours ?",
            (if (running) "${plan?.objOrNull("plan")?.str("name")} s'arrête et celui-ci prend sa place. Tes séances courues ne changent pas. " else "") +
                if (where == "coros") "Il s'ajoute à ton compte COROS et arrive sur ta montre. Tu pourras le modifier ici ensuite." else "",
            if (where == "coros") "Créer le plan" else "Remplacer", onClose = { replace = null }) { replace = null; launch(where) }
    }
}

/** A day: chips for the next weeks, grouped by month. */
@Composable
fun DatePick(value: String, from: String, weeksAhead: Int = 40, onPick: (String) -> Unit) {
    var shown by remember { mutableStateOf(value.take(7)) }
    val all = (0 until weeksAhead * 7).map { addDays(from, it) }
    val months = all.map { it.take(7) }.distinct()
    Chips { months.forEach { m -> Chip(month(m + "-01"), on = m == shown) { shown = m } } }
    Chips { all.filter { it.startsWith(shown) }.forEach { d -> Chip(dayw(d), on = d == value) { onPick(d) } } }
}
