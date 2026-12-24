package com.roflsockie.urvcards.logic

import java.net.HttpURLConnection
import java.net.URL
import kotlinx.serialization.json.*

/** Порт deepl.rs: usage/check_key, protect/restore токенов ⟦n⟧, translate_card. */

private fun baseFor(key: String): String =
    if (key.endsWith(":fx")) "https://api-free.deepl.com" else "https://api.deepl.com"

private fun percentEncode(s: String): String {
    val sb = StringBuilder(s.length * 3)
    for (b in s.toByteArray(Charsets.UTF_8)) {
        val c = b.toInt().and(0xFF).toChar()
        if (c.isAsciiAlphanumeric2() || c == '-' || c == '_' || c == '.' || c == '~') sb.append(c)
        else sb.append(String.format("%%%02X", b.toInt().and(0xFF)))
    }
    return sb.toString()
}

private fun Char.isAsciiAlphanumeric2(): Boolean = (this in '0'..'9') || (this in 'A'..'Z') || (this in 'a'..'z')

private fun httpError(code: Int, body: String): String {
    val msg = try {
        ((prettyJson.parseToJsonElement(body) as? JsonObject)?.get("message") as? JsonPrimitive)?.contentOrNull
    } catch (_: Exception) { null } ?: body.take(160)
    return if (msg.trim().isEmpty()) "DeepL HTTP $code" else "DeepL HTTP $code: ${msg.trim()}"
}

fun deeplUsage(keyRaw: String): Pair<Long, Long> {
    val k = keyRaw.trim()
    if (k.isEmpty()) throw IllegalArgumentException("ключ DeepL не задан")
    val conn = (URL("${baseFor(k)}/v2/usage").openConnection() as HttpURLConnection).apply {
        connectTimeout = 15_000; readTimeout = 40_000
        setRequestProperty("Authorization", "DeepL-Auth-Key $k")
    }
    val code = conn.responseCode
    val body = (if (code in 200..299) conn.inputStream else conn.errorStream)
        ?.bufferedReader()?.use { it.readText() }.orEmpty()
    if (code !in 200..299) throw IllegalArgumentException(httpError(code, body))
    val json = try { prettyJson.parseToJsonElement(body) as? JsonObject }
        catch (e: Exception) { throw IllegalArgumentException("ответ DeepL: ${e.message}") }
        ?: throw IllegalArgumentException("ответ DeepL: не JSON")
    val used = (json["character_count"] as? JsonPrimitive)?.longOrNull ?: 0L
    val limit = (json["character_limit"] as? JsonPrimitive)?.longOrNull ?: 0L
    return used to limit
}

fun deeplCheckKey(key: String): String {
    val (used, limit) = deeplUsage(key)
    return "Ключ DeepL работает. Использовано $used из $limit знаков."
}

private fun deeplTranslateRaw(text: String, targetLang: String, key: String): String {
    val body = "text=${percentEncode(text)}&target_lang=${percentEncode(targetLang)}&preserve_formatting=1"
    val conn = (URL("${baseFor(key)}/v2/translate").openConnection() as HttpURLConnection).apply {
        connectTimeout = 15_000; readTimeout = 40_000
        requestMethod = "POST"; doOutput = true
        setRequestProperty("Authorization", "DeepL-Auth-Key $key")
        setRequestProperty("Content-Type", "application/x-www-form-urlencoded")
    }
    conn.outputStream.use { it.write(body.toByteArray(Charsets.UTF_8)) }
    val code = conn.responseCode
    val respBody = (if (code in 200..299) conn.inputStream else conn.errorStream)
        ?.bufferedReader()?.use { it.readText() }.orEmpty()
    if (code !in 200..299) throw IllegalArgumentException(httpError(code, respBody))
    val json = try { prettyJson.parseToJsonElement(respBody) as? JsonObject }
        catch (e: Exception) { throw IllegalArgumentException("ответ DeepL: ${e.message}") }
        ?: throw IllegalArgumentException("ответ DeepL: не JSON")
    val first = (json["translations"] as? JsonArray)?.firstOrNull() as? JsonObject
    return (first?.get("text") as? JsonPrimitive)?.contentOrNull
        ?: throw IllegalArgumentException("DeepL вернул ответ без перевода")
}

private fun protectWith(re: Regex, text: String, tokens: MutableList<String>, out: StringBuilder) {
    var cursor = 0
    for (m in re.findAll(text)) {
        if (m.range.first < cursor) continue
        out.append(text.substring(cursor, m.range.first))
        val idx = tokens.size
        tokens.add(m.value)
        out.append('\u27e6').append(idx).append('\u27e7')
        cursor = m.range.last + 1
    }
    if (cursor < text.length) out.append(text.substring(cursor))
}

/** Защита разметки: {{user}}, блоки кода, звёздочки, переносы строк и т.п. */
fun deeplProtect(text: String): Pair<String, List<String>> {
    val fenced = Regex("```.*?```", RegexOption.DOT_MATCHES_ALL)
    val rest = Regex(
        "\\{\\{[^}]*\\}\\}|\\{[^}\\n]*\\}|<[^>\\n]+>|\\[[^\\]\\n]{1,100}\\]|`[^`\\n]*`|(?:https?://|mailto:)\\S+|\\([^\\w()\\n]{1,40}\\)|\\*|«|»|_|\\n+|^[ \\t]+|[ \\t]+$",
        setOf(RegexOption.MULTILINE),
    )
    val tokens = mutableListOf<String>()
    val afterFenced = StringBuilder()
    protectWith(fenced, text, tokens, afterFenced)
    val out = StringBuilder()
    protectWith(rest, afterFenced.toString(), tokens, out)
    return out.toString() to tokens
}

