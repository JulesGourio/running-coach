package fr.julesgourio.coach.ui.components

import java.text.NumberFormat
import java.time.LocalDate
import java.time.temporal.ChronoUnit
import java.util.Locale
import kotlin.math.abs
import kotlin.math.floor
import kotlin.math.pow
import kotlin.math.roundToInt
import kotlin.math.roundToLong

// Numbers, times and dates as a French runner writes them (same rules as web/js/format.js).

val DAYS = listOf("lun.", "mar.", "mer.", "jeu.", "ven.", "sam.", "dim.")
val DAYS_LONG = listOf("Lundi", "Mardi", "Mercredi", "Jeudi", "Vendredi", "Samedi", "Dimanche")
val MONTHS = listOf("janv.", "févr.", "mars", "avr.", "mai", "juin", "juil.", "août", "sept.", "oct.", "nov.", "déc.")
private val MONTHS_LONG = listOf("janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre", "novembre", "décembre")
private const val MINUS = "−"
private const val NB = " "
const val NONE = "—"

fun num(v: Number?, dec: Int = 0): String {
    val x = v?.toDouble() ?: return NONE
    if (x.isNaN() || x.isInfinite()) return NONE
    val s = NumberFormat.getNumberInstance(Locale.FRANCE).apply { maximumFractionDigits = dec; minimumFractionDigits = dec }.format(x)
    return if (s.trimStart('-').all { it == '0' || it == ',' }) s.trimStart('-') else s.replace("-", MINUS)
}

/** As few decimals as needed: 21,1 but 10. */
fun short(v: Double?, dec: Int = 1): String = if (v == null) NONE else num(v, if (abs(v - v.roundToLong()) < 0.05 && dec == 1) 0 else dec)

fun signed(v: Number?, dec: Int = 0): String {
    val x = v?.toDouble() ?: return NONE
    return if (abs(x) < 0.5 / 10.0.pow(dec)) "=" else (if (x > 0) "+" else MINUS) + num(abs(x), dec)
}

fun pct(v: Double?, dec: Int = 0): String = if (v == null) NONE else num(v * 100, dec) + "$NB%"
fun km(v: Double?, dec: Int = 1): String = if (v == null) NONE else num(v, dec) + "${NB}km"

fun pace(v: Number?): String {
    val x = v?.toDouble() ?: return NONE
    if (x.isNaN() || x.isInfinite()) return NONE
    val s = x.roundToLong()
    return "${s / 60}:${(s % 60).toString().padStart(2, '0')}"
}

fun paceKm(v: Number?): String = if (v == null) NONE else pace(v) + "/km"

fun dur(v: Number?): String {
    val s = v?.toDouble()?.takeUnless { it.isNaN() }?.roundToLong() ?: return NONE
    val h = s / 3600
    val m = s % 3600 / 60
    val x = (s % 60).toString().padStart(2, '0')
    return if (h > 0) "$h:${m.toString().padStart(2, '0')}:$x" else "$m:$x"
}

/** « 7 h 45 » from minutes. */
fun hm(minutes: Number?): String {
    val m = minutes?.toDouble()?.takeUnless { it.isNaN() }?.roundToLong() ?: return NONE
    return "${m / 60}${NB}h$NB${(m % 60).toString().padStart(2, '0')}"
}

fun date(iso: String?): LocalDate? = try {
    iso?.let { LocalDate.parse(it.take(10)) }
} catch (e: Exception) {
    null
}

fun today(): String = LocalDate.now().toString()
fun wday(iso: String): Int = (date(iso)?.dayOfWeek?.value ?: 1) - 1
fun monday(iso: String): String = date(iso)?.let { it.minusDays(wday(iso).toLong()).toString() } ?: iso
fun addDays(iso: String, n: Int): String = date(iso)?.plusDays(n.toLong())?.toString() ?: iso
fun weeksBetween(a: String, b: String): Int {
    val x = date(a) ?: return 0
    val y = date(b) ?: return 0
    return (ChronoUnit.DAYS.between(x, y) / 7.0).roundToInt()
}

/** « 12 nov. », with the year when it is not this one. */
fun day(iso: String?): String {
    val d = date(iso) ?: return NONE
    return "${d.dayOfMonth}$NB${MONTHS[d.monthValue - 1]}" + if (d.year == LocalDate.now().year) "" else "$NB${d.year}"
}

fun dayw(iso: String?): String = if (date(iso) == null) NONE else "${DAYS[wday(iso!!)]} ${day(iso)}"
fun dayLong(iso: String?): String = date(iso)?.let { "${DAYS_LONG[wday(iso!!)]} ${it.dayOfMonth}${if (it.dayOfMonth == 1) "er" else ""} ${MONTHS_LONG[it.monthValue - 1]}" } ?: NONE
fun month(iso: String?): String = date(iso)?.let { "${MONTHS[it.monthValue - 1]} ${(it.year % 100).toString().padStart(2, '0')}" } ?: NONE

fun ago(iso: String?): String {
    val n = ChronoUnit.DAYS.between(date(iso) ?: return NONE, LocalDate.now())
    return when {
        n == 0L -> "aujourd'hui"
        n == 1L -> "hier"
        n == -1L -> "demain"
        n in 2..6 -> "il y a $n jours"
        else -> dayw(iso)
    }
}

/** "1:29:00", "41:30" → seconds; blank → null. */
@Throws(BadInput::class)
fun secs(text: String?, message: String = "Écris les temps comme 45:00 ou 1:42:00."): Double? {
    val t = (text ?: "").trim().replace(Regex("[h'’]"), ":").removeSuffix(":")
    if (t.isEmpty()) return null
    if (!Regex("\\d+(:\\d{1,2}){1,2}").matches(t)) throw BadInput(message)
    return t.split(":").fold(0.0) { a, x -> a * 60 + x.toDouble() }
}

/** A number typed with a comma or a point; blank → null. */
@Throws(BadInput::class)
fun typed(text: String?, name: String = "Ce champ"): Double? {
    val t = (text ?: "").trim().replace(',', '.').replace(NB, "").replace(" ", "")
    if (t.isEmpty()) return null
    return t.toDoubleOrNull() ?: throw BadInput("$name attend un nombre.")
}

class BadInput(message: String) : Exception(message)

/** How a number shows in a field. */
fun plain(v: Double?): String = when {
    v == null -> ""
    v == floor(v) && abs(v) < 1e9 -> v.toLong().toString()
    else -> (Math.round(v * 1000) / 1000.0).toString().replace('.', ',')
}

fun distance(m: Double?): String = when {
    m == null -> NONE
    abs(m - 21097) < 150 -> "semi-marathon"
    abs(m - 42195) < 150 -> "marathon"
    else -> num(m / 1000, if (m % 1000 != 0.0) 1 else 0) + "${NB}km"
}

fun plural(n: Number?, one: String, many: String? = null): String = "${num(n)} ${if ((n?.toDouble() ?: 0.0) >= 2) many ?: (one + "s") else one}"

/** First letter in capital. */
fun cap(s: String): String = s.replaceFirstChar { it.titlecase(Locale.FRANCE) }
