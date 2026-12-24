package com.roflsockie.urvcards.logic

import kotlinx.serialization.json.*

/** Порт fork.rs: forks.json, run_fork, load_catalog, load_sources, delete_*. */

data class ForkEntry(val file: String, val title: String = "", val source: String = "", val sourceLanguage: String = "")

fun readForksList(storage: CardsStorage): List<ForkEntry> {
    val text = try { storage.readText(CardsStorage.REL_FORKS, "forks.json") } catch (_: Exception) { return emptyList() }
    val value = try { prettyJson.parseToJsonElement(text) } catch (_: Exception) { return emptyList() }
    val arr: List<JsonElement> = when (value) {
        is JsonObject -> (value["forks"] as? JsonArray)?.toList().orEmpty()
        is JsonArray -> value.toList()
        else -> emptyList()
    }
    return arr.mapNotNull { el ->
        val o = el as? JsonObject ?: return@mapNotNull null
        val file = (o["file"] as? JsonPrimitive)?.contentOrNull ?: return@mapNotNull null
        ForkEntry(
            file = file,
            title = (o["title"] as? JsonPrimitive)?.contentOrNull.orEmpty(),
            source = (o["source"] as? JsonPrimitive)?.contentOrNull.orEmpty(),
            sourceLanguage = (o["source_language"] as? JsonPrimitive)?.contentOrNull.orEmpty(),
        )
    }
}

fun writeForksList(storage: CardsStorage, entries: List<ForkEntry>) {
    val value = buildJsonObject {
        put("forks", JsonArray(entries.map { e ->
            buildJsonObject {
                put("file", e.file); put("title", e.title); put("source", e.source); put("source_language", e.sourceLanguage)
            }
        }))
    }
    storage.writeJson(CardsStorage.REL_FORKS, "forks.json", prettyJson.encodeToString(value) + "\n")
}

data class ForkResult(val written: String, val title: String, val source: String, val check: List<String>, val chars: Int)

/** Форк: конвертация -> DeepL -> напоминание -> проверка -> запись. При ошибке ничего не пишет. */
fun runFork(storage: CardsStorage, sourceFileName: String, deeplKey: String): ForkResult {
    val sourceText = try { storage.readText(CardsStorage.REL_SOURCES, sourceFileName) }
        catch (e: Exception) { throw IllegalArgumentException("не удалось прочитать источник $sourceFileName: ${e.message}") }
    val source = try { prettyJson.parseToJsonElement(sourceText) as? JsonObject }
        catch (e: Exception) { throw IllegalArgumentException("источник не JSON: ${e.message}") }
        ?: throw IllegalArgumentException("источник не JSON")
    if (source["data"] !is JsonObject) {
        throw IllegalArgumentException("источник должен быть карточкой Chub chara_card_v2 (нет объекта data)")
    }
    val key = deeplKey.trim()
    if (key.isEmpty()) {
        throw IllegalArgumentException("DeepL: ключ не задан. Укажите ключ в «Настройках». Форк остановлен, файлы не записаны.")
    }
    try { deeplCheckKey(key) }
    catch (e: Exception) { throw IllegalArgumentException("DeepL: проверка ключа не прошла (${e.message}). Форк остановлен, файлы не записаны.") }

    val converted = try { mapChubToUrv(source) }
        catch (e: Exception) { throw IllegalArgumentException("Ошибка конвертации: ${e.message}. Форк остановлен, файлы не записаны.") }
    val (translated, rep) = try { translateCard(converted, key) }
        catch (e: Exception) { throw IllegalArgumentException("Перевод DeepL не удался: ${e.message}. Форк остановлен, файлы не записаны.") }
    val card = setReminder(translated)

    val errs = checkCard(card)
    if (errs.isNotEmpty()) {
        throw IllegalArgumentException("Проверка карточки не пройдена: ${errs.joinToString("; ")}. Форк остановлен, файлы не записаны.")
    }
    val sourceUrl = sourceUrlOf(sourceFileName, source)
    if (sourceUrl.isEmpty()) {
        throw IllegalArgumentException("В источнике нет ссылки на Chub. Форк остановлен, файлы не записаны.")
    }
    val outName = forkOutputName(sourceFileName)
    var entries = readForksList(storage)
    if (storage.exists(CardsStorage.REL_FORKS, outName) || entries.any { it.file == outName }) {
        throw IllegalArgumentException("Форк $outName уже есть в каталоге. Файл не перезаписан.")
    }
    val title = (card["data"] as? JsonObject).strAt("name").ifEmpty { sourceStem(sourceFileName) }

    storage.writeJson(CardsStorage.REL_FORKS, outName, prettyJson.encodeToString(card) + "\n")
    entries = entries + ForkEntry(outName, title, sourceUrl, "EN")
    try { writeForksList(storage, entries) }
    catch (e: Exception) {
        try { storage.delete(CardsStorage.REL_FORKS, outName) } catch (_: Exception) {}
        throw IllegalArgumentException("Не удалось обновить forks.json: ${e.message}. Файл форка удалён.")
    }
    val finalErrs = try {
        val t = storage.readText(CardsStorage.REL_FORKS, outName)
        val c = prettyJson.parseToJsonElement(t)
        checkCard(c)
    } catch (_: Exception) { listOf("не удалось перечитать записанный файл") }

    return ForkResult("forks/$outName", title, sourceUrl, finalErrs, rep.chars)
}

