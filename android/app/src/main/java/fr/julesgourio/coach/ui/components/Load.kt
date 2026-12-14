package fr.julesgourio.coach.ui.components

import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.runtime.staticCompositionLocalOf
import fr.julesgourio.coach.engine.Engine
import fr.julesgourio.coach.engine.Reply
import org.json.JSONObject

/** Bumped when something changed (sync, import, edit): every screen on show reads its data again. */
val LocalRefresh = staticCompositionLocalOf { 0 }

sealed interface Load {
    data object Loading : Load
    data class Done(val data: JSONObject) : Load
    data class Failed(val message: String) : Load
}

class LoadState(val load: Load, val reload: () -> Unit) {
    val data: JSONObject? get() = (load as? Load.Done)?.data
}

/**
 * The answer of `Engine.call(name, args)`, read again when the arguments or the athlete change and after any change.
 * The previous answer stays on screen meanwhile, except for another athlete.
 */
@Composable
fun rememberCall(name: String, vararg args: Pair<String, Any?>): LoadState {
    val refresh = LocalRefresh.current
    val who = Engine.athlete
    val key = args.joinToString { "${it.first}=${it.second}" }
    var reloads by remember { mutableStateOf(0) }
    var load by remember(name, who) { mutableStateOf<Load>(Load.Loading) }
    LaunchedEffect(name, who, key, refresh, reloads) {
        load = when (val r = Engine.call(name, *args)) {
            is Reply.Ok -> Load.Done(r.json)
            is Reply.Err -> if (load is Load.Done && reloads == 0) load else Load.Failed(r.message)
        }
    }
    return LoadState(load) { reloads++ }
}
