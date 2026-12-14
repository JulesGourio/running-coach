package fr.julesgourio.coach.ui.components

import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ColumnScope
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.statusBarsPadding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.ArrowBack
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.ModalBottomSheet
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.OutlinedTextFieldDefaults
import androidx.compose.material3.SnackbarHostState
import androidx.compose.material3.SnackbarResult
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.rememberModalBottomSheetState
import androidx.compose.runtime.Composable
import androidx.compose.runtime.staticCompositionLocalOf
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.navigation.NavHostController
import fr.julesgourio.coach.engine.Engine
import fr.julesgourio.coach.engine.Reply
import fr.julesgourio.coach.ui.theme.Pt
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.launch
import org.json.JSONObject

// The frame shared by every screen: navigation, messages, actions on the engine, sheets and forms.

/** The sync button's state; [start] asks WorkManager for a sync now. */
class SyncControl(val running: Boolean = false, val lastLines: String? = null, val lastError: String? = null, val start: () -> Unit = {})

val LocalSync = staticCompositionLocalOf { SyncControl() }
val LocalNav = staticCompositionLocalOf<NavHostController?> { null }

/**
 * What a button does to the data: one operation of the engine, then a message that says what just happened, and every
 * screen reads its data again. [undo]: a second operation offered in the message (« Annuler »).
 */
class Actor(
    private val scope: CoroutineScope, private val snack: SnackbarHostState, private val changed: () -> Unit, private val login: () -> Unit,
) {
    fun say(text: String, error: Boolean = false) {
        scope.launch { snack.currentSnackbarData?.dismiss(); snack.showSnackbar(text, withDismissAction = error) }
    }

    fun act(
        name: String, args: JSONObject = JSONObject(), done: String? = null, undo: Pair<String, JSONObject>? = null,
        onBusy: (Boolean) -> Unit = {}, onError: ((String) -> Unit)? = null, onOk: (JSONObject) -> Unit = {},
    ) {
        scope.launch {
            onBusy(true)
            val r = Engine.call(name, args)
            onBusy(false)
            when (r) {
                is Reply.Ok -> {
                    onOk(r.json)
                    changed()
                    if (done != null) {
                        snack.currentSnackbarData?.dismiss()
                        val res = snack.showSnackbar(done, actionLabel = if (undo != null) "Annuler" else null, withDismissAction = undo == null)
                        if (res == SnackbarResult.ActionPerformed && undo != null) {
                            val back = Engine.call(undo.first, undo.second)
                            changed()
                            say(if (back is Reply.Err) back.message else "Annulé.", back is Reply.Err)
                        }
                    }
                }
                is Reply.Err -> if (r.login) login() else onError?.invoke(r.message) ?: say(r.message, true)
            }
        }
    }

    /**
     * A change of the plan kept: a plan followed in the app changes at once and the message offers to undo it; a COROS
     * plan keeps it waiting until the athlete sends it.
     */
    fun plan(name: String, args: JSONObject, text: String, onBusy: (Boolean) -> Unit = {}, onOk: () -> Unit = {}) {
        args.put("keep", true)
        scope.launch {
            onBusy(true)
            val r = Engine.call(name, args)
            onBusy(false)
            if (r is Reply.Err) { if (r.login) login() else say(r.message, true); return@launch }
            val d = r.json
            onOk()
            changed()
            snack.currentSnackbarData?.dismiss()
            when {
                d.optInt("applied") > 0 -> {
                    if (snack.showSnackbar(text, actionLabel = "Annuler") == SnackbarResult.ActionPerformed) {
                        val back = Engine.call("plan_undo")
                        changed()
                        say(if (back is Reply.Err) back.message else "Changement annulé.", back is Reply.Err)
                    }
                }
                d.optInt("pending") > 0 -> snack.showSnackbar("$text À envoyer à COROS quand tu as fini.", withDismissAction = true)
                else -> snack.showSnackbar("Rien n'a changé.")
            }
        }
    }

    /** An answer without any change (a preview). */
    fun ask(name: String, args: JSONObject = JSONObject(), onError: (String) -> Unit = { say(it, true) }, onOk: (JSONObject) -> Unit) {
        scope.launch {
            when (val r = Engine.call(name, args)) {
                is Reply.Ok -> onOk(r.json)
                is Reply.Err -> if (r.login) login() else onError(r.message)
            }
        }
    }
}

val LocalActor = staticCompositionLocalOf<Actor?> { null }

val actor: Actor @Composable get() = LocalActor.current!!

fun args(vararg pairs: Pair<String, Any?>): JSONObject = Engine.args(*pairs)

// ---- pages ------------------------------------------------------------------------------------------------

/** A screen: its title, buttons on the right, then cards one under the other. [back]: a detail screen. */
@Composable
fun Page(title: String, back: (() -> Unit)? = null, right: @Composable () -> Unit = {}, content: @Composable ColumnScope.() -> Unit) {
    Column(Modifier.fillMaxSize().background(Pt.bg).verticalScroll(rememberScrollState())) {
        Row(Modifier.fillMaxWidth().statusBarsPadding().padding(start = if (back != null) 4.dp else 16.dp, end = 8.dp, top = 8.dp, bottom = 4.dp),
            verticalAlignment = Alignment.CenterVertically) {
            if (back != null) IconButton(onClick = back) { Icon(Icons.AutoMirrored.Filled.ArrowBack, "Retour", tint = Pt.ink) }
            Text(title, Modifier.weight(1f), fontSize = if (back != null) 20.sp else 26.sp, fontWeight = FontWeight.Bold, color = Pt.ink, maxLines = 2)
            right()
        }
        Column(Modifier.fillMaxWidth().padding(horizontal = 16.dp).padding(bottom = 24.dp), verticalArrangement = Arrangement.spacedBy(12.dp), content = content)
    }
}

