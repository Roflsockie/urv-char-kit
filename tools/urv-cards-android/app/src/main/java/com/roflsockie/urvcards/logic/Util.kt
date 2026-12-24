package com.roflsockie.urvcards.logic

import android.content.ContentValues
import android.content.Context
import android.net.Uri
import android.os.Build
import android.os.Environment
import android.provider.MediaStore
import java.io.File
import kotlinx.serialization.json.Json

/** Порт util.rs: UA, now_ms, sanitize_filename, source_stem, write_json_pretty, каталоги. */

const val UA: String =
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"

fun nowMs(): Long = System.currentTimeMillis()

fun sanitizeFilename(name: String): String {
    val out = StringBuilder()
    var lastUs = false
    for (c in name) {
        if (c.isLetterOrDigit() || c == '.' || c == '-') {
            out.append(c); lastUs = false
        } else if (c.isWhitespace() || c == '_') {
            if (!lastUs && out.isNotEmpty()) { out.append('_'); lastUs = true }
        } else if (!lastUs && out.isNotEmpty()) {
            out.append('_'); lastUs = true
        }
        if (out.length >= 80) break
    }
    val trimmed = out.toString().trim { it == '_' || it == '.' || it == '-' }
    return if (trimmed.isEmpty()) "card" else trimmed
}

fun sourceStem(sourceFile: String): String {
    val base = File(sourceFile).nameWithoutExtension
    return if (base.lowercase().endsWith("_source")) base.dropLast(7) else base
}

val prettyJson = Json { prettyPrint = true }

/** Подкаталог внутри Download/cards для REL_* констант: sources/forks/cache/covers или "". */
fun relSubdir(relDir: String): String =
    relDir.removePrefix("Download/cards").trim('/')

/** Подкаталог внутри Download/cards/cards — ошибочный путь старых файлов (только чтение). */
fun legacyRelSubdir(relDir: String): String = "cards/" + relSubdir(relDir)

fun fnv1aHex(text: String): String {
    var hash: ULong = 0xcbf29ce484222325uL
    for (b in text.toByteArray(Charsets.UTF_8)) {
        hash = hash xor (b.toInt().and(0xFF).toULong())
        hash *= 0x100000001b3uL
    }
    return hash.toString(16).padStart(16, '0')
}

/**
 * Хранилище карточек в Download/cards.
 * Сначала пробуем прямой File (если есть доступ), иначе MediaStore Downloads
 * с RELATIVE_PATH — так работает на Android 11+ без ручных разрешений.
 */
class CardsStorage(private val context: Context) {
    companion object {
        const val REL_ROOT = "Download/cards"
        const val REL_SOURCES = "Download/cards/sources"
        const val REL_FORKS = "Download/cards/forks"
        const val REL_COVERS = "Download/cards/cache/covers"
        const val ROOT_PATH = "/storage/emulated/0/Download/cards"
    }

    private fun fileFor(relDir: String, fileName: String): File {
        val sub = relSubdir(relDir)
        val base = File(ROOT_PATH)
        return if (sub.isEmpty()) File(base, fileName) else File(File(base, sub), fileName)
    }

    /** Файл по старому ошибочному пути Download/cards/cards/... (только чтение/удаление). */
    private fun legacyFileFor(relDir: String, fileName: String): File {
        val sub = legacyRelSubdir(relDir).trim('/')
        val base = File(ROOT_PATH)
        return if (sub.isEmpty()) File(base, fileName) else File(File(base, sub), fileName)
    }

    fun ensureCardsDirs() {
        for (rel in listOf(REL_ROOT, REL_SOURCES, REL_FORKS, REL_COVERS)) {
            try {
                val sub = rel.removePrefix("Download/").trim('/')
                File(Environment.getExternalStoragePublicDirectory(Environment.DIRECTORY_DOWNLOADS), sub).mkdirs()
            } catch (_: Exception) {}
        }
        // Папки под sources/forks создаст MediaStore при первой записи.
    }

    private fun queryUri(relDir: String, fileName: String): Uri? {
        if (Build.VERSION.SDK_INT < 29) return null
        return try {
            val uri = MediaStore.Downloads.EXTERNAL_CONTENT_URI
            val proj = arrayOf(MediaStore.MediaColumns._ID)
            val sel = "${MediaStore.MediaColumns.DISPLAY_NAME}=? AND (${MediaStore.MediaColumns.RELATIVE_PATH}=? OR ${MediaStore.MediaColumns.RELATIVE_PATH}=?)"
            context.contentResolver.query(uri, proj, sel, arrayOf(fileName, "$relDir/", relDir), null)?.use { c ->
                if (c.moveToFirst()) Uri.withAppendedPath(uri, c.getLong(0).toString()) else null
            }
        } catch (_: Exception) { null }
    }

    fun exists(relDir: String, fileName: String): Boolean {
        return try { fileFor(relDir, fileName).exists() || legacyFileFor(relDir, fileName).exists() }
            catch (_: Exception) { false } || queryUri(relDir, fileName) != null
    }

    fun writeJson(relDir: String, fileName: String, text: String) =
        writeBytes(relDir, fileName, text.toByteArray(Charsets.UTF_8))

    fun writeBytes(relDir: String, fileName: String, bytes: ByteArray) {
        ensureCardsDirs()
        // 1) Прямая запись файлом (работает при выданном доступе / на старых схемах).
        try {
            val f = fileFor(relDir, fileName)
            val parent = f.parentFile
            if (parent != null && (parent.exists() || parent.mkdirs())) {
                val tmp = File(parent, "$fileName.tmp")
                tmp.writeBytes(bytes)
                if (!tmp.renameTo(f)) { f.writeBytes(bytes); tmp.delete() }
                // Проверка, что файл реально читается, иначе уйдём в MediaStore.
                if (f.canRead() && f.length() > 0L) return
            }
        } catch (_: Exception) { /* fallthrough to MediaStore */ }
        writeViaMediaStore(relDir, fileName, bytes)
    }

