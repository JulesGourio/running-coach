package fr.julesgourio.coach.ui.screens

import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Switch
import androidx.compose.material3.SwitchDefaults
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import fr.julesgourio.coach.ui.Routes
import fr.julesgourio.coach.ui.components.Acts
import fr.julesgourio.coach.ui.components.Bar
import fr.julesgourio.coach.ui.components.Bold
import fr.julesgourio.coach.ui.components.Btn
import fr.julesgourio.coach.ui.components.Carte
import fr.julesgourio.coach.ui.components.Chip
import fr.julesgourio.coach.ui.components.Chips
import fr.julesgourio.coach.ui.components.Confirm
import fr.julesgourio.coach.ui.components.CourseCard
import fr.julesgourio.coach.ui.components.DAYS
import fr.julesgourio.coach.ui.components.DAYS_LONG
import fr.julesgourio.coach.ui.components.DayPicker
import fr.julesgourio.coach.ui.components.Dot
import fr.julesgourio.coach.ui.components.Empty
import fr.julesgourio.coach.ui.components.Item
import fr.julesgourio.coach.ui.components.Kind
import fr.julesgourio.coach.ui.components.Lead
import fr.julesgourio.coach.ui.components.Loaded
import fr.julesgourio.coach.ui.components.Note
import fr.julesgourio.coach.ui.components.Page
import fr.julesgourio.coach.ui.components.Pill
import fr.julesgourio.coach.ui.components.Profile
import fr.julesgourio.coach.ui.components.Seg
import fr.julesgourio.coach.ui.components.Sheet
import fr.julesgourio.coach.ui.components.Stepper
import fr.julesgourio.coach.ui.components.Tone
import fr.julesgourio.coach.ui.components.Trio
import fr.julesgourio.coach.ui.components.actor
import fr.julesgourio.coach.ui.components.addDays
import fr.julesgourio.coach.ui.components.args
import fr.julesgourio.coach.ui.components.bool
import fr.julesgourio.coach.ui.components.date
import fr.julesgourio.coach.ui.components.day
import fr.julesgourio.coach.ui.components.dayw
import fr.julesgourio.coach.ui.components.family
import fr.julesgourio.coach.ui.components.int
import fr.julesgourio.coach.ui.components.ints
import fr.julesgourio.coach.ui.components.km
import fr.julesgourio.coach.ui.components.list
import fr.julesgourio.coach.ui.components.num
import fr.julesgourio.coach.ui.components.objOrNull
import fr.julesgourio.coach.ui.components.paceKm
import fr.julesgourio.coach.ui.components.pct
import fr.julesgourio.coach.ui.components.plural
import fr.julesgourio.coach.ui.components.rememberCall
import fr.julesgourio.coach.ui.components.str
import fr.julesgourio.coach.ui.components.today
import fr.julesgourio.coach.ui.components.wday
import fr.julesgourio.coach.ui.theme.Pt
import org.json.JSONArray
import org.json.JSONObject

/** The rule a run is compared to the plan by (also in web/js/views/plan.js). */
const val RULE = "Une séance n'est notée que si elle ressemble à la séance prévue ce jour-là : même famille (footing ou sortie longue d'un côté, " +
    "séance avec partie rapide de l'autre), une distance entre 60 et 160 % de celle prévue (150 % pour une séance rapide) et, pour une séance " +
    "rapide, des répétitions proches de la cible. Sinon, pas de note : l'analyse porte sur ce que tu as couru."

private sealed interface Open {
    data class Day(val x: JSONObject) : Open
    data class Free(val x: JSONObject) : Open
    data object Runs : Open
    data object Bulk : Open
    data object Plans : Open
    data object More : Open
}

