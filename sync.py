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
    "DT_Spotlight": "2/3/2/7",
    "danielamram3": "2/4/1",
    "Bidur": "2/4/2",
    "checkpointheb": "2/4/3",
    "CelebIL": "2/4/4",
    "OvadiaTubul": "2/4/5",
}

LINK_PATTERN = re.compile(
    r'(?:https?://\S+|www\.\S+|t\.me/\S+|telegram\.me/\S+|youtu\.be/\S+|bit\.ly/\S+|tinyurl\.com/\S+|'
    r'\b[a-zA-Z0-9-]+(?:\.[a-zA-Z0-9-]+)*\.(?:com|co\.il|org\.il|net|org|me|ly|gl|gg|io|tv|news|il)(?:/\S*)?)',
    re.IGNORECASE
)

WORD_RE = re.compile(r'[\u0590-\u05FFa-zA-Z0-9]+')
TAG_OR_MENTION_RE = re.compile(r'(?:^|\s)[@#][\u0590-\u05FFa-zA-Z0-9_.-]+')
TRAILING_TAGS_RE = re.compile(r'(?:[\s.,!?:;\-–—|()"\']*[@#][\u0590-\u05FFa-zA-Z0-9_.-]+)+[\s.,!?:;\-–—|()"\']*$')
BIDI_CONTROL_RE = re.compile(r'[\u200b-\u200f\u202a-\u202e\u2066-\u2069\ufeff]')
INLINE_BTN_CLASS_RE = re.compile(r'tgme_widget_message_inline_(?:keyboard|button|row)')

# Tier 1: Unambiguous ad disclosures (1 match = guaranteed ad)
DEFINITE_AD_PHRASES = [
    "פרסום ממומן",
    "תוכן ממומן",
    "תוכן שיווקי",
    "תוכן פרסומי",
    "פוסט ממומן",
    "מודעה ממומנת",
    "כתבה ממומנת",
    "שיתוף פעולה ממומן",
    'שת"פ ממומן',
    "כדי לפרסם בערוץ",
    "לפרסום בערוץ",
    "לפרסום בקבוצה",
    "לפרסום אצלנו",
    "רוצים לפרסם אצלנו",
    "לפרסום ושיתופי פעולה",
    "מטעם המפרסם",
    "באדיבות המפרסם",
]

DEFINITE_AD_HASHTAGS_RE = re.compile(
    r'(?:^|\s)#(?:פרסום|ממומן|תוכן_שיווקי|תוכןשיווקי|תוכן_ממומן|מודעה)(?=\s|$|[.,!?:;])'
)

# Tier 2: High-precision commercial signal groups (requires 2+ distinct groups to block)
DIRECT_CONTACT_RE = re.compile(
    r'(?:\b(?:05\d|0[23489]|07[2-9])[-\s]?\d{3}[-\s]?\d{4}\b|'
    r'\b1[-\s]?[78]00[-\s]?\d{3}[-\s]?\d{3}\b|'
    r'wa\.me/\d+|api\.whatsapp\.com/send)',
    re.IGNORECASE
)

COMMERCIAL_SIGNAL_GROUPS = {
    "consultation": [
        "ללא התחייבות",
        "ייעוץ ראשוני",
        "שיחת ייעוץ",
        "ייעוץ חינם",
        "פגישת ייעוץ",
        "בדיקת זכאות",
    ],
    "lead_cta": [
        "השאירו פרטים",
        "להשארת פרטים",
        "לפרטים והרשמה",
        "לפרטים ולהזמנות",
        "דברו איתנו",
        "שלחו לנו הודעה",
        "לחצו כאן להרשמה",
        "לחצו כאן לרכישה",
        "לחצו כאן לפרטים",
        "להזמנה לחצו",
        "לרכישה לחצו",
    ],
    "coupon_deal": [
        "קוד קופון",
        "קוד הנחה",
        "הזינו את הקוד",
        "הנחה בלעדית",
        "הטבה בלעדית",
        "הנחה לעוקבים",
        "הטבה לעוקבים",
        "מחיר מיוחד לעוקבים",
    ],
    "sales_urgency": [
        "משלוח חינם",
        "עד גמר המלאי",
        "מלאי מוגבל",
        "מספר המקומות מוגבל",
        "מחיר השקה",
    ],
    "business_pitch": [
        "הלוואה לכל מטרה",
        "הלוואה מהירה",
        "הכנסה נוספת",
        "רוצים להרוויח",
        "בפריסה ארצית",
        "שירות מקצועי ואמין",
    ],
}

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
    "קישורי ספורט",
    "ליגת האלופות | ישראל",
    "חדשות ישראל ללא צנזורה",
    "כל הפושים בזמן אמת",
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


def has_inline_button(message_el):
    if message_el.find(class_=INLINE_BTN_CLASS_RE):
        return True
    parent = message_el.parent
    if parent and "tgme_widget_message_wrap" in (parent.get("class") or []):
        if parent.find(class_=INLINE_BTN_CLASS_RE):
            return True
    return False


