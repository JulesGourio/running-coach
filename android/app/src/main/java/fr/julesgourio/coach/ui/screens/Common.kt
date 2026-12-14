package fr.julesgourio.coach.ui.screens

import android.annotation.SuppressLint
import android.graphics.Bitmap
import android.webkit.WebResourceError
import android.webkit.WebResourceRequest
import android.webkit.WebView
import android.webkit.WebViewClient
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.statusBarsPadding
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Close
import androidx.compose.material.icons.outlined.Settings
import androidx.compose.material.icons.outlined.Sync
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.SnackbarHostState
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.compose.ui.viewinterop.AndroidView
import androidx.navigation.NavHostController
import fr.julesgourio.coach.engine.Engine
import fr.julesgourio.coach.engine.Reply
import fr.julesgourio.coach.ui.Routes
import fr.julesgourio.coach.ui.components.LocalNav
import fr.julesgourio.coach.ui.components.LocalSync
import fr.julesgourio.coach.ui.components.Chip
import fr.julesgourio.coach.ui.components.actor
import fr.julesgourio.coach.ui.components.args
import fr.julesgourio.coach.ui.components.bool
import fr.julesgourio.coach.ui.components.list
import fr.julesgourio.coach.ui.components.rememberCall
import fr.julesgourio.coach.ui.components.str
import fr.julesgourio.coach.ui.theme.Pt
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.launch

val nav: NavHostController @Composable get() = LocalNav.current!!

/** Top right of each tab: the athlete (when there are several), the sync with COROS, the settings. */
@Composable
fun TopActions() {
    val state = rememberCall("state").data
    val sync = LocalSync.current
    val n = nav
    var menu by remember { mutableStateOf(false) }
    val people = state?.list("athletes").orEmpty()
    if (people.size > 1) Box {
        Chip((people.firstOrNull { it.str("slug") == Engine.athlete }?.str("name") ?: "Moi").take(14)) { menu = true }
        DropdownMenu(menu, { menu = false }) {
            people.forEach { a -> DropdownMenuItem({ Text(a.str("name") ?: "Moi") }, { menu = false; Engine.choose(a.str("slug") ?: Engine.MAIN) }) }
        }
    }
    if (state?.bool("coros") == true) IconButton(onClick = sync.start, enabled = !sync.running) {
        if (sync.running) CircularProgressIndicator(Modifier.padding(12.dp), color = Pt.mute, strokeWidth = 2.dp)
        else Icon(Icons.Outlined.Sync, "Synchroniser avec COROS", tint = Pt.ink)
    }
    IconButton(onClick = { n.navigate(Routes.SETTINGS) }) { Icon(Icons.Outlined.Settings, "Réglages", tint = Pt.ink) }
}

/** The COROS sign-in: its page opens in the app, the authorisation comes back to the engine, the password never. */
fun startLogin(scope: CoroutineScope, nav: NavHostController, snack: SnackbarHostState, region: String? = null) {
    scope.launch {
        when (val r = Engine.call("login_start", args("region" to region))) {
            is Reply.Ok -> nav.navigate(Routes.login(r.json.optString("url"), r.json.optString("back")))
            is Reply.Err -> snack.showSnackbar(r.message, withDismissAction = true)
        }
    }
}

/** The sign-in page. The redirect to [back] never loads: it goes to `login_finish`, then the page closes. */
@SuppressLint("SetJavaScriptEnabled")
@Composable
fun LoginScreen(url: String, back: String, close: () -> Unit) {
    val act = actor
    var loading by remember { mutableStateOf(true) }
    var finishing by remember { mutableStateOf(false) }
    val sync = LocalSync.current
    fun done(redirect: String) {
        if (finishing) return
        finishing = true
        act.act("login_finish", args("url" to redirect), "Compte COROS connecté : chargement de tes séances.", onError = { m -> close(); act.say(m, true) }) {
            close()
            sync.start()
        }
    }
    Column(Modifier.fillMaxSize().statusBarsPadding()) {
        androidx.compose.foundation.layout.Row(Modifier.fillMaxWidth().padding(4.dp), verticalAlignment = Alignment.CenterVertically) {
            IconButton(onClick = close) { Icon(Icons.Filled.Close, "Fermer", tint = Pt.ink) }
            Text("Connexion à COROS", fontSize = 17.sp, fontWeight = FontWeight.SemiBold, color = Pt.ink)
        }
        if (loading) LinearProgressIndicator(Modifier.fillMaxWidth(), color = Pt.accent, trackColor = Pt.chip)
        if (finishing) Box(Modifier.fillMaxSize(), contentAlignment = Alignment.Center) { CircularProgressIndicator(color = Pt.mute) }
        else AndroidView(
            modifier = Modifier.fillMaxSize(),
            factory = { ctx ->
                WebView(ctx).apply {
                    settings.javaScriptEnabled = true
                    settings.domStorageEnabled = true
                    webViewClient = object : WebViewClient() {
                        override fun shouldOverrideUrlLoading(view: WebView, request: WebResourceRequest): Boolean {
                            val u = request.url.toString()
                            if (u.startsWith(back)) { done(u); return true }
                            return false
                        }

                        override fun onPageStarted(view: WebView, u: String?, favicon: Bitmap?) {
                            loading = true
                            if (u != null && u.startsWith(back)) { view.stopLoading(); done(u) }
                        }

                        override fun onPageFinished(view: WebView, u: String?) { loading = false }

                        override fun onReceivedError(view: WebView, request: WebResourceRequest, error: WebResourceError) {
                            if (request.isForMainFrame && request.url.toString().startsWith(back)) done(request.url.toString())
                        }
                    }
                    loadUrl(url)
                }
            },
        )
    }
}
