from array import array
import wave
import sys
import os
import re
import json
import math
import time
import shutil
import subprocess
import tempfile
import requests
from difflib import SequenceMatcher
from datetime import datetime, timezone
from bs4 import BeautifulSoup
from gtts import gTTS

PHONE_NUMBER = os.environ["NAME"]
PASSWORD = os.environ["PASS"]
INITIAL_FETCH = 5
SPEECH_SPEED = 1.3529
STATE_FILE = "channels_state.json"
SHABBAT_STATE_FILE = "last_shabbat_run.txt"
ACRONYMS_DB_FILE = "acronyms_db.json"
SHABBAT_INTERVAL_SECONDS = 5 * 3600

ROLLOVER_THRESHOLD = 990
KEEP_RECENT_FILES = 50
MAX_TTS_CHARS = 2500
MAX_TTS_RETRIES = 3

ENDING_WINDOW_SIZE = 20
ENDING_LEARN_THRESHOLD = 5
CONSECUTIVE_INLINE_THRESHOLD = 5
LINE_PAUSE_SECONDS = 0.35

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
    r'(?:https?://\S+|www\.\S+|t\.me/\S+|telegram\.me/\S+|youtu\.be/\S+|bit\.ly/\S+|tinyurl\.com/\S+|wa\.me/\S+|@\w+|'
    r'\b[a-zA-Z0-9-]+(?:\.[a-zA-Z0-9-]+)*\.(?:com|co\.il|org\.il|net|org|me|ly|gl|gg|io|tv|news|il)(?:/\S*)?)',
    re.IGNORECASE,
)

TAG_PATTERN = re.compile(r'(?:@\w+|#[\w\u0590-\u05FF]+)')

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

GENERIC_SAFE_PHRASES = {
    "שמח",
    "חנוכה שמח",
    "חג שמח",
    "שבת שלום",
    "שבת שלום ומבורך",
    "שבוע טוב",
    "שבוע טוב ומבורך",
    "בוקר טוב",
    "לילה טוב",
    "ערב טוב",
    "מזל טוב",
    "תודה רבה",
    "בשורות טובות",
    "חודש טוב",
    "שנה טובה",
    "חג פורים שמח",
    "פורים שמח",
    "פסח כשר ושמח",
    "מועדים לשמחה",
    "גמר חתימה טובה",
    "צום קל",
    "בהצלחה",
    "אמן",
    "יהי זכרו ברוך",
    "יהי זכרם ברוך",
    "השם ייקום דמו",
    "רפואה שלמה",
}

DEFINITE_AD_PHRASES = [
    "פרסום ממומן",
    "תוכן ממומן",
    "תוכן שיווקי",
    "בשיתוף פעולה ממומן",
    "לפרסום בערוץ",
    "כדי לפרסם בערוץ",
    "לפרסום ושיתופי פעולה",
    "הודעה ממומנת",
    "#ממומן",
    "#פרסום",
]

AD_CATEGORY_PATTERNS = [
    re.compile(r'(?:05\d[-\s]?\d{3}[-\s]?\d{4}|\*\d{4}|wa\.me/\S+)', re.IGNORECASE),
    re.compile(r'(?:קוד קופון|קופון הנחה|קוד הנחה|הנחה בלעדית|במחיר מיוחד)', re.IGNORECASE),
    re.compile(r'(?:ללא התחייבות|ייעוץ ראשוני|שיחת ייעוץ|השאירו פרטים|לפרטים והרשמה)', re.IGNORECASE),
    re.compile(r'(?:משלוח חינם|להזמנה לחצו|לרכישה לחצו|לחצו כאן לרכישה|מלאי מוגבל)', re.IGNORECASE),
]