def is_advertisement(text_div):
    raw_text = text_div.get_text(separator=" ")
    normalized = BIDI_CONTROL_RE.sub("", raw_text)
    normalized = normalized.replace("״", '"').replace("”", '"').replace("“", '"').replace("׳", "'")
    normalized = re.sub(r'\s+', ' ', normalized).strip()

    # Check hrefs as well for direct WhatsApp DM links
    all_hrefs = " ".join((a.get("href") or "") for a in text_div.find_all("a"))
    combined_for_contact = f"{normalized} {all_hrefs}"

    # Tier 1: Unambiguous ad disclosure
    for phrase in DEFINITE_AD_PHRASES:
        if phrase in normalized:
            return True, f"definite phrase '{phrase}'"

    if DEFINITE_AD_HASHTAGS_RE.search(normalized):
        return True, "ad hashtag"

    # Tier 2: Requires 2+ distinct commercial signal categories
    matched_groups = []
    if DIRECT_CONTACT_RE.search(combined_for_contact):
        matched_groups.append("direct_contact")

    for group_name, phrases in COMMERCIAL_SIGNAL_GROUPS.items():
        if any(p in normalized for p in phrases):
            matched_groups.append(group_name)

    if len(matched_groups) >= 2:
        return True, f"commercial signals ({', '.join(matched_groups)})"

    return False, ""


def count_words(text):
    return len(WORD_RE.findall(text))


def normalize_for_ending_match(text):
    cleaned = re.sub(r'[^\u0590-\u05FFa-zA-Z0-9\s|]', ' ', text)
    return re.sub(r'\s+', ' ', cleaned).strip().lower()


def extract_lines_with_link_flags(text_div):
    for br in text_div.find_all("br"):
        br.replace_with("\n")

    for a in text_div.find_all("a"):
        href = (a.get("href") or "").strip()
        if href and not href.startswith("#"):
            a.insert_before(" __HAS_LINK__ ")

    raw_text = text_div.get_text()
    lines = []
    for line in raw_text.splitlines():
        has_link = "__HAS_LINK__" in line or bool(LINK_PATTERN.search(line))
        line_clean = line.replace("__HAS_LINK__", " ")
        lines.append((line_clean, has_link))
    return lines


def strip_trailing_tags_and_mentions(lines):
    while lines:
        without_tags = TAG_OR_MENTION_RE.sub(' ', lines[-1])
        if count_words(without_tags) == 0:
            lines.pop()
        else:
            break

    if lines:
        lines[-1] = TRAILING_TAGS_RE.sub('', lines[-1]).strip()
        if count_words(lines[-1]) == 0:
            lines.pop()

    cleaned = []
    for line in lines:
        if count_words(TAG_OR_MENTION_RE.sub(' ', line)) == 0:
            continue
        line = re.sub(r'(?:^|\s)@[\u0590-\u05FFa-zA-Z0-9_.-]+', ' ', line)
        line = re.sub(r'#([\u0590-\u05FFa-zA-Z0-9_]+)', lambda m: m.group(1).replace('_', ' '), line)
        line = re.sub(r'\s+', ' ', line).strip()
        if line:
            cleaned.append(line)
    return cleaned


def strip_static_signatures_from_end(lines):
    if not lines:
        return lines

    full_text = "\n".join(lines)
    changed = True
    while changed and full_text:
        changed = False
        full_text = full_text.strip(" -–—:.,|\n\t")
        for sig in CHANNEL_SIGNATURES:
            if full_text.endswith(sig):
                prefix = full_text[:-len(sig)]
                if not prefix or prefix[-1] in " \n\t-–—:.,|()\"'":
                    full_text = prefix.strip(" -–—:.,|\n\t")
                    changed = True

    return [l.strip() for l in full_text.splitlines() if l.strip()]