@Composable
fun PlanScreen() {
    val call = rememberCall("plan")
    val n = nav
    var open by remember { mutableStateOf<Open?>(null) }
    Page("Plan", right = { TopActions() }) {
        Acts {
            Chip("Mon plan", on = true) {}
            Chip("Nouveau plan") { n.navigate(Routes.NEW_PLAN) }
            Chip("Séances types") { n.navigate(Routes.LIBRARY) }
        }
        Loaded(call) { d ->
            val p = d.objOrNull("plan")
            if (p == null || p.bool("over")) NoPlan(d, p) { open = it } else Plan(d, p) { open = it }
            when (val o = open) {
                is Open.Day -> DaySheet(o.x, p?.bool("local") == true, d) { open = null }
                is Open.Free -> FreeSheet(o.x, d.bool("coros")) { open = null }
                Open.Runs -> RunsSheet(d) { open = null }
                Open.Bulk -> BulkSheet(d) { open = null }
                Open.Plans -> PlansSheet(d.list("plans")) { open = null }
                Open.More -> MoreSheet(d) { open = it }
                null -> {}
            }
        }
    }
}

@Composable
private fun NoPlan(d: JSONObject, p: JSONObject?, open: (Open) -> Unit) {
    val n = nav
    val act = actor
    Empty(if (p != null) "Ton dernier plan est terminé" else "Pas encore de plan",
        if (p != null) "${p.str("name")} (jusqu'au ${day(p.str("end"))}). Place au suivant : il partira de ce que tu cours vraiment en ce moment."
        else "Dis ce que tu prépares et combien de fois tu cours : l'app écrit toutes les séances, et tu les changes comme tu veux.") {
        Btn("Créer mon plan", Kind.MAIN) { n.navigate(Routes.NEW_PLAN) }
        Btn("Choisir une séance type") { n.navigate(Routes.LIBRARY) }
        if (d.bool("coros")) Btn("Lire mon plan COROS") { act.act("reread_plan", done = "Plan COROS relu.") }
        if (d.list("plans").isNotEmpty()) Btn("Mes plans précédents") { open(Open.Plans) }
    }
    FreeList(d.list("free"), open)
    val w = d.optJSONObject("week") ?: JSONObject()
    if (w.list("days").any { it.list("done").isNotEmpty() || it.list("free").isNotEmpty() }) WeekCard(w.put("no", 0), d.str("today") ?: today(), open)
}

@Composable
private fun FreeList(xs: List<JSONObject>, open: (Open) -> Unit) {
    val n = nav
    if (xs.isEmpty()) return
    Carte("Séances hors plan à venir", link = "Ajouter" to { n.navigate(Routes.LIBRARY) }) {
        xs.forEachIndexed { i, c ->
            Item(c.str("name") ?: "Séance", "${dayw(c.str("date"))} · ${km(c.num("km"))}${if (c.list("sent").isNotEmpty()) " · sur COROS" else ""}", first = i == 0,
                onClick = { open(Open.Free(c)) }, left = { Dot(Pt.family(c.str("kind")), 10.dp) })
        }
    }
}

