# 5-Minute Shorts-agent

Deze agent maakt **elke maandag automatisch 3 faceless Shorts** en zet ze **privé** op je YouTube-kanaal. Jij kijkt ze terug en drukt zelf op "Publiceren". Zo houd je altijd de laatste klik.

## Wat de agent doet

| Stap | Wat er gebeurt | Dienst |
|---|---|---|
| 1 | Kiest op volgorde een huishoud-, een gezins- en een ontspannings-Short (3 oefeningen van 30 sec) uit `agent/topics.yaml`. Is een groep op, dan bedenkt Claude zelf een passend onderwerp. | Claude |
| 2 | Maakt een Amerikaans-Engelse voiceover per scène | ElevenLabs |
| 3 | Zoekt passende faceless stockbeelden (handen, keuken, wasmand…) | Pixabay (gratis) |
| 4 | Monteert een verticale video (1080×1920) met grote tekst, ondertitels, je koraal timer en het "5-MINUTE"-label | ffmpeg |
| 5 | Zet de video **privé** op YouTube, met titel, beschrijving en hashtags | YouTube |
| 6 | Schrijft een verslag met links en de reactie die je kunt vastzetten | GitHub |

De agent draait gratis op **GitHub Actions**, dus je computer hoeft niet aan te staan.

---

## Eenmalig instellen (ongeveer 1 uur)

Je maakt vier accounts aan en zet de sleutels in GitHub. Een sleutel is een geheime code waarmee de agent namens jou een dienst mag gebruiken. **Deel ze nooit in een chat of e-mail.**

### 1. Claude (scripts schrijven)
1. Ga naar **platform.claude.com**, maak een account en zet tegoed op je account.
2. Ga naar **API Keys** → **Create Key** en kopieer de sleutel. Dit is `ANTHROPIC_API_KEY`.

### 2. ElevenLabs (AI-stem)
1. Maak een account op **elevenlabs.io**. Voor video's waarmee je geld verdient heb je een **betaald abonnement** nodig. Check de actuele voorwaarden.
2. Kies in de **Voice Library** een warme Amerikaanse vrouwenstem en voeg die toe aan je stemmen.
3. Kopieer de **Voice ID** van die stem. Dit is `ELEVENLABS_VOICE_ID`.
4. Ga naar je profiel → **API Keys** → maak een sleutel. Dit is `ELEVENLABS_API_KEY`.

### 3. Pixabay (gratis stockbeelden)
1. Maak een gratis account op **pixabay.com** en log in.
2. Ga naar **pixabay.com/api/docs**. Als je ingelogd bent, staat je persoonlijke sleutel bij het kopje **Parameters**, achter `key`. Dit is `PIXABAY_API_KEY`.

> Heb je al een Pexels-sleutel? Die werkt ook, als `PEXELS_API_KEY`. Pexels geeft op dit moment geen nieuwe sleutels uit, daarom gebruikt de agent standaard Pixabay.

### 4. YouTube (uploaden)
Dit is de langste stap. Neem er rustig de tijd voor.

1. Ga naar **console.cloud.google.com** en maak een nieuw project, bijvoorbeeld "5-Minute agent".
2. Ga naar **APIs & Services → Library**, zoek **YouTube Data API v3** en klik op **Enable**.
3. Ga naar **APIs & Services → OAuth consent screen**:
   - kies **External**, vul de appnaam en je e-mailadres in;
   - voeg bij **Scopes** toe: `https://www.googleapis.com/auth/youtube.upload`;
   - zet de app daarna op **Publish app / In production**. Doe je dat niet, dan stopt de koppeling na 7 dagen.
4. Ga naar **APIs & Services → Credentials → Create credentials → OAuth client ID**:
   - type: **Web application**;
   - bij **Authorized redirect URIs**: `https://developers.google.com/oauthplayground`;
   - kopieer de **Client ID** (`YT_CLIENT_ID`) en het **Client secret** (`YT_CLIENT_SECRET`).
5. Ga naar **developers.google.com/oauthplayground**:
   - klik rechtsboven op het tandwiel → vink **Use your own OAuth credentials** aan → plak je Client ID en Client secret;
   - typ links bij scope: `https://www.googleapis.com/auth/youtube.upload` → **Authorize APIs**;
   - log in met het Google-account van je **5-Minute-kanaal**. Zie je "Google hasn't verified this app"? Klik dan op **Advanced → Go to … (unsafe)**. Dat mag, want het is je eigen app;
   - klik op **Exchange authorization code for tokens** en kopieer de **Refresh token**. Dit is `YT_REFRESH_TOKEN`.