def apply_and_learn_endings(channel_name, lines, state):
    if not lines:
        return lines

    ch_state = state.setdefault(channel_name, {"last_post_id": 0, "next_file_num": 0})
    learned = ch_state.setdefault("learned_endings", [])
    recent = ch_state.setdefault("recent_endings", [])

    removed = True
    while removed and len(lines) >= 2:
        removed = False
        max_k = min(3, len(lines) - 1)
        for k in range(max_k, 0, -1):
            suffix_norm = normalize_for_ending_match("\n".join(lines[-k:]))
            if suffix_norm in learned:
                lines = lines[:-k]
                removed = True
                break

    if lines and learned:
        last_line = lines[-1]
        for end_norm in sorted(learned, key=len, reverse=True):
            parts = re.split(r'\s*\|\s*', last_line)
            if len(parts) >= 2:
                for split_idx in range(1, len(parts)):
                    tail = " | ".join(parts[split_idx:])
                    if normalize_for_ending_match(tail) == end_norm:
                        remaining_line = " | ".join(parts[:split_idx]).strip(" -–—:.,|")
                        if count_words(remaining_line) > 0:
                            lines[-1] = remaining_line
                        else:
                            lines.pop()
                        break

    if len(lines) >= 2:
        full_norm = normalize_for_ending_match("\n".join(lines))
        post_candidates = set()
        max_k = min(3, len(lines) - 1)
        for k in range(1, max_k + 1):
            cand = normalize_for_ending_match("\n".join(lines[-k:]))
            if len(cand) >= 4 and len(cand) <= len(full_norm) * 0.65:
                post_candidates.add(cand)

        for cand in post_candidates:
            recent.append(cand)

        if len(recent) > 45:
            del recent[:-45]

        newly_learned = False
        for cand in sorted(post_candidates, key=len, reverse=True):
            if cand not in learned and recent.count(cand) >= 5:
                learned.append(cand)
                newly_learned = True
                print(f"  Learned permanent ending for {channel_name}: '{cand}'")

        if newly_learned and len(lines) >= 2:
            max_k = min(3, len(lines) - 1)
            for k in range(max_k, 0, -1):
                suffix_norm = normalize_for_ending_match("\n".join(lines[-k:]))
                if suffix_norm in learned:
                    lines = lines[:-k]
                    break

    return lines


def clean_and_filter_post(lines_with_flags, channel_name, state):
    had_any_link = any(has_link for _, has_link in lines_with_flags)
    cleaned_lines = []

    for raw_line, has_link in lines_with_flags:
        line = BIDI_CONTROL_RE.sub('', raw_line)
        line = LINK_PATTERN.sub(' ', line)
        line = re.sub(r'[^\u0590-\u05FFa-zA-Z0-9\s.,!?\'"():\-–—%|@#]', ' ', line)
        line = re.sub(r'\s+', ' ', line).strip()

        if not line:
            continue

        if has_link and count_words(line) <= 4:
            continue

        cleaned_lines.append(line)

    cleaned_lines = strip_trailing_tags_and_mentions(cleaned_lines)
    cleaned_lines = strip_static_signatures_from_end(cleaned_lines)
    cleaned_lines = apply_and_learn_endings(channel_name, cleaned_lines, state)
    cleaned_lines = strip_trailing_tags_and_mentions(cleaned_lines)
    cleaned_lines = strip_static_signatures_from_end(cleaned_lines)

    text = " ".join(cleaned_lines)
    text = re.sub(r'\s+', ' ', text).strip(" -–—:.,|")

    words = WORD_RE.findall(text)
    if not words:
        return ""

    if had_any_link and len(words) < 5:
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
        json.dump(state, f, indent=2, ensure_ascii=False)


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
    ch_state = state.setdefault(channel_name, {"last_post_id": 0, "next_file_num": 0})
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

        raw_posts = []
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
            raw_posts.append((post_id, w, text_div))

        if not raw_posts:
            print(f"No readable text posts in {channel_name}.")
            return

        raw_posts.sort(key=lambda x: x[0])

        if last_post_id == 0:
            new_raw_posts = raw_posts[-INITIAL_FETCH:]
        else:
            new_raw_posts = [p for p in raw_posts if p[0] > last_post_id]

        if not new_raw_posts:
            print(f"No new posts in {channel_name} (last ID: {last_post_id}).")
            return

        print(f"Found {len(new_raw_posts)} new post(s) in {channel_name}! Processing...")

        for post_id, message_el, text_div in new_raw_posts:
            # Rule 5a: Skip any post with an inline Telegram button (always an ad)
            if has_inline_button(message_el):
                print(f"  Skipping post #{post_id} (inline Telegram button detected).")
                last_post_id = post_id
                ch_state["last_post_id"] = last_post_id
                save_state(state)
                continue

            # Rule 5b: Conservative 2-tier classic ad filter
            is_ad, ad_reason = is_advertisement(text_div)
            if is_ad:
                print(f"  Skipping post #{post_id} (ad filter: {ad_reason}).")
                last_post_id = post_id
                ch_state["last_post_id"] = last_post_id
                save_state(state)
                continue

            lines_with_flags = extract_lines_with_link_flags(text_div)
            post_text = clean_and_filter_post(lines_with_flags, channel_name, state)

            if not post_text:
                print(f"  Skipping post #{post_id} (empty/filtered after cleanup).")
                last_post_id = post_id
                ch_state["last_post_id"] = last_post_id
                save_state(state)
                continue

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
                ch_state["last_post_id"] = last_post_id
                ch_state["next_file_num"] = next_file_num
                save_state(state)
            else:
                print(f"  Upload failed for post #{post_id}, stopping channel sync to retry later.")
                break

    except Exception as e:
        print(f"Error syncing {channel_name}: {e}")


def main():
    if should_skip_for_shabbat():
        return

    state = load_state()
    for channel, ext in CHANNELS.items():
        sync_channel(channel, ext, state)
    save_state(state)


if __name__ == "__main__":
    main()
