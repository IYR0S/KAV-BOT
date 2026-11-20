import os
import re
import hashlib
import requests
from bs4 import BeautifulSoup
from gtts import gTTS

PHONE_NUMBER = os.environ["NAME"]
PASSWORD = os.environ["PASS"]
MAX_MESSAGES = 5

# מיפוי הערוצים לשלוחות תחת 2/2
CHANNELS = {
    "barcamaniail": "2/2/1",      # בארסה מאניה
    "BarcaOnlineChannel": "2/2/2", # בארסה אונליין
    "madrid_behind": "2/2/5",     # מאחורי הקלעים
    "realmadrid_il": "2/2/6",     # גלקטיקוס
    "madridismoISR": "2/2/7",     # מדרידיסימו
    "israelrealmadrid": "2/2/8",  # ריאל מדריד ישראל
    ,    # הסר את הסולמית והתאם שלוחה אם תרצה לשמור גם אותו
}

def sync_channel(channel_name, extension):
    hash_file = f"last_hash_{channel_name}.txt"
    print(f"--- בודק ערוץ: {channel_name} (שלוחה {extension}) ---")
    
    try:
        res = requests.get(f"https://t.me/s/{channel_name}", headers={"User-Agent": "Mozilla/5.0"}, timeout=15)
        soup = BeautifulSoup(res.text, "html.parser")
        msgs = soup.find_all("div", class_="tgme_widget_message_text")
        
        if not msgs:
            print(f"לא נמצאו הודעות בערוץ {channel_name}.")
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
        if os.path.exists(hash_file):
            with open(hash_file, "r") as f:
                last_hash = f.read().strip()

        if current_hash == last_hash:
            print(f"אין עדכונים חדשים ב-{channel_name}.")
            return

        print(f"זוהו הודעות חדשות ב-{channel_name}! מעלה לשלוחה {extension}...")

        for idx, post_text in enumerate(cleaned_posts):
            local_file = f"temp_{channel_name}_{idx}.mp3"
            tts = gTTS(text=post_text, lang='iw')
            tts.save(local_file)

            yemot_filename = f"{idx:03d}.mp3"
            with open(local_file, "rb") as f:
                resp = requests.post(
                    "https://www.call2all.co.il/ym/api/UploadFile",
                    data={
                        "token": f"{PHONE_NUMBER}:{PASSWORD}",
                        "path": f"ivr2:{extension}/{yemot_filename}",
                        "convertAudio": "1"
                    },
                    files={"file": f}
                )
            print(f"  הועלה {yemot_filename} לשלוחה {extension}: {resp.json().get('responseStatus')}")

        with open(hash_file, "w") as f:
            f.write(current_hash)
        print(f"הסנכרון עבור {channel_name} הושלם!")

    except Exception as e:
        print(f"שגיאה בסנכרון הערוץ {channel_name}: {e}")

def main():
    for channel, ext in CHANNELS.items():
        sync_channel(channel, ext)

if __name__ == "__main__":
    main()