CORE_ACRONYMS = {
    'רה"מ': "ראש הממשלה",
    'רמטכ"ל': "ראש המטה הכללי",
    'שב"כ': "שירות הביטחון הכללי",
    'צה"ל': "צבא הגנה לישראל",
    'ח"כ': "חבר כנסת",
    'ח"כים': "חברי כנסת",
    'בג"ץ': "בית המשפט הגבוה לצדק",
    'יו"ש': "יהודה ושומרון",
    'ארה"ב': "ארצות הברית",
    'או"ם': "האומות המאוחדות",
    'מפכ"ל': "המפקח הכללי",
    'קמ"ש': "קילומטר לשעה",
    'ש"ח': "שקלים חדשים",
    'מד"א': "מגן דוד אדום",
    'זק"א': "זיהוי קורבנות אסון",
    'מג"ב': "משמר הגבול",
    'ימ"מ': "היחידה המרכזית המיוחדת",
    'דובר צה"ל': "דובר צהל",
    'ע"פ': "על פי",
    'בד"כ': "בדרך כלל",
    'סה"כ': "סך הכל",
    'וכו\'': "וכולי",
    'מס\'': "מספר",
    'רח\'': "רחוב",
    'ת"א': "תל אביב",
    'י-ם': "ירושלים",
    'ב"ש': "באר שבע",
    'פ"ת': "פתח תקווה",
    'ר"ג': "רמת גן",
    'ראשל"צ': "ראשון לציון",
    'ק"ש': "קריית שמונה",
    'בית"ר': "ביתר",
    'מל"ט': "מטוס ללא טייס",
    'כטב"ם': "כלי טיס בלתי מאויש",
    'כטב"מ': "כלי טיס בלתי מאויש",
    'כטב"מים': "כלי טיס בלתי מאוישים",
    'נ"ט': "נגד טנקים",
    'נ"מ': "נגד מטוסים",
    'רק"ם': "רכב קרבי משוריין",
    'נגמ"ש': "נושא גייסות משוריין",
    'חמ"ל': "חדר מלחמה",
    'פד"ם': "פיקוד הדרום",
    'פצ"ן': "פיקוד הצפון",
    'אמ"ן': "אגף המודיעין",
    'אט"ל': "אגף הטכנולוגיה והלוגיסטיקה",
    'יועמ"ש': "היועץ המשפטי לממשלה",
    'יועמ"שית': "היועצת המשפטית לממשלה",
    'ועדת חו"ב': "ועדת החוץ והביטחון",
    'מנכ"ל': "מנהל כללי",
    'סמנכ"ל': "סגן מנהל כללי",
    'יו"ר': "יושב ראש",
    'עו"ד': "עורך דין",
    'רו"ח': "רואה חשבון",
    'ד"ר': "דוקטור",
    'פרופ\'': "פרופסור",
    'בע"מ': "בערבון מוגבל",
    'מע"מ': "מס ערך מוסף",
    'ביטוח לאומי': "ביטוח לאומי",
    'מו"מ': "משא ומתן",
    'שת"פ': "שיתוף פעולה",
    'לו"ז': "לוח זמנים",
    'דצמ\'': "דצמבר",
    'ינו\'': "ינואר",
    'פבר\'': "פברואר",
    'אפר\'': "אפריל",
    'אוג\'': "אוגוסט",
    'ספט\'': "ספטמבר",
    'אוק\'': "אוקטובר",
    'נוב\'': "נובמבר",
    'NBA': "אן בי איי",
    'NFL': "אן אף אל",
    'MVP': "אם וי פי",
    'VAR': "ואר",
    'UEFA': "אופא",
    'FIFA': "פיפא",
    'AI': "בינה מלאכותית",
    'GPT': "גי פי טי",
    'LLM': "מודל שפה",
    'API': "איי פי איי",
    'CEO': "מנכל",
    'CTO': "סמנכל טכנולוגיות",
}

HEBREW_PREFIXES = ["ול", "וה", "וב", "ומ", "וש", "וכ", "מה", "שה", "כש", "לה", "בה", "ב", "ל", "ה", "מ", "ש", "כ", "ו"]

SESSION = requests.Session()
SESSION.headers.update({"User-Agent": "Mozilla/5.0"})


def is_shabbat_now():
    now_utc = datetime.now(timezone.utc)
    israel_hour = (now_utc.hour + 2) % 24
    weekday = now_utc.weekday()
    if weekday == 4 and israel_hour >= 16:
        return True
    if weekday == 5 and israel_hour < 21:
        return True
    return False


def should_skip_for_shabbat():
    if os.environ.get("GITHUB_EVENT_NAME") == "workflow_dispatch":
        return False
    if not is_shabbat_now():
        return False
    now_ts = time.time()
    if os.path.exists(SHABBAT_STATE_FILE):
        try:
            with open(SHABBAT_STATE_FILE, "r", encoding="utf-8") as f:
                last_ts = float(f.read().strip())
            if now_ts - last_ts < SHABBAT_INTERVAL_SECONDS:
                return True
        except Exception:
            pass
    with open(SHABBAT_STATE_FILE, "w", encoding="utf-8") as f:
        f.write(str(now_ts))
    return False


def load_or_build_acronyms():
    db = dict(CORE_ACRONYMS)
    if os.path.exists(ACRONYMS_DB_FILE):
        try:
            with open(ACRONYMS_DB_FILE, "r", encoding="utf-8") as f:
                loaded = json.load(f)
            if isinstance(loaded, dict):
                loaded.update(CORE_ACRONYMS)
                return loaded
        except Exception:
            pass

    print("Building acronyms database from Hebrew Wiktionary...")
    wikt_db = {}
    try:
        cmcontinue = None
        pages_fetched = 0
        while pages_fetched < 12:
            params = {
                "action": "query",
                "list": "categorymembers",
                "cmtitle": "קטגוריה:ראשי תיבות",
                "cmlimit": "500",
                "format": "json",
            }
            if cmcontinue:
                params["cmcontinue"] = cmcontinue
            resp = SESSION.get("https://he.wiktionary.org/w/api.php", params=params, timeout=15)
            data = resp.json()
            members = data.get("query", {}).get("categorymembers", [])
            titles = [m["title"] for m in members if '"' in m["title"] or "״" in m["title"]]

            for i in range(0, len(titles), 50):
                batch = titles[i:i + 50]
                ext_resp = SESSION.get(
                    "https://he.wiktionary.org/w/api.php",
                    params={
                        "action": "query",
                        "prop": "extracts",
                        "exintro": "1",
                        "explaintext": "1",
                        "titles": "|".join(batch),
                        "format": "json",
                    },
                    timeout=15,
                )
                pages = ext_resp.json().get("query", {}).get("pages", {})
                for page in pages.values():
                    title = page.get("title", "").replace("״", '"').strip()
                    extract = page.get("extract", "")
                    if not title or not extract or len(title) < 3:
                        continue
                    match = re.search(r'ראשי תיבות של[:\s]+([^\n.;()]+)', extract)
                    if match:
                        expansion = re.sub(r'\s+', ' ', match.group(1)).strip(" .,:;\"'")
                        if 3 <= len(expansion) <= 45 and len(expansion.split()) <= 5:
                            wikt_db[title] = expansion

            pages_fetched += 1
            cmcontinue = data.get("continue", {}).get("cmcontinue")
            if not cmcontinue:
                break
    except Exception as e:
        print(f"Wiktionary fetch warning: {e}")

    wikt_db.update(CORE_ACRONYMS)
    try:
        with open(ACRONYMS_DB_FILE, "w", encoding="utf-8") as f:
            json.dump(wikt_db, f, ensure_ascii=False, indent=2)
    except Exception:
        pass
    return wikt_db


