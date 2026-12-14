package fr.julesgourio.coach.ui.screens

import android.Manifest
import android.os.Build
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.layout.*
import androidx.compose.material3.Switch
import androidx.compose.material3.SwitchDefaults
import androidx.compose.material3.Text
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import fr.julesgourio.coach.engine.Engine
import fr.julesgourio.coach.engine.Files
import fr.julesgourio.coach.ui.Routes
import fr.julesgourio.coach.ui.components.*
import fr.julesgourio.coach.ui.theme.Look
import fr.julesgourio.coach.ui.theme.Pt
import org.json.JSONArray
import org.json.JSONObject
import java.io.File
import kotlin.math.roundToInt

/** The athlete, the data (COROS, files, a copy from the PC), the phone (notifications, look). */
@Composable
fun SettingsScreen(back: () -> Unit) {
    val call = rememberCall("settings")
    val state = rememberCall("state").data
    val phone = rememberCall("phone")
    Page("Réglages", back) {
        Loaded(call) { d ->
            Data(d, state)
            Coros(d, state)
            phone.data?.let { Phone(it) }
            Tests(d)
            ProfileCard(d)
            Zones(d)
            Athletes(state)
            Carte("Affichage") {
                val ctx = LocalContext.current
                Seg(listOf("auto" to "Automatique", "light" to "Clair", "dark" to "Sombre"), Look.mode, fill = true) { Look.choose(ctx, it) }
            }
            Note("Tout reste sur ce téléphone : tes séances, ton plan et tes réglages. L'app ne parle qu'à COROS, quand tu l'as connecté.", align = androidx.compose.ui.text.style.TextAlign.Center)
        }
    }
}

@Composable
private fun Data(d: JSONObject, state: JSONObject?) {
    val act = actor
    val ctx = LocalContext.current
    val c = d.obj("counts")
    var busy by remember { mutableStateOf(false) }
    val pick = rememberLauncherForActivityResult(ActivityResultContracts.OpenMultipleDocuments()) { uris ->
        if (uris.isEmpty()) return@rememberLauncherForActivityResult
        val files = uris.mapNotNull { runCatching { Files.toCache(ctx, it, "seance.fit") }.getOrNull() }
        importAll(act, files) { busy = it }
    }
    val restore = rememberLauncherForActivityResult(ActivityResultContracts.OpenDocument()) { uri ->
        val f = uri?.let { runCatching { Files.toCache(ctx, it, "carnet.zip") }.getOrNull() } ?: return@rememberLauncherForActivityResult
        act.act("import_archive", args("path" to f.path), "Données importées.", onBusy = { busy = it })
    }
    val save = rememberLauncherForActivityResult(ActivityResultContracts.CreateDocument("application/zip")) { uri ->
        if (uri == null) return@rememberLauncherForActivityResult
        val f = File(ctx.cacheDir, "export-${System.nanoTime()}.zip")
        act.act("export_archive", args("path" to f.path), "Copie enregistrée.", onBusy = { busy = it }, onOk = {
            runCatching { Files.copyToUri(ctx, f, uri) }.onFailure { act.say("Copie impossible : ${it.message}", true) }
            f.delete()
        })
    }
    Carte("Mes séances") {
        Tiles(Tile("Activités", num(c.num("activities"))), Tile("Avec détail", num(c.num("detailed"))), Tile("Nuits", num(c.num("nights"))), columns = 3)
        Acts {
            Btn("Importer des fichiers", Kind.MAIN, busy = busy) { pick.launch(arrayOf("*/*")) }
        }
        Note("Fichiers .fit, .fit.gz ou .zip de n'importe quelle montre, y compris l'export complet de Garmin ou de Strava. Tu peux aussi partager un fichier vers l'app depuis une autre app.")
        Line()
        Bold("Copie complète")
        Note("Pour passer de l'ordinateur au téléphone : lance « coach export » sur le PC, puis importe le fichier ici. La copie remplace les données de cet appareil.")
        Acts {
            Btn("Importer une copie") { restore.launch(arrayOf("application/zip", "application/octet-stream")) }
            Btn("Enregistrer une copie") { save.launch("carnet-de-course.zip") }
        }
    }
}

