package fr.julesgourio.coach.ui.screens

import androidx.compose.foundation.layout.*
import androidx.compose.material3.Checkbox
import androidx.compose.material3.CheckboxDefaults
import androidx.compose.material3.Text
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import fr.julesgourio.coach.ui.Routes
import fr.julesgourio.coach.ui.components.*
import fr.julesgourio.coach.ui.theme.Pt
import org.json.JSONArray
import org.json.JSONObject
import kotlin.math.abs
import kotlin.math.ceil
import kotlin.math.roundToInt

// ---- the time aimed at: written once, for the goal and for a new plan --------------------------------------

/** What the chances of a time mean, in words. */
fun reach(c: Double?): Pair<Tone, String>? = when {
    c == null -> null
    c >= 0.75 -> Tone.UP to "à ta portée"
    c >= 0.4 -> Tone.NONE to "jouable"
    c >= 0.15 -> Tone.WARN to "ambitieux"
    else -> Tone.DOWN to "hors de portée d'ici là"
}

fun chance(odds: JSONArray?, t: Double): Double? {
    if (odds == null || odds.length() == 0) return null
    val xs = (0 until odds.length()).map { odds.getJSONArray(it).let { o -> o.getDouble(0) to o.getDouble(1) } }
    val i = xs.indexOfFirst { it.first >= t }
    if (i < 0) return 1.0
    if (i == 0) return xs[0].second
    val (a, pa) = xs[i - 1]
    val (b, pb) = xs[i]
    return pa + (pb - pa) * (t - a) / (b - a)
}

private fun step(m: Double) = when { m > 30000 -> 60.0; m > 12000 -> 30.0; m > 7000 -> 15.0; else -> 5.0 }

/** The time proposed when there is none: the projection, or today's level, on a round number. */
fun proposed(meters: Double, e: JSONObject): Double? {
    val t = e.objOrNull("projection")?.num("projected") ?: e.num("estimate") ?: return null
    val s = if (meters > 12000) 60.0 else 10.0
    return ceil(t / s) * s
}

/**
 * Choosing a race time: type it or step it, and see at once what the app thinks of it. [e]: the estimate for that
 * distance and day ({estimate, projection, odds}). [change]: the time (null: none) and whether it reads.
 */
@Composable
fun Aim(meters: Double, e: JSONObject, value: Double?, change: (Double?, Boolean) -> Unit) {
    var t by remember(meters) { mutableStateOf(value) }
    var text by remember(meters) { mutableStateOf(value?.let { dur(it) } ?: "") }
    var bad by remember { mutableStateOf(false) }
    val s = step(meters)
    fun set(v: Double?) { t = v; bad = false; text = v?.let { dur(it) } ?: ""; change(v, true) }
    Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(10.dp)) {
        Btn("−", small = true) { set(((t ?: proposed(meters, e) ?: (meters * 0.3)) - s).coerceAtLeast(60.0)) }
        Field("Temps visé", text, Modifier.weight(1f), hint = proposed(meters, e)?.let { "par exemple ${dur(it)}" }) { x ->
            text = x
            try { t = secs(x); bad = false; change(t, true) } catch (_: BadInput) { bad = true; change(null, false) }
        }
        Btn("+", small = true) { set((t ?: proposed(meters, e) ?: (meters * 0.3)) + s) }
    }
    val est = e.num("estimate")
    val proj = e.objOrNull("projection")?.num("projected")
    if (est != null) Trio(Triple("Aujourd'hui", dur(est), "estimé"), proj?.let { Triple("Le jour J", dur(it), "au rythme actuel") })
    val tt = t
    when {
        bad -> Text("Écris le temps comme 45:00 ou 1:42:00.", color = Pt.down, fontSize = 13.sp)
        tt == null -> Note("Sans temps visé, l'app suit simplement ton niveau.")
        else -> {
            val p = chance(e.optJSONArray("odds"), tt)
            val r = reach(p)
            val pace = paceKm(tt / meters * 1000)
            if (r != null) Text("${cap(r.second)} : environ ${pct(p!!.coerceIn(0.05, 0.95))} de chances si tu suis ta préparation. Il faudra tenir $pace.",
                color = r.first.color(Pt.ink), fontSize = 13.5.sp, lineHeight = 19.sp)
            else if (est != null) Note("$pace, " + if (abs(tt - est) < s) "ton niveau d'aujourd'hui." else "${dur(abs(tt - est))} ${if (tt < est) "plus vite" else "plus lent"} que ton niveau d'aujourd'hui.")
            else Note("Il faudra tenir $pace.")
        }
    }
}

