import os
import re
import json
import math
import time
import subprocess
import requests
from datetime import datetime, timezone
from bs4 import BeautifulSoup
from gtts import gTTS

PHONE_NUMBER = os.environ["NAME"]
PASSWORD = os.environ["PASS"]
INITIAL_FETCH = 5
SPEECH_SPEED = 1.75
STATE_FILE = "channels_state.json"
INI_SYNC_FLAG = "ini_synced_v2.flag"
SHABBAT_STATE_FILE = "last_shabbat_run.txt"
SHABBAT_INTERVAL_SECONDS = 5 * 3600

CHANNELS = {
    "N12_news_Israel": "2/1/0",
    "Moshepargod": "2/1/1/1",
    "GbmMDm": "2/1/1/2",
    "amitsegal": "2/1/2/1/1",
    "yinonews": "2/1/2/1/2",
    "lieldaphna": "2/1/2/1/3",
    "MichaelShemesh": "2/1/2/1/4",
    "barakravid1": "2/1/2/1/5",
    "kastelmoti14": "2/1/2/1/6",
    "moriahdoron": "2/1/2/1/7",
    "abualiexpress": "2/1/2/2/1",
    "HallelBittonRosen": "2/1/2/2/2",
    "amirbohbot": "2/1/2/2/3",
    "Doron_Kadosh": "2/1/2/2/4",
    "yosiyehoshua": "2/1/2/2/5",
    "tzap1": "2/1/3/1",
    "ZiratNews": "2/1/3/2",
    "merkaz": "2/1/3/3",
    "newsonlineils": "2/1/3/4",
    "Newsssssss11": "2/1/3/5",
    "merega_lerega": "2/1/3/6",
    "idofootball": "2/2/1/0",
    "barcamaniail": "2/2/1/1",
    "BarcaOnlineChannel": "2/2/1/2",
    "TikiTachles1": "2/2/1/3",
    "madrid_behind": "2/2/1/5",
    "realmadrid_il": "2/2/1/6",
    "madridismoISR": "2/2/1/7",
    "israelrealmadrid": "2/2/1/8",
    "la_masiafcb": "2/2/1/9",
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
    "bengoldfriend_n12": "2/2/3/5",
    "NBAstatistics1": "2/2/4/0",
    "Nbalifetime": "2/2/4/1",
    "deni_avdija_israel": "2/2/4/2",
    "BasketballzoneIL": "2/2/4/3",
    "basketballdell": "2/2/4/4",
    "euroleageisraelgiboy": "2/2/4/5",
    "IsraeliBasketbal": "2/2/4/6",
    "pointsinthepaint": "2/2/4/7",
    "DeniAvdijaUpdates": "2/2/4/8",
    "OsimNBA": "2/2/4/9",
    "AI_tg_il": "2/3/1/1",
    "aiilnews": "2/3/1/2",
    "ai_hebrew": "2/3/1/3",
    "AI_Trick": "2/3/1/4",
    "TechNewsHeb": "2/3/2/1",
    "TechIL": "2/3/2/2",
    "Y4PCfriends": "2/3/2/3",
    "hitech_news_il": "2/3/2/4",
    "RoyGsystem": "2/3/2/5",
    "TGleaks_IL": "2/3/2/6",
    "danielamram3": "2/4/1",
    "Bidur": "2/4/2",
    "checkpointheb": "2/4/3",
    "CelebIL": "2/4/4",
    "OvadiaTubul": "2/4/5",
}

PLAYFILE_EXT_INI = """type=playfile
say_details_message=no
playfile_beep=no
playfile_save_location=yes
playfile_seek_time=10
control_play1=seek_back
control_play2=prev
control_play3=seek_forward
control_play4=seek_back_5m
control_play5=pause
control_play6=seek_forward_5m
control_play7=speed
control_play8=next
control_play9=favorite_add
control_play0=return_root
control_play*=return
"""

LINK_PATTERN = re.compile(
    r'(?:https?://\S+|www\.\S+|t\.me/\S+|telegram\.me/\S+|youtu\.be/\S+|bit\.ly/\S+|tinyurl\.com/\S+|@\w+|'
    r'\b[a-zA-Z0-9-]+(?:\.[a-zA-Z0-9-]+)*\.(?:com|co\.il|org\.il|net|org|me|ly|gl|gg|io|tv|news|il)(?:/\S*)?)',
    re.IGNORECASE
)

CHANNEL_SIGNATURES = [
    "נטו ספורט",
    "נטו כדורגל בטלגרם",
    "נטו כדורגל",
    "בארסה מאניה",
    "בארסה אונליין",
    "פוטבול פור יו",
    "עולמו של הכדור",
    "שערים בזמן אמת",
    "כדורגלנד",
    "כדרוגלנד",
    "אנביאיי ישראל",
    "אנביאיי לייפטיים",
    "באסקטבול זון",
    "כדורסל לייב",
    "יורוליג ישראל",
    "כדורסל ישראלי עדכונים",
    "דני אבדיה עדכונים",
    "עושים אן בי איי",
    "לערוץ הרשמי",
    "להצטרפות לערוץ",
    "הצטרפו לערוץ",
    "לכל העדכונים",
    "לצפייה בכתבה",
    "לכתבה המלאה",
    "לקריאה נוספת",
]

