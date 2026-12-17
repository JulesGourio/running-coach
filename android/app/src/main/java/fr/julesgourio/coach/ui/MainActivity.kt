package fr.julesgourio.coach.ui

import android.Manifest
import android.content.Intent
import android.net.Uri
import android.os.Build
import android.os.Bundle
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.statusBarsPadding
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.outlined.List
import androidx.compose.material.icons.automirrored.outlined.TrendingUp
import androidx.compose.material.icons.outlined.CalendarMonth
import androidx.compose.material.icons.outlined.Flag
import androidx.compose.material.icons.outlined.Home
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.NavigationBar
import androidx.compose.material3.NavigationBarItem
import androidx.compose.material3.NavigationBarItemDefaults
import androidx.compose.material3.Scaffold
import androidx.compose.material3.SnackbarHost
import androidx.compose.material3.SnackbarHostState
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.core.content.ContextCompat
import androidx.fragment.app.FragmentActivity
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import androidx.navigation.NavGraph.Companion.findStartDestination
import androidx.navigation.NavHostController
import androidx.navigation.NavType
import androidx.navigation.compose.NavHost
import androidx.navigation.compose.composable
import androidx.navigation.compose.rememberNavController
import androidx.navigation.navArgument
import androidx.work.WorkInfo
import androidx.work.WorkManager
import fr.julesgourio.coach.engine.Engine
import fr.julesgourio.coach.engine.Files
import fr.julesgourio.coach.engine.Reply
import fr.julesgourio.coach.ui.components.Actor
import fr.julesgourio.coach.ui.components.LocalActor
import fr.julesgourio.coach.ui.components.LocalNav
import fr.julesgourio.coach.ui.components.LocalRefresh
import fr.julesgourio.coach.ui.components.LocalSync
import fr.julesgourio.coach.ui.components.SyncControl
import fr.julesgourio.coach.ui.screens.ActivityScreen
import fr.julesgourio.coach.ui.screens.GeneratorScreen
import fr.julesgourio.coach.ui.screens.GoalScreen
import fr.julesgourio.coach.ui.screens.LibraryScreen
import fr.julesgourio.coach.ui.screens.LoginScreen
import fr.julesgourio.coach.ui.screens.PlanScreen
import fr.julesgourio.coach.ui.screens.ProgressScreen
import fr.julesgourio.coach.ui.screens.SessionsScreen
import fr.julesgourio.coach.ui.screens.SettingsScreen
import fr.julesgourio.coach.ui.screens.TodayScreen
import fr.julesgourio.coach.ui.screens.startLogin
import fr.julesgourio.coach.ui.theme.CoachTheme
import fr.julesgourio.coach.ui.theme.Look
import fr.julesgourio.coach.ui.theme.Pt
import fr.julesgourio.coach.work.Scheduler
import fr.julesgourio.coach.work.SyncWorker
import kotlinx.coroutines.launch

/** FragmentActivity: the file pickers of Settings need one. Health data has no lock of its own: the phone's is enough. */
class MainActivity : FragmentActivity() {
    /** A file shared to the app (« Partager » from the watch's app, or opened from Files): imported once shown. */
    private var shared by mutableStateOf<List<Uri>>(emptyList())

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        enableEdgeToEdge()
        Look.load(this)
        shared = uris(intent)
        setContent {
            CoachTheme {
                Surface(Modifier.fillMaxSize(), color = Pt.bg) {
                    App(shared) { shared = emptyList() }
                }
            }
        }
    }

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        shared = uris(intent)
    }

    @Suppress("DEPRECATION")
    private fun uris(i: Intent?): List<Uri> = when (i?.action) {
        Intent.ACTION_SEND -> listOfNotNull(i.getParcelableExtra(Intent.EXTRA_STREAM))
        Intent.ACTION_SEND_MULTIPLE -> i.getParcelableArrayListExtra<Uri>(Intent.EXTRA_STREAM).orEmpty()
        Intent.ACTION_VIEW -> listOfNotNull(i.data)
        else -> emptyList()
    }
}

private data class Tab(val route: String, val label: String, val icon: ImageVector)

private val TABS = listOf(
    Tab(Routes.TODAY, "Aujourd'hui", Icons.Outlined.Home),
    Tab(Routes.PLAN, "Plan", Icons.Outlined.CalendarMonth),
    Tab(Routes.GOAL, "Objectif", Icons.Outlined.Flag),
    Tab(Routes.SESSIONS, "Séances", Icons.AutoMirrored.Outlined.List),
    Tab(Routes.PROGRESS, "Progrès", Icons.AutoMirrored.Outlined.TrendingUp),
)

@Composable
private fun App(shared: List<Uri>, onShared: () -> Unit) {
    val context = LocalContext.current
    val nav = rememberNavController()

    val askNotifications = rememberLauncherForActivityResult(ActivityResultContracts.RequestPermission()) {}
    LaunchedEffect(Unit) {
        if (Build.VERSION.SDK_INT >= 33 &&
            ContextCompat.checkSelfPermission(context, Manifest.permission.POST_NOTIFICATIONS) != android.content.pm.PackageManager.PERMISSION_GRANTED
        ) askNotifications.launch(Manifest.permission.POST_NOTIFICATIONS)
    }

    // Sync: the button's one-off job and the background ones; every screen reads its data again when one finishes.
    val wm = remember { WorkManager.getInstance(context) }
    val now by wm.getWorkInfosForUniqueWorkFlow(Scheduler.NOW).collectAsStateWithLifecycle(emptyList())
    val daily by wm.getWorkInfosForUniqueWorkFlow(Scheduler.DAILY).collectAsStateWithLifecycle(emptyList())
    val day by wm.getWorkInfosForUniqueWorkFlow(Scheduler.DAY).collectAsStateWithLifecycle(emptyList())
    val running = (now + daily + day).any { it.state == WorkInfo.State.RUNNING }
    val last = now.firstOrNull { it.state.isFinished }
    var refresh by remember { mutableIntStateOf(0) }
    var wasRunning by remember { mutableStateOf(false) }
    LaunchedEffect(running) {
        if (wasRunning && !running) refresh++
        wasRunning = running
    }
    val sync = SyncControl(running, last?.outputData?.getString(SyncWorker.KEY_LINES), last?.outputData?.getString(SyncWorker.KEY_ERROR)) {
        Scheduler.syncNow(context)
    }
    AppContent(nav, refresh, sync, { refresh++ }, shared, onShared)
}