// ---- the screen ----------------------------------------------------------------------------------------------

private val HOW = mapOf("VMA d'entraînement" to "Ta vitesse à l'entraînement", "Allure seuil" to "Ton allure au seuil", "COROS" to "La prédiction de COROS")

/** Am I getting closer to my goal. */
@Composable
fun GoalScreen() {
    val call = rememberCall("goals")
    var edit by remember { mutableStateOf<JSONObject?>(null) }
    var adding by remember { mutableStateOf(false) }
    Page("Objectif", right = { TopActions() }) {
        Loaded(call) { d ->
            val g = d.objOrNull("goal")
            when {
                g == null -> Empty("Qu'est-ce que tu prépares ?", "Donne une course et sa date. L'app calcule ce que tu peux viser, puis écrit le plan qui y mène.") {
                    Btn("Choisir un objectif", Kind.MAIN) { adding = true }
                }
                !g.bool("is_race") -> Carte(g.str("label") ?: "", link = "Modifier" to { edit = g }) {
                    g.objOrNull("progress")?.let { p ->
                        Big(num(p.num("now"), if (g.str("kind") == "volume") 0 else 1), "/ ${short(p.num("target"))} ${p.str("unit") ?: ""}", size = 34)
                        Bar((p.num("ratio") ?: 0.0).coerceIn(0.0, 1.0), Pt.accent, 8.dp)
                    }
                }
                else -> Race(d, g) { edit = g }
            }
            val goals = d.list("goals")
            val others = goals.filter { !it.bool("main") && !it.bool("past") }
            val past = goals.filter { it.bool("past") }.sortedByDescending { it.str("date") }
            if (others.isNotEmpty()) Carte("Autres objectifs") { others.forEachIndexed { i, x -> GoalLine(x, i == 0) { edit = x } } }
            if (past.isNotEmpty()) Carte("Courses passées") { past.forEachIndexed { i, x -> GoalLine(x, i == 0) { edit = x } } }
            if (g != null) Btn("Nouvel objectif", modifier = Modifier.fillMaxWidth()) { adding = true }
            if (adding || edit != null) GoalSheet(d, edit) { adding = false; edit = null }
        }
    }
}

@Composable
private fun GoalLine(x: JSONObject, first: Boolean, onClick: () -> Unit) {
    val p = x.objOrNull("progress")
    Item(x.str("label") ?: "", (x.str("kind_fr") ?: "") + if (x.bool("is_race")) " · ${distance(x.num("distance_m"))} · ${day(x.str("date"))}" else "", first, onClick = onClick, right = {
        Column(horizontalAlignment = Alignment.End) {
            when {
                x.bool("past") -> {
                    Bold(dur(x.num("time_s")))
                    x.num("target_s")?.let { t -> Note(if ((x.num("time_s") ?: Double.MAX_VALUE) <= t) "objectif atteint" else "visé ${dur(t)}") }
                }
                p != null -> { Bold("${num(p.num("now"), 1)} / ${short(p.num("target"))}"); Note(p.str("unit") ?: "") }
            }
        }
    })
}

