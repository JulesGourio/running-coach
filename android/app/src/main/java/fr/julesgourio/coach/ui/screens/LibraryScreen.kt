package fr.julesgourio.coach.ui.screens

import androidx.compose.foundation.layout.*
import androidx.compose.material3.Text
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import fr.julesgourio.coach.ui.components.*
import fr.julesgourio.coach.ui.theme.Pt
import kotlinx.coroutines.delay
import org.json.JSONObject
import kotlin.math.roundToInt

private fun paceText(w: JSONObject): String {
    val f = w.num("fast") ?: return "ressenti"
    val s = w.num("slow")
    return pace(f) + if (s != null && s.roundToInt() != f.roundToInt()) "–" + pace(s) else ""
}

// "récup 1:00 trottée (~135 m)" -> "1:00"
private fun rest(r: String?): String = (r ?: "—").removePrefix("récup ").replace(Regex(" \\(~.*"), "")
    .replace(Regex(" (trottée|marchée).*"), "").replace("effort continu", "aucune")

/** What the VMA used here is, and why a ramp test gives more. */
private fun vmaNote(d: JSONObject): String {
    val t = num(d.num("training_kmh"), 1)
    if (d.bool("typed")) return "Allures calculées pour ${num(d.num("vma_kmh"), 1)} km/h, la VMA que tu as saisie : seul cet écran change, ton plan garde ta VMA d'entraînement ($t km/h)."
    val ramp = d.num("ramp_kmh")
    return "Allures calculées pour ta VMA d'entraînement : $t km/h${d.str("source")?.let { " (d'après $it)" } ?: ""}. " +
        (if (ramp != null && ramp > (d.num("training_kmh") ?: 0.0) + 0.2) "Ta vitesse maximale atteinte en test progressif est plus haute (${num(ramp, 1)} km/h) : "
        else "Une VMA de test progressif (VAMEVAL, Léger) est souvent plus haute : ") +
        "elle mesure une vitesse tenue une minute en fin de test, alors qu'une répétition de 3 à 5 min se court plutôt vers 95 % de cette valeur. Les séances s'appuient donc sur ce que tu tiens vraiment."
}

/** The catalogue of typical sessions: paces and % of VMA for this athlete, then on the calendar, in the plan or on COROS. */
@Composable
fun LibraryScreen(back: () -> Unit) {
    var vma by rememberSaveable { mutableStateOf<String?>(null) }
    var cat by rememberSaveable { mutableStateOf("") }
    var picked by remember { mutableStateOf<String?>(null) }
    val lib = rememberCall("library", "vma_kmh" to vma?.replace(',', '.')?.toDoubleOrNull())
    val fr = rememberCall("free")
    val coros = fr.data?.bool("coros") ?: false
    Page("Séances types", back) {
        Loaded(lib) { d ->
            Carte {
                Note(vmaNote(d))
                var typed by remember(d) { mutableStateOf(num(d.num("vma_kmh"), 1)) }
                Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                    Field("VMA (km/h)", typed, Modifier.weight(1f), number = true) { typed = it }
                    Btn("Calculer", small = true) {
                        val v = typed.replace(',', '.').toDoubleOrNull()
                        vma = if (v == null || kotlin.math.abs(v - (d.num("training_kmh") ?: 0.0)) < 0.05) null else typed
                    }
                }
                if (d.bool("typed")) Link("Revenir à ${num(d.num("training_kmh"), 1)} km/h") { vma = null }
            }
            Chips {
                Chip("Toutes", on = cat.isEmpty(), onCard = false) { cat = "" }
                d.strings("categories").forEach { c -> Chip(c, on = cat == c, onCard = false) { cat = c } }
            }
            d.list("items").filter { cat.isEmpty() || it.str("category") == cat }.forEach { w ->
                Carte(onClick = { picked = w.str("key") }) {
                    Bold(w.str("name") ?: "")
                    Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                        Tag(w.str("name"), w.str("category"))
                        pctText(w.nums("pct"))?.let { Pill(it) }
                    }
                    Note(w.str("objective") ?: "")
                    Trio(Triple("Allure", paceText(w), null), Triple("Récup.", rest(w.str("recovery")), null), Triple("Total", km(w.num("km")), null))
                }
            }
            picked?.let { k -> d.list("items").firstOrNull { it.str("key") == k }?.let { w -> UseSheet(w, d, coros, vma) { picked = null } } }
        }
    }
}

