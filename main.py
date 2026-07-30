import os
import json
import subprocess
import requests
import time
from tempfile import NamedTemporaryFile
from google import genai
from google.genai import types
import whisper

# === CONFIGURATION ===
# All credentials come from the environment — see .env.example
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")
ELEVENLABS_API_KEY = os.getenv("ELEVENLABS_API_KEY", "")
VOICE_ID = os.getenv("VOICE_ID", "")
BOT_TOKEN = os.getenv("BOT_TOKEN", "")
USER_ID = os.getenv("USER_ID", "")

TOPICS_FILE = "topics.json"
AUDIO_FILE = "topic.wav"
VIDEO_TEMPLATE = "fon.mp4"
ASS_FILE = "subtitles.ass"
TEMP_MP4 = "final.mp4"
CONTENT_DIR = "content"

# === INIT GEMINI ===
client = genai.Client(api_key=GEMINI_API_KEY)

# === FUNCTIONS ===
def load_topics():
    try:
        with open(TOPICS_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
            return data.get("used_topics", [])
    except (FileNotFoundError, json.JSONDecodeError):
        return []

def save_topic(new_topic):
    topics = load_topics()
    if new_topic not in topics:
        topics.append(new_topic)
        with open(TOPICS_FILE, "w", encoding="utf-8") as f:
            json.dump({"used_topics": topics}, f, indent=2, ensure_ascii=False)

def generate_content(prompt, model="gemini-2.0-flash", max_tokens=200):
    contents = [types.Content(role="user", parts=[types.Part.from_text(text=prompt)])]
    response = "".join(
        chunk.text for chunk in client.models.generate_content_stream(
            model=model,
            contents=contents,
            config=types.GenerateContentConfig(
                temperature=0.9,
                top_p=0.95,
                top_k=40,
                max_output_tokens=max_tokens,
                response_mime_type="text/plain",
            ),
        ) if chunk.text is not None
    )
    return response.strip()

def generate_content_with_retry(prompt, model="gemini-2.0-flash", max_tokens=200, retries=5, delay=5):
    for attempt in range(retries):
        try:
            return generate_content(prompt, model, max_tokens)
        except Exception as e:
            if "503" in str(e) or "UNAVAILABLE" in str(e):
                print(f"[!] Модель перегружена. Повтор через {delay} секунд... ({attempt+1}/{retries})")
                time.sleep(delay)
            else:
                raise
    raise RuntimeError("Gemini API перегружена. Повторите позже.")

def generate_new_topic(old_topics):
    prompt = f"""
Вот список тем, которые я уже использовал:

{', '.join(old_topics)}

Придумай одну новую уникальную тему-вопрос похожую на эти. Без повторений. Только текст темы-вопроса. И не более 7 слов.
"""
    return generate_content_with_retry(prompt, max_tokens=100)

def generate_script(topic):
    prompt = f"""
Напиши монолог (~250 слов, без заголовков и лишнего текста, только текст для озвучки) на тему "{topic}", но не рассказывай обычные факты, мне нужны Мистика + Психология + Философия. 
Начни с цепляющего интро, затем объяснение темы и пример. Стиль — простой, но не сильно эмоциональный.
"""
    return generate_content_with_retry(prompt, max_tokens=600)

def generate_audio_from_script(script_text, output_file):
    response = requests.post(
        f"https://api.elevenlabs.io/v1/text-to-speech/{VOICE_ID}",
        headers={
            "xi-api-key": ELEVENLABS_API_KEY,
            "Content-Type": "application/json"
        },
        json={
            "text": script_text,
            "model_id": "eleven_flash_v2_5",
            "voice_settings": {"stability": 0.5, "similarity_boost": 0.75}
        }
    )
    with open(output_file, "wb") as f:
        f.write(response.content)

def generate_subtitles(audio_path, ass_path):
    model = whisper.load_model("base")
    result = model.transcribe(audio_path, word_timestamps=True)

    header = """[Script Info]
ScriptType: v4.00+
PlayResX: 720
PlayResY: 1280

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Default,Arial,80,&H00FFFFFF,&H00000000,-1,0,0,0,100,100,0,0,1,2,0,5,10,10,120,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""

    def to_ass_time(seconds):
        h = int(seconds // 3600)
        m = int((seconds % 3600) // 60)
        s = int(seconds % 60)
        cs = int((seconds - int(seconds)) * 100)
        return f"{h}:{m:02d}:{s:02d}.{cs:02d}"

    events = []
    for seg in result.get("segments", []):
        for word in seg.get("words", []):
            text = word["word"].strip()
            if text and not all(c in ",.?!:;–-" for c in text):
                start = to_ass_time(word["start"])
                end = to_ass_time(word["end"])
                line = f"Dialogue: 0,{start},{end},Default,,0,0,0,,{{\\an5}}{text}"
                events.append(line)

    with open(ass_path, "w", encoding="utf-8") as f:
        f.write(header + "\n".join(events))

def combine_video_audio_subs(video_path, audio_path, ass_path, output_path):
    subprocess.run([
        "ffmpeg",
        "-i", video_path,
        "-i", audio_path,
        "-filter_complex",
        "[0:a][1:a]amix=inputs=2:duration=shortest:dropout_transition=0,volume=1.5[aout];"
        f"[0:v]ass={ass_path}[v]",
        "-map", "[v]",
        "-map", "[aout]",
        "-c:v", "libx264",
        "-preset", "veryslow",
        "-crf", "18",
        "-c:a", "aac",
        "-b:a", "256k",
        "-shortest",
        output_path
    ])

def get_next_video_name(directory="content", prefix="video", ext="mp4"):
    os.makedirs(directory, exist_ok=True)
    existing = [f for f in os.listdir(directory) if f.startswith(prefix) and f.endswith(f".{ext}")]
    numbers = [int(f[len(prefix):-len(f".{ext}")]) for f in existing if f[len(prefix):-len(f".{ext}")].isdigit()]
    next_number = max(numbers) + 1 if numbers else 1
    return os.path.join(directory, f"{prefix}{next_number}.{ext}")

# === MAIN WORKFLOW ===
def generate_video_by_topic(topic):
    old_topics = load_topics()
    script = generate_script(topic)

    print("\n[Сценарий]\n", script)
    generate_audio_from_script(script, AUDIO_FILE)
    print("[+] Аудио сгенерировано.")

    generate_subtitles(AUDIO_FILE, ASS_FILE)
    print("[+] Субтитры сгенерированы.")

    combine_video_audio_subs(VIDEO_TEMPLATE, AUDIO_FILE, ASS_FILE, TEMP_MP4)
    print(f"[✓] Видео собрано: {TEMP_MP4}")

    # Переименовываем в следующее имя и перемещаем в content/
    output_file = get_next_video_name()
    os.rename(TEMP_MP4, output_file)
    print(f"[→] Финальный файл: {output_file}")

    # Очистка временных файлов
    for temp in [AUDIO_FILE, ASS_FILE]:
        if os.path.exists(temp):
            os.remove(temp)
            print(f"[×] Удалён временный файл: {temp}")

    save_topic(topic)
    print(f"[✓] Тема сохранена: {topic}")

    return output_file
