# YouTube Shorts AI Agent

Агент сам делает и публикует YouTube Shorts на английском.
Ниша по умолчанию: **«Philosophy in 60 seconds»** (мысленные эксперименты, парадоксы, идеи философов).

```
ИИ (Gemini / Groq / Ollama) выбирает тему (без повторов) → пишет сценарий, заголовок, описание, теги
   → озвучка (Edge TTS, бесплатно) → стоковое видео под каждую сцену (Pexels, бесплатно)
   → монтаж 1080×1920 + анимированные субтитры + фоновая музыка
   → загрузка на YouTube (Data API v3)
```

## Что нужно

| Что | Где взять | Цена |
|---|---|---|
| Python 3.10+ и **ffmpeg** | python.org, ffmpeg.org (`winget install ffmpeg` / `brew install ffmpeg`) | бесплатно |
| `LLM_API_KEY` | **Gemini**: aistudio.google.com/apikey (или Groq: console.groq.com/keys) | бесплатно / кредиты Google AI Pro |
| `PEXELS_API_KEY` | pexels.com/api | бесплатно |
| `client_secret.json` | Google Cloud Console (см. ниже) | бесплатно |

## Установка

```bash
pip install -r requirements.txt
cp .env.example .env        # и впишите ключи
```

## Подключение YouTube (один раз)

1. https://console.cloud.google.com → создайте проект → **APIs & Services → Library** → включите **YouTube Data API v3**.
2. **OAuth consent screen**: тип *External*, добавьте свою почту в *Test users*.
   Затем нажмите **Publish app** (статус *In production*). Иначе токен будет истекать каждые 7 дней.
3. **Credentials → Create credentials → OAuth client ID → Desktop app** → скачайте JSON,
   положите в корень проекта как `client_secret.json`.
4. Запустите `python main.py --auth` и войдите в Google-аккаунт канала. Появится `token.json`.

### ⚠️ Важно: публичная публикация через API

