Статус: рабочая версия, бета.

Работает:
- каталог с обложками и поиском
- две вкладки (`Входные`, `Готовые`) с метками формата, языка и напоминания
- конвертация чужого формата в urv
- напоминание (эталонная строка только в `reminderMessage`)
- проверка полей
- одна папка `output`
- кнопки `На главную`, `Открыть input`, `Открыть output`, `Копировать лог`

Ещё нет:
- перевод карточек через внешний сервис

# URV Cards

Программа для карточек персонажей: конвертация формата, перевод, напоминание о формате.
Работает на Windows и в Android (Termux).

## Windows
1. Установи Python с python.org (галочка "Add python.exe to PATH").
2. Двойной клик по `urv.bat`. Окно браузера откроется само.

## Android / Termux
```
pkg install python
bash urv
```

## Перевод
Положи ключ Inferway в `config.json` рядом с `urv.py`:
```json
{ "inferway_key": "ТВОЙ_КЛЮЧ", "inferway_base": "https://api.inferway.ai/v1",
  "model": "inferway/qwen3.8-27b-uncensored" }
```
Без ключа работают конвертация и напоминание, перевод недоступен.

## Командная строка
```
python3 urv.py convert  <файл|папка> --out output
python3 urv.py translate <файл|папка> --out output
python3 urv.py check    <файл|папка>
```

Скопируйте `config.example.json` в `config.json` и при необходимости измените значения.