@Composable
private fun Plan(d: JSONObject, p: JSONObject, open: (Open) -> Unit) {
    val act = actor
    val cal = d.list("calendar")
    val now = cal.firstOrNull { it.bool("current") }
    val fo = d.optJSONObject("follow") ?: JSONObject()
    var past by remember { mutableStateOf(false) }
    var send by remember { mutableStateOf(false) }
    val pending = d.list("pending")
    if (pending.isNotEmpty()) Carte("${plural(pending.size, "changement")} à envoyer") {
        Note("Ta montre garde l'ancien plan tant que tu n'as pas envoyé.")
        pending.forEachIndexed { i, c ->
            Item(dayw(c.str("date")) + " : " + (c.str("after") ?: ""), "au lieu de : ${c.str("before")}", first = i == 0, wrap = true, right = {
                Btn("Annuler", small = true) { act.act("plan_unqueue", args("day" to c.str("date"))) }
            })
        }
        Acts {
            Btn("Envoyer à COROS", Kind.MAIN) { send = true }
            Btn("Tout annuler") { act.act("plan_unqueue", done = "Changements annulés.") }
        }
    }
    if (send) Confirm("Envoyer à COROS ?", "${plural(pending.size, "jour")} de ton plan COROS seront modifiés. Ta montre les recevra à sa prochaine synchronisation.", "Envoyer",
        onClose = { send = false }) { act.act("plan_push", done = "Plan COROS mis à jour.") }
    Carte {
        Text(p.str("name") ?: "Plan", fontSize = 19.sp, fontWeight = FontWeight.Bold, color = Pt.ink)
        Note(listOfNotNull(
            if (now != null) "Semaine ${now.int("no")} sur ${cal.size}" else "Commence le ${day(p.str("start"))}",
            if (p.bool("local")) "suivi dans l'app" else "synchronisé avec COROS",
            if (!p.bool("counted")) "séances non notées" else null,
        ).joinToString(" · "))
        WeekBars(cal)
        Trio(
            Triple("Séances faites", if ((fo.int("due") ?: 0) > 0) "${fo.int("done")} / ${fo.int("due")}" else "0 / ${fo.int("sessions") ?: 0}",
                if (!p.bool("counted")) "plan non suivi" else if ((fo.int("due") ?: 0) == 0) "le plan commence" else if ((fo.int("done") ?: 0) >= (fo.int("due") ?: 1) * 0.9) "tu suis le plan" else "quelques manques"),
            now?.let { Triple("Cette semaine", "${num(it.num("done_km"))} / ${num(it.num("planned_km"))} km", "${plural(it.int("n_done") ?: 0, "séance")} sur ${it.int("n_planned")}") },
            Triple("Depuis le début", km(fo.num("km"), 0), fo.num("km_due")?.let { "pour ${km(it, 0)} prévus" }),
        )
        Acts {
            Btn("Mes séances") { open(Open.Runs) }
            Btn("Alléger ou charger") { open(Open.Bulk) }
            Btn("Plus") { open(Open.More) }
        }
    }
    d.list("suggestions").take(2).takeIf { it.isNotEmpty() }?.let { sg ->
        Carte("Suggestions") {
            sg.forEachIndexed { i, s ->
                Item(s.str("title") ?: "", s.str("why"), first = i == 0, wrap = true, right = {
                    Btn(if (p.bool("local")) "Appliquer" else "Préparer", small = true) { act.plan("plan_suggestion", args("title" to s.str("title")), "Changement fait.") }
                })
            }
        }
    }
    FreeList(d.list("free").filter { f -> cal.none { w -> w.list("days").any { it.str("date") == f.str("date") } } }, open)
    val pastWeeks = cal.filter { it.bool("past") }
    if (pastWeeks.isNotEmpty()) Btn(if (past) "Masquer les semaines passées" else "Voir ${if (pastWeeks.size > 1) "les ${pastWeeks.size} semaines passées" else "la semaine passée"}") { past = !past }
    cal.filter { past || !it.bool("past") }.forEach { w -> WeekCard(w, d.str("today") ?: today(), open) }
}

/** The weeks of the plan as bars: planned, and what was run. */
@Composable
private fun WeekBars(cal: List<JSONObject>) {
    val max = cal.maxOfOrNull { maxOf(it.num("planned_km") ?: 0.0, it.num("done_km") ?: 0.0) }?.takeIf { it > 0 } ?: 1.0
    Row(Modifier.fillMaxWidth().padding(top = 4.dp), horizontalArrangement = Arrangement.spacedBy(3.dp), verticalAlignment = Alignment.Bottom) {
        cal.forEach { w ->
            val h = ((w.num("planned_km") ?: 0.0) / max).coerceIn(0.08, 1.0)
            val done = ((w.num("done_km") ?: 0.0) / (w.num("planned_km") ?: 1.0)).coerceIn(0.0, 1.0)
            Box(Modifier.weight(1f).height((56.0 * h).dp).clip(RoundedCornerShape(4.dp)).background(Pt.chip)
                .let { if (w.bool("current")) it.border(1.5.dp, Pt.ink, RoundedCornerShape(4.dp)) else it }, contentAlignment = Alignment.BottomCenter) {
                if (done > 0) Box(Modifier.fillMaxWidth().fillMaxHeight(done.toFloat()).background(Pt.accent))
            }
        }
    }
}