fun deeplExpected(text: String): List<Int> =
    Regex("\u27e6(\\d+)\u27e7").findAll(text).mapNotNull { it.groupValues[1].toIntOrNull() }.toList()

fun deeplRestore(text: String, expected: List<Int>, tokens: List<String>): String? {
    if (deeplExpected(text) != expected) return null
    var result = text
    for (n in expected) {
        val pat = "\u27e6$n\u27e7"
        val v = tokens.getOrNull(n) ?: return null
        result = result.replaceFirst(pat, v)
    }
    return result
}

private fun splitChunks(text: String, sep: String, limit: Int): List<String> {
    val parts = text.split(sep)
    val chunks = mutableListOf<String>()
    var cur = ""
    for (part in parts) {
        if (cur.isNotEmpty() && cur.length + sep.length + part.length > limit) {
            chunks.add(cur); cur = part
        } else if (cur.isEmpty()) cur = part
        else cur += sep + part
    }
    if (cur.isNotEmpty()) chunks.add(cur)
    return chunks
}

private fun tryTranslate(text: String, targetLang: String, key: String, sep: String, limit: Int): String {
    val outParts = mutableListOf<String>()
    for (chunk in splitChunks(text, sep, limit)) {
        val (protected, tokens) = deeplProtect(chunk)
        val expected = deeplExpected(protected)
        val translated = deeplTranslateRaw(protected, targetLang, key)
        outParts.add(deeplRestore(translated, expected, tokens)
            ?: throw IllegalArgumentException("DeepL нарушил разметку (токены не совпали)"))
    }
    return outParts.joinToString(sep)
}

fun deeplTranslateText(text: String, targetLang: String, key: String): String {
    if (text.trim().isEmpty()) return text
    var lastErr = "перевод не удался"
    for ((sep, limit) in listOf("\n\n" to 3000, "\n" to 1000)) {
        try { return tryTranslate(text, targetLang, key, sep, limit) }
        catch (e: Exception) { lastErr = e.message ?: lastErr }
    }
    throw IllegalArgumentException(lastErr)
}

data class TranslateReport(val fieldsSent: Int, val fieldsTranslated: Int, val chars: Int)

/** Перевод URV-карточки: имя, текст, профиль, сообщения, lorebook, теги. id и avatar не трогаем. */
fun translateCard(card: JsonObject, key: String): Pair<JsonObject, TranslateReport> {
    val lang = "RU"
    var sent = 0; var translatedCount = 0; var chars = 0
    fun tr(path: String, value: String): String {
        if (value.trim().isEmpty()) return value
        sent++; chars += value.length
        val out = try { deeplTranslateText(value, lang, key) }
            catch (e: Exception) { throw IllegalArgumentException("поле $path: ${e.message}") }
        translatedCount++
        return out
    }
    fun trEl(path: String, el: JsonElement?): JsonElement {
        val s = (el as? JsonPrimitive)?.contentOrNull ?: return el ?: JsonNull
        return JsonPrimitive(tr(path, s))
    }

    val data0 = card["data"] as? JsonObject ?: throw IllegalArgumentException("в карточке нет объекта data")
    val data = LinkedHashMap(data0)
    data["name"]?.let { data["name"] = trEl("name", it) }
    val newName = (data["name"] as? JsonPrimitive)?.contentOrNull.orEmpty()
    for (k in listOf("description", "systemPrompt", "systemNoteDesc")) {
        data[k]?.let { data[k] = trEl(k, it) }
    }
    (data["profile"] as? JsonObject)?.let { prof0 ->
        val prof = LinkedHashMap(prof0)
        if (newName.isNotEmpty()) prof["name"] = JsonPrimitive(newName)
        for (k in listOf("appearance", "personality", "background", "scenario", "systemNote")) {
            prof[k]?.let { prof[k] = trEl("profile.$k", it) }
        }
        data["profile"] = JsonObject(prof)
    }
    for (k in listOf("firstMessage", "exampleDialogue")) {
        (data[k] as? JsonArray)?.let { arr ->
            data[k] = JsonArray(arr.mapIndexed { i, item -> trEl("$k[$i]", item) })
        }
    }
    (data["lorebook"] as? JsonObject)?.let { lb0 ->
        val lb = LinkedHashMap<String, JsonElement>()
        for ((ek, entry) in lb0) {
            val eo = entry as? JsonObject
            if (eo != null && eo["content"] != null) {
                val m = LinkedHashMap(eo); m["content"] = trEl("lorebook.$ek.content", eo["content"])
                lb[ek] = JsonObject(m)
            } else lb[ek] = entry
        }
        data["lorebook"] = JsonObject(lb)
    }
    (data["tags"] as? JsonArray)?.let { arr ->
        data["tags"] = JsonArray(arr.mapIndexed { i, item -> trEl("tags[$i]", item) })
    }

    val outCard = LinkedHashMap(card); outCard["data"] = JsonObject(data)
    return JsonObject(outCard) to TranslateReport(sent, translatedCount, chars)
}