def expand_acronyms(text, acronyms_db):
    if not text or not acronyms_db:
        return text

    def replace_token(match):
        token = match.group(0)
        norm = token.replace("״", '"').replace("׳", "'")
        if norm in acronyms_db:
            return acronyms_db[norm]
        upper = norm.upper()
        if upper in acronyms_db:
            return acronyms_db[upper]
        for pref in HEBREW_PREFIXES:
            if norm.startswith(pref) and len(norm) - len(pref) >= 3:
                stem = norm[len(pref):]
                if stem in acronyms_db:
                    exp = acronyms_db[stem]
                    if pref.endswith("ה") and exp.startswith("ה"):
                        return pref[:-1] + exp
                    return pref + exp
        return token

    pattern = re.compile(r'(?:[\u0590-\u05FF]+["״][\u0590-\u05FF]+|[\u0590-\u05FF]+[\'׳]|\b[A-Z]{2,5}\b)')
    return pattern.sub(replace_token, text)


def load_state():
    if os.path.exists(STATE_FILE):
        try:
            with open(STATE_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, dict):
                return data
        except Exception:
            pass
    return {}


def save_state(state):
    with open(STATE_FILE, "w", encoding="utf-8") as f:
        json.dump(state, f, ensure_ascii=False, indent=2)


def strip_emojis_and_symbols(text):
    text = text.replace("\u200d", "").replace("\ufe0f", "").replace("\u200f", "").replace("\u200e", "")
    text = text.replace("\u2066", "").replace("\u2067", "").replace("\u2068", "").replace("\u2069", "")
    text = re.sub(r'[^\u0590-\u05FFa-zA-Z0-9\s.,?!:;"\'״׳()\-–—|•\n]', ' ', text)
    return text


def normalize_for_compare(text):
    text = LINK_PATTERN.sub(" ", text)
    text = TAG_PATTERN.sub(" ", text)
    text = strip_emojis_and_symbols(text)
    text = re.sub(r'[.,?!:;"\'״׳()\-–—|•]', ' ', text)
    text = re.sub(r'\s+', ' ', text).strip().lower()
    return text


def count_real_words(text):
    cleaned = re.sub(r'[^\u0590-\u05FFa-zA-Z0-9\s]', ' ', text)
    words = [w for w in cleaned.split() if len(w) > 0]
    return len(words)


def has_inline_button(msg_wrap):
    if msg_wrap.find("div", class_="tgme_widget_message_inline_keyboard"):
        return True
    if msg_wrap.find("a", class_="tgme_widget_message_inline_button"):
        return True
    return False


def is_advertisement(raw_text):
    lower_text = raw_text.lower()
    for phrase in DEFINITE_AD_PHRASES:
        if phrase in lower_text:
            return True, f"definite phrase: {phrase}"
    matched_categories = 0
    for pat in AD_CATEGORY_PATTERNS:
        if pat.search(raw_text):
            matched_categories += 1
    if matched_categories >= 2:
        return True, f"commercial categories matched: {matched_categories}"
    return False, ""


def extract_clean_lines_from_html(msg_text_div):
    soup_copy = BeautifulSoup(str(msg_text_div), "html.parser")
    for br in soup_copy.find_all("br"):
        br.replace_with("\n")

    raw_full_text = soup_copy.get_text()
    raw_lines = raw_full_text.split("\n")

    anchor_texts_with_href = set()
    for a in soup_copy.find_all("a", href=True):
        href = a.get("href", "")
        a_txt = a.get_text().strip()
        if href and a_txt:
            anchor_texts_with_href.add(a_txt)

    processed_lines = []
    for line in raw_lines:
        orig_line = line.strip()
        if not orig_line:
            continue

        line_has_link = bool(LINK_PATTERN.search(orig_line))
        working = LINK_PATTERN.sub(" ", orig_line)

        if not line_has_link:
            for a_txt in anchor_texts_with_href:
                if a_txt and a_txt in orig_line:
                    line_has_link = True
                    if count_real_words(orig_line.replace(a_txt, " ")) <= 4:
                        working = working.replace(a_txt, " ")

        working = strip_emojis_and_symbols(working)
        working = re.sub(r'[ \t]+', ' ', working).strip()

        if line_has_link and count_real_words(working) <= 4:
            continue

        if working:
            processed_lines.append(working)

    while processed_lines:
        last_no_tags = TAG_PATTERN.sub("", processed_lines[-1]).strip(" .,?!:;|-–—•")
        if not last_no_tags:
            processed_lines.pop()
        else:
            processed_lines[-1] = re.sub(r'(?:\s*(?:@\w+|#[\w\u0590-\u05FF]+))+\s*$', '', processed_lines[-1]).strip()
            break

    while processed_lines:
        last_norm = normalize_for_compare(processed_lines[-1])
        removed_sig = False
        for sig in CHANNEL_SIGNATURES:
            sig_norm = normalize_for_compare(sig)
            if last_norm == sig_norm or (last_norm.endswith(sig_norm) and count_real_words(last_norm) <= count_real_words(sig_norm) + 1):
                processed_lines.pop()
                removed_sig = True
                break
        if not removed_sig:
            break

    return raw_full_text, processed_lines