private fun importAll(act: Actor, files: List<File>, busy: (Boolean) -> Unit) {
    if (files.isEmpty()) { act.say("Fichiers illisibles.", true); return }
    // one after the other: the engine reads one file at a time
    fun next(i: Int, n: Int, bad: List<String>) {
        if (i == files.size) {
            act.say(when {
                bad.isNotEmpty() -> "${plural(n, "séance")} ajoutée${if (n > 1) "s" else ""}. Non importé : ${bad.take(3).joinToString(" ; ")}"
                n > 0 -> "${plural(n, "séance")} ajoutée${if (n > 1) "s" else ""}."
                else -> "Ces séances étaient déjà là, ou ces fichiers n'en contiennent pas."
            }, bad.isNotEmpty())
            return
        }
        act.act("import_fit", args("path" to files[i].path), onBusy = busy, onError = { m -> next(i + 1, n, bad + "${files[i].name} : $m") }) { r ->
            val errs = r.optJSONArray("errors")?.let { a -> (0 until a.length()).map { a.optString(it) } }.orEmpty()
            next(i + 1, n + (r.optJSONArray("imported")?.length() ?: 0), bad + errs)
        }
    }
    next(0, 0, emptyList())
}

@Composable
private fun Coros(d: JSONObject, state: JSONObject?) {
    val co = d.obj("coros")
    val on = co.bool("connected")
    val sync = LocalSync.current
    val act = actor
    val n = nav
    var region by remember { mutableStateOf(co.str("region") ?: "eu") }
    val login = { act.ask("login_start", args("region" to region)) { r -> n.navigate(Routes.login(r.optString("url"), r.optString("back"))) } }
    var leave by remember { mutableStateOf(false) }
    Carte("COROS", if (on) "connecté" else "non connecté") {
        if (on) {
            Acts {
                Btn("Synchroniser", Kind.MAIN, busy = sync.running) { sync.start() }
                Btn("Reconnecter") { login() }
                Btn("Déconnecter", Kind.DANGER) { leave = true }
            }
            Note((state?.str("last_sync")?.let { "Dernière synchronisation : ${ago(it.take(10))}. " } ?: "") +
                "Elle se fait chaque matin et quand tu touches le bouton en haut des onglets. La première charge aussi toutes tes séances passées.")
            sync.lastError?.let { Text(it, color = Pt.down, fontSize = 13.sp) }
        } else {
            Note("Région du compte")
            Seg(listOf("eu" to "Europe", "us" to "Amérique et monde", "cn" to "Chine"), region, fill = true) { region = it }
            Acts { Btn("Connecter mon compte COROS", Kind.MAIN) { login() } }
            Note("La page de connexion de COROS s'ouvre dans l'app. Ton mot de passe ne passe jamais par l'app : elle reçoit seulement l'autorisation de lire tes séances et d'écrire ton plan.")
        }
    }
    if (leave) Confirm("Déconnecter COROS ?", "Tes séances restent sur le téléphone. La synchronisation s'arrête jusqu'à la prochaine connexion.", "Déconnecter", danger = true, onClose = { leave = false }) {
        act.act("logout", done = "Compte COROS déconnecté.")
    }
}

@Composable
private fun Phone(p: JSONObject) {
    val act = actor
    val ctx = LocalContext.current
    var want by remember { mutableStateOf<String?>(null) }
    val ask = rememberLauncherForActivityResult(ActivityResultContracts.RequestPermission()) { ok ->
        val k = want ?: return@rememberLauncherForActivityResult
        if (ok) act.act("set_notify", args("key" to k, "on" to true), "Notification activée.")
        else act.say("Android refuse les notifications à l'app : autorise-les dans les réglages du téléphone.", true)
        want = null
    }
    Carte("Notifications") {
        p.list("notify").forEach { x ->
            Row(verticalAlignment = Alignment.CenterVertically) {
                Text(x.str("label") ?: "", Modifier.weight(1f), color = Pt.ink, fontSize = 14.5.sp)
                Switch(x.bool("on"), { on ->
                    val k = x.str("key") ?: return@Switch
                    if (on && Build.VERSION.SDK_INT >= 33) { want = k; ask.launch(Manifest.permission.POST_NOTIFICATIONS) }
                    else act.act("set_notify", args("key" to k, "on" to on), if (on) "Notification activée." else "Notification désactivée.")
                }, colors = SwitchDefaults.colors(checkedTrackColor = Pt.accent))
            }
        }
        Acts { Btn("Essayer", small = true) { act.act("test_notification") { r -> if (!r.optBoolean("shown")) act.say("Android n'a pas affiché la notification : vérifie qu'elle est autorisée pour l'app.", true) } } }
    }
}

@Composable
private fun Tests(d: JSONObject) {
    val act = actor
    var adding by remember { mutableStateOf(false) }
    Carte("Tests de VMA", link = "Ajouter" to { adding = true }) {
        val tests = d.list("tests")
        if (tests.isEmpty()) Note("Un test de 6 minutes à fond donne des allures plus justes que l'estimation automatique.")
        tests.forEachIndexed { i, t ->
            Item("${num((t.num("vma") ?: 0.0) * 3.6, 1)} km/h", "${day(t.str("date"))} · ${t.str("detail") ?: ""}", i == 0, right = {
                Btn("Supprimer", small = true) { act.act("delete_test", args("day" to t.str("date")), "Test supprimé.") }
            })
        }
    }
    if (adding) TestSheet(d) { adding = false }
}

