package fr.julesgourio.coach.ui

import android.net.Uri

/** Every destination of the app: the five tabs of the web app, then the screens opened from them. */
object Routes {
    const val TODAY = "aujourdhui"
    const val PLAN = "plan"
    const val GOAL = "objectif"
    const val SESSIONS = "seances"
    const val PROGRESS = "progres"

    const val LIBRARY = "seances-types"
    const val NEW_PLAN = "nouveau-plan"
    const val ACTIVITY = "seance/{id}"
    const val SETTINGS = "reglages"
    const val LOGIN = "connexion?url={url}&back={back}"

    fun activity(id: String) = "seance/" + Uri.encode(id)
    fun login(url: String, back: String) = "connexion?url=" + Uri.encode(url) + "&back=" + Uri.encode(back)
}
