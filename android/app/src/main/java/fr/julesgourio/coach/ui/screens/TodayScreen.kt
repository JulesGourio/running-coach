package fr.julesgourio.coach.ui.screens

import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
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
import fr.julesgourio.coach.ui.components.ActivityItem
import fr.julesgourio.coach.ui.components.Acts
import fr.julesgourio.coach.ui.components.Bar
import fr.julesgourio.coach.ui.components.Bold
import fr.julesgourio.coach.ui.components.Btn
import fr.julesgourio.coach.ui.components.Bullets
import fr.julesgourio.coach.ui.components.Carte
import fr.julesgourio.coach.ui.components.CourseCard
import fr.julesgourio.coach.ui.components.Empty
import fr.julesgourio.coach.ui.components.Eyebrow
import fr.julesgourio.coach.ui.components.Kind
import fr.julesgourio.coach.ui.components.Lead
import fr.julesgourio.coach.ui.components.Loaded
import fr.julesgourio.coach.ui.components.Note
import fr.julesgourio.coach.ui.components.Page
import fr.julesgourio.coach.ui.components.Pill
import fr.julesgourio.coach.ui.components.Tag
import fr.julesgourio.coach.ui.components.Tone
import fr.julesgourio.coach.ui.components.Trio
import fr.julesgourio.coach.ui.components.bool
import fr.julesgourio.coach.ui.components.cap
import fr.julesgourio.coach.ui.components.color
import fr.julesgourio.coach.ui.components.dayLong
import fr.julesgourio.coach.ui.components.dayw
import fr.julesgourio.coach.ui.components.dur
import fr.julesgourio.coach.ui.components.family
import fr.julesgourio.coach.ui.components.int
import fr.julesgourio.coach.ui.components.km
import fr.julesgourio.coach.ui.components.list
import fr.julesgourio.coach.ui.components.num
import fr.julesgourio.coach.ui.components.objOrNull
import fr.julesgourio.coach.ui.components.paceKm
import fr.julesgourio.coach.ui.components.plural
import fr.julesgourio.coach.ui.components.rememberCall
import fr.julesgourio.coach.ui.components.str
import fr.julesgourio.coach.ui.components.strings
import fr.julesgourio.coach.ui.components.today
import fr.julesgourio.coach.ui.theme.Pt
import org.json.JSONObject

/** What to do today: the session (planned or not), what was run, the week, the shape, the goal. */
@Composable
fun TodayScreen() {
    val state = rememberCall("state")
    val call = rememberCall("today")
    val n = nav
    Page(cap(dayLong(today())), right = { TopActions() }) {
        val st = state.data
        if (st != null && !st.bool("has_data") && st.objOrNull("plan") == null) {
            Welcome()
            return@Page
        }
        Loaded(call) { d -> Today(d) }
    }
}

@Composable
private fun Welcome() {
    val n = nav
    Carte {
        Text("Bienvenue", fontSize = 22.sp, fontWeight = FontWeight.Bold, color = Pt.ink)
        Lead("Trois étapes et l'app fait le reste.")
        listOf(
            Triple("Ajoute tes séances", "Connecte ton compte COROS ou importe les fichiers de ta montre, quelle que soit la marque.", Routes.SETTINGS),
            Triple("Dis ce que tu prépares", "Une course, un trail, un volume par semaine. L'app calcule ce qui est réaliste.", Routes.GOAL),
            Triple("Crée ton plan", "Il part de ton volume actuel et de tes jours, et se change à tout moment.", Routes.NEW_PLAN),
        ).forEachIndexed { i, (t, x, r) ->
            Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                Text("${i + 1}", Modifier.clip(RoundedCornerShape(10.dp)).background(Pt.accent).padding(horizontal = 11.dp, vertical = 6.dp), color = Pt.bg, fontWeight = FontWeight.Bold)
                Column(Modifier.weight(1f)) { Bold(t); Note(x) }
                Btn(if (i == 0) "Ajouter" else if (i == 1) "Choisir" else "Créer", if (i == 0) Kind.MAIN else Kind.NORMAL, small = true) { n.navigate(r) }
            }
        }
    }
}