@Composable
private fun TestSheet(d: JSONObject, close: () -> Unit) {
    val act = actor
    val kinds = d.obj("test_kinds")
    var kind by remember { mutableStateOf("6min") }
    var on by remember { mutableStateOf(today()) }
    var dist by remember { mutableStateOf("") }
    var time by remember { mutableStateOf("") }
    var kmh by remember { mutableStateOf("") }
    var err by remember { mutableStateOf<String?>(null) }
    Sheet("Ajouter un test de VMA", close) {
        Chips { kinds.keys().forEach { k -> Chip(kinds.optString(k).substringBefore(" ("), on = kind == k) { kind = k } } }
        Note(kinds.optString(kind))
        if (kind == "manuel") Note("Une VMA de test progressif n'est jamais utilisée pour tes allures : elle surestime souvent ce qui se tient en fractionné. Elle sert de repère.")
        Note("Jour du test")
        DayPicker((0..20).map { addDays(today(), -it) }, on) { on = it }
        if (kind != "manuel") Field("Distance (m)", dist, number = true) { dist = it }
        if (kind == "effort") Field("Temps", time, hint = "par exemple 5:10") { time = it }
        if (kind == "manuel") Field("VMA (km/h)", kmh, number = true) { kmh = it }
        err?.let { Text(it, color = Pt.down, fontSize = 13.sp) }
        Acts {
            Btn("Enregistrer", Kind.MAIN) {
                try {
                    val a = args("kind" to kind, "day" to on, "distance_m" to if (kind != "manuel") typed(dist, "Distance") else null,
                        "time_s" to if (kind == "effort") secs(time, "Écris le temps comme 5:10.") else null, "kmh" to if (kind == "manuel") typed(kmh, "VMA") else null)
                    act.act("add_test", a, onError = { err = it }) { r -> act.say("Test enregistré : ${num(r.num("vma_kmh"), 1)} km/h."); close() }
                } catch (x: BadInput) { err = x.message }
            }
        }
    }
}

