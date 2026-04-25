import requests
import time
import os
import main

BOT_TOKEN = "6476705045:AAEfrpcQ0qPqK8fQGv_12rAf0hI0El967qk"
USER_ID = 1049516806  # число, не строка
API_URL = f"http://localhost:8081/bot{BOT_TOKEN}"

def send_message(chat_id, text):
    url = f"{API_URL}/sendMessage"
    data = {"chat_id": chat_id, "text": text}
    requests.post(url, data=data)

def send_video(chat_id, video_path):
    filesize = os.path.getsize(video_path)
    url = f"{API_URL}/sendVideo" if filesize <= 50*1024*1024 else f"{API_URL}/sendDocument"
    with open(video_path, "rb") as f:
        files = {"video" if filesize <= 50*1024*1024 else "document": f}
        data = {"chat_id": chat_id}
        r = requests.post(url, data=data, files=files)
    return r.ok

def handle_update(update):
    message = update.get("message")
    if not message:
        return
    text = message.get("text", "")
    chat_id = message["chat"]["id"]

    if text.startswith("/start"):
        send_message(chat_id, "Привет! Это приложение для создания видео")
        return

    if text.startswith("/video"):
        parts = text.split(maxsplit=1)
        if len(parts) < 2:
            send_message(chat_id, "❗️ Пожалуйста, укажи тему после команды /video")
            return
        topic = parts[1].strip()
        send_message(chat_id, f"🎬 Начинаю генерацию видео по теме: {topic}")
        try:
            video_path = main.generate_video_by_topic(topic)
            send_message(chat_id, "✅ Видео готово! Отправляю...")
            sent = send_video(chat_id, video_path)
            if sent:
                send_message(chat_id, "🎉 Видео отправлено!")
            else:
                send_message(chat_id, "❌ Ошибка при отправке видео.")
        except Exception as e:
            send_message(chat_id, f"❌ Ошибка генерации видео: {e}")

    elif text.startswith("/topics"):
        topics = main.load_topics()
        if not topics:
            send_message(chat_id, "Список тем пуст.")
        else:
            chunk_size = 4000
            full_text = "Использованные темы:\n" + "\n".join(f"- {t}" for t in topics)
            for i in range(0, len(full_text), chunk_size):
                send_message(chat_id, full_text[i:i+chunk_size])


def main_loop():
    offset = None
    while True:
        params = {"timeout": 30, "offset": offset}
        try:
            resp = requests.get(f"{API_URL}/getUpdates", params=params, timeout=35)
            result = resp.json()
            if result.get("ok"):
                updates = result.get("result", [])
                for update in updates:
                    offset = update["update_id"] + 1
                    handle_update(update)
        except Exception as e:
            print(f"[!] Ошибка в основном цикле: {e}")
            time.sleep(5)

if __name__ == "__main__":
    print("[*] Запускаю Telegram бот...")
    main_loop()