@Composable
private fun Race(d: JSONObject, g: JSONObject, change: () -> Unit) {
    val act = actor
    val n = nav
    val meters = g.num("distance_m") ?: 10000.0
    var aim by remember(g.num("target_s")) { mutableStateOf(g.num("target_s") ?: proposed(meters, g)) }
    var ok by remember { mutableStateOf(true) }
    val save = { t: Double? ->
        val body = args("id" to g.str("id"), "kind" to g.str("kind"), "label" to g.str("label"), "primary" to g.bool("primary"), "date" to g.str("date"),
            "distance_m" to meters, "ascent_m" to (g.num("ascent_m") ?: 0.0), "target_s" to t)
        act.act("save_goal", args("goal" to body), if (t != null) "Objectif : ${dur(t)}." else "Temps visé retiré.")
    }
    Carte {
        Row(verticalAlignment = Alignment.Top) {
            Column(Modifier.weight(1f)) {
                Text(g.str("label") ?: "", fontSize = 22.sp, fontWeight = FontWeight.Bold, color = Pt.ink)
                Lead("${distance(meters)}${g.num("ascent_m")?.takeIf { it > 0 }?.let { " · ${num(it)} m D+" } ?: ""} · ${dayw(g.str("date"))} · dans ${plural(g.int("days_left") ?: 0, "jour")}")
            }
        }
        Link("Changer la course", change)
        Line()
        Bold("Ton temps visé")
        Aim(meters, g, aim) { t, valid -> aim = t; ok = valid }
        Acts {
            val t = aim
            Btn(if (t == null || !ok) "Enregistrer" else if (t == g.num("target_s")) "C'est ton objectif" else "Viser ${dur(t)}", Kind.MAIN,
                enabled = ok && t != null && t != g.num("target_s")) { save(t) }
            if (g.num("target_s") != null) Btn("Sans temps visé") { save(null) }
        }
    }
    // Does the plan in progress still lead to this race, in this time?
    val p = d.objOrNull("plan_race")
    when {
        p == null && !d.bool("plan") -> Carte("Pas encore de plan pour cette course") {
            Note("Il partira de ton volume actuel, de tes jours et de ce temps visé.")
            Acts { Btn("Créer mon plan", Kind.MAIN) { n.navigate(Routes.NEW_PLAN) } }
        }
        p == null -> {}
        p.str("date") != g.str("date") || abs((p.num("distance_m") ?: 0.0) / meters - 1) > 0.03 -> Carte("Ton plan mène à une autre course") {
            Note("${distance(p.num("distance_m"))} le ${day(p.str("date"))}.")
            Acts { Btn("Refaire le plan") { n.navigate(Routes.NEW_PLAN) } }
        }
        else -> g.num("target_s")?.let { t ->
            if ((t / meters * 1000).roundToInt() != (p.num("pace") ?: 0.0).roundToInt()) Carte("Ton plan est écrit pour ${dur(p.num("time_s"))}") {
                Note("Adapte les séances à allure course à ton nouveau temps.")
                Acts { Btn("Adapter à ${dur(t)}", Kind.MAIN) { act.plan("plan_target", args("time_s" to t), "Séances adaptées à ${dur(t)}.") } }
            }
        }
    }
    val tr = d.list("track").filter { it.num("estimate") != null }
    if (tr.size > 1) Carte("Semaine après semaine") {
        Plot(Axis.Dates(tr.map { it.str("week") ?: "" }), listOf(
            Series("Ton niveau", Mark.AREA, Pt.c[1], tr.map { it.num("estimate") }, { dur(it) }),
            Series("Projection au jour J", Mark.LINE, Pt.c[2], tr.map { it.num("projected") }, { dur(it) }),
        ), { dur(it) }, height = 190, invert = true, steps = TIME_STEPS, refs = listOfNotNull(g.num("target_s")?.let { Ref(it, "visé ${dur(it)}") }),
            head = { "Semaine du ${day(tr[it].str("week"))}" })
    }
    Carte("D'où vient l'estimation") {
        val ms = d.obj("methods")
        ms.keys().forEach { k -> Row { Text(HOW[k] ?: k, Modifier.weight(1f), color = Pt.sub, fontSize = 14.sp); Bold(dur(ms.optDouble(k))) } }
        val c = d.num("correction") ?: 0.0
        Note("L'app retient la valeur du milieu." + if (c > 0.003) " Elle ajoute ${num(c * 100, 1)} % à ses calculs car ton volume est encore court pour cette distance." else "")
    }
    Carte("Ce qui te fera progresser") {
        Row { Text("Volume par semaine", Modifier.weight(1f), color = Pt.sub, fontSize = 14.sp); Bold(km(d.num("week_km"), 0)) }
        d.objOrNull("longest")?.let { l -> Row { Text("Plus longue sortie (2 mois)", Modifier.weight(1f), color = Pt.sub, fontSize = 14.sp); Bold(km(l.num("km"), 0)) } }
        Note("Pour ${if (meters > 15000) "tenir la distance" else "gagner du temps"}, ce sont les deux chiffres à faire monter en premier, doucement.")
    }
}

private val GOAL_HELP = mapOf("trail" to "100 m de montée comptent comme 1 km de plat dans les estimations.", "volume" to "Moyenne des quatre dernières semaines complètes.",
    "regularite" to "Nombre de sorties par semaine.", "vma" to "VMA d'entraînement, en km/h.")
private val DISTANCES = listOf(5000.0 to "5 km", 10000.0 to "10 km", 21097.0 to "Semi", 42195.0 to "Marathon")