SESSION = requests.Session()
SESSION.headers.update({"User-Agent": "Mozilla/5.0"})

def push_ext_ini_to_all():
    if os.path.exists(INI_SYNC_FLAG):
        return
    print("Uploading playfile ext.ini settings to all extensions...")
    temp_ini = "temp_ext.ini"
    with open(temp_ini, "w", encoding="utf-8") as f:
        f.write(PLAYFILE_EXT_INI)

    all_paths = list(CHANNELS.values()) + ["9/1"]
    for ext in all_paths:
        try:
            with open(temp_ini, "rb") as f:
                resp = SESSION.post(
                    "https://www.call2all.co.il/ym/api/UploadFile",
                    data={
                        "token": f"{PHONE_NUMBER}:{PASSWORD}",
                        "path": f"ivr2:{ext}/ext.ini"
                    },
                    files={"file": f},
                    timeout=15
                )
            print(f"  ext.ini -> {ext}: {resp.json().get('responseStatus')}")
        except Exception as e:
            print(f"  ext.ini failed for {ext}: {e}")

    if os.path.exists(temp_ini):
        os.remove(temp_ini)

    with open(INI_SYNC_FLAG, "w") as f:
        f.write("done")

def get_israel_sunset_utc(dt_date):
    lat = 31.7683
    lon = 35.2137
    zenith = 90.833
    n = dt_date.timetuple().tm_yday
    lng_hour = lon / 15.0
    t = n + ((18.0 - lng_hour) / 24.0)
    m = (0.9856 * t) - 3.289
    l = m + (1.916 * math.sin(math.radians(m))) + (0.020 * math.sin(math.radians(2 * m))) + 282.634
    l = l % 360
    ra = math.degrees(math.atan(0.91764 * math.tan(math.radians(l))))
    ra = ra % 360
    l_quadrant = (math.floor(l / 90.0)) * 90.0
    ra_quadrant = (math.floor(ra / 90.0)) * 90.0
    ra = (ra + (l_quadrant - ra_quadrant)) / 15.0
    sin_dec = 0.39782 * math.sin(math.radians(l))
    cos_dec = math.cos(math.asin(sin_dec))
    cos_h = (math.cos(math.radians(zenith)) - (sin_dec * math.sin(math.radians(lat)))) / (cos_dec * math.cos(math.radians(lat)))
    h = math.degrees(math.acos(cos_h)) / 15.0
    local_t = h + ra - (0.06571 * t) - 6.622
    ut = (local_t - lng_hour) % 24.0
    hours = int(ut)
    minutes = int((ut - hours) * 60)
    seconds = int((((ut - hours) * 60) - minutes) * 60)
    return datetime(dt_date.year, dt_date.month, dt_date.day, hours, minutes, seconds, tzinfo=timezone.utc)

def is_shabbat_now(now_utc):
    weekday = now_utc.weekday()
    if weekday == 4:
        sunset = get_israel_sunset_utc(now_utc.date())
        return now_utc >= sunset
    elif weekday == 5:
        sunset = get_israel_sunset_utc(now_utc.date())
        return now_utc < sunset
    return False

def should_skip_for_shabbat():
    if os.environ.get("GITHUB_EVENT_NAME") == "workflow_dispatch":
        return False

    now_utc = datetime.now(timezone.utc)
    if not is_shabbat_now(now_utc):
        return False

    now_ts = time.time()
    last_ts = 0.0
    if os.path.exists(SHABBAT_STATE_FILE):
        try:
            with open(SHABBAT_STATE_FILE, "r") as f:
                last_ts = float(f.read().strip())
        except Exception:
            last_ts = 0.0

    elapsed = now_ts - last_ts
    if elapsed < SHABBAT_INTERVAL_SECONDS:
        remaining_min = int((SHABBAT_INTERVAL_SECONDS - elapsed) / 60)
        print(f"Shabbat mode active. Next sync in {remaining_min} minutes. Skipping.")
        return True

    print("Shabbat mode active: 5 hours passed. Running scheduled sync.")
    with open(SHABBAT_STATE_FILE, "w") as f:
        f.write(str(now_ts))
    return False

def clean_and_filter_text(raw_text, has_link_tag=False):
    had_link = has_link_tag or bool(LINK_PATTERN.search(raw_text))
    text = LINK_PATTERN.sub(' ', raw_text)
    text = text.replace('\u200d', '').replace('\ufe0f', '')
    text = re.sub(r'[^\u0590-\u05FFa-zA-Z0-9\s.,!?\'"():\-–—%]', ' ', text)
    text = re.sub(r'\s+', ' ', text).strip()

    changed = True
    while changed and text:
        changed = False
        text = text.strip(" -–—:.,|")
        for sig in CHANNEL_SIGNATURES:
            if text.endswith(sig):
                text = text[:-len(sig)].strip(" -–—:.,|")
                changed = True

    words = [w for w in text.split() if len(w) > 1 or w.isdigit()]
    if not words:
        return ""

    if had_link and len(words) < 5:
        return ""

    if len(words) < 2 and len(text) < 8:
        return ""

    return text

