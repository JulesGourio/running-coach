package fr.julesgourio.coach.engine

import org.json.JSONObject

/** What every Python bridge function returns: `{"ok": true, "data": …}` or `{"ok": false, "erreur": "…", "login": …}`. */
sealed interface Reply {
    data class Ok(val data: Any?) : Reply

    /** [login]: the COROS sign-in has expired and must be done again. */
    data class Err(val message: String, val login: Boolean = false) : Reply

    /** The data as an object (empty when the operation returns nothing). */
    val json: JSONObject get() = (this as? Ok)?.data as? JSONObject ?: JSONObject()

    companion object {
        fun parse(raw: String): Reply = try {
            val o = JSONObject(raw)
            if (o.optBoolean("ok")) Ok(o.opt("data").takeUnless { it == JSONObject.NULL })
            else Err(o.optString("erreur").ifBlank { "Erreur inconnue." }, o.optBoolean("login"))
        } catch (e: Exception) {
            Err("Réponse illisible : ${e.message}")
        }
    }
}
