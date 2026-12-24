# URV Cards — Android

Android-версия URV Cards: импорт карточек с Chub, перевод через DeepL и форки в формате urv-char v2. Написана на шаблоне [ZeroUI](https://github.com/Xocio/ZeroUI) (дизайн-система `:kit`, тёмная тема Miuix), интерфейс на русском. Логика портирована с десктопной Rust-версии в `tools/urv-cards-rs` этого же репозитория.

- Пакет: `com.roflsockie.urvcards`, версия 0.1.0 (debug).
- Экраны: **Каталог** (обложки, бейджи EN/RU, вкладки Все/Форки/Исходники, поиск), **Импорт с Chub**, **Настройки** (ключ DeepL).

## Что умеет

- Импорт: ссылка `https://chub.ai/characters/<creator>/<slug>` или просто `<creator>/<slug>`; карточка скачивается с `gateway.chub.ai` и сразу сохраняется в `Download/cards/sources/<Title>_Source.json`.
- Форк: кнопка «Форк» на исходнике — конвертация в URV, перевод DeepL (включая имя, теги и lorebook), эталонное `reminderMessage`, проверка карточки, запись в `Download/cards/forks/`, обновление `forks.json`. При ошибке форк останавливается и ничего не записывает. `{{user}}`/`{{char}}` и разметка защищены от DeepL токенами и восстанавливаются после перевода.
- Проверка карточки: обязательные поля urv-char v2, профиль, пустой `userOverride`, эталонное напоминание, отсутствие разметки Chub в `systemPrompt`, повторов длинных абзацев между полями. Латинское собственное имя (DeepL может оставить название как есть) ошибкой не считается — имя должно быть только непустым.
- Обложки: скачиваются при импорте в `cache/covers/` и показываются из локального кэша; иконка приложения — красная «U» с десктопной версии.
- Папка карточек по умолчанию: `/storage/emulated/0/Download/cards` (`sources/`, `forks/`, `forks.json`, `cache/covers/`). На Android 11+ запись идёт через MediaStore без ручных разрешений; старые файлы, лежащие по ошибочному пути `Download/cards/cards/...`, читаются оттуда же (fallback), не удаляются.

## Ключ DeepL

Ключ **никогда не хранится в Git**. Значение по умолчанию для форков берётся из игнорируемого `local.properties` в корне проекта:

```properties
DEEPL_KEY=ваш-ключ
```

`app/build.gradle.kts` читает `DEEPL_KEY` из `local.properties` и отдаёт в `BuildConfig.DEFAULT_DEEPL_KEY` (пусто, если файла нет). В приложении ключ можно изменить в «Настройках» — он сохраняется в SharedPreferences устройства и в поле показывается маскированным.

## Сборка (Termux, телефон)

Нужны JDK 21 и Android SDK 37 (platform `android-37.2`, build-tools 37):

```bash
cd tools/urv-cards-android
# local.properties уже содержит sdk.dir=... и при необходимости DEEPL_KEY=...
JAVA_HOME=$PREFIX/lib/jvm/java-21-openjdk ANDROID_HOME=$HOME/android-sdk \
  ./gradlew :app:assembleDebug :app:testDebugUnitTest --no-daemon
```

Готовый APK: `app/build/outputs/apk/debug/app-debug.apk`. На устройстве Ogi он также лежит в `/storage/emulated/0/Download/urv-cards-debug.apk`. APK с ключом из `local.properties` в GitHub не публикуется; в репозитории лежит только keyless-сборка `dist/urv-cards-android-0.1.0-debug-nokey.apk` (собрана с пустым `DEEPL_KEY`, ключа в APK нет) — для работы нужно ввести ключ DeepL в «Настройки» приложения.
