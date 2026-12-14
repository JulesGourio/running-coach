package fr.julesgourio.coach.work

import android.content.Context
import android.content.pm.ServiceInfo
import android.os.Build
import androidx.core.app.NotificationCompat
import androidx.work.CoroutineWorker
import androidx.work.ForegroundInfo
import androidx.work.WorkerParameters
import androidx.work.workDataOf
import fr.julesgourio.coach.R
import fr.julesgourio.coach.engine.Engine
import fr.julesgourio.coach.engine.Notifier
import fr.julesgourio.coach.engine.Reply
import org.json.JSONObject
import java.time.LocalTime

/** Reads COROS, analyses the new sessions and shows the notifications, for every athlete of the phone. */
class SyncWorker(context: Context, params: WorkerParameters) : CoroutineWorker(context, params) {

    override suspend fun doWork(): Result {
        try {
            setForeground(getForegroundInfo())
        } catch (e: Exception) {
            // Android may refuse a foreground job from the background: the sync still runs, with less time.
        }
        // The daily job drifts when the phone was off: past the morning it only syncs.
        val morning = inputData.getBoolean(KEY_MORNING, false) && LocalTime.now().hour in 4..11
        val reply = Engine.sync(morning)
        WidgetRefresh.run(applicationContext)
        return when (reply) {
            is Reply.Ok -> {
                val lines = (reply.data as? JSONObject)?.optJSONArray("lines")
                val text = (0 until (lines?.length() ?: 0)).joinToString("\n") { lines!!.optString(it) }
                Result.success(workDataOf(KEY_LINES to text.take(8000)))
            }
            // A new sign-in is the user's to do, and the button reports at once: only background network failures retry.
            is Reply.Err ->
                if (!reply.login && KEY_MORNING in inputData.keyValueMap && runAttemptCount < 2) Result.retry()
                else Result.failure(workDataOf(KEY_ERROR to reply.message.take(2000)))
        }
    }

    override suspend fun getForegroundInfo(): ForegroundInfo {
        val n = NotificationCompat.Builder(applicationContext, Notifier.SYNC)
            .setSmallIcon(R.drawable.ic_notification)
            .setContentTitle("Synchronisation")
            .setContentText("Lecture de COROS et analyse des séances…")
            .setOngoing(true)
            .setSilent(true)
            .build()
        return if (Build.VERSION.SDK_INT >= 29) {
            ForegroundInfo(NOTIFICATION_ID, n, ServiceInfo.FOREGROUND_SERVICE_TYPE_DATA_SYNC)
        } else {
            ForegroundInfo(NOTIFICATION_ID, n)
        }
    }

    companion object {
        const val KEY_MORNING = "matin"
        const val KEY_LINES = "lignes"
        const val KEY_ERROR = "erreur"
        private const val NOTIFICATION_ID = 7_30
    }
}
