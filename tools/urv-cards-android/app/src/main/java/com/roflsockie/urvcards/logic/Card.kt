package com.roflsockie.urvcards.logic

import kotlinx.serialization.json.*

/** Порт card.rs: REF, REQUIRED_KEYS, map_chub_to_urv, check_card. */

const val REF: String =
    "Формат: *действия* курсивом, речь — через тире «...». Мысль — всегда одной строкой: ```он смотрит, пусть смотрит``` — бэктики вплотную к тексту, переносов внутри нет. Каомодзи — на новой строке."

val REQUIRED_KEYS = listOf(
    "id", "name", "avatar", "description", "systemPrompt", "systemNoteDesc", "profile",
    "firstMessage", "reminderMessage", "imagePrefix", "visualMap", "userOverride",
    "preInstruction", "chatBackground", "bgBlur", "bgOpacity", "lorebook", "tags", "npcs",
    "lastModified", "customSections", "exampleDialogue",
)

val PROFILE_KEYS = listOf(
    "name", "age", "gender", "appearance", "personality", "background", "scenario", "systemNote",
)

private val SCAFFOLDING = listOf("[Character(", "[Roleplay Rules]", "[Formatting]", "[Examples]", "[Source Notes]")

internal fun JsonObject?.strAt(vararg keys: String): String {
    if (this == null) return ""
    for (k in keys) {
        val v = (this[k] as? JsonPrimitive)?.contentOrNull ?: continue
        val t = v.replace("\r\n", "\n").replace('\r', '\n').trim()
        if (t.isNotEmpty()) return t
    }
    return ""
}

internal fun JsonObject?.strListAt(vararg keys: String): List<String> {
    if (this == null) return emptyList()
    for (k in keys) {
        when (val v = this[k]) {
            is JsonArray -> {
                val out = v.mapNotNull { (it as? JsonPrimitive)?.contentOrNull?.trim()?.takeIf { s -> s.isNotEmpty() } }
                if (out.isNotEmpty()) return out
            }
            is JsonPrimitive -> {
                val t = v.contentOrNull?.trim().orEmpty()
                if (t.isNotEmpty()) return t.split(',').map { it.trim() }.filter { it.isNotEmpty() }
            }
            else -> {}
        }
    }
    return emptyList()
}

internal fun hasScaffolding(text: String): String? {
    for (m in SCAFFOLDING) if (text.contains(m)) return m
    if (text.contains("[Character")) return "[Character"
    val low = text.lowercase()
    for (m in listOf("создал этого бота на rochat", "made this bot on rochat", "created this bot on rochat", "i made this bot on rochat")) {
        if (low.contains(m)) return "заметка автора о Rochat"
    }
    return null
}

private fun realSystemPrompt(src: JsonObject): String {
    val raw = src.strAt("system_prompt", "systemPrompt", "post_history_instructions_unused")
    if (raw.isEmpty()) return ""
    if (hasScaffolding(raw) != null) return ""
    return raw
}

private fun cleanDescription(text: String): String {
    val normalized = text.replace("\r\n", "\n").replace('\r', '\n')
    val kept = mutableListOf<String>()
    for (line in normalized.lines()) {
        val trimmed = line.trim()
        val low = trimmed.lowercase()
        val startsDigit = low.firstOrNull()?.isDigit() == true
        val isGreetings = low.startsWith("greetings") ||
            low.startsWith("\u043f\u0440\u0438\u0432\u0435\u0442\u0441\u0442\u0432\u0438\u044f") ||
            low.startsWith("alternate greetings") ||
            (startsDigit && (low.contains(" greetings:") || low.contains(" \u043f\u0440\u0438\u0432\u0435\u0442\u0441\u0442\u0432\u0438\u044f:")))
        val isNotes = low.startsWith("notes:") ||
            low.startsWith("\u043f\u0440\u0438\u043c\u0435\u0447\u0430\u043d") ||
            low.startsWith("(released") ||
            low.startsWith("(everything written") ||
            low.startsWith("credit") ||
            low.startsWith("\u0430\u0432\u0442\u043e\u0440:")
        if (isGreetings || isNotes) break
        kept.add(line)
    }
    return kept.joinToString("\n").trim()
}

