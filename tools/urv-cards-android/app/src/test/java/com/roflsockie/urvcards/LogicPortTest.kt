package com.roflsockie.urvcards

import com.roflsockie.urvcards.logic.*
import kotlinx.serialization.json.*
import org.junit.Assert.*
import org.junit.Test

class LogicPortTest {
    @Test fun parseLinkVariants() {
        assertEquals("creator/slug-1", parseLink("https://chub.ai/characters/creator/slug-1"))
        assertEquals("creator/slug-1", parseLink("https://www.chub.ai/characters/creator/slug-1?x=1"))
        assertEquals("creator/slug_1", parseLink("creator/slug_1"))
        assertEquals("creator/slug", parseLink("/creator/slug/"))
        assertThrows(IllegalArgumentException::class.java) { parseLink("") }
        assertThrows(IllegalArgumentException::class.java) { parseLink("https://example.com/characters/a/b") }
        assertThrows(IllegalArgumentException::class.java) { parseLink("onlyone") }
        assertThrows(IllegalArgumentException::class.java) { parseLink("creator/bad slug!") }
    }

    @Test fun sanitizeAndStems() {
        assertEquals("card", sanitizeFilename("!!!"))
        assertEquals("Anna_Maria", sanitizeFilename("Anna  Maria"))
        assertEquals("x", sourceStem("x_Source.json"))
        assertEquals("x", sourceStem("x.json"))
        assertEquals("x_RU.json", forkOutputName("x_Source.json"))
    }

    @Test fun protectRestoreRoundTrip() {
        val src = "Привет {{user}}, смотри ```код\nстрока``` и *этот* текст\n\n{{char}}!"
        val (protectedText, tokens) = deeplProtect(src)
        assertFalse(protectedText.contains("{{user}}"))
        assertEquals(listOf(0, 1, 2).size, tokens.size.let { if (it >= 3) 3 else it })
        val restored = deeplRestore(protectedText, deeplExpected(protectedText), tokens)
        assertEquals(src, restored)
        assertNull(deeplRestore("без токенов", deeplExpected(protectedText), tokens))
    }

    @Test fun mapAndCheck() {
        val chub = prettyJson.parseToJsonElement(
            """{"spec":"chara_card_v2","data":{
              "name":"Тестовый Персонаж","description":"Описание","personality":"Личность",
              "scenario":"Сцена","first_mes":"Привет {{user}}","alternate_greetings":["Ещё привет"],
              "mes_example":"<START>\n{{user}}: hi","system_prompt":"Настоящий системный промпт",
              "post_history_instructions":"Заметка после истории","tags":["a","b"],
              "avatar":"https://example.com/avatar.webp",
              "character_book":{"entries":[{"keys":["привет","hi"],"content":"Лор","priority":5}]}
            }}"""
        ) as JsonObject
        val urv = mapChubToUrv(chub)
        assertEquals("urv-char", (urv["type"] as JsonPrimitive).content)
        val data = urv["data"] as JsonObject
        assertEquals(REF, (data["reminderMessage"] as JsonPrimitive).content)
        assertEquals(22, data.size)
        assertEquals(2, (data["firstMessage"] as JsonArray).size)
        assertTrue((data["lorebook"] as JsonObject).isNotEmpty())
        val errs = checkCard(urv)
        assertTrue("check errors: $errs", errs.isEmpty())

        // Латинское собственное имя DeepL может оставить без перевода — это не ошибка проверки.
        val en = JsonObject(linkedMapOf<String, JsonElement>(
            "data" to JsonObject(linkedMapOf<String, JsonElement>(
                "name" to JsonPrimitive("Black Jetstream — Remake"),
                "description" to JsonPrimitive("d"),
                "first_mes" to JsonPrimitive("hi {{user}}"),
            )),
        ))
        val mappedEn = mapChubToUrv(en)
        val enName = ((mappedEn["data"] as JsonObject)["name"] as JsonPrimitive).content
        assertEquals("Black Jetstream — Remake", enName)
        assertTrue("latin name check errors: ${checkCard(mappedEn)}", checkCard(mappedEn).isEmpty())

        // Пустое имя по-прежнему ошибка.
        val blankData = LinkedHashMap(mappedEn["data"] as JsonObject).apply { put("name", JsonPrimitive("")) }
        val blankCard = JsonObject(LinkedHashMap<String, JsonElement>(mappedEn).apply { put("data", JsonObject(blankData)) })
        assertTrue(checkCard(blankCard).any { it.contains("нет имени персонажа") })
    }

    @Test fun storagePaths() {
        assertEquals("sources", relSubdir(CardsStorage.REL_SOURCES))
        assertEquals("forks", relSubdir(CardsStorage.REL_FORKS))
        assertEquals("cache/covers", relSubdir(CardsStorage.REL_COVERS))
        assertEquals("", relSubdir(CardsStorage.REL_ROOT))
        assertEquals("cards/sources", legacyRelSubdir(CardsStorage.REL_SOURCES))
        assertEquals(16, fnv1aHex("https://example.com/a.webp").length)
        assertNotEquals(fnv1aHex("a"), fnv1aHex("b"))
        assertEquals("${fnv1aHex("u")}.webp", CoverStore.cacheFileName("u"))
    }

    @Test fun defaultDeeplKeyPresent() {
        // Ключ не печатаем и не требуем: в чистой сборке без local.properties он пустой,
        // в локальной сборке Ogi — непустой free-ключ (оканчивается на :fx).
        val k = com.roflsockie.urvcards.ui.KeyStore.DEFAULT_DEEPL_KEY
        assertTrue(k.isEmpty() || (k.length > 10 && k.endsWith(":fx")))
    }

    @Test fun scaffoldingSystemPromptDropped() {
        val chub = JsonObject(linkedMapOf<String, JsonElement>(
            "data" to JsonObject(linkedMapOf<String, JsonElement>(
                "name" to JsonPrimitive("Тест"),
                "system_prompt" to JsonPrimitive("[Formatting] шаблон"),
            )),
        ))
        val urv = mapChubToUrv(chub)
        val data = urv["data"] as JsonObject
        assertEquals("", (data["systemPrompt"] as JsonPrimitive).content)
    }

    @Test fun cleanDescriptionStripsGreetingsAndNotes() {
        val chub = JsonObject(linkedMapOf<String, JsonElement>(
            "data" to JsonObject(linkedMapOf<String, JsonElement>(
                "name" to JsonPrimitive("Тест"),
                "description" to JsonPrimitive("Short bio.\n\n6 Greetings:\n\n1. Hi\n\nNotes: author text"),
                "personality" to JsonPrimitive("Hero prompt"),
            )),
        ))
        val data = mapChubToUrv(chub)["data"] as JsonObject
        assertEquals("Short bio.", (data["description"] as JsonPrimitive).content)
        assertEquals("Hero prompt", (data["systemPrompt"] as JsonPrimitive).content)
        assertEquals("", ((data["profile"] as JsonObject)["personality"] as JsonPrimitive).content)
    }
}