def is_valid_learnable_ending(norm_text):
    if not norm_text:
        return False
    if norm_text in GENERIC_SAFE_PHRASES:
        return False
    words = norm_text.split()
    if len(words) < 2:
        return False
    if len(norm_text) < 7:
        return False
    return True


def longest_common_word_suffix(texts):
    if not texts or len(texts) < 2:
        return ""
    word_lists = [t.split() for t in texts if t.strip()]
    if len(word_lists) < len(texts):
        return ""
    min_len = min(len(wl) for wl in word_lists)
    common_rev = []
    for i in range(1, min_len + 1):
        w = word_lists[0][-i]
        if all(wl[-i] == w for wl in word_lists[1:]):
            common_rev.append(w)
        else:
            break
    if not common_rev:
        return ""
    return " ".join(reversed(common_rev))


def strip_inline_suffix_from_line(line, suffix_norm):
    suffix_words = suffix_norm.split()
    if not suffix_words:
        return line
    pattern_parts = [re.escape(w) for w in suffix_words]
    pattern = r'(?:[\s.,?!:|;\-–—•]+)?' + r'[\s.,?!:|;\-–—•"\'״׳]+'.join(pattern_parts) + r'[\s.,?!:|;\-–—•"\'״׳]*$'
    new_line = re.sub(pattern, '', line, flags=re.IGNORECASE).strip()
    return new_line


def apply_and_update_ending_learning(lines, ch_state, channel_name):
    learned_blocks = ch_state.setdefault("learned_endings", [])
    learned_inline = ch_state.setdefault("learned_inline_endings", [])
    ending_window = ch_state.setdefault("ending_window_20", [])
    last_lines_5 = ch_state.setdefault("last_lines_5", [])

    if not lines:
        return lines

    # Record link-free standalone ending candidates ONLY if there is content before them
    standalone_candidates = []
    if len(lines) >= 2:
        cand_1 = normalize_for_compare(lines[-1])
        if is_valid_learnable_ending(cand_1):
            standalone_candidates.append(cand_1)
    if len(lines) >= 3:
        cand_2 = normalize_for_compare(lines[-2] + " " + lines[-1])
        if is_valid_learnable_ending(cand_2) and len(cand_2.split()) <= 14:
            standalone_candidates.append(cand_2)

    ending_window.append(standalone_candidates)
    if len(ending_window) > ENDING_WINDOW_SIZE:
        del ending_window[:-ENDING_WINDOW_SIZE]

    # Rule A: 5 out of last 20 messages -> learn standalone ending block
    for cand in standalone_candidates:
        if cand in learned_blocks:
            continue
        occurrences = sum(1 for item in ending_window if cand in item)
        if occurrences >= ENDING_LEARN_THRESHOLD:
            learned_blocks.append(cand)
            print(f"  Learned permanent block ending (5/20) for {channel_name}: {cand}")

    # Rule B: 5 out of 5 consecutive messages -> even inline at end of same sentence
    last_line_norm = normalize_for_compare(lines[-1])
    last_lines_5.append(last_line_norm)
    if len(last_lines_5) > CONSECUTIVE_INLINE_THRESHOLD:
        del last_lines_5[:-CONSECUTIVE_INLINE_THRESHOLD]

    if len(last_lines_5) == CONSECUTIVE_INLINE_THRESHOLD:
        common_suf = longest_common_word_suffix(last_lines_5)
        if is_valid_learnable_ending(common_suf) and common_suf not in learned_inline:
            # Make sure it is not the entire message of all 5 posts
            if any(len(t.split()) > len(common_suf.split()) + 1 for t in last_lines_5):
                learned_inline.append(common_suf)
                print(f"  Learned permanent inline ending (5/5) for {channel_name}: {common_suf}")

    # Apply learned standalone blocks (remove trailing lines matching learned blocks)
    changed = True
    while changed and len(lines) >= 2:
        changed = False
        if len(lines) >= 3:
            two_norm = normalize_for_compare(lines[-2] + " " + lines[-1])
            if two_norm in learned_blocks:
                lines.pop()
                lines.pop()
                changed = True
                continue
        one_norm = normalize_for_compare(lines[-1])
        if one_norm in learned_blocks:
            lines.pop()
            changed = True

    # Apply learned inline endings (strip suffix from last line while keeping sentence)
    if lines and learned_inline:
        for suf in sorted(learned_inline, key=len, reverse=True):
            if normalize_for_compare(lines[-1]).endswith(suf):
                trimmed = strip_inline_suffix_from_line(lines[-1], suf)
                if trimmed and count_real_words(trimmed) >= 1:
                    lines[-1] = trimmed
                elif len(lines) >= 2:
                    lines.pop()
                break

    return lines


def is_similar_to_recent(norm_text, recent_fingerprints):
    if not norm_text:
        return False
    for prev in recent_fingerprints[-5:]:
        if not prev:
            continue
        if norm_text == prev:
            return True
        if abs(len(norm_text) - len(prev)) / max(len(norm_text), len(prev), 1) < 0.25:
            ratio = SequenceMatcher(None, norm_text, prev).ratio()
            if ratio >= 0.88:
                return True
    return False