private val short = listOf(
    Regex("^COURSE - ") to "", Regex("^Sortie longue [\\d,.]+ km dont ") to "Longue, ", Regex("^Footing [\\d,.]+ km \\+ accélérations") to "Footing + accélérations",
    Regex("^Footing [\\d,.]+ km") to "Footing", Regex("^Sortie longue.*") to "Sortie longue", Regex("^(VMA) (courte|longue) ") to "VMA ",
)

fun shortName(n: String?): String = short.fold(n ?: "Séance") { s, (r, v) -> r.replace(s, v) }

@Composable
private fun WeekCard(w: JSONObject, today: String, open: (Open) -> Unit) {
    Carte {
        Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            Bold(if ((w.int("no") ?: 0) > 0) "Semaine ${w.int("no")}" else "En cours")
            Note(span(w.str("start") ?: today), Modifier.weight(1f))
            Text(if ((w.num("done_km") ?: 0.0) > 0) "${num(w.num("done_km"))}${if ((w.num("planned_km") ?: 0.0) > 0) " / " + num(w.num("planned_km")) else ""} km" else km(w.num("planned_km"), 0),
                fontSize = 13.sp, fontWeight = FontWeight.SemiBold, color = Pt.sub)
        }
        w.str("phase")?.let { Pill(it) }
        val pk = w.num("planned_km") ?: 0.0
        if (pk > 0 && ((w.num("done_km") ?: 0.0) > 0 || w.bool("current"))) Bar(((w.num("done_km") ?: 0.0) / pk).coerceIn(0.0, 1.0), Pt.accent, 4.dp)
        Column {
            w.list("days").forEachIndexed { i, x -> DayRow(x, x.str("date") == today, i == 0) { open(it) } }
        }
    }
}

/** « 14 – 20 déc. », or « 29 déc. – 4 janv. » across two months. */
private fun span(s: String): String {
    val a = date(s) ?: return day(s)
    val e = addDays(s, 6)
    return if (a.monthValue == date(e)?.monthValue) "${a.dayOfMonth} – ${day(e)}" else "${day(s)} – ${day(e)}"
}

@Composable
private fun DayRow(x: JSONObject, isToday: Boolean, first: Boolean, open: (Open) -> Unit) {
    val ran = x.list("done").filter { it.bool("run") }
    val n = nav
    val free = if (ran.isEmpty()) x.list("free") else emptyList()
    val date = x.str("date") ?: today()
    Column(Modifier.fillMaxWidth()) {
        if (!first) fr.julesgourio.coach.ui.components.Line()
        Row(Modifier.fillMaxWidth().padding(vertical = 8.dp), verticalAlignment = Alignment.Top, horizontalArrangement = Arrangement.spacedBy(10.dp)) {
            Column(Modifier.width(52.dp)) {
                Text(DAYS[wday(date)], fontSize = 12.sp, fontWeight = FontWeight.SemiBold, color = if (isToday) Pt.accent else Pt.sub)
                Text(date.takeLast(2).trimStart('0'), fontSize = 16.sp, fontWeight = FontWeight.Bold, color = if (isToday) Pt.accent else Pt.ink)
            }
            Column(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(6.dp)) {
                ran.forEach { a ->
                    Event(a.str("headline") ?: a.str("name") ?: "Séance", "fait · ${km(a.num("distance_km"))}${a.num("avg_pace")?.let { " · " + paceKm(it) } ?: ""}",
                        Pt.family(a.str("kind_fr")), filled = true) { n.navigate(Routes.activity(a.str("label_id") ?: "")) }
                }
                if (ran.isEmpty()) x.list("planned").forEach { c ->
                    val miss = x.str("status") == "manquée"
                    Event(shortName(c.str("name")), if (miss) "manquée" else if (x.str("status") == "non suivi" && date < today()) "non suivi" else km(c.num("km"), 1),
                        Pt.family(c.str("kind")), missed = miss, profile = if (miss || c.bool("race")) null else c) { open(Open.Day(x)) }
                }
                free.forEach { c -> Event(shortName(c.str("name")), "hors plan · ${km(c.num("km"))}", Pt.family(c.str("kind")), dashed = true, profile = c) { open(Open.Free(c)) } }
                x.list("done").filter { !it.bool("run") }.forEach { a -> Event(a.str("name") ?: a.str("type") ?: "Autre sport", "autre sport", Pt.c[5], dashed = true) { n.navigate(Routes.activity(a.str("label_id") ?: "")) } }
                if (ran.isEmpty() && x.list("planned").isEmpty() && free.isEmpty() && x.list("done").isEmpty()) {
                    Row(Modifier.fillMaxWidth().clickable(enabled = x.bool("editable") || x.bool("in_plan").not()) { open(Open.Day(x)) }.padding(vertical = 4.dp)) {
                        Text("Repos", fontSize = 13.5.sp, color = Pt.mute)
                    }
                }
            }
        }
    }
}

