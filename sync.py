import os
import re
import hashlib
import requests
from bs4 import BeautifulSoup
from gtts import gTTS

PHONE_NUMBER = os.environ["NAME"]
PASSWORD = os.environ["PASS"]
EXTENSION = "2/2/1"
CHANNEL_NAME = "danielamram3"
MAX_MESSAGES = 5
HASH_FILE = "last_hash.txt"

def main():
    res = requests.get(f"https://t.me/s/{CHANNEL_NAME}", headers={"User-Agent": "Mozilla/5.0"}, timeout=15)
    soup = BeautifulSoup(res.text, "html.parser")
    msgs = soup.find_all("div", class_="tgme_widget_message_text")
    
    if not msgs:
        print("לא נמצאו הודעות בערוץ.")
        return

    recent = list(reversed(msgs[-MAX_MESSAGES:]))
    cleaned_posts = []
    
    for m in recent:
        text = m.get_text(separator=" ")
        text = re.sub(r'https?://\S+', '', text)
        text = re.sub(r'\s+', ' ', text).strip()
        if text:
            cleaned_posts.append(text)

    current_hash = hashlib.md5("".join(cleaned_posts).encode('utf-8')).hexdigest()
    
    last_hash = ""
    if os.path.exists(HASH_FILE):
        with open(HASH_FILE, "r") as f:
            last_hash = f.read().strip()

    if current_hash == last_hash:
        print("אין עדכונים חדשים.")
        return

    print("זוהו הודעות חדשות! מעלה לימות המשיח...")

    for idx, post_text in enumerate(cleaned_posts):
        local_file = f"temp_{idx}.mp3"
        tts = gTTS(text=post_text, lang='iw')
        tts.save(local_file)

        yemot_filename = f"{idx:03d}.mp3"
        with open(local_file, "rb") as f:
            resp = requests.post(
                "https://www.call2all.co.il/ym/api/UploadFile",
                data={
                    "token": f"{PHONE_NUMBER}:{PASSWORD}",
                    "path": f"ivr2:{EXTENSION}/{yemot_filename}",
                    "convertAudio": "1"
                },
                files={"file": f}
            )
        print(f"הועלה {yemot_filename}: {resp.json().get('responseStatus')}")

    with open(HASH_FILE, "w") as f:
        f.write(current_hash)
    print("הסנכרון הושלם!")

if __name__ == "__main__":
    main()