/** One typical session: difficulty, reps, a preview, then where it goes. */
@Composable
private fun UseSheet(w: JSONObject, d: JSONObject, coros: Boolean, vma: String?, close: () -> Unit) {
    val act = actor
    val p = w.obj("params")
    var level by remember { mutableIntStateOf(0) }
    var reps by remember { mutableStateOf(p.int("reps")?.toString() ?: "") }
    var sets by remember { mutableStateOf(p.int("sets")?.toString() ?: "") }
    var value by remember { mutableStateOf(p.int("value")?.toString() ?: "") }
    var rec by remember { mutableStateOf(p.int("rec")?.toString() ?: "") }
    var course by remember { mutableStateOf<JSONObject?>(null) }
    var err by remember { mutableStateOf<String?>(null) }
    var to by remember { mutableStateOf(addDays(today(), 1)) }
    val planDays = d.list("days")
    var pday by remember { mutableStateOf(planDays.firstOrNull()?.str("date")) }
    var sending by remember { mutableStateOf<Pair<String, JSONObject>?>(null) }
    var busy by remember { mutableStateOf(false) }
    val params = {
        val a = args("key" to w.str("key"), "walk" to false, "level" to level, "vma_kmh" to vma?.replace(',', '.')?.toDoubleOrNull())
        if (w.bool("editable")) listOf("reps" to reps, "sets" to sets, "value" to value, "rec" to rec).forEach { (k, v) -> v.toIntOrNull()?.let { a.put(k, it) } }
        a
    }
    LaunchedEffect(level, reps, sets, value, rec) {
        delay(300)
        act.ask("free_preview", args("params" to params()), onError = { err = it; course = null }) { err = null; course = it.optJSONObject("course") }
    }
    Sheet(w.str("name") ?: "Séance", close) {
        Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            Tag(w.str("name"), w.str("category"))
            pctText(w.nums("pct"))?.let { Pill(it) }
        }
        Lead(w.str("objective") ?: "")
        Note("Difficulté")
        val lv = d.obj("levels")
        Seg(listOf(-1, 0, 1).map { it to (lv.str("$it") ?: "$it") }, level, fill = true) { level = it }
        if (w.bool("editable")) {
            Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                Field("Répétitions", reps, Modifier.weight(1f), number = true) { reps = it }
                Field("Séries", sets, Modifier.weight(1f), number = true) { sets = it }
            }
            Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                Field(if (p.str("unit") == "s") "Durée (s)" else "Longueur (m)", value, Modifier.weight(1f), number = true) { value = it }
                Field("Récup. (${p.str("rec_unit") ?: "s"})", rec, Modifier.weight(1f), number = true) { rec = it }
            }
        }
        err?.let { Text(it, color = Pt.down, fontSize = 13.sp) }
        course?.let { c -> Facts(c); Profile(c, 64); Steps(c) }
        Text("Où la mettre", fontSize = 16.sp, fontWeight = FontWeight.Bold, color = Pt.ink)
        Note("Jour")
        DayPicker((0..41).map { addDays(today(), it) }, to) { to = it }
        Acts {
            Btn("Mettre dans mon calendrier", Kind.MAIN, busy = busy) {
                act.act("free_add", args("day" to to, "params" to params()), "Séance ajoutée à ton calendrier : ${dayw(to)}", onBusy = { busy = it }) { close() }
            }
        }
        if (planDays.isNotEmpty()) {
            Note("Dans mon plan, à la place de")
            Chips { planDays.take(28).forEach { x -> Chip("${dayw(x.str("date"))} : ${x.str("what")?.takeIf { it.isNotEmpty() } ?: "libre"}", on = pday == x.str("date")) { pday = x.str("date") } } }
            Acts {
                Btn("Mettre dans mon plan", enabled = pday != null) {
                    act.plan("plan_change", args("day" to pday, "op" to args("type" to "workout", "params" to params())), "Séance placée dans ton plan.") { close() }
                }
            }
        }
        Acts {
            Btn("Programmer sur COROS") { sending = "date" to params() }
            Btn("Garder dans ma bibliothèque COROS") { sending = "library" to params() }
        }
        Note("« Mon calendrier » : la séance s'affiche dans Aujourd'hui et Plan, hors plan, sans rien changer au plan" +
            (if (planDays.isNotEmpty()) " ; « Mon plan » la met à la place de ce qui était prévu ce jour-là" else "") +
            ". Sur COROS, « Programmer » la met au jour choisi (90 jours au plus), « Bibliothèque » la garde sans date. $NOTE_COROS")
    }
    sending?.let { (where, prm) -> ToCoros(args("params" to prm), where, if (where == "date") to else null, coros, { sending = null }) { sending = null; close() } }
}