@Composable
private fun Event(title: String, under: String, color: androidx.compose.ui.graphics.Color, filled: Boolean = false, missed: Boolean = false, dashed: Boolean = false,
                  profile: JSONObject? = null, onClick: () -> Unit) {
    val shape = RoundedCornerShape(10.dp)
    Column(
        Modifier.fillMaxWidth().clip(shape)
            .let { if (missed || dashed) it.border(1.5.dp, if (dashed) color.copy(alpha = 0.6f) else Pt.line, shape) else it.background(color.copy(alpha = if (filled) 0.22f else 0.12f)) }
            .clickable(onClick = onClick).padding(horizontal = 11.dp, vertical = 8.dp),
        verticalArrangement = Arrangement.spacedBy(3.dp),
    ) {
        Text(title, fontSize = 14.sp, fontWeight = FontWeight.SemiBold, color = if (missed) Pt.mute else Pt.ink, maxLines = 2)
        Text(under, fontSize = 12.sp, color = if (missed) Pt.down else if (filled) Pt.up else Pt.sub)
        if (profile != null) Profile(profile, 18)
    }
}

// ---- sheets -----------------------------------------------------------------------------------------------

/** One day of the plan: its sessions, and what can be done with them. */
@Composable
private fun DaySheet(x: JSONObject, local: Boolean, d: JSONObject, close: () -> Unit) {
    val act = actor
    val n = nav
    val date = x.str("date") ?: today()
    val editor = rememberCall("plan_editor", "day" to date).data
    var moving by remember { mutableIntStateOf(-1) }
    var target by remember { mutableStateOf<String?>(null) }
    Sheet("${DAYS_LONG[wday(date)]} ${day(date)}", close) {
        val cs = x.list("planned")
        if (cs.isEmpty()) Lead(if (x.bool("editable")) "Rien de prévu ce jour-là." else "Jour de repos.")
        cs.forEachIndexed { i, c ->
            CourseCard(c, profile = 70) {
                if (x.bool("editable") && !c.bool("race")) Acts {
                    Btn("Déplacer", small = true) { moving = i; target = null }
                    Btn("Alléger de 20 %", small = true) { act.plan("plan_change", args("day" to date, "op" to JSONObject().put("type", "adjust").put("volume_pct", 80).put("index", i)), "Séance allégée.") { close() } }
                    Btn("Retirer", Kind.DANGER, small = true) { act.plan("plan_change", args("day" to date, "op" to JSONObject().put("type", "remove").put("index", i)), "Séance retirée.") { close() } }
                }
            }
            if (moving == i) {
                val swaps = editor?.list("swaps").orEmpty()
                Note("Vers quel jour ? Un jour libre reçoit la séance ; un jour avec une séance l'échange.")
                DayPicker(swaps.mapNotNull { it.str("date") }, target, label = { s -> dayw(s) + if (swaps.firstOrNull { it.str("date") == s }?.bool("free") == true) "" else " ⇄" }) { target = it }
                Btn("Déplacer ici", Kind.MAIN, enabled = target != null) {
                    act.plan("plan_change", args("day" to date, "op" to JSONObject().put("type", "swap").put("with", target).put("index", i)), "Séance déplacée.") { close() }
                }
            }
        }
        if (x.bool("editable")) Acts {
            Btn("Ajouter une séance type") { close(); n.navigate(Routes.LIBRARY) }
        }
        if (!local && x.bool("editable")) Note("Plan COROS : les changements attendent que tu les envoies, en haut de l'écran Plan.")
    }
}