private fun buildLorebook(src: JsonObject, ts: Long): JsonObject {
    val cb: JsonElement? = src["character_book"] ?: src["embedded_lorebook"]
    val entries: List<JsonElement> = when (cb) {
        is JsonObject -> (cb["entries"] as? JsonArray)?.toList().orEmpty()
        is JsonArray -> cb.toList()
        else -> emptyList()
    }
    val lore = LinkedHashMap<String, JsonElement>()
    for ((i, e) in entries.withIndex()) {
        val eo = e as? JsonObject ?: continue
        val keys = mutableListOf<String>()
        val seen = HashSet<String>()
        for (field in listOf("keys", "key", "secondary_keys", "keysecondary")) {
            val v = eo[field] ?: continue
            fun add(s: String) {
                val t = s.trim()
                if (t.isNotEmpty() && seen.add(t.lowercase())) keys.add(t)
            }
            when (v) {
                is JsonPrimitive -> v.contentOrNull?.let { add(it) }
                is JsonArray -> v.forEach { (it as? JsonPrimitive)?.contentOrNull?.let { add(it) } }
                else -> {}
            }
        }
        fun numOf(vararg ks: String): Long? {
            for (k in ks) {
                val v = eo[k] ?: continue
                val n = (v as? JsonPrimitive)?.longOrNull ?: v.let { (it as? JsonPrimitive)?.contentOrNull?.toLongOrNull() }
                if (n != null) return n
            }
            return null
        }
        val priority = (numOf("priority", "insertion_order", "order") ?: 10L).coerceIn(1, 100)
        val scanDepth: JsonElement = if (eo["scanDepth"] != null || eo["scan_depth"] != null || eo["depth"] != null) {
            JsonPrimitive((numOf("scanDepth", "scan_depth", "depth") ?: 0L).coerceIn(0, 20))
        } else JsonNull
        val name = eo.strAt("comment", "name").ifEmpty { "Entry ${i + 1}" }
        val enabled = if (eo["disable"] != null) {
            !((eo["disable"] as? JsonPrimitive)?.booleanOrNull ?: false)
        } else {
            (eo["enabled"] as? JsonPrimitive)?.booleanOrNull ?: true
        }
        val content = eo.strAt("content", "description", "text").replace("\r\n", "\n")
            .let { if ((eo["content"] as? JsonPrimitive)?.contentOrNull != null || (eo["description"] as? JsonPrimitive)?.contentOrNull != null || (eo["text"] as? JsonPrimitive)?.contentOrNull != null) (eo["content"] as? JsonPrimitive)?.contentOrNull ?: (eo["description"] as? JsonPrimitive)?.contentOrNull ?: (eo["text"] as? JsonPrimitive)?.contentOrNull.orEmpty() else "" }
        val constant = (eo["constant"] as? JsonPrimitive)?.booleanOrNull ?: false
        val vectorized = (eo["vectorized"] as? JsonPrimitive)?.booleanOrNull ?: false
        val excludeRecursion = (eo["excludeRecursion"] as? JsonPrimitive)?.booleanOrNull ?: false
        val entryId = "lore_${ts}_$i"
        lore[entryId] = buildJsonObject {
            put("id", entryId); put("name", name); put("keys", JsonArray(keys.map { JsonPrimitive(it) }))
            put("content", content); put("priority", priority); put("constant", constant)
            put("vectorized", vectorized); put("enabled", enabled); put("excludeRecursion", excludeRecursion)
            put("scanDepth", scanDepth); put("keyEmbedding", JsonNull)
        }
    }
    return JsonObject(lore)
}

