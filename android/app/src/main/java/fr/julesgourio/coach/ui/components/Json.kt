package fr.julesgourio.coach.ui.components

import org.json.JSONArray
import org.json.JSONObject

// org.json turns JSON null into JSONObject.NULL and optString into "null": these helpers give real nulls.

fun JSONObject.str(key: String): String? =
    if (!has(key) || isNull(key)) null else optString(key).takeUnless { it.isEmpty() }

fun JSONObject.num(key: String): Double? =
    if (!has(key) || isNull(key)) null else optDouble(key).takeUnless { it.isNaN() }

fun JSONObject.int(key: String): Int? = num(key)?.toInt()

fun JSONObject.bool(key: String): Boolean = has(key) && !isNull(key) && optBoolean(key)

fun JSONObject.objOrNull(key: String): JSONObject? = if (!has(key) || isNull(key)) null else optJSONObject(key)

/** The object, empty when it is missing. */
fun JSONObject.obj(key: String): JSONObject = objOrNull(key) ?: JSONObject()

fun JSONObject.list(key: String): List<JSONObject> = optJSONArray(key).objects()

fun JSONObject.strings(key: String): List<String> = optJSONArray(key)?.let { a ->
    (0 until a.length()).mapNotNull { i -> if (a.isNull(i)) null else a.optString(i) }
} ?: emptyList()

/** A list of numbers, nulls kept in place. */
fun JSONObject.nums(key: String): List<Double?> = optJSONArray(key)?.let { a ->
    (0 until a.length()).map { i -> if (a.isNull(i)) null else a.optDouble(i).takeUnless { it.isNaN() } }
} ?: emptyList()

fun JSONArray?.objects(): List<JSONObject> =
    if (this == null) emptyList() else (0 until length()).mapNotNull { optJSONObject(it) }

/** `{"course": "Course", …}` in its own order. */
fun JSONObject.pairs(key: String): List<Pair<String, String>> =
    objOrNull(key)?.let { o -> o.keys().asSequence().map { it to o.optString(it) }.toList() } ?: emptyList()

fun JSONObject.ints(key: String): List<Int> = optJSONArray(key)?.let { a -> (0 until a.length()).map { a.optInt(it) } }.orEmpty()