/** A session put on the calendar outside the plan. */
@Composable
fun FreeSheet(x: JSONObject, coros: Boolean, close: () -> Unit) {
    val act = actor
    val date = x.str("date") ?: today()
    var to by remember { mutableStateOf<String?>(null) }
    var sending by remember { mutableStateOf<String?>(null) }
    Sheet("${DAYS_LONG[wday(date)]} ${day(date)}", close) {
        CourseCard(x, badge = "Hors plan", profile = 80)
        val sent = x.list("sent")
        if (sent.isNotEmpty()) Note(sent.joinToString(" ") { if (it.str("where") == "date") "Programmée sur COROS pour le ${day(it.str("date"))}." else "Dans ta bibliothèque COROS." } + " " + NOTE_COROS)
        Bold("Changer de jour")
        DayPicker((0..27).map { addDays(today(), it) }.filter { it != date }, to) { to = it }
        Acts {
            Btn("Déplacer", Kind.MAIN, enabled = to != null) { act.act("free_update", args("sid" to x.str("id"), "day" to to), "Séance déplacée : ${dayw(to)}") { close() } }
            Btn("Retirer du calendrier", Kind.DANGER) { act.act("free_delete", args("sid" to x.str("id")), "Séance retirée de ton calendrier.") { close() } }
        }
        Bold("Sur COROS")
        Acts {
            Btn("Programmer sur COROS") { sending = "date" }
            Btn("Garder dans ma bibliothèque COROS") { sending = "library" }
        }
        if (!coros) Note("Connecte d'abord ton compte COROS dans les réglages.")
    }
    sending?.let { where -> ToCoros(args("sid" to x.str("id")), where, if (where == "date") (to ?: date) else null, coros, { sending = null }) { close() } }
}

const val NOTE_COROS = "COROS ne permet pas de retirer une séance depuis l'app : une séance envoyée se supprime dans l'app COROS."

/** Checks what goes to COROS, says it, then sends it once. */
@Composable
fun ToCoros(what: JSONObject, where: String, day: String?, coros: Boolean, close: () -> Unit, done: () -> Unit) {
    val act = actor
    var check by remember { mutableStateOf<JSONObject?>(null) }
    LaunchedEffect(what, where, day) {
        if (!coros) { act.say("Connecte d'abord ton compte COROS dans les réglages.", true); close(); return@LaunchedEffect }
        val a = JSONObject(what.toString()).put("where", where).put("day", day)
        act.ask("free_coros", a, onError = { act.say(it, true); close() }) { check = it }
    }
    check?.let { c ->
        Confirm(if (where == "date") "Programmer sur COROS ?" else "Garder dans ta bibliothèque COROS ?",
            (if (where == "date") "« ${c.str("name")} » arrive sur ta montre pour le ${dayw(day)}." else "« ${c.str("name")} » ira dans ta bibliothèque COROS, sans date.") + " " + NOTE_COROS,
            "Envoyer", onClose = close) {
            act.act("free_coros", JSONObject(what.toString()).put("where", where).put("day", day).put("keep", true),
                if (where == "date") "Séance programmée sur COROS." else "Séance ajoutée à ta bibliothèque COROS.") { done() }
        }
    }
}

