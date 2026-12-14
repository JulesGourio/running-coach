package fr.julesgourio.coach.engine

import android.annotation.SuppressLint
import android.content.Context
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import com.chaquo.python.PyObject
import com.chaquo.python.Python
import com.chaquo.python.android.AndroidPlatform
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import kotlinx.coroutines.withContext
import org.json.JSONObject
import java.io.File

/**
 * The Python engine (`coach.mobile`), started once per process on first use.
 * Every call runs off the main thread and comes back as a [Reply].
 */
@SuppressLint("StaticFieldLeak") // the application context lives as long as the process
object Engine {
    const val MAIN = "principal"

    private lateinit var context: Context
    private val startLock = Mutex()

    @Volatile
    private var module: PyObject? = null

    /** The athlete on screen; kept between launches. Sync and notifications always cover everyone. */
    var athlete by mutableStateOf(MAIN)
        private set

    fun attach(context: Context) {
        this.context = context.applicationContext
        athlete = prefs().getString("athlete", MAIN) ?: MAIN
    }

    fun choose(slug: String) {
        athlete = slug
        if (::context.isInitialized) prefs().edit().putString("athlete", slug).apply()
    }

    private fun prefs() = context.getSharedPreferences("coach", Context.MODE_PRIVATE)

    val dataDir: File get() = File(context.filesDir, "data")

    private suspend fun mobile(): PyObject = module ?: startLock.withLock {
        module ?: run {
            if (!Python.isStarted()) Python.start(AndroidPlatform(context))
            val m = Python.getInstance().getModule("coach.mobile")
            val reply = Reply.parse(
                m.callAttr("init", dataDir.absolutePath, SecretStore(context), Notifier(context)).toString(),
            )
            if (reply is Reply.Err) throw IllegalStateException("Démarrage impossible : ${reply.message}")
            m.also { module = it }
        }
    }

    private suspend fun invoke(function: String, vararg args: Any?): Reply = withContext(Dispatchers.IO) {
        try {
            Reply.parse(mobile().callAttr(function, *args).toString())
        } catch (e: Throwable) {
            Reply.Err(e.message ?: e.toString())
        }
    }

    /**
     * Replaces the Python engine for screen captures (`app/src/test`): answers come from JSON files written by
     * `scripts/ecrans_json.py` instead of the engine. Always null in the real app.
     */
    @Volatile
    var override: (suspend (name: String, args: JSONObject) -> Reply)? = null

    /** An operation of `coach.mobile`, by name, for the athlete on screen. */
    suspend fun call(name: String, vararg args: Pair<String, Any?>): Reply = call(name, args(*args))

    suspend fun call(name: String, args: JSONObject): Reply =
        override?.invoke(name, args) ?: invoke("call", name, args.toString(), athlete)

    /** `args("days" to 30)`: keyword arguments for [call]. */
    fun args(vararg pairs: Pair<String, Any?>): JSONObject =
        JSONObject().apply { pairs.forEach { (k, v) -> put(k, v ?: JSONObject.NULL) } }

    suspend fun sync(morning: Boolean = false): Reply = invoke("sync", morning)
}