fun mapChubToUrv(card: JsonObject): JsonObject {
    val src = (card["data"] as? JsonObject) ?: throw IllegalArgumentException("в источнике нет объекта data")
    val ts = nowMs()
    val name = src.strAt("name", "char_name")
    if (name.isEmpty()) throw IllegalArgumentException("в источнике нет имени персонажа")
    val avatar = src.strAt("avatar")
    val rawDescription = src.strAt("description")
    val description = cleanDescription(rawDescription)
    val systemNote = src.strAt("post_history_instructions", "postHistoryInstructions")
    val personalityRaw = src.strAt("personality", "tavern_personality")
    val personality = if (hasScaffolding(personalityRaw) != null) "" else personalityRaw.trim()
    val systemParts = mutableListOf<String>()
    val realSystem = realSystemPrompt(src)
    if (realSystem.isNotEmpty()) systemParts.add(realSystem)
    if (personality.isNotEmpty()) systemParts.add(personality)
    val systemPrompt = systemParts.joinToString("\n\n")
    val scenario = src.strAt("scenario")

    fun stringListOf(el: JsonElement?): List<String> = when (el) {
        is JsonPrimitive -> el.contentOrNull?.replace("\r\n", "\n")?.replace('\r', '\n')?.trim()?.takeIf { it.isNotEmpty() }?.let { listOf(it) }.orEmpty()
        is JsonArray -> el.mapNotNull { (it as? JsonPrimitive)?.contentOrNull?.trim()?.takeIf { s -> s.isNotEmpty() } }
        else -> emptyList()
    }
    val firstMessages = stringListOf(src["first_mes"] ?: src["first_message"] ?: src["char_greeting"]).toMutableList()
    (src["alternate_greetings"] as? JsonArray)?.let { arr ->
        firstMessages.addAll(arr.mapNotNull { (it as? JsonPrimitive)?.contentOrNull?.trim()?.takeIf { s -> s.isNotEmpty() } })
    }
    val exampleDialogue = stringListOf(src["mes_example"] ?: src["example_dialogs"])
    val tags = src.strListAt("tags", "topics")
    val lorebook = buildLorebook(src, ts)

    val profile = buildJsonObject {
        put("name", name); put("age", ""); put("gender", ""); put("appearance", "")
        put("personality", ""); put("background", ""); put("scenario", scenario); put("systemNote", "")
    }
    val data = buildJsonObject {
        put("id", "char_$ts"); put("name", name); put("avatar", avatar); put("description", description)
        put("systemPrompt", systemPrompt); put("systemNoteDesc", systemNote); put("profile", profile)
        put("firstMessage", JsonArray(firstMessages.map { JsonPrimitive(it) }))
        put("reminderMessage", REF); put("imagePrefix", ""); put("visualMap", "")
        put("userOverride", buildJsonObject { put("name", ""); put("description", "") })
        put("preInstruction", "roleplay"); put("chatBackground", ""); put("bgBlur", "0"); put("bgOpacity", "1")
        put("lorebook", lorebook); put("tags", JsonArray(tags.map { JsonPrimitive(it) }))
        put("npcs", buildJsonObject {}); put("lastModified", ts); put("customSections", buildJsonArray {})
        put("exampleDialogue", JsonArray(exampleDialogue.map { JsonPrimitive(it) }))
    }
    return buildJsonObject { put("type", "urv-char"); put("version", 2); put("data", data) }
}

fun setReminder(card: JsonObject): JsonObject {
    val data = card["data"] as? JsonObject ?: return card
    val newData = LinkedHashMap(data); newData["reminderMessage"] = JsonPrimitive(REF)
    val out = LinkedHashMap(card); out["data"] = JsonObject(newData)
    return JsonObject(out)
}

fun hasCyrillic(text: String): Boolean = text.any { it in '\u0400'..'\u04FF' }

private fun normalizeBlock(s: String): String = s.split(Regex("\\s+")).filter { it.isNotEmpty() }.joinToString(" ")

private fun collectLongBlocks(text: String, minLen: Int): List<String> {
    val norm = text.replace("\r\n", "\n").replace('\r', '\n')
    return norm.split("\n\n").map { normalizeBlock(it) }.filter { it.length >= minLen }
}