> **Belangrijk: de YouTube-controle.** Video's die via een nieuwe, nog niet gecontroleerde Google-app worden geüpload, blijven op **privé vergrendeld**. Dat geldt tot Google je app heeft gecontroleerd met de "YouTube API Services Audit". Die controle vraag je gratis aan via het formulier van Google. Zoek daarvoor op "YouTube API Services audit and quota extension form".
> **In de tussentijd:** download de video's uit GitHub (zie hieronder) en upload ze zelf via de YouTube-app. Dat kost één minuut per video.

### 5. Sleutels in GitHub zetten
1. Open **github.com/Glowyst/GlowyStyle/settings/secrets/actions**.
2. Klik bij het tabblad **Secrets** op **New repository secret** en voeg er zes toe:
   `ANTHROPIC_API_KEY`, `ELEVENLABS_API_KEY`, `PIXABAY_API_KEY`, `YT_CLIENT_ID`, `YT_CLIENT_SECRET`, `YT_REFRESH_TOKEN`
3. Klik bij het tabblad **Variables** op **New repository variable**: `ELEVENLABS_VOICE_ID`.

Heb je YouTube nog niet ingesteld? Geen probleem. De agent maakt de video's dan wel, en je downloadt ze zelf.

---

## Testen

1. Ga naar **github.com/Glowyst/GlowyStyle/actions** → **Make Shorts (5-Minute agent)** → **Run workflow**.
2. Kies **mode: test** → **Run workflow**. Hiervoor zijn geen sleutels nodig. Je krijgt een stille demovideo om te zien of alles werkt.
3. Daarna **mode: no-upload** met **count: 1**. Dan maakt de agent één echte Short, maar uploadt hem niet.
4. Is die goed? Dan kies je **mode: normal**.

**Video's downloaden:** open de run → scrol naar **Artifacts** → klik op `shorts-…`. Je krijgt een zip met de video's. Ze blijven 14 dagen beschikbaar.

---

## Jouw wekelijkse routine (5 minuten)

1. **Maandagochtend** heeft de agent 3 nieuwe Shorts gemaakt.
2. Open **YouTube Studio → Content**. Daar staan ze als **Privé**.
3. Bekijk elke Short. Let op: staat er per ongeluk een gezicht in beeld, klopt de tekst?
4. Plan ze in: **maandag, woensdag en vrijdag om 13:00 Nederlandse tijd** (7:00 in de VS).
5. Zet na het publiceren de **Pinned comment** uit het verslag als eerste reactie en zet die vast.

Het verslag staat in GitHub bij de run, onder **Summary**.

---

## Aanpassen

| Wat | Waar |
|---|---|
| Aantal Shorts per week | `agent/config.yaml` → `shorts_per_run` |
| Dag en tijd waarop de agent draait | `.github/workflows/make-shorts.yml` → `cron` |
| Welke soort Shorts nu gemaakt worden | `agent/config.yaml` → `make_now` (nu: `house`, `family`, `relax`; later ook `beauty`, `mind`) |
| Stem, tempo, beelden en seconden per oefening van de ontspannings-Shorts | `agent/config.yaml` → `relax` |
| Muziek voor de ontspannings-Shorts | Zet muziekbestanden in `agent/music/relax/` (zie de uitleg in die map) |
| Een aparte, zachtere stem voor de ontspannings-Shorts (optioneel) | GitHub-variabele `ELEVENLABS_MEDITATION_VOICE_ID` |
| Nieuwe onderwerpen en volgorde | `agent/topics.yaml`: per groep één regel per idee |
| Kleuren, timer aan/uit, lettertypes | `agent/config.yaml` → `style` |
| Hoe vrolijk/snel de stem klinkt | `agent/config.yaml` → `voice` → `style`, `stability`, `speed` |
| Hoe rustig de beelden bewegen | `agent/config.yaml` → `style` → `footage_speed` (0.85 = iets vertraagd) |
| Achtergrondmuziek | Zet een mp3 uit de YouTube Audio Library in `agent/music/` en vul `music_file` in |
| AI-label op YouTube | `agent/config.yaml` → `synthetic_media` (staat aan bij een AI-stem) |

Een video opnieuw laten maken: verwijder het item uit `agent/state.json`.

## Wat het ongeveer kost
- **GitHub Actions:** gratis. Een run duurt ongeveer 5 tot 10 minuten.
- **Claude:** een paar cent per Short.
- **ElevenLabs:** afhankelijk van je abonnement. Een Short is ongeveer 700 tekens.
- **Pixabay:** gratis.

## Bestanden
```
agent/
├── main.py          ← de agent (stap 1 t/m 6)
├── writer.py        ← Claude maakt het scèneplan
├── media.py         ← stem (ElevenLabs) en beelden (Pixabay of Pexels)
├── editor.py        ← montage (ffmpeg)
├── uploader.py      ← privé uploaden naar YouTube
├── config.yaml      ← instellingen
├── topics.yaml      ← lijst met nieuwe onderwerpen
├── state.json       ← welke Shorts al gemaakt zijn
└── history/         ← scèneplannen van gemaakte Shorts
```
