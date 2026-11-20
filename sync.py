import os
import re
import hashlib
import requests
from bs4 import BeautifulSoup
from gtts import gTTS

PHONE_NUMBER = os.environ["NAME"]
PASSWORD = os.environ["PASS"]
MAX_MESSAGES = 5

CHANNELS = {
    "idofootball": "2/2/1/0",
    "barcamaniail": "2/2/1/1",
    "BarcaOnlineChannel": "2/2/1/2",
    "TikiTachles1": "2/2/1/3",
    "madrid_behind": "2/2/1/5",
    "realmadrid_il": "2/2/1/6",
    "madridismoISR": "2/2/1/7",
    "israelrealmadrid": "2/2/1/8",
    "antony4u": "2/2/2/0",
    "neto_sport": "2/2/2/1",
    "OlamoShelHacadur1": "2/2/2/2",
    "israellivegoal": "2/2/2/3",
    "Net_Football_on_Telegram": "2/2/2/4",
    "Kaduregeland": "2/2/2/5",
    "tfdchannel": "2/2/3/1",
    "vilensikur": "2/2/3/2",
    "HoleAlKaduregel": "2/2/3/3",
    "sport5israel": "2/2/3/4",
    "NBAstatistics1": "2/2/4/0",
    "Nbalifetime": "2/2/4/1",
    "deni_avdija_israel": "2/2/4/2",
    "BasketballzoneIL": "2/2/4/3",
    "basketballdell": "2/2/4/4",
    "euroleageisraelgiboy": "2/2/4/5",
    "IsraeliBasketbal": "2/2/4/6",
    "pointsinthepaint": "2/2/4/7",
    "DeniAvdijaUpdates": "2/2/4/8",
}

def clean_text(raw_text):
    text = re.sub(r'https?://\S+', '', raw_text)
    text = re.sub(r'[^\u0590-\u05FFa-zA-Z0-9\s.,!?\'"():\-–—%/@#]', '', text)
    text = re.sub(r'\s+', ' ', text).strip()
    return text

def sync_channel(channel_name, extension):
    hash_file = f"last_hash_{channel_name}.txt"
    print(f"Checking channel: {channel_name} -> {extension}")
    
    try:
        res = requests.get(f"https://t.me/s/{channel_name}", headers={"User-Agent": "Mozilla/5.0"}, timeout=15)
        soup = BeautifulSoup(res.text, "html.parser")
        msgs = soup.find_all("div", class_="tgme_widget_message_text")
        
        if not msgs:
            print(f"No messages found in {channel_name}.")
            return

        recent = list(reversed(msgs[-MAX_MESSAGES:]))
        cleaned_posts = []
        
        for m in recent:
            text = clean_text(m.get_text(separator=" "))
            if text:
                cleaned_posts.append(text)

        current_hash = hashlib.md5("".join(cleaned_posts).encode('utf-8')).hexdigest()
        
        last_hash = ""
        if os.path.exists(hash_file):
            with open(hash_file, "r") as f:
                last_hash = f.read().strip()

        if current_hash == last_hash:
            print(f"No new updates in {channel_name}.")
            return

        print(f"New messages in {channel_name}! Uploading to {extension}...")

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
            print(f"  Uploaded {yemot_filename} to {extension}: {resp.json().get('responseStatus')}")

        with open(hash_file, "w") as f:
            f.write(current_hash)
        print(f"Sync completed for {channel_name}!")

    except Exception as e:
        print(f"Error syncing {channel_name}: {e}")

def main():
    for channel, ext in CHANNELS.items():
        sync_channel(channel, ext)

if __name__ == "__main__":
    main()