/** How many runs a week, now and at the end of the plan, and on which days. */
@Composable
private fun RunsSheet(d: JSONObject, close: () -> Unit) {
    val act = actor
    // starts from the plan as it is: its days, its runs a week; nothing changes until a choice is made
    val start = d.int("sessions") ?: 4
    val runs = remember { Runs(start, d.int("sessions_end") ?: start, false, d.ints("run_days").ifEmpty { listOf(1, 3, 6) }, d.int("long_day") ?: 6) }
    var tick by remember { mutableIntStateOf(0) }
    var preview by remember { mutableStateOf<JSONObject?>(null) }
    var error by remember { mutableStateOf<String?>(null) }
    val body = { runs.json().put("sessions", runs.start).put("sessions_end", runs.end) }
    LaunchedEffect(tick) {
        error = null
        act.ask("plan_days", body(), onError = { error = it; preview = null }) { preview = it }
    }
    Sheet("Mes séances", close) {
        Lead("Le reste du plan suit ces réglages dès la semaine prochaine : les séances dures restent, les footings s'ajoutent ou partent, et le volume de chaque semaine change peu. La semaine de la course ne bouge pas.")
        RunsForm(runs, "La semaine prochaine", "En fin de plan") { tick++ }
        error?.let { Text(it, color = Pt.down, fontSize = 13.sp) }
        preview?.let { p ->
            val nDays = p.int("days") ?: 0
            Lead(if (nDays == 0) "Rien à changer." else "${plural(nDays, "jour")} du plan change${if (nDays > 1) "nt" else ""}, à partir de la semaine prochaine.")
        }
        Btn("Appliquer", Kind.MAIN, enabled = (preview?.int("days") ?: 0) > 0) { act.plan("plan_days", body(), "Séances du plan changées.") { close() } }
    }
}

@Composable
private fun BulkSheet(d: JSONObject, close: () -> Unit) {
    val act = actor
    var scope by remember { mutableStateOf("week") }
    var vol by remember { mutableIntStateOf(85) }
    var quality by remember { mutableStateOf(false) }
    var days by remember { mutableStateOf<Int?>(null) }
    val week = (d.list("calendar").firstOrNull { it.bool("current") } ?: d.list("calendar").firstOrNull())?.str("start") ?: today()
    val body = { args("week" to week, "scope" to scope, "only_quality" to quality, "volume_pct" to vol, "shift_s" to 0) }
    LaunchedEffect(scope, vol, quality) { act.ask("plan_bulk", body(), onError = { days = 0 }) { days = it.int("days") } }
    Sheet("Alléger ou charger", close) {
        Seg(listOf("week" to "Cette semaine", "rest" to "Tout le reste du plan"), scope, fill = true) { scope = it }
        Row(verticalAlignment = Alignment.CenterVertically) {
            Column(Modifier.weight(1f)) { Bold("Seulement les séances rapides") }
            Switch(quality, { quality = it }, colors = SwitchDefaults.colors(checkedTrackColor = Pt.accent))
        }
        Stepper("Volume", vol, 50, 150, "en % de ce qui est prévu", step = 5) { vol = it }
        Lead(days?.let { if (it > 0) "${plural(it, "séance")} modifiée${if (it > 1) "s" else ""}. La course et les jours passés ne changent jamais." else "Aucune séance concernée." } ?: "…")
        Btn("Appliquer", Kind.MAIN, enabled = (days ?: 0) > 0 && vol != 100) { act.plan("plan_bulk", body(), "Séances ajustées.") { close() } }
    }
}