def load_state():
    if os.path.exists(STATE_FILE):
        try:
            with open(STATE_FILE, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return {}
    return {}

def save_state(state):
    with open(STATE_FILE, "w", encoding="utf-8") as f:
        json.dump(state, f, indent=2)

def generate_fast_audio(text, output_file, speed=1.75):
    raw_file = f"raw_{output_file}"
    try:
        tts = gTTS(text=text, lang='iw')
        tts.save(raw_file)
    except Exception as e:
        print(f"  TTS failed: {e}")
        if os.path.exists(raw_file):
            os.remove(raw_file)
        return False

    try:
        subprocess.run(
            ["ffmpeg", "-y", "-i", raw_file, "-filter:a", f"atempo={speed}", "-vn", output_file],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL
        )
    except Exception as e:
        print(f"  ffmpeg speed failed ({e}), using standard speed.")
        if os.path.exists(raw_file):
            os.replace(raw_file, output_file)
    finally:
        if os.path.exists(raw_file):
            os.remove(raw_file)

    return os.path.exists(output_file)

def sync_channel(channel_name, extension, state):
    print(f"Checking channel: {channel_name} -> {extension}")
    ch_state = state.get(channel_name, {"last_post_id": 0, "next_file_num": 0})
    last_post_id = ch_state.get("last_post_id", 0)
    next_file_num = ch_state.get("next_file_num", 0)

    try:
        res = SESSION.get(f"https://t.me/s/{channel_name}", timeout=15)
        res.raise_for_status()
        soup = BeautifulSoup(res.text, "html.parser")
        wrappers = soup.find_all("div", class_="tgme_widget_message")

        if not wrappers:
            print(f"No messages found in {channel_name}.")
            return

        posts = []
        for w in wrappers:
            data_post = w.get("data-post", "")
            if "/" not in data_post:
                continue
            try:
                post_id = int(data_post.split("/")[-1])
            except ValueError:
                continue
            text_div = w.find("div", class_="tgme_widget_message_text")
            if not text_div:
                continue
            has_link_tag = bool(text_div.find("a"))
            text = clean_and_filter_text(text_div.get_text(separator=" "), has_link_tag=has_link_tag)
            if text:
                posts.append((post_id, text))

        if not posts:
            print(f"No readable text posts in {channel_name}.")
            return

        posts.sort(key=lambda x: x[0])

        if last_post_id == 0:
            new_posts = posts[-INITIAL_FETCH:]
        else:
            new_posts = [p for p in posts if p[0] > last_post_id]

        if not new_posts:
            print(f"No new posts in {channel_name} (last ID: {last_post_id}).")
            return

        print(f"Found {len(new_posts)} new post(s) in {channel_name}! Uploading to {extension}...")

        for post_id, post_text in new_posts:
            local_file = f"temp_{channel_name}_{post_id}.mp3"
            if not generate_fast_audio(post_text, local_file, SPEECH_SPEED):
                print(f"  Skipping post #{post_id} due to TTS error, stopping channel sync to retry later.")
                break

            yemot_filename = f"{next_file_num:03d}.mp3"
            status = "ERROR"
            try:
                with open(local_file, "rb") as f:
                    resp = SESSION.post(
                        "https://www.call2all.co.il/ym/api/UploadFile",
                        data={
                            "token": f"{PHONE_NUMBER}:{PASSWORD}",
                            "path": f"ivr2:{extension}/{yemot_filename}",
                            "convertAudio": "1"
                        },
                        files={"file": f},
                        timeout=30
                    )
                status = resp.json().get("responseStatus", "ERROR")
            except Exception as upload_err:
                print(f"  Upload exception for post #{post_id}: {upload_err}")
            finally:
                if os.path.exists(local_file):
                    os.remove(local_file)

            print(f"  Post #{post_id} -> {yemot_filename} in {extension}: {status}")

            if status == "OK":
                last_post_id = post_id
                next_file_num += 1
                state[channel_name] = {
                    "last_post_id": last_post_id,
                    "next_file_num": next_file_num
                }
                save_state(state)
            else:
                print(f"  Upload failed for post #{post_id}, stopping channel sync to retry later.")
                break

    except Exception as e:
        print(f"Error syncing {channel_name}: {e}")

def main():
    if should_skip_for_shabbat():
        return

    push_ext_ini_to_all()

    state = load_state()
    for channel, ext in CHANNELS.items():
        sync_channel(channel, ext, state)
    save_state(state)

if __name__ == "__main__":
    main()
