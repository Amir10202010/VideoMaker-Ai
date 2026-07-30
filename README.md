<div align="center">

# VideoMaker-Ai

**Send a topic to a Telegram bot and get back a finished short-form video — script, voiceover, word-by-word subtitles and all.**

A small Python pipeline that chains Gemini, ElevenLabs, Whisper and FFmpeg: the AI writes a ~250-word monologue, speaks it, transcribes its own speech to recover word-level timings, and burns those words onto a looping background clip as karaoke-style captions.

![Python](https://img.shields.io/badge/Python-3776AB?style=flat&logo=python&logoColor=white)
![Google Gemini](https://img.shields.io/badge/Google%20Gemini-8E75B2?style=flat&logo=googlegemini&logoColor=white)
![ElevenLabs](https://img.shields.io/badge/ElevenLabs-000000?style=flat&logo=elevenlabs&logoColor=white)
![Whisper](https://img.shields.io/badge/Whisper-412991?style=flat&logo=openai&logoColor=white)
![FFmpeg](https://img.shields.io/badge/FFmpeg-007808?style=flat&logo=ffmpeg&logoColor=white)
![Telegram](https://img.shields.io/badge/Telegram-26A5E4?style=flat&logo=telegram&logoColor=white)

</div>

## The pipeline

Everything below is one call to `generate_video_by_topic(topic)` in `main.py`, triggered by `/video <topic>` in the bot.

```
/video <topic>
      │
      ▼
 Gemini 2.0 Flash ──► script          ~250 words, streamed, retries on 503
      │
      ▼
 ElevenLabs ────────► topic.wav       (eleven_flash_v2_5)
      │
      ▼
 Whisper "base" ────► word timings    (transcribes the audio it just made)
      │
      ▼
 .ass writer ───────► subtitles.ass   (720×1280, one word per line, centered)
      │
      ▼
 FFmpeg ────────────► final.mp4       (subs burned onto fon.mp4, audio mixed)
      │
      ▼
 content/videoN.mp4 ─► Telegram
```

1. **Topic.** You supply it with `/video <topic>`. `topics.json` keeps the list of topics already used; `generate_new_topic()` can ask Gemini for a fresh unused one (it lives in `main.py` but isn't bound to a bot command yet).
2. **Script.** `gemini-2.0-flash` writes a monologue for the topic — temperature 0.9, streamed, with a retry loop that backs off when the model returns 503.
3. **Voice.** The script is POSTed to the ElevenLabs text-to-speech endpoint with your `VOICE_ID` and saved as **`topic.wav`**.
4. **Timings.** Whisper (`base`) transcribes that same wav with `word_timestamps=True` — this is how the captions stay in sync without any manual alignment.
5. **Subtitles.** Each word becomes one `Dialogue` line in **`subtitles.ass`** — 720×1280 canvas, Arial 80 bold, screen-centered via `{\an5}`. Bare punctuation is skipped.
6. **Burn.** FFmpeg mixes the background clip's audio with the narration (`amix`, volume 1.5), applies the `ass` filter, and encodes to **`final.mp4`** — libx264, `-preset veryslow`, CRF 18, AAC 256k.
7. **Deliver.** `final.mp4` is renamed to the next free `content/videoN.mp4`, the temp wav and ass files are deleted, the topic is appended to `topics.json`, and `run.py` sends the result back over Telegram.

## Running it

```bash
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
python run.py
```

You also need:

- **FFmpeg** installed and on your `PATH` (`brew install ffmpeg` / `apt install ffmpeg`). It is a system dependency — `pip` will not bring it in, and Whisper needs it too.
- **`fon.mp4`** — the background clip, in the repo root. It is not committed; supply your own vertical video, long enough to cover the narration.
- **Credentials.** Copy `.env.example` to `.env`, fill it in, and export it into your shell (`set -a; source .env; set +a`). Required: `GEMINI_API_KEY`, `ELEVENLABS_API_KEY`, `VOICE_ID`, `BOT_TOKEN`, `USER_ID`.
- **A local Telegram Bot API server** on `http://localhost:8081` — `run.py` talks to that address, not to `api.telegram.org`. Telegram's public API caps bot uploads at 50 MB; a self-hosted [Bot API server](https://github.com/tdlib/telegram-bot-api) raises the limit, which these videos need. Files over 50 MB are sent with `sendDocument` instead of `sendVideo` so they arrive uncompressed.

Bot commands: `/start`, `/video <topic>`, `/topics`.

## Status

A personal automation project — built to stop hand-editing the same kind of short video over and over. It runs manually on a laptop, isn't deployed anywhere, and its prompts and generated scripts are in Russian. Expect rough edges: generation is slow (`-preset veryslow` does exactly what it says), and there is no queue, no retry-on-crash and no persistence beyond `topics.json`.

---

Built by [Amirkhan Sagyndyk](https://github.com/Amir10202010).