/** What a screen shows while its data loads, or why it could not. */
@Composable
fun Loaded(state: LoadState, content: @Composable (JSONObject) -> Unit) {
    when (val l = state.load) {
        is Load.Loading -> Box(Modifier.fillMaxWidth().height(240.dp), contentAlignment = Alignment.Center) { CircularProgressIndicator(color = Pt.mute) }
        is Load.Failed -> Carte {
            Bold("Cet écran n'a pas pu s'afficher")
            Lead(l.message)
            Btn("Réessayer", Kind.MAIN) { state.reload() }
        }
        is Load.Done -> content(l.data)
    }
}

/** A card that says there is nothing yet, and what to do. */
@Composable
fun Empty(title: String, text: String, content: @Composable () -> Unit = {}) {
    Carte {
        Text(title, fontSize = 18.sp, fontWeight = FontWeight.Bold, color = Pt.ink)
        Lead(text)
        Acts { content() }
    }
}

// ---- sheets and dialogs -----------------------------------------------------------------------------------

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun Sheet(title: String, onClose: () -> Unit, content: @Composable ColumnScope.() -> Unit) {
    ModalBottomSheet(onDismissRequest = onClose, sheetState = rememberModalBottomSheetState(skipPartiallyExpanded = true), containerColor = Pt.card) {
        Column(
            Modifier.fillMaxWidth().verticalScroll(rememberScrollState()).padding(horizontal = 18.dp).padding(bottom = 24.dp).navigationBarsPadding(),
            verticalArrangement = Arrangement.spacedBy(14.dp),
        ) {
            Text(title, fontSize = 19.sp, fontWeight = FontWeight.Bold, color = Pt.ink)
            content()
        }
    }
}

/** An explanation, behind a « ? ». */
@Composable
fun Info(title: String, text: String, onClose: () -> Unit) {
    AlertDialog(
        onDismissRequest = onClose, containerColor = Pt.card,
        title = { Text(title, fontWeight = FontWeight.SemiBold, color = Pt.ink) },
        text = { Lead(text) },
        confirmButton = { TextButton(onClick = onClose) { Text("OK", color = Pt.link) } },
    )
}

@Composable
fun Confirm(title: String, text: String, yes: String, danger: Boolean = false, onClose: () -> Unit, onYes: () -> Unit) {
    AlertDialog(
        onDismissRequest = onClose, containerColor = Pt.card,
        title = { Text(title, fontWeight = FontWeight.SemiBold, color = Pt.ink) },
        text = { Lead(text) },
        confirmButton = { TextButton(onClick = { onClose(); onYes() }) { Text(yes, color = if (danger) Pt.down else Pt.link, fontWeight = FontWeight.SemiBold) } },
        dismissButton = { TextButton(onClick = onClose) { Text("Annuler", color = Pt.sub) } },
    )
}

// ---- forms ------------------------------------------------------------------------------------------------

@Composable
fun Field(label: String, value: String, modifier: Modifier = Modifier, number: Boolean = false, hint: String? = null, onChange: (String) -> Unit) {
    OutlinedTextField(
        value, onChange, modifier.fillMaxWidth(), label = { Text(label) }, singleLine = true,
        supportingText = hint?.let { { Text(it, color = Pt.mute) } },
        keyboardOptions = if (number) KeyboardOptions(keyboardType = KeyboardType.Decimal) else KeyboardOptions.Default,
        shape = RoundedCornerShape(12.dp),
        colors = OutlinedTextFieldDefaults.colors(focusedBorderColor = Pt.accent, unfocusedBorderColor = Pt.line, focusedLabelColor = Pt.accent),
    )
}

/** − value + */
@Composable
fun Stepper(label: String, value: Int, min: Int, max: Int, under: String? = null, step: Int = 1, onChange: (Int) -> Unit) {
    Row(Modifier.fillMaxWidth().clip(RoundedCornerShape(14.dp)).background(Pt.chip).padding(horizontal = 14.dp, vertical = 10.dp),
        verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(10.dp)) {
        Column(Modifier.weight(1f)) {
            Bold(label)
            if (under != null) Note(under)
        }
        Round("−", value > min) { onChange((value - step).coerceAtLeast(min)) }
        Text("$value", Modifier.padding(horizontal = 4.dp), fontSize = 20.sp, fontWeight = FontWeight.Bold, color = Pt.ink, textAlign = TextAlign.Center)
        Round("+", value < max) { onChange((value + step).coerceAtMost(max)) }
    }
}

@Composable
private fun Round(text: String, enabled: Boolean, onClick: () -> Unit) {
    Box(Modifier.size(36.dp).clip(RoundedCornerShape(18.dp)).background(Pt.card).clickable(enabled = enabled, role = Role.Button, onClick = onClick),
        contentAlignment = Alignment.Center) {
        Text(text, fontSize = 20.sp, fontWeight = FontWeight.SemiBold, color = if (enabled) Pt.ink else Pt.line)
    }
}

/** A day picked among the next ones: chips by week, today first. */
@Composable
fun DayPicker(days: List<String>, current: String?, label: (String) -> String = { dayw(it) }, onPick: (String) -> Unit) {
    Chips { days.forEach { d -> Chip(label(d), on = d == current) { onPick(d) } } }
}

/** « 85–88 % de VMA » */
fun pctText(a: List<Double?>): String? {
    val lo = a.getOrNull(0) ?: return null
    val hi = a.getOrNull(1) ?: lo
    return (if (Math.round(lo) == Math.round(hi)) "${num(lo)} %" else "${num(lo)}–${num(hi)} %") + " de VMA"
}
