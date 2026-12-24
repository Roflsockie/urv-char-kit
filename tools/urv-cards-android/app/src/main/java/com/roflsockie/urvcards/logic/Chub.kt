package com.roflsockie.urvcards.logic

import java.net.HttpURLConnection
import java.net.URL
import kotlinx.serialization.json.*

/** Порт chub.rs: parse_link, import_chub (gateway.chub.ai), source_url_of, fork_output_name. */

fun parseLink(raw: String): String {
    var s = raw.trim()
    if (s.isEmpty()) throw IllegalArgumentException(
        "Вставьте ссылку на персонажа Chub: https://chub.ai/characters/<creator>/<slug> или <creator>/<slug>."
    )
    if (s.contains("://")) {
        val lower = s.lowercase()
        val afterScheme = lower.split("://").getOrElse(1) { "" }
        val host = afterScheme.split('/').firstOrNull().orEmpty()
        if (host != "chub.ai" && host != "www.chub.ai" && host != "gateway.chub.ai") {
            throw IllegalArgumentException("Неверная ссылка: нужен сайт chub.ai (https://chub.ai/characters/...).")
        }
        val marker = "/characters/"
        val pos = lower.indexOf(marker)
        if (pos < 0) throw IllegalArgumentException("Неверная ссылка Chub: нет части /characters/<creator>/<slug>.")
        s = s.substring(pos + marker.length)
    }
    val cut = s.indexOfAny(charArrayOf('?', '#'))
    if (cut >= 0) s = s.substring(0, cut)
    val path = s.trim('/')
    val parts = path.split('/')
    if (parts.size < 2 || parts.any { it.isEmpty() }) {
        throw IllegalArgumentException(
            "Неверная ссылка Chub. Нужна ссылка вида https://chub.ai/characters/<creator>/<slug> или <creator>/<slug>."
        )
    }
    val ok = parts.all { p -> p.all { c -> c.isAsciiAlphanumeric() || c == '-' || c == '_' || c == '.' } }
    if (!ok) throw IllegalArgumentException("Неверная ссылка Chub: в пути есть недопустимые символы.")
    return path
}

private fun Char.isAsciiAlphanumeric(): Boolean = (this in '0'..'9') || (this in 'A'..'Z') || (this in 'a'..'z')

private fun nonemptyStr(v: JsonElement?): String {
    val s = (v as? JsonPrimitive)?.contentOrNull ?: return ""
    return s.replace("\r\n", "\n").replace('\r', '\n').trim()
}

data class Imported(val fileName: String, val title: String, val avatarUrl: String = "")

