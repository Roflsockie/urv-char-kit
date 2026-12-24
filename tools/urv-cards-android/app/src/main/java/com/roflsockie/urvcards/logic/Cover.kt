package com.roflsockie.urvcards.logic

import android.graphics.Bitmap
import android.graphics.BitmapFactory
import java.net.HttpURLConnection
import java.net.URL

/**
 * Обложки: сначала локальный кэш Download/cards/cache/covers/<fnv(url)>.webp,
 * иначе скачивание с повторами и разными заголовками; успешные байты сохраняются в кэш.
 * Вызывать только с Dispatchers.IO.
 */
object CoverStore {
    fun cacheFileName(url: String): String = "${fnv1aHex(url)}.webp"

    fun loadBitmap(storage: CardsStorage, url: String): Bitmap? {
        if (url.isBlank()) return null
        val name = cacheFileName(url)
        storage.readBytes(CardsStorage.REL_COVERS, name)?.let { bytes ->
            decode(bytes)?.let { return it }
        }
        val bytes = download(url) ?: return null
        val bmp = decode(bytes) ?: return null
        try { storage.writeBytes(CardsStorage.REL_COVERS, name, bytes) } catch (_: Exception) {}
        return bmp
    }

    /** Скачать и закэшировать (для импорта). Ошибка — null, импорт не падает. */
    fun fetchAndCache(storage: CardsStorage, url: String): Boolean {
        if (url.isBlank()) return false
        val name = cacheFileName(url)
        if (storage.readBytes(CardsStorage.REL_COVERS, name) != null) return true
        val bytes = download(url) ?: return false
        if (decode(bytes) == null) return false
        return try {
            storage.writeBytes(CardsStorage.REL_COVERS, name, bytes); true
        } catch (_: Exception) { false }
    }

    private fun decode(bytes: ByteArray): Bitmap? {
        if (bytes.isEmpty()) return null
        val bmp = try { BitmapFactory.decodeByteArray(bytes, 0, bytes.size) } catch (_: Exception) { null } ?: return null
        val maxSide = 600
        val m = maxOf(bmp.width, bmp.height)
        return if (m > maxSide) {
            Bitmap.createScaledBitmap(bmp, (bmp.width * maxSide / m).coerceAtLeast(1), (bmp.height * maxSide / m).coerceAtLeast(1), true)
        } else bmp
    }

    private fun download(url: String): ByteArray? {
        val headerSets = listOf(
            mapOf("User-Agent" to UA, "Referer" to "https://chub.ai/", "Accept" to "image/webp,image/png,image/jpeg,*/*"),
            mapOf("Accept" to "image/webp,*/*"),
            emptyMap(),
        )
        for (headers in headerSets) {
            for (attempt in 0..1) {
                try {
                    val conn = (URL(url).openConnection() as HttpURLConnection).apply {
                        connectTimeout = 10_000; readTimeout = 15_000
                        instanceFollowRedirects = true
                        for ((k, v) in headers) setRequestProperty(k, v)
                    }
                    val code = conn.responseCode
                    if (code !in 200..299) continue
                    val bytes = conn.inputStream.use { it.readBytes() }
                    if (bytes.isNotEmpty()) return bytes
                } catch (_: Exception) { /* следующая попытка */ }
            }
        }
        return null
    }
}