@Composable
private fun Today(d: JSONObject) {
    val n = nav
    val t = d.optJSONObject("today") ?: JSONObject()
    val done = t.list("done").filter { it.bool("run") }
    val planned = t.list("courses")
    val free = t.list("free")
    val next = d.objOrNull("next")
    d.objOrNull("race_result")?.let { r ->
        val g = r.optJSONObject("goal") ?: JSONObject()
        Carte("${g.str("label")} : c'est fait", dayw(g.str("date"))) {
            Trio(Triple("Temps", dur(r.num("time_s")), null), Triple("Allure", paceKm(r.num("pace")), null),
                r.num("target_s")?.let { Triple("Temps visé", dur(it), if (r.isNull("reached")) null else if (r.bool("reached")) "atteint" else "pas atteint") })
        }
    }
    when {
        done.isNotEmpty() -> {
            done.forEach { a -> Ran(a) }
            next?.let { x -> Eyebrow("Prochaine séance"); x.list("courses").forEach { c -> Doing(c, whenText(x.str("date")), x.bool("free") || c.has("id")) } }
        }
        planned.isNotEmpty() || free.isNotEmpty() -> {
            planned.forEach { Doing(it, "aujourd'hui", false) }
            free.forEach { Doing(it, "aujourd'hui", true) }
        }
        next != null -> {
            Carte {
                val inPlan = t.bool("in_plan")
                Text(if (inPlan) "Repos aujourd'hui" else if (next.bool("free")) "Rien de prévu aujourd'hui" else "Ton plan commence bientôt", fontSize = 18.sp, fontWeight = FontWeight.Bold, color = Pt.ink)
                Lead(if (inPlan) "Le repos fait partie du plan : c'est là que tu progresses." else if (next.bool("free")) "Ta prochaine séance est hors plan, ${dayw(next.str("date"))}." else "Première séance : ${dayw(next.str("date"))}. D'ici là, cours comme d'habitude.")
            }
            Eyebrow("Prochaine séance")
            next.list("courses").forEach { c -> Doing(c, whenText(next.str("date")), next.bool("free") || c.has("id")) }
        }
        else -> Empty("Rien de prévu", "Crée un plan : il part de ton volume actuel et des jours qui t'arrangent. Ou choisis une séance type pour un jour précis.") {
            Btn("Créer un plan", Kind.MAIN) { n.navigate(Routes.NEW_PLAN) }
            Btn("Choisir une séance type") { n.navigate(Routes.LIBRARY) }
        }
    }
    Week(d.optJSONObject("week") ?: JSONObject(), d.str("date") ?: today(), t.bool("in_plan"))
    Goal(d.objOrNull("goal"))
    Shape(d)
    d.list("alerts").take(2).takeIf { it.isNotEmpty() }?.let { al ->
        Carte("À surveiller") {
            al.forEach { a ->
                val tone = when (a.str("level")) { "rouge" -> Tone.DOWN; "orange" -> Tone.WARN; else -> Tone.NONE }
                Column(verticalArrangement = Arrangement.spacedBy(2.dp)) {
                    Text(a.str("title") ?: "", fontWeight = FontWeight.SemiBold, color = tone.color(Pt.ink))
                    Note(a.str("advice") ?: a.str("detail") ?: "")
                }
            }
        }
    }
    d.objOrNull("report")?.let { r ->
        var open by remember { mutableStateOf(false) }
        Carte(onClick = { open = !open }) {
            Bold("Bilan de la semaine passée" + if (open) "" else "  ›")
            if (open) Bullets(r.strings("summary") + r.strings("proposals"))
        }
    }
    val recent = d.list("recent")
    Carte("Dernières séances", link = "Toutes" to { n.navigate(Routes.SESSIONS) }) {
        if (recent.isEmpty()) Lead("Ajoute tes séances : l'app les compare au plan et adapte tes allures.")
        recent.take(4).forEachIndexed { i, a -> ActivityItem(a, first = i == 0) { n.navigate(Routes.activity(a.str("label_id") ?: "")) } }
    }
}

private fun whenText(iso: String?): String = if (iso == fr.julesgourio.coach.ui.components.addDays(today(), 1)) "demain" else dayw(iso)

@Composable
private fun Doing(c: JSONObject, label: String, free: Boolean) {
    val n = nav
    CourseCard(c, label = label, badge = if (free) "Hors plan" else null) {
        Acts { Btn("Voir dans le plan") { n.navigate(Routes.PLAN) } }
    }
}

@Composable
private fun Ran(a: JSONObject) {
    val n = nav
    Carte(onClick = { n.navigate(Routes.activity(a.str("label_id") ?: "")) }) {
        Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) { Tag(a.str("kind_fr")); Pill("Fait aujourd'hui", Tone.UP) }
        Text(a.str("headline") ?: a.str("name") ?: "Séance", fontSize = 19.sp, fontWeight = FontWeight.Bold, color = Pt.ink)
        Trio(Triple("Distance", km(a.num("distance_km")), null), Triple("Allure", paceKm(a.num("avg_pace")), null),
            a.num("score")?.let { Triple("Respect du plan", "${num(it, 1)}/10", null) } ?: Triple("FC moyenne", a.num("avg_hr")?.let { num(it) } ?: "—", null))
        a.str("finding")?.let { Lead(it) }
    }
}