/** Tabs and screens, without WorkManager or permissions: what the screen captures render (`app/src/test`). */
@Composable
internal fun AppContent(
    nav: NavHostController, refresh: Int, sync: SyncControl, changed: () -> Unit = {}, shared: List<Uri> = emptyList(), onShared: () -> Unit = {},
) {
    val snack = remember { SnackbarHostState() }
    val scope = rememberCoroutineScope()
    val context = LocalContext.current
    val actor = remember(snack) { Actor(scope, snack, changed) { startLogin(scope, nav, snack) } }
    LaunchedEffect(shared) {
        if (shared.isEmpty()) return@LaunchedEffect
        val files = shared.mapNotNull { runCatching { Files.toCache(context, it, "seance.fit") }.getOrNull() }
        onShared()
        scope.launch {
            snack.showSnackbar("Import de ${files.size} fichier${if (files.size > 1) "s" else ""}…")
        }
        var n = 0
        for (f in files) {
            val r = Engine.call("import_fit", "path" to f.absolutePath)
            if (r is Reply.Ok) n += r.json.optJSONArray("imported")?.length() ?: 0 else if (r is Reply.Err) snack.showSnackbar(r.message, withDismissAction = true)
            f.delete()
        }
        changed()
        snack.showSnackbar(if (n > 0) "$n séance${if (n > 1) "s" else ""} importée${if (n > 1) "s" else ""} et analysée${if (n > 1) "s" else ""}." else "Aucune nouvelle séance dans ce fichier.")
    }
    CompositionLocalProvider(LocalRefresh provides refresh, LocalSync provides sync, LocalNav provides nav, LocalActor provides actor) {
        Scaffold(bottomBar = { BottomBar(nav) }, snackbarHost = { SnackbarHost(snack) }, containerColor = Pt.bg) { padding ->
            // the status bar stays clear: content scrolls under it otherwise
            Column(Modifier.fillMaxSize().padding(bottom = padding.calculateBottomPadding()).statusBarsPadding()) {
                if (sync.running) LinearProgressIndicator(Modifier.fillMaxWidth(), color = Pt.accent, trackColor = Pt.chip)
                Graph(nav, Modifier.weight(1f))
            }
        }
    }
}

@Composable
private fun BottomBar(nav: NavHostController) {
    // the tab a screen such as Settings or an activity was opened from stays lit, and touching a tab already in the stack goes back to it:
    // navigating to it would restore the saved stack, the open screen included
    val stack by nav.currentBackStack.collectAsStateWithLifecycle()
    val current = stack.lastOrNull { e -> TABS.any { it.route == e.destination.route } }?.destination?.route
    Column {
        HorizontalDivider(color = Pt.line)
        NavigationBar(containerColor = Pt.card, tonalElevation = 0.dp) {
            TABS.forEach { tab ->
                val selected = tab.route == current
                NavigationBarItem(
                    selected = selected,
                    onClick = {
                        if (stack.any { it.destination.route == tab.route }) {
                            nav.popBackStack(tab.route, inclusive = false)
                            return@NavigationBarItem
                        }
                        nav.navigate(tab.route) {
                            popUpTo(nav.graph.findStartDestination().id) { saveState = true }
                            launchSingleTop = true
                            restoreState = true
                        }
                    },
                    icon = { Icon(tab.icon, contentDescription = null) },
                    label = { Text(tab.label, maxLines = 1, fontSize = 11.sp, fontWeight = if (selected) FontWeight.SemiBold else FontWeight.Medium) },
                    colors = NavigationBarItemDefaults.colors(
                        selectedIconColor = Pt.ink, selectedTextColor = Pt.ink, indicatorColor = Color.Transparent,
                        unselectedIconColor = Pt.mute, unselectedTextColor = Pt.mute,
                    ),
                )
            }
        }
    }
}

@Composable
private fun Graph(nav: NavHostController, modifier: Modifier) {
    val back: () -> Unit = { nav.popBackStack() }
    NavHost(nav, startDestination = Routes.TODAY, modifier = modifier) {
        composable(Routes.TODAY) { TodayScreen() }
        composable(Routes.PLAN) { PlanScreen() }
        composable(Routes.GOAL) { GoalScreen() }
        composable(Routes.SESSIONS) { SessionsScreen() }
        composable(Routes.PROGRESS) { ProgressScreen() }
        composable(Routes.LIBRARY) { LibraryScreen(back) }
        composable(Routes.NEW_PLAN) { GeneratorScreen(back) }
        composable(Routes.SETTINGS) { SettingsScreen(back) }
        composable(Routes.ACTIVITY, arguments = listOf(navArgument("id") { type = NavType.StringType })) {
            ActivityScreen(it.arguments?.getString("id").orEmpty(), back)
        }
        composable(Routes.LOGIN, arguments = listOf(navArgument("url") { type = NavType.StringType }, navArgument("back") { type = NavType.StringType })) {
            LoginScreen(it.arguments?.getString("url").orEmpty(), it.arguments?.getString("back").orEmpty(), back)
        }
    }
}