fun checkCard(cardEl: JsonElement): List<String> {
    val card = cardEl as? JsonObject ?: return listOf("type не urv-char", "нет объекта data")
    val errs = mutableListOf<String>()
    if ((card["type"] as? JsonPrimitive)?.contentOrNull != "urv-char") errs.add("type не urv-char")
    val data = card["data"] as? JsonObject ?: run { errs.add("нет объекта data"); return errs }

    for (k in REQUIRED_KEYS) if (k !in data) errs.add("нет обязательного поля data.$k")
    for (k in data.keys) if (k !in REQUIRED_KEYS) errs.add("лишнее поле data.$k (не формат URV)")

    when (val p = data["profile"] as? JsonObject) {
        null -> errs.add("data.profile должен быть объектом")
        else -> for (k in PROFILE_KEYS) if (k !in p) errs.add("нет обязательного поля data.profile.$k")
    }
    when (val u = data["userOverride"] as? JsonObject) {
        null -> errs.add("data.userOverride должен быть объектом")
        else -> {
            for (k in listOf("name", "description")) if (k !in u) errs.add("нет обязательного поля data.userOverride.$k")
            for (k in listOf("name", "description")) {
                val v = (u[k] as? JsonPrimitive)?.contentOrNull
                if (!v.isNullOrEmpty() && v.trim().isNotEmpty()) {
                    errs.add("data.userOverride.$k должен быть пустым (в NSFW используется {{user}})")
                }
            }
        }
    }
    if ((data["reminderMessage"] as? JsonPrimitive)?.contentOrNull != REF) {
        errs.add("reminderMessage не совпадает с эталонной строкой из RULES.md")
    }
    val name = (data["name"] as? JsonPrimitive)?.contentOrNull
    // Собственное имя/название DeepL может правомерно оставить латиницей — нужна только непустота.
    if (name.isNullOrEmpty() || name.trim().isEmpty()) errs.add("нет имени персонажа")

    val sp = data["systemPrompt"] as? JsonPrimitive
    if (sp != null) {
        val s = sp.content
        hasScaffolding(s)?.let { errs.add("в systemPrompt осталась разметка Chub или заметка автора: $it") }
        if (s.lowercase().contains("формат:")) errs.add("в systemPrompt есть правило формата (ему место только в reminderMessage)")
    } else errs.add("data.systemPrompt должен быть строкой")

    if (data["firstMessage"] !is JsonArray) errs.add("data.firstMessage должен быть массивом")
    if (data["exampleDialogue"] !is JsonArray) errs.add("data.exampleDialogue должен быть массивом")
    val tagsOk = (data["tags"] as? JsonArray)?.all { it is JsonPrimitive && it.isString } == true
    if (!tagsOk) errs.add("data.tags должен быть массивом строк")
    if (data["lorebook"] !is JsonObject) errs.add("data.lorebook должен быть объектом")

    val fields = mutableListOf<Pair<String, String>>()
    fun push(label: String, el: JsonElement?) { (el as? JsonPrimitive)?.contentOrNull?.let { fields.add(label to it) } }
    push("description", data["description"]); push("systemPrompt", data["systemPrompt"]); push("systemNoteDesc", data["systemNoteDesc"])
    (data["profile"] as? JsonObject)?.let { p ->
        for (k in listOf("appearance", "personality", "background", "scenario", "systemNote")) push("profile.$k", p[k])
    }
    (data["firstMessage"] as? JsonArray)?.forEach { push("firstMessage", it) }
    (data["exampleDialogue"] as? JsonArray)?.forEach { push("exampleDialogue", it) }
    (data["lorebook"] as? JsonObject)?.values?.forEach { e -> (e as? JsonObject)?.let { push("lorebook", it["content"]) } }

    val seen = HashMap<String, String>(); val reported = HashSet<String>()
    for ((label, text) in fields) {
        for (block in collectLongBlocks(text, 120)) {
            val prev = seen[block]
            if (prev != null && prev != label) {
                val msg = "один и тот же длинный абзац повторяется в полях $prev и $label"
                if (reported.add(msg)) { errs.add(msg); break }
            } else if (prev == null) seen[block] = label
        }
    }
    return errs
}