fun deleteFork(storage: CardsStorage, file: String) {
    val raw = file.substringAfterLast('/').substringAfterLast('\\')
    if (raw.isEmpty() || !raw.endsWith(".json", ignoreCase = true) || raw.equals("forks.json", ignoreCase = true)) {
        throw IllegalArgumentException("неверный файл форка")
    }
    storage.delete(CardsStorage.REL_FORKS, raw)
    val entries = readForksList(storage)
    val kept = entries.filter { it.file != raw }
    if (kept.size != entries.size) writeForksList(storage, kept)
}

fun deleteSource(storage: CardsStorage, file: String) {
    val raw = file.substringAfterLast('/').substringAfterLast('\\')
    if (raw.isEmpty() || !raw.endsWith(".json", ignoreCase = true)) throw IllegalArgumentException("неверный файл исходника")
    storage.delete(CardsStorage.REL_SOURCES, raw)
}

data class CatalogItem(
    val file: String, val title: String, val name: String, val source: String,
    val tags: List<String>, val labels: List<String>, val avatarUrl: String,
)

fun loadCatalog(storage: CardsStorage): List<CatalogItem> {
    val out = mutableListOf<CatalogItem>()
    for (entry in readForksList(storage)) {
        val pathName = entry.file
        var item = CatalogItem(pathName, entry.title.ifBlank { pathName }, entry.title.ifBlank { pathName }, entry.source, emptyList(), emptyList(), "")
        val card = try {
            prettyJson.parseToJsonElement(storage.readText(CardsStorage.REL_FORKS, entry.file)) as? JsonObject
        } catch (_: Exception) { null }
        if (card != null) {
            val d = card["data"] as? JsonObject ?: buildJsonObject {}
            val nm = d.strAt("name")
            if (nm.isNotEmpty()) item = item.copy(title = nm, name = nm)
            val avatar = (d["avatar"] as? JsonPrimitive)?.contentOrNull?.trim().orEmpty()
            val tags = (d["tags"] as? JsonArray)?.mapNotNull { (it as? JsonPrimitive)?.contentOrNull }.orEmpty()
            val desc = (d["description"] as? JsonPrimitive)?.contentOrNull.orEmpty()
            val translated = hasCyrillic(item.name) || hasCyrillic(desc)
            val remOk = (d["reminderMessage"] as? JsonPrimitive)?.contentOrNull == REF
            val isUrv = (card["type"] as? JsonPrimitive)?.contentOrNull == "urv-char"
            val labels = mutableListOf<String>()
            if (entry.sourceLanguage.equals("EN", ignoreCase = true)) labels.add("источник EN")
            labels.add(if (translated) "перевод RU" else "не переведено")
            labels.add(if (remOk) "напоминание есть" else "без напоминания")
            labels.add(if (isUrv) "URV v2" else "формат: не URV")
            item = item.copy(avatarUrl = avatar, tags = tags, labels = labels)
        } else {
            item = item.copy(labels = listOf("файл не найден или битый JSON"))
        }
        out.add(item)
    }
    return out
}

data class SourceItem(
    val file: String, val name: String, val tags: List<String>, val source: String, val avatarUrl: String,
)

fun loadSources(storage: CardsStorage): List<SourceItem> {
    val out = mutableListOf<SourceItem>()
    val files = storage.listJsonFiles(CardsStorage.REL_SOURCES)
        .filter { !it.startsWith('_') && !it.equals("forks.json", ignoreCase = true) }
    for (fname in files) {
        var item = SourceItem(fname, sourceStem(fname), emptyList(), "", "")
        val card = try {
            prettyJson.parseToJsonElement(storage.readText(CardsStorage.REL_SOURCES, fname)) as? JsonObject
        } catch (_: Exception) { null }
        if (card != null) {
            val d = card["data"] as? JsonObject ?: buildJsonObject {}
            val nm = d.strAt("name")
            if (nm.isNotEmpty()) item = item.copy(name = nm)
            val tagsArr = (d["tags"] as? JsonArray) ?: (d["topics"] as? JsonArray)
            val tags = tagsArr?.mapNotNull { (it as? JsonPrimitive)?.contentOrNull }.orEmpty()
            item = item.copy(tags = tags, source = sourceUrlOf(fname, card),
                avatarUrl = (d["avatar"] as? JsonPrimitive)?.contentOrNull?.trim().orEmpty())
        }
        out.add(item)
    }
    return out
}

fun checkCardFile(storage: CardsStorage, relDir: String, fileName: String): List<String> {
    return try {
        val t = storage.readText(relDir, fileName)
        checkCard(prettyJson.parseToJsonElement(t))
    } catch (_: Exception) { listOf("файл не читается как JSON") }
}