/** A new goal, or a change of one. */
@Composable
private fun GoalSheet(d: JSONObject, g: JSONObject?, close: () -> Unit) {
    val act = actor
    val kinds = d.obj("kinds")
    var kind by remember { mutableStateOf(g?.str("kind") ?: "course") }
    val race = kind == "course" || kind == "trail"
    var kmText by remember { mutableStateOf(g?.num("distance_m")?.let { plain(it / 1000) } ?: "") }
    var raceDay by remember { mutableStateOf(g?.str("date") ?: "") }
    var ascent by remember { mutableStateOf(g?.num("ascent_m")?.let { num(it) } ?: "") }
    var label by remember { mutableStateOf(g?.str("label") ?: "") }
    var value by remember { mutableStateOf(g?.num("value")?.let { plain(it) } ?: "") }
    var result by remember { mutableStateOf(g?.num("result_s")?.let { dur(it) } ?: "") }
    var primary by remember { mutableStateOf(g == null || g.bool("primary")) }
    var aim by remember { mutableStateOf(g?.num("target_s")) }
    var aimOk by remember { mutableStateOf(true) }
    var est by remember { mutableStateOf<JSONObject?>(null) }
    var err by remember { mutableStateOf<String?>(null) }
    var ask by remember { mutableStateOf(false) }
    val meters = (kmText.replace(',', '.').toDoubleOrNull() ?: 0.0) * 1000
    LaunchedEffect(meters, ascent, raceDay, kind) {
        if (!race || meters < 400) { est = null; return@LaunchedEffect }
        kotlinx.coroutines.delay(300)
        act.ask("estimate", args("distance_m" to meters, "ascent_m" to (ascent.toDoubleOrNull() ?: 0.0), "day" to raceDay.ifBlank { null }), onError = { est = null }) { est = it }
    }
    Sheet(if (g != null) "Modifier l'objectif" else "Nouvel objectif", close) {
        Chips { kinds.keys().forEach { k -> Chip(kinds.optString(k), on = kind == k) { kind = k } } }
        GOAL_HELP[kind]?.let { Note(it) }
        if (race) {
            Chips { DISTANCES.forEach { (m, l) -> Chip(l, on = abs(meters - m) < 150) { kmText = plain(m / 1000) } } }
            Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                Field("Distance (km)", kmText, Modifier.weight(1f), number = true) { kmText = it }
                if (kind == "trail") Field("Dénivelé + (m)", ascent, Modifier.weight(1f), number = true) { ascent = it }
            }
            Field("Date (AAAA-MM-JJ)", raceDay, hint = raceDay.takeIf { date(it) != null }?.let { dayLong(it) }) { raceDay = it.trim() }
            Field("Nom", label, hint = "par défaut : la distance") { label = it }
            if (g?.bool("past") == true) Field("Ton temps (résultat)", result) { result = it }
            else if (meters >= 400) {
                Bold("Temps visé (facultatif)")
                Aim(meters, est ?: JSONObject(), aim) { t, ok -> aim = t; aimOk = ok }
            }
        } else {
            Field("Objectif (${d.obj("units").str(kind) ?: ""})", value, number = true) { value = it }
            Field("Nom", label, hint = kinds.optString(kind)) { label = it }
        }
        if (d.list("goals").any { it.str("id") != g?.str("id") && !it.bool("past") }) Row(verticalAlignment = Alignment.CenterVertically) {
            Checkbox(primary, { primary = it }, colors = CheckboxDefaults.colors(checkedColor = Pt.accent))
            Note("Objectif principal : c'est lui que suivent les prédictions et le plan")
        }
        err?.let { Text(it, color = Pt.down, fontSize = 13.sp) }
        Acts {
            Btn("Enregistrer", Kind.MAIN) {
                try {
                    if (race && !aimOk) throw BadInput("Écris le temps comme 45:00 ou 1:42:00.")
                    if (race && date(raceDay) == null) throw BadInput("Date de la course : écris-la comme 2027-03-28.")
                    val b = args("kind" to kind, "label" to label, "primary" to primary, "id" to g?.str("id"))
                    if (race) b.put("date", raceDay).put("distance_m", meters.roundToInt()).put("ascent_m", typed(ascent, "Dénivelé") ?: 0.0)
                        .put("target_s", aim ?: JSONObject.NULL).put("result_s", secs(result) ?: g?.num("result_s") ?: JSONObject.NULL)
                    else b.put("value", typed(value, "Objectif") ?: throw BadInput("Donne une valeur."))
                    act.act("save_goal", args("goal" to b), "Objectif enregistré.", onError = { err = it }) { close() }
                } catch (x: BadInput) { err = x.message }
            }
            if (g != null) Btn("Supprimer", Kind.DANGER) { ask = true }
        }
    }
    if (ask && g != null) Confirm("Supprimer cet objectif ?", g.str("label") ?: "", "Supprimer", danger = true, onClose = { ask = false }) {
        act.act("delete_goal", args("goal_id" to g.str("id")), "Objectif supprimé.") { close() }
    }
}