@Composable
private fun Week(w: JSONObject, date: String, inPlan: Boolean) {
    val n = nav
    Carte("Cette semaine", link = "Voir le plan" to { n.navigate(Routes.PLAN) }) {
        Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(4.dp)) {
            w.list("days").forEach { x ->
                val a = x.list("done").firstOrNull { it.bool("run") }
                val c = x.list("planned").firstOrNull() ?: x.list("free").firstOrNull()
                val k = a?.str("kind_fr") ?: c?.str("kind")
                val color = if (a != null || c != null) Pt.family(k) else Pt.line
                Column(
                    Modifier.weight(1f).clip(RoundedCornerShape(10.dp))
                        .background(if (x.str("date") == date) Pt.chip else Pt.card)
                        .clickable { if (a != null) n.navigate(Routes.activity(a.str("label_id") ?: "")) else n.navigate(Routes.PLAN) }
                        .padding(vertical = 6.dp),
                    horizontalAlignment = Alignment.CenterHorizontally, verticalArrangement = Arrangement.spacedBy(4.dp),
                ) {
                    Text(fr.julesgourio.coach.ui.components.DAYS[fr.julesgourio.coach.ui.components.wday(x.str("date") ?: date)].take(3), fontSize = 11.sp, color = Pt.mute)
                    androidx.compose.foundation.layout.Box(Modifier.width(18.dp).height(if (a != null || c != null) 18.dp else 4.dp).clip(RoundedCornerShape(5.dp))
                        .background(if (a != null) color else if (c != null) color.copy(alpha = if (x.str("status") == "manquée") 0.25f else 0.45f) else color))
                    Text(when { a != null -> km(a.num("distance_km"), 0); c != null -> km(c.num("km"), 0); else -> "" }, fontSize = 10.5.sp, color = Pt.sub, maxLines = 1)
                }
            }
        }
        val pk = w.num("planned_km") ?: 0.0
        if (pk > 0) {
            Row { Text("${km(w.num("done_km"))} sur ${km(pk, 0)} prévus", Modifier.weight(1f), fontSize = 13.sp, color = Pt.ink); Note("${w.int("n_done")} séance${if ((w.int("n_done") ?: 0) > 1) "s" else ""} sur ${w.int("n_planned")}") }
            Bar(((w.num("done_km") ?: 0.0) / pk).coerceIn(0.0, 1.0), Pt.accent)
        } else Note("${km(w.num("done_km"))} · ${plural(w.int("n_runs") ?: 0, "sortie")}${if (!inPlan) "" else ""}")
    }
}

@Composable
private fun Goal(g: JSONObject?) {
    val n = nav
    if (g == null) return
    Carte(g.str("label") ?: "Objectif", if (g.bool("is_race")) "dans ${plural(g.int("days_left") ?: 0, "jour")}" else null, link = "Détails" to { n.navigate(Routes.GOAL) }) {
        if (g.bool("is_race")) Trio(
            Triple("Aujourd'hui", dur(g.num("estimate")), "estimé"),
            g.num("target_s")?.let { Triple("Visé", dur(it), g.num("chance")?.let { c -> "${num(c * 100)} % de chances" }) },
            g.objOrNull("projection")?.let { Triple("Le jour J", dur(it.num("projected")), "au rythme actuel") },
        ) else g.objOrNull("progress")?.let { p ->
            Text("${num(p.num("now"), 1)} / ${num(p.num("target"), 1)} ${p.str("unit") ?: ""}", fontSize = 19.sp, fontWeight = FontWeight.Bold, color = Pt.ink)
            Bar((p.num("ratio") ?: 0.0).coerceIn(0.0, 1.0), Pt.accent)
        }
    }
}

@Composable
private fun Shape(d: JSONObject) {
    val n = nav
    val r = d.optJSONObject("readiness") ?: JSONObject()
    val l = d.optJSONObject("load") ?: JSONObject()
    if (r.num("score") == null && l.num("ratio") == null) return
    val word = when (r.str("level")) { "vert" -> "Prêt à t'entraîner" to Tone.UP; "orange" -> "À ménager aujourd'hui" to Tone.WARN; "rouge" -> "Récupération nécessaire" to Tone.DOWN; else -> "Forme du jour" to Tone.NONE }
    val ratio = l.num("ratio")
    val rw = when { ratio == null -> "—"; ratio < 0.8 -> "sous ton habitude"; ratio <= 1.3 -> "bien dosée"; ratio <= 1.5 -> "à surveiller"; else -> "trop forte" }
    Carte("Ta forme", link = "Détails" to { n.navigate(Routes.PROGRESS) }) {
        Text(word.first, fontSize = 18.sp, fontWeight = FontWeight.Bold, color = word.second.color(Pt.ink))
        r.strings("reasons").firstOrNull()?.let { Note(it) }
        Trio(r.num("score")?.let { Triple("Récupération", "${num(it)} / 100", null) }, Triple("Charge de la semaine", rw, null))
    }
}
