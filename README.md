# urv-char-kit

Набор для сборки карточек персонажей в формате **`urv-char` v2** — с готовой базой каомодзи, шпаргалкой по эмоциям и промтом для ИИ.

Репозиторий помогает ИИ-агенту (или человеку) собрать валидную JSON-карточку: описание, `systemPrompt`, 5 приветствий, ролевые правила, лорбук и **уникальный набор каомодзи под характер персонажа**.

---

## Что внутри

| Файл | Назначение |
|---|---|
| [`urv-ai-prompt.md`](./urv-ai-prompt.md) | Промт: трёхэтапная сборка карточки `urv-char` v2 (уточнение → план → JSON) |
| [`KAOMOJI-CHEATSHEET.md`](./KAOMOJI-CHEATSHEET.md) | Шпаргалка: анатомия каомодзи, 25 эмоций, 12 архетипов, правила выбора, источники |
| [`data/kaomoji-curated.json`](./data/kaomoji-curated.json) | Машиночитаемый набор: 296 отобранных каомодзи по эмоциям и архетипам |
| [`data/kaomoji-full.json`](./data/kaomoji-full.json) | Полная база: **41 596** каомодзи в **535** категориях |
| [`data/LICENSE-kaomoji-collection`](./data/LICENSE-kaomoji-collection) | Лицензия исходного датасета (MIT, Kaomojiya) |
| [`THIRD-PARTY-NOTICES.md`](./THIRD-PARTY-NOTICES.md) | Атрибуция и источники |

---

## Быстрый старт

1. Открой `urv-ai-prompt.md` в ИИ-агенте с доступом к файлам (OpenCode, Claude Code, Cursor, Codex CLI и т.п.).
2. Агент задаст 6 уточняющих вопросов (персонаж, язык, роль `{{user}}`, динамика, каомодзи, приветствия).
3. Утверди план сборки.
4. Получи готовый `<Character_Name_Latin>_Profile.json`, проверенный на валидность.

Для чата без доступа к файлам промт сам переключается на вывод JSON одним блоком кода.

### Пример запроса агенту

> Собери карточку по `urv-ai-prompt.md`. Персонаж: Luce Rubis. Язык: русский. `{{user}}` — оригинальный персонаж, новый напарник. Каомодзи — да, подбери по шпаргалке `KAOMOJI-CHEATSHEET.md`.

---

## Каомодзи: как это работает

- **5–8 лиц на карточку**, по 1–2 на ведущую эмоцию персонажа.
- **Один каомодзи в конце каждой реплики** `{{char}}` — включая все 5 приветствий и примеры диалога.
- Лицо записывается вместе со смыслом: `(￢_￢) — скепсис`, `(⁄ ⁄•⁄ω⁄•⁄ ⁄) — сильное смущение`.
- В JSON обратные слэши и кавычки экранируются: `\\(^o^)/`, `\\"`.

Полные правила — в [`KAOMOJI-CHEATSHEET.md`](./KAOMOJI-CHEATSHEET.md), разделы 5–6.

### Формат `kaomoji-curated.json`

```json
{
  "version": 1,
  "sections": [
    {
      "slug": "anger",
      "title_ru": "Злость",
      "description": "гнев, крик, «да как ты!»",
      "kaomoji": ["(╬ Ò﹏Ó)", "(＃`Д´)"]
    }
  ],
  "archetypes": [
    {
      "slug": "tsundere",
      "title_ru": "Цундере",
      "description": "ворчит и отнекивается, но смущается",
      "kaomoji": ["(￣^￣)", "(｀へ´)"]
    }
  ]
}
```

Подходит для загрузки в агента, скрипты и собственные генераторы карточек.

---

## Формат карточки

`urv-char` v2 — JSON с ключами `type`, `version`, `data`. В `data` входят:

- `name`, `avatar`, `description`;
- `systemPrompt` с блоками `[Character("...")]`, `[Roleplay Rules]`, `[Examples]`;
- `profile` (внешность дублирует блок `[Character]`);
- `firstMessage` — ровно 5 приветствий;
- `userOverride` — роль `{{user}}`;
- `lorebook` — 2–3 записи по 11 обязательных полей;
- `tags`, `npcs`, `customSections`, `exampleDialogue`.

Полный шаблон — в конце `urv-ai-prompt.md`.

---

## Источники и лицензии

- Код, промт и шпаргалка — **MIT**, см. [`LICENSE`](./LICENSE).
- `data/kaomoji-full.json` — датасет [kaomojiya-collection](https://github.com/kaomojiya-collection/kaomoji-collection), **MIT © 2026 Kaomojiya**, лицензия сохранена в [`data/LICENSE-kaomoji-collection`](./data/LICENSE-kaomoji-collection).
- Справочники, использованные при отборе (kaomoji.ru, japaneseemoticons.org, kaomojikan, Piliapp и др.), перечислены в [`THIRD-PARTY-NOTICES.md`](./THIRD-PARTY-NOTICES.md) и в разделе 7 шпаргалки.

---

## Структура

```text
urv-char-kit/
├── README.md
├── LICENSE
├── THIRD-PARTY-NOTICES.md
├── urv-ai-prompt.md
├── KAOMOJI-CHEATSHEET.md
└── data/
    ├── kaomoji-curated.json
    ├── kaomoji-full.json
    └── LICENSE-kaomoji-collection
```

---

Автор: [Roflshockie](https://github.com/Roflsockie). Issues и pull requests приветствуются: новые эмоции, архетипы и исправления каомодзи.
