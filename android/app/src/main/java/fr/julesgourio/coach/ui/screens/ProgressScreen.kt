package fr.julesgourio.coach.ui.screens

import androidx.compose.foundation.layout.*
import androidx.compose.material3.Text
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import fr.julesgourio.coach.ui.Routes
import fr.julesgourio.coach.ui.components.*
import fr.julesgourio.coach.ui.theme.Pt
import org.json.JSONObject
import kotlin.math.abs

/** Centred rolling mean without the extremes: the trend under scattered runs. */
private fun trend(ys: List<Double?>, k: Int = 13): List<Double?> = ys.indices.map { i ->
    val w = ys.subList((i - k / 2).coerceAtLeast(0), (i + k / 2 + 1).coerceAtMost(ys.size)).filterNotNull().sorted()
    val c = w.size / 5
    val m = w.subList(c, w.size - c)
    if (w.size < 4 || m.isEmpty()) null else m.average()
}

/** Am I getting better: the level on the goal's distance, the times possible today, the paces. */
@Composable
fun ProgressScreen() {
    val state = rememberCall("state")
    val call = rememberCall("progress")
    val n = nav
    Page("Progrès", right = { TopActions() }) {
        if (state.data?.bool("has_data") == false) {
            Empty("Pas encore de séances", "Connecte ton compte COROS ou importe les fichiers de ta montre : tes progrès s'afficheront ici.") {
                Btn("Ajouter mes séances", Kind.MAIN) { n.navigate(Routes.SETTINGS) }
            }
            return@Page
        }
        Loaded(call) { Progress(it) }
    }
}