    private fun writeViaMediaStore(relDir: String, fileName: String, bytes: ByteArray) {
        if (Build.VERSION.SDK_INT < 29) throw IllegalStateException("не удалось записать $fileName: нет доступа к Download/cards")
        val existing = queryUri(relDir, fileName)
        if (existing != null) {
            context.contentResolver.openOutputStream(existing, "wt")?.use { it.write(bytes) }
                ?: throw IllegalStateException("не удалось открыть $fileName для записи")
            return
        }
        val values = ContentValues().apply {
            put(MediaStore.MediaColumns.DISPLAY_NAME, fileName)
            put(MediaStore.MediaColumns.MIME_TYPE, "application/json")
            put(MediaStore.MediaColumns.RELATIVE_PATH, relDir)
            put(MediaStore.MediaColumns.IS_PENDING, 1)
        }
        val uri = context.contentResolver.insert(MediaStore.Downloads.EXTERNAL_CONTENT_URI, values)
            ?: throw IllegalStateException("не удалось создать $fileName в Download/cards")
        try {
            context.contentResolver.openOutputStream(uri)?.use { it.write(bytes) }
                ?: throw IllegalStateException("не удалось записать $fileName")
            val done = ContentValues().apply { put(MediaStore.MediaColumns.IS_PENDING, 0) }
            context.contentResolver.update(uri, done, null, null)
        } catch (e: Exception) {
            try { context.contentResolver.delete(uri, null, null) } catch (_: Exception) {}
            throw e
        }
    }

    fun readText(relDir: String, fileName: String): String =
        readBytes(relDir, fileName)?.toString(Charsets.UTF_8)
            ?: throw IllegalStateException("файл не найден: $fileName")

    fun readBytes(relDir: String, fileName: String): ByteArray? {
        try {
            val f = fileFor(relDir, fileName)
            if (f.exists() && f.canRead()) return f.readBytes()
        } catch (_: Exception) {}
        try {
            val f = legacyFileFor(relDir, fileName)
            if (f.exists() && f.canRead()) return f.readBytes()
        } catch (_: Exception) {}
        val uri = queryUri(relDir, fileName) ?: return null
        return try {
            context.contentResolver.openInputStream(uri)?.use { it.readBytes() }
        } catch (_: Exception) { null }
    }

    fun delete(relDir: String, fileName: String): Boolean {
        var ok = true
        try { val f = fileFor(relDir, fileName); if (f.exists()) ok = f.delete() } catch (_: Exception) {}
        try { val f = legacyFileFor(relDir, fileName); if (f.exists()) f.delete() } catch (_: Exception) {}
        try {
            val uri = queryUri(relDir, fileName)
            if (uri != null) context.contentResolver.delete(uri, null, null)
        } catch (_: Exception) {}
        return ok
    }

    fun listJsonFiles(relDir: String): List<String> {
        val names = sortedSetOf<String>()
        try {
            val sub = relDir.removePrefix("Download/")
            val dir = File(Environment.getExternalStoragePublicDirectory(Environment.DIRECTORY_DOWNLOADS), sub)
            dir.listFiles()?.forEach { f ->
                if (f.isFile && f.name.endsWith(".json", ignoreCase = true)) names.add(f.name)
            }
            // Старый ошибочный путь cards/cards/... — только чтение, файлы не трогаем.
            val legacySub = legacyRelSubdir(relDir)
            val legacyDir = File(File(ROOT_PATH).parentFile ?: File(ROOT_PATH), legacySub)
            // ROOT_PATH = .../Download/cards, legacy-директория: .../Download/cards/cards/<sub>
            val legacyDir2 = File(File(ROOT_PATH, "cards"), relSubdir(relDir))
            listOf(legacyDir, legacyDir2).forEach { ld ->
                try {
                    ld.listFiles()?.forEach { f ->
                        if (f.isFile && f.name.endsWith(".json", ignoreCase = true)) names.add(f.name)
                    }
                } catch (_: Exception) {}
            }
        } catch (_: Exception) {}
        if (Build.VERSION.SDK_INT >= 29) {
            try {
                val uri = MediaStore.Downloads.EXTERNAL_CONTENT_URI
                val proj = arrayOf(MediaStore.MediaColumns.DISPLAY_NAME, MediaStore.MediaColumns.RELATIVE_PATH)
                context.contentResolver.query(
                    uri, proj,
                    "${MediaStore.MediaColumns.RELATIVE_PATH} LIKE ?",
                    arrayOf("$relDir/%"), null,
                )?.use { c ->
                    val nIdx = c.getColumnIndex(MediaStore.MediaColumns.DISPLAY_NAME)
                    while (c.moveToNext()) {
                        val n = if (nIdx >= 0) c.getString(nIdx) else null
                        if (!n.isNullOrEmpty() && n.endsWith(".json", ignoreCase = true)) names.add(n)
                    }
                }
            } catch (_: Exception) {}
        }
        return names.toList()
    }

    fun uriFor(relDir: String, fileName: String): Uri? {
        queryUri(relDir, fileName)?.let { return it }
        return try {
            val f = fileFor(relDir, fileName)
            if (f.exists()) androidx.core.content.FileProvider.getUriForFile(context, "${context.packageName}.provider", f) else null
        } catch (_: Exception) { null }
    }
}