def format_line_for_tts(line):
    text = line.strip()
    if not text:
        return ""
    text = re.sub(r'\s*[|•]\s*', ', ', text)
    text = re.sub(r'\s+[–—-]\s+', ', ', text)
    text = re.sub(r'(?<!\d):(?=\S)', ': ', text)
    text = re.sub(r'([.,?!])(?=[^\s0-9])', r'\1 ', text)
    text = re.sub(r'\s+', ' ', text).strip()
    if text and text[-1] not in ".?!:,;…״”":
        text += "."
    return text


def tokenize_for_speech(text):
    # gTTS limits each service request to 100 characters.
    limit = gTTS.GOOGLE_TTS_MAX_CHARS
    parts = []
    while len(text) > limit:
        window = text[:limit + 1]
        cut = 0
        for marks in (r'[.!?…]', r'[,;:،؛—–]'):
            boundaries = list(re.finditer(marks + r'["”»)]*(?=\s)', window))
            if boundaries:
                cut = boundaries[-1].end()
                break
        if not cut:
            cut = window.rfind(" ")
            if cut <= 0:
                cut = limit
        parts.append(text[:cut].rstrip())
        text = text[cut:].lstrip()
    if text:
        parts.append(text)
    return parts


def soften_phone_audio(output_file):
    """Apply only a tiny click-prevention fade at the file opening.

    Do not silence quiet regions inside the recording: weak consonants and word endings
    must remain intact, especially around joins between TTS chunks.
    """
    with wave.open(output_file, "rb") as source:
        params = source.getparams()
        samples = array("h")
        samples.frombytes(source.readframes(params.nframes))
    if sys.byteorder != "little":
        samples.byteswap()

    # 5 ms is enough to avoid a click without fading away the first syllable.
    fade_in = min(40, len(samples))  # 5 ms at 8 kHz
    for index in range(fade_in):
        samples[index] = round(samples[index] * index / max(1, fade_in - 1))

    if sys.byteorder != "little":
        samples.byteswap()
    with wave.open(output_file, "wb") as result:
        result.setparams(params)
        result.writeframes(samples.tobytes())


def ensure_silence_file(silence_path, duration=LINE_PAUSE_SECONDS):
    if os.path.exists(silence_path):
        return
    subprocess.run(
        [
            "ffmpeg", "-y", "-f", "lavfi",
            "-i", "anullsrc=r=24000:cl=mono",
            "-t", str(duration),
            "-q:a", "9", "-acodec", "libmp3lame",
            silence_path,
        ],
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )


