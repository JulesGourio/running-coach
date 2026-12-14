package fr.julesgourio.coach.work

import android.content.Context
import androidx.glance.appwidget.updateAll
import fr.julesgourio.coach.engine.Engine
import fr.julesgourio.coach.engine.Reply
import fr.julesgourio.coach.widget.CoachWidget
import fr.julesgourio.coach.widget.WidgetData
import org.json.JSONObject

/** Reads the engine's `widget` answer and redraws the home screen widget. Does nothing when the call fails. */
object WidgetRefresh {
    suspend fun run(context: Context) {
        try {
            val data = (Engine.call("widget") as? Reply.Ok)?.data as? JSONObject ?: return
            WidgetData.save(context, data)
            CoachWidget().updateAll(context)
        } catch (e: Exception) {
            // The widget keeps its last values.
        }
    }
}