@Composable
private fun Progress(d: JSONObject) {
    val g = d.objOrNull("goal")
    val p = d.objOrNull("projection")
    val v = d.obj("vma")
    val series = d.list("series")
    val meters = d.num("distance_m") ?: 10000.0
    val t0 = series.firstOrNull()
    val gain = if (t0 != null) (series.last().num("time") ?: 0.0) - (t0.num("time") ?: 0.0) else null
    var more by rememberSaveable { mutableStateOf(false) }
    Hero {
        Eyebrow("${cap(distance(meters))} aujourd'hui")
        Big(dur(d.num("estimate")))
        Text(
            when {
                gain != null && abs(gain) >= 5 -> "${dur(abs(gain))} de ${if (gain < 0) "mieux" else "moins bien"} depuis le ${day(t0!!.str("date"))}"
                t0 != null -> "stable depuis le ${day(t0.str("date"))}"
                else -> paceKm((d.num("estimate") ?: 0.0) / meters * 1000)
            }, fontSize = 13.sp, color = if (gain != null && abs(gain) >= 5) (if (gain < 0) Tone.UP else Tone.DOWN).color(Pt.sub) else Pt.sub,
        )
        Trio(
            g?.num("target_s")?.let { Triple("Visé", dur(it), d.num("chance")?.let { c -> "${num(c * 100)} % de chances" }) },
            p?.let { Triple("Le jour J", dur(it.num("projected")), "au rythme actuel") },
            Triple("VMA", num((v.num("retenue") ?: 0.0) * 3.6, 1), "km/h"),
        )
        if (series.size > 1) {
            Note("Temps estimé sur ${distance(meters)}, semaine après semaine (plus haut : plus rapide)")
            Plot(Axis.Dates(series.map { it.str("date") ?: "" }), listOf(Series("Selon ta VMA", Mark.AREA, Pt.c[1], series.map { it.num("time") }, { dur(it) })),
                { dur(it) }, height = 180, invert = true, steps = TIME_STEPS, refs = listOfNotNull(g?.num("target_s")?.let { Ref(it, "visé ${dur(it)}") }),
                tip = { i -> paceKm((series[i].num("time") ?: 0.0) / meters * 1000) })
        }
    }
    Carte("Temps possibles aujourd'hui") {
        Table(listOf("Distance", "Estimation", "Allure", "Ton meilleur"), d.list("predictions").map { x ->
            val r = x.objOrNull("real")
            listOf(x.str("distance") ?: "", dur(x.num("estimate")), paceKm(x.num("pace")), r?.let { (if (it.bool("approx")) "≤ " else "") + dur(it.num("time")) } ?: "—")
        }, bold = 1, weights = listOf(1.35f, 1f, 1f, 1.05f))
        Note("« Ton meilleur » est retrouvé dans tes sorties, pas forcément couru à fond.")
    }
    Carte("Mes allures", "calculées sur ton niveau") {
        d.list("paces").forEachIndexed { i, x ->
            Item(x.str("name") ?: "", x.str("hint"), i == 0, wrap = true, right = {
                Bold(if (x.num("slow") != null) "${pace(x.num("fast"))}–${pace(x.num("slow"))}" else pace(x.num("fast")))
            })
        }
    }
    Btn(if (more) "Masquer les analyses détaillées" else "Analyses détaillées", modifier = Modifier.fillMaxWidth()) { more = !more }
    if (!more) return
    val src = v.str("source")
    Carte("D'où vient la VMA", when (src) { "coros" -> "COROS"; "saisie" -> "ta valeur saisie"; else -> "tes séances les plus rapides" }) {
        val proofs = if (src == "allures") v.list("preuves").take(4) else emptyList()
        when (src) {
            "coros" -> Lead("La valeur vient de COROS (son VO₂max divisé par 3,5).")
            "saisie" -> Lead("La valeur vient de ce que tu as saisi.")
            else -> if (proofs.isEmpty()) Lead("Pas de séance rapide récente : la valeur vient ${if (src == "cardio") "de ta fréquence cardiaque" else "de ton allure au seuil"}.")
        }
        proofs.forEachIndexed { i, x ->
            Item(dayw(x.str("date")), if (x.str("kind") == "reps") "${x.int("n")} répétitions de ${num(x.num("meters"))} m à ${paceKm(x.num("pace"))}" else "effort continu à ${paceKm(x.num("pace"))}", i == 0, right = {
                Bold("${num((x.num("vma") ?: 0.0) * 3.6, 1)} km/h")
            })
        }
    }
    Carte("D'où vient le temps estimé") {
        val ms = d.obj("methods")
        ms.keys().asSequence().toList().forEachIndexed { i, k -> Item(k, first = i == 0, right = { Bold(dur(ms.optDouble(k))) }) }
        if (g != null && p != null) Lead("Le ${day(g.str("date"))}, au rythme actuel : ${dur(p.num("projected"))}, entre ${dur(p.num("low"))} et ${dur(p.num("high"))}.")
        val c = d.num("correction") ?: 0.0
        Note("Le temps retenu est celui du milieu." + if (c > 0.003) " Les calculs ajoutent ${num(c * 100, 1)} % car ton volume (${num(d.num("endurance"))} km par semaine) est court pour cette distance." else "")
    }
    val reps = d.list("reps")
    val cats = reps.groupBy { it.str("category") ?: "" }.filter { it.value.size >= 3 }.toList().sortedByDescending { it.second.size }
    if (cats.isNotEmpty()) {
        var cat by rememberSaveable { mutableStateOf(cats.first().first) }
        Carte("Allure des répétitions") {
            Chips { cats.forEach { (c, _) -> Chip(c, on = c == cat) { cat = c } } }
            val r = reps.filter { it.str("category") == cat }
            Plot(Axis.Dates(r.map { it.str("date") ?: "" }), listOf(
                Series("Moyenne", Mark.LINE, Pt.c[1], r.map { it.num("pace") }, { paceKm(it) }),
                Series("Plus rapide", Mark.DOTS, Pt.c[2], r.map { it.num("best") }, { paceKm(it) }),
            ), { pace(it) }, height = 210, invert = true, steps = PACE_STEPS, tip = { r[it].str("structure") })
        }
    }
    val eff = d.list("efficiency")
    if (eff.size > 3) Carte("Allure à ${num(d.num("ref_hr"))} bpm", "endurance") {
        val y = eff.map { it.num("pace") }
        Plot(Axis.Dates(eff.map { it.str("date") ?: "" }), listOf(Series("Séance", Mark.DOTS, Pt.c[5], y, { paceKm(it) }), Series("Tendance", Mark.LINE, Pt.c[1], trend(y), { paceKm(it) })),
            { pace(it) }, height = 210, invert = true, steps = PACE_STEPS)
        Note("À fréquence cardiaque égale, plus tu vas vite, plus ton moteur est efficace. La chaleur et la fatigue font remonter les points.")
    }
    val du = d.list("durability")
    if (du.size > 3) Carte("Dérive cardiaque en endurance", "sorties longues et footings longs") {
        val y = du.map { it.num("pct") }
        Plot(Axis.Dates(du.map { it.str("date") ?: "" }), listOf(Series("Séance", Mark.DOTS, Pt.c[5], y, { num(it, 1) + " %" }), Series("Tendance", Mark.LINE, Pt.c[1], trend(y, 9), { num(it, 1) + " %" })),
            { num(it) + " %" }, height = 210, refs = listOf(Ref(5.0, "repère 5 %")))
        Note("Sous 5 %, tu tiens l'allure sans que le cœur s'emballe. C'est le meilleur signe pour allonger les distances.")
    }
}