@Composable
private fun ProfileCard(d: JSONObject) {
    val act = actor
    val p = d.obj("profile")
    val v = d.obj("values")
    val src = d.obj("sources")
    var open by remember { mutableStateOf(false) }
    var name by remember(p) { mutableStateOf(p.str("name") ?: "") }
    var birth by remember(p) { mutableStateOf(p.int("birth_year")?.toString() ?: "") }
    var sex by remember(p) { mutableStateOf(p.str("sex") ?: "") }
    var hrMax by remember(p) { mutableStateOf(p.int("hr_max")?.toString() ?: "") }
    var hrRest by remember(p) { mutableStateOf(p.int("hr_rest")?.toString() ?: "") }
    var lthr by remember(p) { mutableStateOf(p.int("lthr")?.toString() ?: "") }
    var thr by remember(p) { mutableStateOf(p.num("threshold_pace")?.let { pace(it) } ?: "") }
    var refKm by remember(p) { mutableStateOf(plain((p.num("ref_distance_m") ?: 10000.0) / 1000)) }
    var longMin by remember(p) { mutableStateOf(p.int("long_run_min")?.toString() ?: "") }
    var easy by remember(p) { mutableStateOf(((p.num("easy_target") ?: 0.8) * 100).roundToInt().toString()) }
    var zm by remember(p) { mutableStateOf(p.str("zone_method") ?: "seuil") }
    var edges by remember(p) { mutableStateOf(p.optJSONArray("zone_edges")?.let { a -> (0 until a.length()).joinToString(", ") { num(a.optDouble(it)) } } ?: "") }
    var err by remember { mutableStateOf<String?>(null) }
    fun hint(k: String, fmt: (Double) -> String): String? = if (p.num(k) != null) "Saisi par toi." else v.num(k)?.let { "Vide : ${fmt(it)} (${src.str(k) ?: "calculé"})." }
    Carte("Profil", link = (if (open) "Fermer" else "Modifier") to { open = !open }) {
        if (!open) {
            Note("${p.str("name") ?: "Moi"} · FC max ${num(v.num("hr_max"))} · seuil ${paceKm(v.num("threshold_pace"))} · zones : ${d.obj("zone_methods").str(zm) ?: zm}")
            return@Carte
        }
        Field("Prénom", name) { name = it }
        Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
            Field("Année de naissance", birth, Modifier.weight(1f), number = true) { birth = it }
            Field("Distance de réf. (km)", refKm, Modifier.weight(1f), number = true, hint = "sans course en vue") { refKm = it }
        }
        Note("Sexe (sert uniquement au calcul de charge cardiaque)")
        Seg(listOf("" to "Non précisé", "F" to "Femme", "M" to "Homme", "X" to "Autre"), sex, fill = true) { sex = it }
        Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
            Field("FC max", hrMax, Modifier.weight(1f), number = true, hint = hint("hr_max") { "${num(it)} bpm" }) { hrMax = it }
            Field("FC de repos", hrRest, Modifier.weight(1f), number = true, hint = hint("hr_rest") { "${num(it)} bpm" }) { hrRest = it }
        }
        Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
            Field("FC au seuil", lthr, Modifier.weight(1f), number = true, hint = hint("lthr") { "${num(it)} bpm" }) { lthr = it }
            Field("Allure au seuil", thr, Modifier.weight(1f), hint = hint("threshold_pace") { paceKm(it) }) { thr = it }
        }
        Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
            Field("Sortie longue dès (min)", longMin, Modifier.weight(1f), number = true) { longMin = it }
            Field("Part facile visée (%)", easy, Modifier.weight(1f), number = true) { easy = it }
        }
        Note("Zones cardiaques calculées sur")
        val zms = d.obj("zone_methods")
        Chips { zms.keys().forEach { k -> Chip(zms.optString(k), on = zm == k) { zm = k } } }
        if (zm == "perso") Field("Limites des zones (4 valeurs en bpm)", edges, hint = "par exemple 135, 150, 165, 178") { edges = it }
        err?.let { Text(it, color = Pt.down, fontSize = 13.sp) }
        Acts {
            Btn("Enregistrer le profil", Kind.MAIN) {
                try {
                    val t = secs(thr, "Écris l'allure au seuil comme 4:40.")
                    val ch = args("name" to name, "sex" to sex.ifEmpty { null }, "birth_year" to typed(birth, "Année"), "hr_max" to typed(hrMax, "FC max"),
                        "hr_rest" to typed(hrRest, "FC de repos"), "lthr" to typed(lthr, "FC au seuil"), "threshold_pace" to t, "zone_method" to zm,
                        "zone_edges" to JSONArray(edges.split(Regex("[ ,;]+")).filter { it.isNotBlank() }.map { typed(it, "Limites des zones") }),
                        "long_run_min" to typed(longMin, "Sortie longue"), "easy_target" to (typed(easy, "Part facile") ?: 80.0) / 100,
                        "ref_distance_m" to (typed(refKm, "Distance de référence") ?: 10.0) * 1000)
                    act.act("save_profile", args("changes" to ch), "Profil enregistré, analyses recalculées.", onError = { err = it }) { open = false; err = null }
                } catch (x: BadInput) { err = x.message }
            }
        }
    }
}

@Composable
private fun Zones(d: JSONObject) {
    val zones = d.list("zones")
    if (zones.isEmpty()) return
    Carte("Mes zones", d.obj("zone_methods").str(d.obj("profile").str("zone_method") ?: "")) {
        Table(listOf("Zone", "FC", "Allure"), zones.map { z ->
            val hi = z.num("hr_hi") ?: 999.0
            val fast = z.num("fast")
            val slow = z.num("slow")
            listOf(z.str("name") ?: "", if (hi < 900) "${num(z.num("hr_lo"))}–${num(hi)}" else "> ${num(z.num("hr_lo"))}",
                when { fast != null && fast > 60 && slow != null -> "${pace(fast)}–${pace(slow)}"; fast != null && fast > 60 -> "> ${pace(fast)}"; else -> "< ${pace(slow)}" })
        }, weights = listOf(1.4f, 1f, 1.2f))
    }
}

@Composable
private fun Athletes(state: JSONObject?) {
    val act = actor
    var adding by remember { mutableStateOf(false) }
    var name by remember { mutableStateOf("") }
    Carte("Athlètes", link = "Ajouter" to { adding = true }) {
        state?.list("athletes").orEmpty().forEachIndexed { i, a ->
            Item(a.str("name") ?: "Moi", first = i == 0, right = {
                if (a.str("slug") == Engine.athlete) Pill("affiché", Tone.UP) else Btn("Afficher", small = true) { Engine.choose(a.str("slug") ?: Engine.MAIN) }
            })
        }
        Note("Chaque athlète a ses propres données, réglages et compte COROS. Toute personne qui utilise ce téléphone voit tous les profils.")
    }
    if (adding) Sheet("Nouvel athlète", { adding = false }) {
        Field("Prénom", name) { name = it }
        Acts {
            Btn("Créer", Kind.MAIN, enabled = name.isNotBlank()) {
                act.act("add_athlete", args("name" to name.trim())) { r -> adding = false; name = ""; Engine.choose(r.optString("slug")) }
            }
        }
    }
}
