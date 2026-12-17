package fr.julesgourio.coach

import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.material3.Surface
import androidx.compose.ui.Modifier
import androidx.compose.ui.test.hasClickAction
import androidx.compose.ui.test.hasText
import androidx.compose.ui.test.junit4.createComposeRule
import androidx.compose.ui.test.onFirst
import androidx.compose.ui.test.onRoot
import androidx.compose.ui.test.performClick
import androidx.compose.ui.test.performScrollTo
import androidx.navigation.NavHostController
import androidx.navigation.compose.rememberNavController
import com.github.takahirom.roborazzi.captureRoboImage
import fr.julesgourio.coach.engine.Engine
import fr.julesgourio.coach.engine.Reply
import fr.julesgourio.coach.ui.AppContent
import fr.julesgourio.coach.ui.Routes
import fr.julesgourio.coach.ui.components.SyncControl
import fr.julesgourio.coach.ui.theme.CoachTheme
import fr.julesgourio.coach.ui.theme.Pt
import org.json.JSONArray
import org.json.JSONObject
import org.junit.Assume.assumeTrue
import org.junit.Rule
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.ParameterizedRobolectricTestRunner
import org.robolectric.annotation.Config
import org.robolectric.annotation.GraphicsMode
import java.io.File

/**
 * Screen captures with the demo data, without the Python engine: every call is answered from the JSON written by
 * `scripts/ecrans_json.py` (folder in COACH_ECRANS); the PNG go to COACH_CAPTURES. Each case opens a screen, then
 * clicks what a person would click. Skipped when COACH_ECRANS is not set.
 */
@RunWith(ParameterizedRobolectricTestRunner::class)
@GraphicsMode(GraphicsMode.Mode.NATIVE)
@Config(sdk = [35], qualifiers = "w392dp-h2200dp-xxhdpi", application = android.app.Application::class)
class Ecrans(private val athlete: String, private val dark: Boolean) {
    companion object {
        @JvmStatic
        @ParameterizedRobolectricTestRunner.Parameters(name = "{0} sombre={1}")
        fun cases() = listOf(arrayOf<Any>("principal", false), arrayOf<Any>("principal", true), arrayOf<Any>("vide", false))
    }

    @get:Rule
    val compose = createComposeRule()

    private val source = System.getenv("COACH_ECRANS")?.let(::File)
    private val out = File(System.getenv("COACH_CAPTURES") ?: "build/captures")
    private val calls = mutableListOf<String>()

    private fun answers(): JSONObject = JSONObject(File(source, "$athlete.json").readText())

    /** The entry whose arguments are all in the call, else the first one; an unknown operation answers nothing. */
    private fun answer(all: JSONObject, name: String, args: JSONObject): Reply {
        calls += name
        val xs = all.optJSONArray(name) ?: return Reply.Ok(JSONObject())
        val entries = (0 until xs.length()).map { xs.getJSONObject(it) }
        val hit = entries.firstOrNull { e ->
            val a = e.getJSONObject("args")
            a.length() > 0 && a.keys().asSequence().all { k -> args.has(k) && args.opt(k).toString() == a.opt(k).toString() }
        } ?: entries.firstOrNull { it.getJSONObject("args").length() == 0 } ?: entries.first()
        val r = hit.getJSONObject("reply")
        return if (r.optBoolean("ok")) Reply.Ok(r.opt("data").takeUnless { it == JSONObject.NULL }) else Reply.Err(r.optString("erreur"))
    }

    private fun show(route: String, then: (NavHostController) -> Unit = {}): NavHostController {
        assumeTrue("COACH_ECRANS absent : pas de captures", File(source ?: File("-"), "$athlete.json").isFile)
        val all = answers()
        Engine.override = { name, args -> answer(all, name, args) }
        lateinit var nav: NavHostController
        compose.setContent {
            CoachTheme(dark = dark) {
                Surface(Modifier.fillMaxSize(), color = Pt.bg) {
                    nav = rememberNavController()
                    AppContent(nav, 0, SyncControl())
                }
            }
        }
        compose.waitForIdle()
        if (route != Routes.TODAY) compose.runOnIdle { nav.navigate(route) }
        compose.waitForIdle()
        then(nav)
        compose.waitForIdle()
        return nav
    }

    private fun shot(name: String) {
        out.mkdirs()
        compose.onRoot().captureRoboImage(File(out, "$athlete${if (dark) "-sombre" else ""}-$name.png").path)
    }

    private fun click(text: String) {
        compose.onAllNodes(hasText(text, substring = true) and hasClickAction()).onFirst().performScrollTo().performClick()
        compose.waitForIdle()
    }

    @Test fun aujourdhui() { show(Routes.TODAY); shot("1-aujourdhui") }

    @Test fun plan() { show(Routes.PLAN); shot("2-plan") }

    @Test fun objectif() { show(Routes.GOAL); shot("3-objectif") }

    @Test fun seances() { show(Routes.SESSIONS); shot("4-seances") }

    @Test fun progres() { show(Routes.PROGRESS); shot("5-progres") }

    @Test fun reglages() { show(Routes.SETTINGS); shot("6-reglages") }

    @Test fun seancesTypes() {
        show(Routes.LIBRARY); shot("7-seances-types")
        val first = answers().getJSONArray("library").getJSONObject(0).getJSONObject("reply").getJSONObject("data").getJSONArray("items").getJSONObject(0)
        click(first.getString("name")); shot("7b-seance-type")
    }

    @Test fun nouveauPlan() { show(Routes.NEW_PLAN); shot("8-nouveau-plan") }

    @Test fun uneSeance() {
        assumeTrue(File(source ?: File("-"), "$athlete.json").isFile)
        val rows = answers().optJSONArray("activity") ?: JSONArray()
        assumeTrue("pas de séance", rows.length() > 0)
        val id = rows.getJSONObject(0).getJSONObject("args").getString("label_id")
        show(Routes.activity(id)); shot("9-seance")
    }

    @Test fun nouvelObjectif() {
        show(Routes.GOAL)
        val hasGoal = answers().getJSONArray("goals").getJSONObject(0).getJSONObject("reply").optJSONObject("data")?.optJSONObject("goal") != null
        click(if (hasGoal) "Nouvel objectif" else "Choisir un objectif"); shot("3b-nouvel-objectif")
    }
}