YouTube **автоматически делает приватными** все видео, загруженные через API из
непроверенного проекта Google Cloud (созданного после 28.07.2020). Обжаловать это нельзя.
Чтобы видео выходили **сразу публично**, проект должен пройти бесплатный аудит:
**YouTube API Services — Audit and Quota Extension Form**
(https://support.google.com/youtube/contact/yt_api_form).

Пока аудит не пройден:
- поставьте `PRIVACY_STATUS=private` и публикуйте вручную в YouTube Studio (1 клик), **или**
- используйте `--no-upload` и загружайте `final.mp4` сами.

Лимит по умолчанию: 100 загрузок в день, этого с запасом хватит.

## Запуск

```bash
python main.py --no-upload              # тест: только сделать видео (output/…/final.mp4)
python main.py                          # сделать и опубликовать
python main.py --topic "Plato's Cave"   # своя тема
python main.py --count 3                # три Shorts подряд
```

Каждый запуск создаёт папку `output/<дата>-<тема>/` с файлами `script.json`, `subs.ass` и `final.mp4`.
Опубликованные темы записываются в `data/history.json`, поэтому агент их не повторяет.

## Автопубликация каждый день (GitHub Actions, бесплатно)

1. Загрузите проект в **приватный** репозиторий GitHub (без `.env`, `token.json` и `client_secret.json`, они уже в `.gitignore`).
2. **Settings → Secrets and variables → Actions** → добавьте:
   - `LLM_API_KEY`: ключ Gemini
   - `PEXELS_API_KEY`
   - `YT_CLIENT_ID`, `YT_CLIENT_SECRET`: из OAuth-клиента Google Cloud
   - `YT_REFRESH_TOKEN`: получите в https://developers.google.com/oauthplayground
     (⚙ → *Use your own OAuth credentials*, scope `https://www.googleapis.com/auth/youtube.upload`,
     *Authorize APIs* → *Exchange authorization code for tokens* → скопируйте Refresh token).
     Вместо этих трёх можно задать один секрет `YT_TOKEN_JSON`: содержимое `token.json` после `python main.py --auth`.
3. Готово. `.github/workflows/daily-short.yml` выпускает 2 Short в день в 04:17 и 21:17
   по Ташкенту: это вечер на восточном побережье США и обед на восточном. Ручной запуск: вкладка **Actions → Run workflow**.

### Внешний таймер (Outside timer): выпуск без лимита Claude

Расписание GitHub часто опаздывает на 1–6 часов. Поэтому раз в час workflow будит внешний
бесплатный таймер, и ему не нужен лимит Claude. Каждый такой запуск проходит через ту же проверку
(`shorts_agent/slots.py`) и делает ролик, только если он положен по плану, так что лишние запуски безвредны.

1. **Токен GitHub** (Settings → Developer settings → Fine-grained tokens → Generate new token):
   доступ только к репозиторию `youtube-shorts-agent`, разрешение **Actions: Read and write**,
   больше ничего. Срок до года: перед окончанием срока нужно выпустить новый и заменить его в таймере.
2. **Задание в cron-job.org** (Create cronjob):
   - URL: `https://api.github.com/repos/sss1113sss/youtube-shorts-agent/actions/workflows/daily-short.yml/dispatches`
   - Расписание: каждый час в 17 минут, часовой пояс Asia/Tashkent.
   - Advanced → Request method **POST**, заголовки:
     `Accept: application/vnd.github+json`, `X-GitHub-Api-Version: 2022-11-28`,
     `Authorization: Bearer <токен из шага 1>`.
   - Request body: `{"ref":"main","inputs":{"mode":"slot"}}`
   - Успешный ответ GitHub: **204**. Включите письмо о сбоях задания.
3. Проверка: Actions → «YouTube Shorts 2 times a day» → запуск с событием *workflow_dispatch*,
   в задании *gate* строка `Due now: ...`.

## Gemini и подписка Google AI Pro

Подписка Google AI Pro **не делает API-запросы бесплатными сама по себе**: API оплачивается отдельно,
через Google Cloud. Но в подписку входят **ежемесячные кредиты Google Cloud**, и их можно тратить на Gemini API.
Агенту нужно ~1–3 тыс. токенов на видео, поэтому даже бесплатного уровня обычно хватает.

1. Откройте https://aistudio.google.com под аккаунтом с подпиской → **Get API key → Create API key**.
   Вставьте ключ в `.env` как `LLM_API_KEY`. Этого уже достаточно для работы на бесплатном уровне.
2. (Необязательно) Чтобы тратить кредиты подписки: в AI Studio нажмите **Claim Google Cloud Credits**
   (или developers.google.com/program/my-benefits) и привяжите billing-аккаунт к проекту ключа.
   Тогда будут доступны лимиты выше, и ваши запросы не пойдут на обучение моделей Google.
3. Имена моделей у Google меняются. `gemini-flash-latest` всегда указывает на актуальную Flash-модель.
   Другую модель из списка в AI Studio можно задать через `LLM_MODEL`.

## Какой ИИ выбрать

| `LLM_PROVIDER` | Модель по умолчанию | Плюсы | Минусы |
|---|---|---|---|
| `groq` | `openai/gpt-oss-120b` | очень быстро, ключ без карты | дневные лимиты (для 1–5 видео в день хватает) |
| `gemini` (по умолчанию) | `gemini-flash-latest` | хорошее качество текста | на бесплатном тарифе Google может использовать запросы для обучения |
| `ollama` | `qwen3:8b` | полностью локально, без ключа и лимитов | нужен компьютер с 8–16 ГБ ОЗУ, не работает в GitHub Actions |

Модель можно сменить через `LLM_MODEL`. Подойдёт любой сервис с OpenAI-совместимым API: `LLM_PROVIDER=custom` + `LLM_BASE_URL`.

## Настройка

Всё меняется в `.env`:
- Рубрики меняются сами (космос, животные, океан, наука, тело и мозг, история, изобретения,
  чудеса света, загадки): агент берёт ту, что дольше всех не выходила. Список в `shorts_agent/plan.py`.
- Каждый 3-й день вместо обычных роликов выходит мультик из 3 серий (Part 1/3, 2/3, 3/3).
  Частота: переменная `STORY_EVERY_DAYS` (0 = выключить мультики).
- `CHANNEL_NICHE`: если задать, рубрики отключаются и все ролики будут на эту одну тему
- `TTS_VOICE`: голос (`en-US-AndrewNeural`, `en-US-AriaNeural`, `en-GB-RyanNeural`…; полный список: `edge-tts --list-voices`)
- `PRIVACY_STATUS`: `public` / `unlisted` / `private`
- Фоновая музыка: положите свои `.mp3` без авторских прав (например, из YouTube Audio Library) в `assets/music/`

## Советы для роста канала

- YouTube не монетизирует однотипный «конвейерный» контент. Чаще смотрите сценарии, меняйте нишу
  и добавляйте свою ценность: факты должны быть точными, а подача живой.
- 1–2 Shorts в день лучше, чем 10.
- Через 2–3 недели посмотрите, какие темы набрали больше просмотров, и уточните `CHANNEL_NICHE`.

## Структура

```
main.py                    оркестратор (CLI)
shorts_agent/writer.py     ИИ: тема + сценарий + метаданные (с самопроверкой)
shorts_agent/voice.py      озвучка + тайминги слов
shorts_agent/visuals.py    стоковые видео Pexels
shorts_agent/captions.py   анимированные субтитры
shorts_agent/render.py     монтаж ffmpeg
shorts_agent/youtube.py    авторизация и загрузка
```

## AnyModel: анимированные мультяшные сцены

С ключом `ANYMODEL_API_KEY` (секрет GitHub) агент делает всё через anymodel.org:
сценарий пишет `pg/deepseek-v4.1-flash`, каждую сцену рисует бесплатная `am/flux.2-klein-4b`,
затем `xai/grok-imagine-video` (480p) оживляет картинку в короткий мультклип.
Секунда клипа стоит ~125 000 токенов баланса. Если баланса не хватает или сервис видео занят,
сцена остаётся AI-картинкой с движением камеры, и видео всё равно публикуется.
Отключить платную анимацию: переменная `ANYMODEL_ANIMATE=0`.

## Format v2 (с 19.12.2026, после анализа канала)

Агент по умолчанию делает ролики **одного рассказчика (Ollie)** длиной 40–65 секунд и чередует
три формата, чтобы канал не выглядел одним шаблоном (YouTube не монетизирует «шаблонные сюжеты»):

| Формат | Что это | Длина |
|---|---|---|
| `lesson` | финансовая грамотность: одна идея (сложный процент, инфляция, подушка безопасности) с примером в цифрах | 40–55 с |
| `idea` | одна реальная бизнес-идея: на чём зарабатывает, сколько стоит старт, в чём подвох | 45–60 с |
| `story` | правдивая история про деньги или бизнес с уроком в конце | 50–60 с |
| `check` | Ollie проверяет то, во что верят про деньги (кредиты, аренда, накопления): вердикт, почему, что делать | 35–45 с |

Темы только финансы, финансовая грамотность и бизнес-идеи (с 20.12.2026). Без советов куда вкладывать,
без обещаний дохода, без крипты и трейдинга.

Что убрано: реплики Buddy посреди истории и фиксированная фраза в конце (на ней зрители листали дальше),
маскот-сова в углу, надписи на AI-картинках (выходили с ошибками).
Код: `shorts_agent/formats.py`. Старый формат: переменная `VIDEO_FORMAT=dialogue`.
Один формат принудительно: переменная `FORMAT_V2=lesson|idea|story|check`.

## Ollie & Buddy episodes (since 2026-12-29)

2 quality videos a week instead of 2 Shorts a day: Wednesday and Saturday 04:17 Tashkent
(Tuesday and Friday 6:17 PM Eastern), see `shorts_agent/slots.py`. While `data/paused.txt`
exists, nothing is published.

Each episode (`shorts_agent/duo.py`, `VIDEO_FORMAT=duo`) is a ~1 minute (55-75 s) conversation:
Buddy believes an everyday money trick, Ollie checks it: the origin story with a place and a
year, how it works today with real numbers, a myth answered honestly, one practical rule, and
the closing line "Buddy believes. Ollie checks." Both heroes are drawn into almost every scene,
also into the past like time travellers (the owner's sample), from
`assets/characters`. Voices: Ollie = Brian (the What If agent's narrator), Buddy = Andrew,
a little faster and higher. Title = the trick's name in 2-5 words plus 3-4 hashtags; the name
also shows big on the first frames.

Why: 51 near-identical one-narrator Shorts over still pictures got almost no views, while a
channel with the same kind of idea grows with 2-3 polished ~2-minute episodes a week, the same
two heroes in every frame and a fixed story shape. Our own best video was an Ollie + Buddy one.

### Animated fact card

The key fact of an episode ("1958, FRESNO") is an animated card (`shorts_agent/motion.py`): letters
rise from behind an edge and a yellow line draws under them. It is drawn with Pillow and ffmpeg, so
it costs nothing and needs no new key. If a line is too short to read the card, it stays on
screen into the next scene. If the animation fails, the old plain card is used. To switch it off,
set `PLATE_STYLE=simple`. Style rules: `MOTION.md` and `brand.md`.