def _trim_tts_chunk_padding(samples, sample_rate=24000):
    """Remove only long encoder/provider silence at the OUTER edges of one TTS chunk.

    A short safety margin is retained around detected speech so weak Hebrew consonants,
    initial syllables and final word endings are not cut. Silence inside a chunk is never
    touched. If the detector is uncertain, the original audio is returned unchanged.
    """
    if not samples or sample_rate <= 0:
        return samples

    frame_samples = max(1, sample_rate // 200)  # 5 ms analysis windows
    rms_values = []
    for offset in range(0, len(samples), frame_samples):
        frame = samples[offset:offset + frame_samples]
        if not frame:
            continue
        mean_square = sum(int(value) * int(value) for value in frame) / len(frame)
        rms_values.append(math.sqrt(mean_square))

    # Too little audio or no meaningful signal: never guess where speech begins/ends.
    if len(rms_values) < 8:
        return samples
    ordered = sorted(rms_values)
    reference = ordered[min(len(ordered) - 1, int((len(ordered) - 1) * 0.95))]
    threshold = max(35.0, min(90.0, reference * 0.008))
    active = [value >= threshold for value in rms_values]

    # Require at least two active 5 ms windows in a 20 ms span. This ignores isolated
    # MP3 decoder ticks while still detecting quiet consonants and soft speech onsets.
    first_active = None
    for i in range(max(0, len(active) - 3)):
        if sum(active[i:i + 4]) >= 2:
            first_active = i
            break

    last_active = None
    for i in range(len(active) - 4, -1, -1):
        if sum(active[i:i + 4]) >= 2:
            last_active = i + 3
            break

    if first_active is None or last_active is None or last_active < first_active:
        return samples

    # Keep a small guard on both sides of the actual speech. When the source contains
    # only a tiny pause, this leaves it alone; long Google/MP3 chunk padding is reduced.
    guard_samples = int(sample_rate * 0.020)  # 20 ms
    speech_start = first_active * frame_samples
    speech_end = min(len(samples), (last_active + 1) * frame_samples)
    trim_start = max(0, speech_start - guard_samples)
    trim_end = min(len(samples), speech_end + guard_samples)

    # Only trim when there is clearly more than a very short natural boundary pause.
    min_padding = int(sample_rate * 0.060)  # 60 ms
    if trim_start < min_padding:
        trim_start = 0
    if len(samples) - trim_end < min_padding:
        trim_end = len(samples)

    if trim_end <= trim_start or trim_end - trim_start < int(sample_rate * 0.080):
        return samples
    return samples[trim_start:trim_end]


def _crossfade_pcm_chunks(left, right, sample_rate=24000):
    """Join two speech chunks with a short overlap instead of concatenating MP3 padding."""
    if not left:
        return array('h', right)
    if not right:
        return array('h', left)

    overlap = min(int(sample_rate * 0.015), len(left), len(right))  # 15 ms
    if overlap <= 0:
        joined = array('h', left)
        joined.extend(right)
        return joined

    joined = array('h', left[:-overlap])
    denominator = overlap + 1
    for i in range(overlap):
        right_gain = (i + 1) / denominator
        left_gain = 1.0 - right_gain
        mixed = int(round(left[-overlap + i] * left_gain + right[i] * right_gain))
        joined.append(max(-32768, min(32767, mixed)))
    joined.extend(right[overlap:])
    return joined


def generate_structured_audio(lines, output_file, speed=SPEECH_SPEED):
    formatted_lines = [format_line_for_tts(ln) for ln in lines if ln.strip()]
    formatted_lines = [ln for ln in formatted_lines if ln]
    if not formatted_lines:
        return False

    # Keep the original maximum-length behavior unchanged.
    bounded_lines = []
    total_chars = 0
    for ln in formatted_lines:
        if total_chars + len(ln) > MAX_TTS_CHARS:
            remaining = MAX_TTS_CHARS - total_chars
            if remaining > 40:
                bounded_lines.append(ln[:remaining].rsplit(" ", 1)[0] + ".")
            break
        bounded_lines.append(ln)
        total_chars += len(ln)

    if not bounded_lines:
        return False

    source_rate = 24000
    line_pause_samples = int(source_rate * LINE_PAUSE_SECONDS)

    # Each Google response is decoded to lossless PCM separately. The small leading and
    # trailing provider/MP3 padding is trimmed with a speech-aware guard, then adjacent
    # chunks from the SAME line are crossfaded. A deliberate pause is added only between
    # separate source lines, never between chunks of one sentence.
    with tempfile.TemporaryDirectory(prefix=f"kav_tts_{os.getpid()}_") as temp_dir:
        complete_pcm = array('h')
        chunk_number = 0

        for line_index, line_text in enumerate(bounded_lines):
            line_pcm = array('h')
            chunks = tokenize_for_speech(line_text)

            for chunk_index, chunk in enumerate(chunks):
                mp3_path = os.path.join(
                    temp_dir, f"line_{line_index:03d}_part_{chunk_index:03d}.mp3"
                )
                wav_path = os.path.join(
                    temp_dir, f"line_{line_index:03d}_part_{chunk_index:03d}.wav"
                )
                tts = gTTS(text=chunk, lang="iw", tokenizer_func=tokenize_for_speech)
                tts.save(mp3_path)
                if not os.path.isfile(mp3_path) or os.path.getsize(mp3_path) < 128:
                    raise RuntimeError(
                        f"Google TTS returned an empty audio segment (line {line_index + 1}, part {chunk_index + 1})"
                    )

                subprocess.run(
                    [
                        "ffmpeg", "-y", "-nostdin", "-hide_banner", "-loglevel", "error",
                        "-i", mp3_path, "-vn", "-ac", "1", "-ar", str(source_rate),
                        "-c:a", "pcm_s16le", wav_path,
                    ],
                    check=True,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.PIPE,
                    timeout=60,
                )

                with wave.open(wav_path, "rb") as chunk_wav:
                    if (
                        chunk_wav.getnchannels() != 1
                        or chunk_wav.getsampwidth() != 2
                        or chunk_wav.getframerate() != source_rate
                    ):
                        raise RuntimeError("TTS chunk decoder returned an unexpected audio format")
                    raw_samples = array('h')
                    raw_samples.frombytes(chunk_wav.readframes(chunk_wav.getnframes()))

                if sys.byteorder != "little":
                    raw_samples.byteswap()
                trimmed_samples = _trim_tts_chunk_padding(raw_samples, source_rate)
                if not trimmed_samples:
                    raise RuntimeError(
                        f"TTS chunk contains no usable audio (line {line_index + 1}, part {chunk_index + 1})"
                    )

                if line_pcm:
                    line_pcm = _crossfade_pcm_chunks(line_pcm, trimmed_samples, source_rate)
                else:
                    line_pcm = array('h', trimmed_samples)
                chunk_number += 1

            if line_pcm:
                complete_pcm.extend(line_pcm)
                if line_index < len(bounded_lines) - 1:
                    complete_pcm.extend(array('h', [0]) * line_pause_samples)

        if not complete_pcm or chunk_number == 0:
            return False

        joined_wav = os.path.join(temp_dir, "joined_24k.wav")
        with wave.open(joined_wav, "wb") as joined_file:
            joined_file.setnchannels(1)
            joined_file.setsampwidth(2)
            joined_file.setframerate(source_rate)
            pcm_bytes = complete_pcm.tobytes()
            if sys.byteorder != "little":
                swapped = array('h')
                swapped.frombytes(pcm_bytes)
                swapped.byteswap()
                pcm_bytes = swapped.tobytes()
            joined_file.writeframes(pcm_bytes)

        output_temp = os.path.join(temp_dir, "final.wav")
        audio_filter = (
            "apad=pad_dur=0.15,aresample=8000,aformat=sample_fmts=s16,"
            "highpass=f=200:p=2,equalizer=f=265:t=q:w=1:g=-4,"
            "afftdn=nr=4:nf=-54:tn=0:gs=5,equalizer=f=320:t=q:w=1.4:g=-1.3,"
            "aformat=sample_fmts=s16,asetpts=PTS-STARTPTS,apad=pad_len=200,"
            f"atempo={speed},aformat=sample_fmts=s16,"
            "highpass=f=240:p=2,lowpass=f=3450:p=2"
        )
        subprocess.run(
            [
                "ffmpeg", "-y", "-nostdin", "-hide_banner", "-loglevel", "error",
                "-i", joined_wav, "-filter:a", audio_filter,
                "-ar", "8000", "-ac", "1", "-vn", "-c:a", "pcm_s16le", output_temp,
            ],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
            timeout=180,
        )

        with wave.open(output_temp, "rb") as result:
            params = result.getparams()
            if (
                params.nchannels != 1
                or params.sampwidth != 2
                or params.framerate != 8000
                or params.nframes < 800
            ):
                raise RuntimeError("Generated WAV is incomplete or has an unexpected format")

        shutil.copyfile(output_temp, output_file)

    soften_phone_audio(output_file)
    return os.path.exists(output_file) and os.path.getsize(output_file) > 0


def get_yemot_dir_files(extension):
    try:
        resp = SESSION.get(
            "https://www.call2all.co.il/ym/api/GetIVR2Dir",
            params={
                "token": f"{PHONE_NUMBER}:{PASSWORD}",
                "path": f"ivr2:{extension}",
            },
            timeout=20,
        )
        data = resp.json()
        if data.get("responseStatus") != "OK":
            return None
        files = data.get("files", [])
        numbered = []
        for f in files:
            name = f.get("name", "")
            m = re.match(r'^(\d{3,})\.(wav|mp3)$', name, re.IGNORECASE)
            if m:
                numbered.append((int(m.group(1)), name))
        numbered.sort(key=lambda x: x[0])
        return numbered
    except Exception as e:
        print(f"  GetIVR2Dir error on {extension}: {e}")
        return None


def yemot_file_action(action, file_paths, target=None):
    payload = {
        "token": f"{PHONE_NUMBER}:{PASSWORD}",
        "action": action,
    }
    for idx, p in enumerate(file_paths):
        payload[f"what{idx}"] = p
    if target is not None:
        payload["target"] = target
    resp = SESSION.post("https://www.call2all.co.il/ym/api/FileAction", data=payload, timeout=30)
    return resp.json()


def rollover_extension_safely(extension, ch_state):
    print(f"Checking rollover for extension {extension}...")
    numbered = get_yemot_dir_files(extension)
    if numbered is None:
        print(f"  Skipping rollover on {extension} due to directory read error.")
        return False

    if not numbered:
        ch_state["next_file_num"] = 0
        return True

    max_existing = numbered[-1][0]
    if max_existing < ROLLOVER_THRESHOLD - 1:
        ch_state["next_file_num"] = max_existing + 1
        print(f"  Extension {extension} already rolled over (max={max_existing}). Synced next_file_num={max_existing + 1}.")
        return True

    to_keep = numbered[-KEEP_RECENT_FILES:]
    keep_names = {name for _, name in to_keep}
    to_delete = [f"ivr2:{extension}/{name}" for _, name in numbered if name not in keep_names]

    for i in range(0, len(to_delete), 50):
        batch = to_delete[i:i + 50]
        try:
            yemot_file_action("delete", batch)
        except Exception as e:
            print(f"  Batch delete warning on {extension}: {e}")

    new_slot = 0
    for old_num, old_name in to_keep:
        ext_suffix = old_name.split(".")[-1]
        src = f"ivr2:{extension}/{old_name}"
        dst = f"ivr2:{extension}/{new_slot:03d}.{ext_suffix}"
        if src != dst:
            moved = False
            for _ in range(2):
                try:
                    res = yemot_file_action("move", [src], target=dst)
                    if res.get("responseStatus") == "OK":
                        moved = True
                        break
                except Exception:
                    pass
            if not moved:
                try:
                    yemot_file_action("delete", [src])
                except Exception:
                    pass
        new_slot += 1

    verify_files = get_yemot_dir_files(extension)
    if verify_files is not None:
        stragglers = [f"ivr2:{extension}/{name}" for num, name in verify_files if num >= new_slot]
        if stragglers:
            for i in range(0, len(stragglers), 50):
                try:
                    yemot_file_action("delete", stragglers[i:i + 50])
                except Exception:
                    pass

    ch_state["next_file_num"] = new_slot
    print(f"  Rollover complete for {extension}. Next file slot: {new_slot:03d}")
    return True


def upload_to_yemot(local_file, extension, file_num):
    yemot_filename = f"{file_num:03d}.wav"
    with open(local_file, "rb") as f:
        resp = SESSION.post(
            "https://www.call2all.co.il/ym/api/UploadFile",
            data={
                "token": f"{PHONE_NUMBER}:{PASSWORD}",
                "path": f"ivr2:{extension}/{yemot_filename}",
                "convertAudio": "0",
            },
            files={"file": f},
            timeout=30,
        )
    return resp.json().get("responseStatus") == "OK"


def sync_channel(channel_name, extension, state, acronyms_db):
    ch_state = state.setdefault(channel_name, {
        "last_post_id": 0,
        "next_file_num": 0,
        "seen_post_ids": [],
        "recent_fingerprints": [],
        "learned_endings": [],
        "learned_inline_endings": [],
        "ending_window_20": [],
        "last_lines_5": [],
        "tts_failures": {},
    })

    seen_ids = set(ch_state.setdefault("seen_post_ids", []))
    recent_fps = ch_state.setdefault("recent_fingerprints", [])
    tts_failures = ch_state.setdefault("tts_failures", {})

    try:
        res = SESSION.get(f"https://t.me/s/{channel_name}", timeout=15)
        if res.status_code != 200:
            print(f"HTTP {res.status_code} for {channel_name}")
            return False

        soup = BeautifulSoup(res.text, "html.parser")
        wraps = soup.find_all("div", class_="tgme_widget_message_wrap")
        if not wraps:
            return False

        posts = []
        for w in wraps:
            msg_div = w.find("div", class_="tgme_widget_message")
            if not msg_div or not msg_div.get("data-post"):
                continue
            try:
                post_id = int(msg_div["data-post"].split("/")[-1])
            except Exception:
                continue
            text_div = w.find("div", class_="tgme_widget_message_text")
            if not text_div:
                continue
            posts.append((post_id, w, text_div))

        if not posts:
            return False

        posts.sort(key=lambda x: x[0])
        last_post_id = ch_state.get("last_post_id", 0)

        if last_post_id == 0:
            new_posts = posts[-INITIAL_FETCH:]
        else:
            new_posts = [p for p in posts if p[0] > last_post_id and p[0] not in seen_ids]

        if not new_posts:
            return False

        state_changed = False
        print(f"Channel {channel_name} ({extension}): {len(new_posts)} new posts")

        for post_id, wrap_div, text_div in new_posts:
            if post_id in seen_ids or post_id <= ch_state.get("last_post_id", 0):
                continue

            if has_inline_button(wrap_div):
                print(f"  Skipping post #{post_id} (inline Telegram button detected)")
                ch_state["last_post_id"] = post_id
                seen_ids.add(post_id)
                state_changed = True
                continue

            raw_full_text, lines = extract_clean_lines_from_html(text_div)

            is_ad, ad_reason = is_advertisement(raw_full_text)
            if is_ad:
                print(f"  Skipping post #{post_id} (ad filter: {ad_reason})")
                ch_state["last_post_id"] = post_id
                seen_ids.add(post_id)
                state_changed = True
                continue

            if not lines:
                ch_state["last_post_id"] = post_id
                seen_ids.add(post_id)
                state_changed = True
                continue

            lines = apply_and_update_ending_learning(lines, ch_state, channel_name)
            state_changed = True

            if not lines or count_real_words(" ".join(lines)) < 2:
                ch_state["last_post_id"] = post_id
                seen_ids.add(post_id)
                continue

            post_fingerprint = normalize_for_compare(" ".join(lines))
            if is_similar_to_recent(post_fingerprint, recent_fps):
                print(f"  Skipping post #{post_id} (edited/duplicate content detected)")
                ch_state["last_post_id"] = post_id
                seen_ids.add(post_id)
                continue

            expanded_lines = [expand_acronyms(ln, acronyms_db) for ln in lines]

            next_num = ch_state.get("next_file_num", 0)
            if next_num >= ROLLOVER_THRESHOLD:
                if not rollover_extension_safely(extension, ch_state):
                    break
                next_num = ch_state.get("next_file_num", 0)

            local_audio = f"temp_{channel_name}_{post_id}.wav"
            try:
                ok_audio = generate_structured_audio(expanded_lines, local_audio, speed=SPEECH_SPEED)
                if not ok_audio:
                    raise RuntimeError("Empty audio output")

                if upload_to_yemot(local_audio, extension, next_num):
                    print(f"  Uploaded {next_num:03d}.wav (post #{post_id})")
                    ch_state["next_file_num"] = next_num + 1
                    ch_state["last_post_id"] = post_id
                    seen_ids.add(post_id)
                    recent_fps.append(post_fingerprint)
                    if len(recent_fps) > 10:
                        del recent_fps[:-10]
                    tts_failures.pop(str(post_id), None)
                    state_changed = True
                else:
                    print(f"  Upload failed for post #{post_id}")
                    break
            except Exception as e:
                fails = tts_failures.get(str(post_id), 0) + 1
                tts_failures[str(post_id)] = fails
                print(f"  TTS error on post #{post_id} (attempt {fails}/{MAX_TTS_RETRIES}): {e}")
                if fails >= MAX_TTS_RETRIES:
                    print(f"  Skipping stuck post #{post_id} after {MAX_TTS_RETRIES} failures.")
                    ch_state["last_post_id"] = post_id
                    seen_ids.add(post_id)
                    tts_failures.pop(str(post_id), None)
                    state_changed = True
                else:
                    break
            finally:
                if os.path.exists(local_audio):
                    try:
                        os.remove(local_audio)
                    except Exception:
                        pass

        ch_state["seen_post_ids"] = sorted(seen_ids)[-50:]
        return state_changed

    except Exception as e:
        print(f"Error syncing {channel_name}: {e}")
        return False


def main():
    if should_skip_for_shabbat():
        print("Shabbat interval active. Skipping run.")
        return

    acronyms_db = load_or_build_acronyms()
    state = load_state()

    for channel, ext in CHANNELS.items():
        changed = sync_channel(channel, ext, state, acronyms_db)
        if changed:
            save_state(state)

    if os.path.exists("temp_line_silence.mp3"):
        try:
            os.remove("temp_line_silence.mp3")
        except Exception:
            pass


if __name__ == "__main__":
    main()