fun importChub(storage: CardsStorage, rawLink: String): Imported {
    val path = parseLink(rawLink)
    val url = "https://gateway.chub.ai/api/characters/$path?full=true"
    val conn = (URL(url).openConnection() as HttpURLConnection).apply {
        connectTimeout = 15_000; readTimeout = 40_000
        setRequestProperty("User-Agent", UA)
        setRequestProperty("Referer", "https://chub.ai/")
        setRequestProperty("Accept", "application/json")
    }
    val code = conn.responseCode
    val text = try {
        (if (code in 200..299) conn.inputStream else conn.errorStream)?.bufferedReader()?.use { it.readText() }.orEmpty()
    } catch (e: Exception) {
        throw IllegalArgumentException("Не удалось скачать карточку с Chub: ${e.message}")
    }
    if (code == 404) throw IllegalArgumentException("Карточка не найдена на Chub (404). Проверьте ссылку.")
    if (code !in 200..299) throw IllegalArgumentException("Chub вернул ошибку HTTP $code. Проверьте ссылку или сеть.")

    val root = try { prettyJson.parseToJsonElement(text) as? JsonObject }
        catch (_: Exception) { throw IllegalArgumentException("Chub вернул не карточку (не JSON). Проверьте ссылку.") }
        ?: throw IllegalArgumentException("Chub вернул не карточку (не JSON). Проверьте ссылку.")

    root["errors"]?.let { err ->
        if (err != JsonNull) {
            val isBlankString = err is JsonPrimitive && err.contentOrNull?.trim()?.isEmpty() == true
            if (!isBlankString) throw IllegalArgumentException("Chub сообщил об ошибке: карточка не найдена или закрыта.")
        }
    }
    val node = root["node"] as? JsonObject ?: throw IllegalArgumentException("Карточка не найдена на Chub. Проверьте ссылку.")
    val def = node["definition"] as? JsonObject ?: throw IllegalArgumentException("Chub не вернул данные карточки (definition).")

    val title = nonemptyStr(node["name"]).ifEmpty {
        nonemptyStr(def["name"]).ifEmpty { path.substringAfterLast('/') }
    }
    val creator = path.substringBefore('/')

    val name = nonemptyStr(def["name"]).ifEmpty { title }
    val description = nonemptyStr(def["description"]).ifEmpty { nonemptyStr(node["description"]) }
    val personality = nonemptyStr(def["personality"]).ifEmpty { nonemptyStr(def["tavern_personality"]) }
    val scenario = nonemptyStr(def["scenario"])
    val firstMes = nonemptyStr(def["first_message"]).ifEmpty { nonemptyStr(def["first_mes"]) }
    val mesExample = nonemptyStr(def["example_dialogs"]).ifEmpty { nonemptyStr(def["mes_example"]) }
    val systemPrompt = nonemptyStr(def["system_prompt"])
    val postHistory = nonemptyStr(def["post_history_instructions"])

    val alternateGreetings = (def["alternate_greetings"] as? JsonArray)?.mapNotNull {
        (it as? JsonPrimitive)?.contentOrNull?.trim()?.takeIf { s -> s.isNotEmpty() }
    }.orEmpty()

    val tags = ((node["topics"] as? JsonArray) ?: (node["tags"] as? JsonArray))?.mapNotNull { x ->
        when (x) {
            is JsonPrimitive -> x.contentOrNull?.trim()?.takeIf { it.isNotEmpty() }
            is JsonObject -> x.strAt("name").takeIf { it.isNotEmpty() }
            else -> null
        }
    }.orEmpty()

    val characterBook: JsonElement = (def["character_book"] as? JsonObject)
        ?: (def["embedded_lorebook"] as? JsonObject) ?: JsonNull

    val avatarRaw = nonemptyStr(def["avatar"])
    val avatar = if (avatarRaw.startsWith("http")) {
        if (avatarRaw.endsWith('/')) "${avatarRaw}avatar.webp" else avatarRaw
    } else {
        val b = nonemptyStr(node["avatar_url"])
        if (b.startsWith("http")) {
            if (b.endsWith('/')) "${b}avatar.webp" else b
        } else "https://avatars.charhub.io/avatars/$path/avatar.webp"
    }

    val canonicalUrl = "https://chub.ai/characters/$path"
    val data = buildJsonObject {
        put("name", name); put("description", description); put("personality", personality)
        put("scenario", scenario); put("first_mes", firstMes); put("mes_example", mesExample)
        put("system_prompt", systemPrompt); put("post_history_instructions", postHistory)
        put("alternate_greetings", JsonArray(alternateGreetings.map { JsonPrimitive(it) }))
        put("character_book", characterBook)
        put("tags", JsonArray(tags.map { JsonPrimitive(it) }))
        put("creator", creator); put("avatar", avatar); put("character_version", "")
        put("extensions", buildJsonObject {
            put("urv", buildJsonObject { put("source_url", canonicalUrl); put("imported_at", nowMs()) })
        })
    }
    val card = buildJsonObject {
        put("spec", "chara_card_v2"); put("spec_version", "2.0"); put("data", data)
    }
    val fileName = "${sanitizeFilename(title)}_Source.json"
    storage.writeJson(CardsStorage.REL_SOURCES, fileName, prettyJson.encodeToString(card) + "\n")
    // Обложку качаем сразу и сохраняем локально в cache/covers — показ не зависит от сети.
    try { CoverStore.fetchAndCache(storage, avatar) } catch (_: Exception) {}
    return Imported(fileName, title, avatar)
}

fun sourceUrlOf(sourceFileName: String, card: JsonObject): String {
    val fromExt = (((card["data"] as? JsonObject)?.get("extensions") as? JsonObject)?.get("urv") as? JsonObject)
        ?.strAt("source_url")
    if (!fromExt.isNullOrEmpty()) return fromExt
    val fromData = (card["data"] as? JsonObject).strAt("source_url")
    if (fromData.isNotEmpty()) return fromData
    @Suppress("UNUSED_EXPRESSION") sourceFileName
    return ""
}

fun forkOutputName(sourceFile: String): String = "${sanitizeFilename("${sourceStem(sourceFile)}_RU")}.json"
