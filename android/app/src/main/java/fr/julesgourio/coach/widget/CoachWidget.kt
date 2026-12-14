package fr.julesgourio.coach.widget

import android.content.Context
import android.content.Intent
import androidx.compose.runtime.Composable
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.glance.GlanceId
import androidx.glance.GlanceModifier
import androidx.glance.action.clickable
import androidx.glance.appwidget.GlanceAppWidget
import androidx.glance.appwidget.GlanceAppWidgetReceiver
import androidx.glance.appwidget.action.actionStartActivity
import androidx.glance.appwidget.cornerRadius
import androidx.glance.appwidget.provideContent
import androidx.glance.background
import androidx.glance.layout.Alignment
import androidx.glance.layout.Column
import androidx.glance.layout.Row
import androidx.glance.layout.Spacer
import androidx.glance.layout.fillMaxSize
import androidx.glance.layout.fillMaxWidth
import androidx.glance.layout.padding
import androidx.glance.layout.width
import androidx.glance.text.FontWeight
import androidx.glance.text.Text
import androidx.glance.text.TextStyle
import androidx.glance.unit.ColorProvider
import fr.julesgourio.coach.ui.MainActivity
import fr.julesgourio.coach.ui.components.bool
import fr.julesgourio.coach.ui.components.day
import fr.julesgourio.coach.ui.components.int
import fr.julesgourio.coach.ui.components.km
import fr.julesgourio.coach.ui.components.num
import fr.julesgourio.coach.ui.components.objOrNull
import fr.julesgourio.coach.ui.components.str
import org.json.JSONObject
import java.time.LocalDate

/** The last `widget` answer of the engine, so drawing never waits for Python. */
internal object WidgetData {
    private const val PREFS = "widget_coach"

    fun save(context: Context, data: JSONObject) =
        context.getSharedPreferences(PREFS, Context.MODE_PRIVATE).edit().putString("data", data.toString()).apply()

    fun read(context: Context): JSONObject? = try {
        context.getSharedPreferences(PREFS, Context.MODE_PRIVATE).getString("data", null)?.let(::JSONObject)
    } catch (e: Exception) {
        null
    }
}

class CoachWidget : GlanceAppWidget() {
    override suspend fun provideGlance(context: Context, id: GlanceId) {
        val data = WidgetData.read(context)
        provideContent {
            Column(
                modifier = GlanceModifier.fillMaxSize().background(Color(0xFF0E1320)).cornerRadius(22.dp)
                    .padding(horizontal = 14.dp, vertical = 10.dp)
                    .clickable(actionStartActivity(Intent(context, MainActivity::class.java))),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                if (data == null) {
                    Line("Carnet de course", Color.White, 15, true)
                    Line("Ouvre l'app pour commencer", SUB, 12)
                } else Content(data)
            }
        }
    }

    @Composable
    private fun Content(d: JSONObject) {
        // Yesterday's answer says nothing about today: only the week and the goal would still be right.
        val fresh = d.str("date") == LocalDate.now().toString()
        val next = d.objOrNull("next")
        val title = when {
            !fresh -> "Ouvre l'app pour la séance du jour"
            d.str("done") != null -> "Fait : " + d.str("done")
            d.str("today") != null -> d.str("today")!!
            d.bool("rest") -> "Repos"
            else -> "Aucune séance prévue"
        }
        Row(GlanceModifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
            val score = d.int("score").takeIf { fresh }
            if (score != null) {
                val tone = when (d.str("level")) {
                    "vert" -> Color(0xFF4ADE9A)
                    "orange" -> Color(0xFFFFC56B)
                    "rouge" -> Color(0xFFFF8D83)
                    else -> Color.White
                }
                Line("$score", tone, 28, true)
                Spacer(GlanceModifier.width(12.dp))
            }
            Column(GlanceModifier.defaultWeight()) {
                Line(title, Color.White, 14, true)
                val planned = d.num("planned_km")?.takeIf { it > 0 }
                Line(
                    listOfNotNull(
                        "Semaine : " + (if (planned != null) "${km(d.num("done_km"), 0)} sur ${km(planned, 0)}" else km(d.num("done_km"), 0)),
                        d.objOrNull("goal")?.int("days")?.takeIf { fresh && it >= 0 }?.let { "J-$it" },
                    ).joinToString(" · "),
                    SUB, 12,
                )
                if (next != null && (d.bool("rest") || d.str("done") != null)) Line("${day(next.str("date"))} : ${next.str("name")}", SUB, 12)
            }
        }
    }

    @Composable
    private fun Line(text: String, color: Color, size: Int, bold: Boolean = false) =
        Text(text, maxLines = 1, style = TextStyle(color = ColorProvider(color), fontSize = size.sp, fontWeight = if (bold) FontWeight.Bold else FontWeight.Normal))

    private companion object {
        val SUB = Color(0xFF9CA5B8)
    }
}

class CoachWidgetReceiver : GlanceAppWidgetReceiver() {
    override val glanceAppWidget: GlanceAppWidget = CoachWidget()
}