@Composable
private fun MoreSheet(d: JSONObject, open: (Open?) -> Unit) {
    val act = actor
    val n = nav
    val p = d.optJSONObject("plan") ?: JSONObject()
    var leave by remember { mutableStateOf(false) }
    Sheet("Autres actions", { open(null) }) {
        Item("Mes plans et respect du plan", if (p.bool("counted")) "Tes séances sont notées par rapport à ce plan" else "Ce plan ne note pas tes séances", first = true) { open(Open.Plans) }
        if (d.bool("coros") && !p.bool("local")) Item("Relire le plan COROS", "Si tu l'as modifié ailleurs") { open(null); act.act("reread_plan", done = "Plan COROS relu.") }
        Item("Remplacer par un nouveau plan", "Autre course, autre date") { open(null); n.navigate(Routes.NEW_PLAN) }
        d.list("history").take(12).takeIf { it.isNotEmpty() }?.let { h ->
            Bold("Derniers changements")
            h.forEachIndexed { i, x -> Item("${dayw(x.str("date"))} : ${x.str("after")}", "au lieu de ${x.str("before")} · ${x.str("reason")}", first = i == 0, wrap = true) }
        }
        if (p.bool("local")) Btn("Arrêter ce plan", Kind.DANGER) { leave = true }
    }
    if (leave) Confirm("Arrêter ce plan ?", "Les séances à venir disparaissent du calendrier. Tes séances courues ne changent pas, et tu peux reprendre ce plan plus tard.",
        "Arrêter le plan", danger = true, onClose = { leave = false }) { act.act("plan_leave", done = "Plan arrêté.") { open(null) } }
}

/** Every plan, and whether runs are compared to it. */
@Composable
private fun PlansSheet(plans: List<JSONObject>, close: () -> Unit) {
    val act = actor
    var busy by remember { mutableStateOf(false) }
    Sheet("Mes plans", close) {
        Note(RULE)
        if (plans.isEmpty()) Lead("Aucun plan pour l'instant.")
        plans.forEach { p ->
            val ref = p.str("ref")
            Carte {
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Column(Modifier.weight(1f)) {
                        Bold(p.str("name") ?: "Plan")
                        Note("${day(p.str("start"))} – ${day(p.str("end"))} · ${p.str("abandoned")?.let { "abandonné le " + day(it) } ?: p.str("state")}" +
                            (p.num("rate")?.let { " · ${pct(it)} des séances courues comme prévu" } ?: ""))
                    }
                    if (p.bool("counted")) Pill("Notées", Tone.UP) else Pill("Pas de note")
                }
                Note("Comparer mes séances à ce plan")
                val cur = if (p.isNull("follow")) "auto" else if (p.optBoolean("follow")) "on" else "off"
                Seg(listOf("auto" to "Auto", "on" to "Oui", "off" to "Non"), cur, fill = true) { v ->
                    if (v != cur && !busy) act.act("plan_count", args("ref" to ref, "what" to "follow", "value" to when (v) { "on" -> true; "off" -> false; else -> null }),
                        when (v) { "off" -> "Ce plan ne note plus tes séances."; "on" -> "Tes séances sont comparées à ce plan."; else -> "L'app décide selon le suivi du plan." }, onBusy = { busy = it })
                }
                if (p.str("abandoned") != null) Btn("Reprendre le plan", small = true, busy = busy) {
                    act.act("plan_count", args("ref" to ref, "what" to "resume"), "Plan repris : tes séances y sont à nouveau comparées.", onBusy = { busy = it })
                } else if (p.str("state") != "à venir") Btn("Abandonné à partir d'aujourd'hui", small = true, busy = busy) {
                    act.act("plan_count", args("ref" to ref, "what" to "abandon", "value" to minOf(today(), p.str("end") ?: today())), "Plan marqué comme abandonné.", onBusy = { busy = it })
                }
            }
        }
        Note("« Auto » : un plan terminé dont moins de 40 % des séances ont été courues comme prévu n'est plus noté. Les séances concernées sont analysées à nouveau.")
    }
}
