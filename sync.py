import os
import re
import json
import time
import shutil
import tempfile
import subprocess
import requests
from difflib import SequenceMatcher
from datetime import datetime
from zoneinfo import ZoneInfo
from bs4 import BeautifulSoup
from gtts import gTTS
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

PHONE_NUMBER = os.environ.get("NAME", "").strip()
PASSWORD = os.environ.get("PASS", "").strip()

INITIAL_FETCH = 5
SPEECH_SPEED = 1.20
STATE_FILE = "channels_state.json"
SHABBAT_STATE_FILE = "last_shabbat_run.txt"
ACRONYMS_DB_FILE = "acronyms_db.json"
SHABBAT_INTERVAL_SECONDS = 5 * 3600

# ימות המשיח: יעד הניקוי הוא 500. 800 הוא סף חירום שאסור לחצות.
KEEP_RECENT_FILES = 500
SOFT_FILE_LIMIT = 500
HARD_FILE_LIMIT = 800  # מספר הקבצים בפועל בתיקייה, לא המספר הסידורי בשם הקובץ
MAX_FILE_NUMBER = 999
ROLLOVER_THRESHOLD = 990
DIRECTORY_PAGE_SIZE = 200
MAX_DIRECTORY_PAGES = 100
FILE_ACTION_BATCH_SIZE = 50

MAX_TTS_RETRIES = 3
TTS_TIMEOUT = (15, 60)
TELEGRAM_TIMEOUT = (12, 25)
MAX_TELEGRAM_PAGES = 250
MAX_POSTS_PER_CHANNEL_PER_RUN = 50
MAX_PENDING_POSTS = 200
PENDING_RETRIES_PER_RUN = 5

ENDING_WINDOW_SIZE = 20
ENDING_LEARN_THRESHOLD = 5
CONSECUTIVE_INLINE_THRESHOLD = 5
LINE_PAUSE_SECONDS = 0.35
TTS_CHUNK_PAUSE_SECONDS = 0.08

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
SESSION.headers.update({
    "User-Agent": "Mozilla/5.0 (compatible; KAV-BOT/2.0; +https://github.com/IYR0S/KAV-BOT)",
    "Accept-Language": "he,en-US;q=0.8,en;q=0.6",
})

# Retry GETs only. We do not automatically retry POST uploads/deletions because
# a timed-out POST may already have been applied by Yemot.
_get_retry = Retry(
    total=3,
    connect=3,
    read=2,
    status=3,
    backoff_factor=0.7,
    status_forcelist=(429, 500, 502, 503, 504),
    allowed_methods=frozenset({"GET"}),
    raise_on_status=False,
)
SESSION.mount("https://", HTTPAdapter(max_retries=_get_retry, pool_connections=20, pool_maxsize=20))
SESSION.mount("http://", HTTPAdapter(max_retries=_get_retry, pool_connections=20, pool_maxsize=20))


def is_shabbat_now():
    """בדיקת שבת לפי שעון ישראל כולל שעון קיץ/חורף."""
    now = datetime.now(ZoneInfo("Asia/Jerusalem"))
    if now.weekday() == 4 and now.hour >= 16:
        return True
    if now.weekday() == 5 and now.hour < 21:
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

    tmp_path = SHABBAT_STATE_FILE + ".tmp"
    with open(tmp_path, "w", encoding="utf-8") as f:
        f.write(str(now_ts))
    os.replace(tmp_path, SHABBAT_STATE_FILE)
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
        # Keep startup bounded; the built-in Hebrew acronym dictionary is complete
        # enough to keep the channel sync running even if Wiktionary is unavailable.
        while pages_fetched < 1:
            params = {
                "action": "query",
                "list": "categorymembers",
                "cmtitle": "קטגוריה:ראשי תיבות",
                "cmlimit": "100",
                "format": "json",
            }
            if cmcontinue:
                params["cmcontinue"] = cmcontinue
            resp = SESSION.get("https://he.wiktionary.org/w/api.php", params=params, timeout=8)
            data = resp.json()
            members = data.get("query", {}).get("categorymembers", [])
            titles = [m["title"] for m in members if '"' in m["title"] or "״" in m["title"]]

            # One compact extraction batch; never let this optional lookup stall every channel.
            titles = titles[:50]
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
                    timeout=8,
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
    """שמירה אטומית: הפסקת ריצה לא תשאיר JSON חלקי."""
    directory = os.path.dirname(os.path.abspath(STATE_FILE))
    fd, tmp_path = tempfile.mkstemp(prefix="channels_state_", suffix=".tmp", dir=directory)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(state, f, ensure_ascii=False, indent=2)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp_path, STATE_FILE)
    finally:
        if os.path.exists(tmp_path):
            try:
                os.remove(tmp_path)
            except OSError:
                pass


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
    # Require a clearly repeated signature, not a short legitimate sentence ending.
    if len(words) < 3:
        return False
    if len(norm_text) < 13:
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
    """פיצול לבקשות Google TTS בלי לחתוך באמצע מילה או להפריד משפט ככל האפשר."""
    limit = max(60, min(90, int(getattr(gTTS, "GOOGLE_TTS_MAX_CHARS", 100)) - 8))
    parts = []
    remaining = (text or "").strip()

    while remaining:
        if len(remaining) <= limit:
            parts.append(remaining)
            break

        window = remaining[:limit + 1]
        cut = 0
        # קודם גבול משפט, אחר כך פסיק/נקודתיים, ורק לבסוף רווח.
        for marks in (r'[.!?…]+["”»)]*(?=\s)', r'[,;:،؛—–]+["”»)]*(?=\s)'):
            boundaries = list(re.finditer(marks, window))
            if boundaries:
                candidate = boundaries[-1].end()
                if candidate >= int(limit * 0.45):
                    cut = candidate
                    break

        if not cut:
            cut = window.rfind(" ")
        if cut <= 0:
            cut = limit

        chunk = remaining[:cut].strip()
        if chunk:
            parts.append(chunk)
        remaining = remaining[cut:].strip()

    return parts


def _run_ffmpeg(args):
    """הרצת ffmpeg עם הודעת שגיאה שימושית במקום לבלוע את הפלט."""
    result = subprocess.run(
        ["ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "error", *args],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        check=False,
    )
    if result.returncode != 0:
        message = (result.stderr or "ffmpeg failed").strip()
        raise RuntimeError(message[-1600:])


def generate_structured_audio(lines, output_file, speed=SPEECH_SPEED):
    """יוצר WAV רציף מקטעי TTS עצמאיים שהומרו ל-PCM לפני החיבור.

    כל בקשת Google TTS מכילה מקטע קצר אחד בלבד. כך לא מחברים זרמי MP3
    ארוכים, ואין noise-gate / חיתוך שקט שעלולים לבלוע הברה חלשה בסוף מילה.
    """
    formatted_lines = [format_line_for_tts(ln) for ln in lines if ln and ln.strip()]
    formatted_lines = [ln for ln in formatted_lines if ln]
    if not formatted_lines:
        return False

    temp_dir = tempfile.mkdtemp(prefix="kav_tts_")
    wav_segments = []
    try:
        chunk_silence = os.path.join(temp_dir, "chunk_silence.wav")
        line_silence = os.path.join(temp_dir, "line_silence.wav")
        for silence_path, duration in (
            (chunk_silence, TTS_CHUNK_PAUSE_SECONDS),
            (line_silence, LINE_PAUSE_SECONDS),
        ):
            _run_ffmpeg([
                "-y", "-f", "lavfi", "-i", "anullsrc=r=24000:cl=mono",
                "-t", str(duration), "-ac", "1", "-ar", "24000",
                "-c:a", "pcm_s16le", silence_path,
            ])

        segment_index = 0
        for line_index, line_text in enumerate(formatted_lines):
            chunks = tokenize_for_speech(line_text)
            for chunk_index, chunk_text in enumerate(chunks):
                mp3_path = os.path.join(temp_dir, f"segment_{segment_index:05d}.mp3")
                wav_path = os.path.join(temp_dir, f"segment_{segment_index:05d}.wav")
                segment_index += 1

                last_error = None
                for attempt in range(1, MAX_TTS_RETRIES + 1):
                    try:
                        if os.path.exists(mp3_path):
                            os.remove(mp3_path)
                        # The chunk is already <=90 chars; force one TTS request
                        # so gTTS will not concatenate multiple MP3 streams.
                        tts = gTTS(
                            text=chunk_text,
                            lang="iw",
                            slow=False,
                            timeout=TTS_TIMEOUT,
                            tokenizer_func=lambda value: [value],
                        )
                        tts.save(mp3_path)
                        if not os.path.exists(mp3_path) or os.path.getsize(mp3_path) < 256:
                            raise RuntimeError("Google TTS returned an empty/short MP3")
                        last_error = None
                        break
                    except Exception as exc:
                        last_error = exc
                        print(
                            f"  Google TTS segment {segment_index} "
                            f"(line {line_index + 1}/{len(formatted_lines)}) "
                            f"attempt {attempt}/{MAX_TTS_RETRIES}: {exc}"
                        )
                        if attempt < MAX_TTS_RETRIES:
                            time.sleep(attempt * 1.5)

                if last_error is not None:
                    raise RuntimeError(f"Google TTS failed on segment {segment_index}: {last_error}")

                # Decode each individual MP3 to the same PCM format before joining.
                _run_ffmpeg([
                    "-y", "-i", mp3_path, "-vn", "-ac", "1", "-ar", "24000",
                    "-c:a", "pcm_s16le", wav_path,
                ])
                if not os.path.exists(wav_path) or os.path.getsize(wav_path) <= 44:
                    raise RuntimeError(f"Decoded TTS segment {segment_index} is empty")

                wav_segments.append(wav_path)
                if chunk_index < len(chunks) - 1:
                    wav_segments.append(chunk_silence)

            if line_index < len(formatted_lines) - 1:
                wav_segments.append(line_silence)

        concat_list = os.path.join(temp_dir, "concat.txt")
        with open(concat_list, "w", encoding="utf-8") as f:
            for path in wav_segments:
                escaped = os.path.abspath(path).replace("'", "'\\''")
                f.write(f"file '{escaped}'\n")

        merged_wav = os.path.join(temp_dir, "merged.wav")
        _run_ffmpeg([
            "-y", "-f", "concat", "-safe", "0", "-i", concat_list,
            "-ac", "1", "-ar", "24000", "-c:a", "pcm_s16le", merged_wav,
        ])

        final_tmp = os.path.join(temp_dir, "final.wav")
        # No agate/denoiser/atrim/soften pass: these can erase quiet final syllables.
        audio_filter = (
            "highpass=f=100,lowpass=f=3600,"
            f"atempo={float(speed):.4f},aresample=8000,"
            "alimiter=limit=0.95:attack=5:release=80,apad=pad_dur=0.35"
        )
        _run_ffmpeg([
            "-y", "-i", merged_wav, "-af", audio_filter,
            "-ac", "1", "-ar", "8000", "-c:a", "pcm_s16le", final_tmp,
        ])

        if not os.path.exists(final_tmp) or os.path.getsize(final_tmp) <= 1024:
            raise RuntimeError("Final WAV is empty or unexpectedly small")

        os.replace(final_tmp, output_file)
        return True
    finally:
        shutil.rmtree(temp_dir, ignore_errors=True)


def _api_bool(value):
    return value is True or str(value).strip().lower() in {"true", "1", "yes"}


def _json_response(response, operation):
    response.raise_for_status()
    try:
        data = response.json()
    except ValueError as exc:
        raise RuntimeError(f"{operation}: Yemot returned non-JSON response") from exc
    if not isinstance(data, dict):
        raise RuntimeError(f"{operation}: unexpected response type")
    return data


def get_yemot_dir_files(extension):
    """קורא את כל קבצי השמע המספריים, בעמודים, גם מעבר ל-1,000 קבצים."""
    all_records = {}
    offset = 0

    try:
        for page_index in range(MAX_DIRECTORY_PAGES):
            params = {
                "token": f"{PHONE_NUMBER}:{PASSWORD}",
                "path": f"ivr2:{extension}",
                "filesFrom": offset,
                "filesLimit": offset + DIRECTORY_PAGE_SIZE,
                "orderBy": "name",
                "orderDir": "asc",
            }
            response = SESSION.get(
                "https://www.call2all.co.il/ym/api/GetIVR2Dir",
                params=params,
                timeout=30,
            )
            data = _json_response(response, f"GetIVR2Dir {extension}")
            if data.get("responseStatus") != "OK":
                print(f"  GetIVR2Dir rejected {extension}: {data.get('message') or data.get('responseStatus')}")
                return None

            page = data.get("files")
            if not isinstance(page, list):
                print(f"  GetIVR2Dir returned no valid files array for {extension}")
                return None
            if not page:
                break

            new_names = 0
            for record in page:
                if not isinstance(record, dict):
                    continue
                name = str(record.get("name", "")).strip()
                if name and name not in all_records:
                    all_records[name] = record
                    new_names += 1

            # If the API ignores pagination, fail closed instead of assuming the
            # first page is a complete directory and deleting unseen messages.
            if new_names == 0:
                print(f"  GetIVR2Dir pagination repeated a page on {extension}; refusing cleanup.")
                return None

            if len(page) < DIRECTORY_PAGE_SIZE:
                break
            offset += len(page)
        else:
            print(f"  GetIVR2Dir exceeded {MAX_DIRECTORY_PAGES} pages on {extension}; refusing cleanup.")
            return None

        numbered = []
        audio_extensions = {"wav", "mp3", "ogg", "m4a", "aac", "amr", "wma"}
        for name, record in all_records.items():
            match = re.match(r"^(\d{3,})\.([A-Za-z0-9]+)$", name, re.IGNORECASE)
            if not match:
                continue
            extension_name = match.group(2).lower()
            file_type = str(record.get("fileType", "")).strip().upper()
            if extension_name in audio_extensions or file_type == "AUDIO":
                numbered.append((int(match.group(1)), name))
        numbered.sort(key=lambda item: (item[0], item[1].lower()))
        return numbered
    except Exception as exc:
        print(f"  GetIVR2Dir error on {extension}: {exc}")
        return None


def yemot_file_action(action, file_paths, target=None):
    payload = {
        "token": f"{PHONE_NUMBER}:{PASSWORD}",
        "action": action,
    }
    for index, path in enumerate(file_paths):
        payload[f"what{index}"] = path
    if target is not None:
        payload["target"] = target

    response = SESSION.post(
        "https://www.call2all.co.il/ym/api/FileAction",
        data=payload,
        timeout=45,
    )
    return _json_response(response, f"FileAction {action}")


def _file_action_succeeded(result, expected_count):
    """FileAction documents success/reports; responseStatus is not sufficient."""
    if not isinstance(result, dict):
        return False
    reports = result.get("reports")
    if isinstance(reports, list) and reports:
        report_success = len(reports) >= expected_count and all(
            isinstance(report, dict) and _api_bool(report.get("success"))
            for report in reports[:expected_count]
        )
        if not report_success:
            return False
        if "success" in result and not _api_bool(result.get("success")):
            return False
        return True
    if "success" in result:
        return _api_bool(result.get("success"))
    # Some older endpoints may still return responseStatus=OK.
    return result.get("responseStatus") == "OK"


def _set_next_file_num(ch_state, numbered_files):
    ch_state["next_file_num"] = (numbered_files[-1][0] + 1) if numbered_files else 0


def enforce_file_limit(extension, ch_state, target=KEEP_RECENT_FILES):
    """Keep only the newest 500 numbered audio files and verify every deletion."""
    numbered = get_yemot_dir_files(extension)
    if numbered is None:
        print(f"  Cannot verify directory {extension}; cleanup/upload is blocked safely.")
        return False

    if len(numbered) <= target:
        _set_next_file_num(ch_state, numbered)
        return True

    if len(numbered) > target:
        delete_items = numbered[:len(numbered) - target]
        expected_keep = {name for _, name in numbered[-target:]}
        delete_paths = [f"ivr2:{extension}/{name}" for _, name in delete_items]
        print(f"  {extension}: found {len(numbered)} audio files; deleting {len(delete_paths)} oldest to keep {target}.")

        for index in range(0, len(delete_paths), FILE_ACTION_BATCH_SIZE):
            batch = delete_paths[index:index + FILE_ACTION_BATCH_SIZE]
            try:
                result = yemot_file_action("delete", batch)
            except Exception as exc:
                print(f"  Delete request failed on {extension}: {exc}")
                return False
            if not _file_action_succeeded(result, len(batch)):
                print(f"  Yemot did not confirm delete batch on {extension}: {result}")
                return False

    verified = get_yemot_dir_files(extension)
    if verified is None:
        print(f"  Could not verify cleanup for {extension}; no upload will be attempted.")
        return False
    if len(verified) > target:
        print(f"  Cleanup incomplete for {extension}: {len(verified)} files remain (target {target}).")
        return False
    verified_names = {name for _, name in verified}
    if not expected_keep.issubset(verified_names):
        missing = sorted(expected_keep - verified_names)[:10]
        print(f"  Safety check failed for {extension}; some newest files are missing: {missing}")
        return False

    _set_next_file_num(ch_state, verified)
    return True


def prepare_extension_for_upload(extension, ch_state):
    """Preflight real directory state, cleanup to 500, and guard the 1,000 index."""
    numbered = get_yemot_dir_files(extension)
    if numbered is None:
        print(f"  Cannot read {extension}; refusing upload to avoid overwrite/overflow.")
        return None

    if len(numbered) >= HARD_FILE_LIMIT:
        print(f"  HARD LIMIT reached on {extension}: {len(numbered)} files. Emergency cleanup to {SOFT_FILE_LIMIT} required.")
        if not enforce_file_limit(extension, ch_state, target=SOFT_FILE_LIMIT):
            print(f"  HARD LIMIT protection blocked upload on {extension}.")
            return None
    elif len(numbered) > SOFT_FILE_LIMIT:
        if not enforce_file_limit(extension, ch_state, target=SOFT_FILE_LIMIT):
            return None
    else:
        _set_next_file_num(ch_state, numbered)

    # Re-read/verify and safely reset numeric names before reaching 1,000.
    if ch_state.get("next_file_num", 0) >= ROLLOVER_THRESHOLD:
        if not rollover_extension_safely(extension, ch_state):
            print(f"  Rollover protection blocked upload on {extension}.")
            return None

    next_num = int(ch_state.get("next_file_num", 0) or 0)
    # 800 is a limit on the number of files in the folder, not the serial
    # number in the filename. Filenames may continue up to 989; we re-index
    # at 990 so they never cross the 999/1,000 boundary.
    if next_num > MAX_FILE_NUMBER:
        print(f"  Serial filename number {next_num} is beyond {MAX_FILE_NUMBER} on {extension}; refusing upload.")
        return None
    return next_num


def rollover_extension_safely(extension, ch_state):
    """Safely re-number retained files before the serial index reaches 1,000.

    Moves are ordered so a destination is used only after its old file has been
    moved away. If a rename cycle is detected, completed moves are rolled back.
    Sources are never deleted by this procedure.
    """
    numbered = get_yemot_dir_files(extension)
    if numbered is None:
        return False
    if len(numbered) > SOFT_FILE_LIMIT:
        if not enforce_file_limit(extension, ch_state, target=SOFT_FILE_LIMIT):
            return False
        numbered = get_yemot_dir_files(extension)
        if numbered is None:
            return False

    if not numbered:
        ch_state["next_file_num"] = 0
        return True

    if numbered[-1][0] < ROLLOVER_THRESHOLD - 1:
        _set_next_file_num(ch_state, numbered)
        return True

    current_names = {name.lower() for _, name in numbered}
    target_names = set()
    pending_moves = {}
    for new_num, (_, old_name) in enumerate(numbered):
        suffix = old_name.rsplit(".", 1)[-1].lower()
        new_name = f"{new_num:03d}.{suffix}"
        target_lower = new_name.lower()
        if target_lower in target_names:
            print(f"  Cannot re-number {extension}: duplicate target name {new_name}.")
            return False
        target_names.add(target_lower)
        if old_name.lower() != target_lower:
            pending_moves[old_name] = new_name

    if not pending_moves:
        ch_state["next_file_num"] = len(numbered)
        return True

    completed = []

    def rollback_completed_moves():
        rollback_ok = True
        for old_name, new_name in reversed(completed):
            try:
                rollback = yemot_file_action(
                    "move",
                    [f"ivr2:{extension}/{new_name}"],
                    target=f"ivr2:{extension}/{old_name}",
                )
                if not _file_action_succeeded(rollback, 1):
                    rollback_ok = False
                    print(f"  ROLLBACK NOT CONFIRMED: {new_name} -> {old_name}")
            except Exception as rollback_exc:
                rollback_ok = False
                print(f"  ROLLBACK ERROR {new_name} -> {old_name}: {rollback_exc}")
        return rollback_ok

    move_count = len(pending_moves)
    while pending_moves:
        ready = None
        # A move is safe only when its destination is currently vacant.
        for old_name, new_name in pending_moves.items():
            if new_name.lower() not in current_names:
                ready = (old_name, new_name)
                break

        if ready is None:
            print(f"  Re-numbering cycle detected on {extension}; rolling back without deleting files.")
            if not rollback_completed_moves():
                print(f"  WARNING: inspect extension {extension}; rollback could not be fully confirmed.")
            return False

        old_name, new_name = ready
        source = f"ivr2:{extension}/{old_name}"
        target = f"ivr2:{extension}/{new_name}"
        try:
            result = yemot_file_action("move", [source], target=target)
        except Exception as exc:
            result = None
            print(f"  Re-number move exception {old_name} -> {new_name}: {exc}")

        move_confirmed = result is not None and _file_action_succeeded(result, 1)
        if not move_confirmed:
            # A timed-out response may still have moved the file. Verify before
            # rolling back so a successful but unacknowledged move is not lost.
            current = get_yemot_dir_files(extension)
            if current is not None:
                actual_names = {name.lower() for _, name in current}
                if new_name.lower() in actual_names and old_name.lower() not in actual_names:
                    move_confirmed = True

        if not move_confirmed:
            print(f"  Re-numbering failed on {extension} at {old_name} -> {new_name}; rolling back.")
            if not rollback_completed_moves():
                print(f"  WARNING: inspect extension {extension}; rollback could not be fully confirmed.")
            return False

        current_names.discard(old_name.lower())
        current_names.add(new_name.lower())
        completed.append((old_name, new_name))
        del pending_moves[old_name]

        done = len(completed)
        if done % 100 == 0 or done == move_count:
            print(f"  Re-numbering {extension}: {done}/{move_count} files moved.")

    verified = get_yemot_dir_files(extension)
    expected_names = {
        f"{index:03d}.{name.rsplit('.', 1)[-1].lower()}"
        for index, (_, name) in enumerate(numbered)
    }
    verified_names = {name.lower() for _, name in verified} if verified is not None else set()
    if verified is None or len(verified) != len(numbered) or verified_names != expected_names:
        print(f"  Re-number verification failed for {extension}; attempting rollback.")
        if not rollback_completed_moves():
            print(f"  WARNING: rollback could not be fully confirmed for {extension}.")
        return False

    ch_state["next_file_num"] = len(verified)
    print(f"  Re-numbering complete for {extension}. Next file slot: {ch_state['next_file_num']:03d}")
    return True


def upload_to_yemot(local_file, extension, file_num):
    yemot_filename = f"{file_num:03d}.wav"
    try:
        with open(local_file, "rb") as audio_file:
            response = SESSION.post(
                "https://www.call2all.co.il/ym/api/UploadFile",
                data={
                    "token": f"{PHONE_NUMBER}:{PASSWORD}",
                    "path": f"ivr2:{extension}/{yemot_filename}",
                    "convertAudio": "0",
                },
                files={"file": (yemot_filename, audio_file, "audio/wav")},
                timeout=120,
            )
        data = _json_response(response, f"UploadFile {extension}/{yemot_filename}")
    except Exception as exc:
        print(f"  Upload response uncertain for {extension}/{yemot_filename}: {exc}")
        current = get_yemot_dir_files(extension)
        if current is not None and any(name.lower() == yemot_filename.lower() for _, name in current):
            print(f"  Verified {yemot_filename} on Yemot after uncertain upload response.")
            return True
        # Try the documented single-file lookup if the directory could not be read.
        try:
            check = SESSION.get(
                "https://www.call2all.co.il/ym/api/GetFile",
                params={
                    "token": f"{PHONE_NUMBER}:{PASSWORD}",
                    "what": f"ivr2:{extension}/{yemot_filename}",
                },
                timeout=20,
            )
            check_data = _json_response(check, f"GetFile {extension}/{yemot_filename}")
            if check_data.get("responseStatus") == "OK" or _api_bool(check_data.get("exists")):
                return True
        except Exception:
            pass
        return False
    if data.get("responseStatus") == "OK" or _api_bool(data.get("success")):
        return True

    # If the HTTP response was ambiguous, verify whether the uniquely chosen
    # filename actually appeared. Never delete or overwrite another file.
    print(f"  UploadFile response was not successful for {extension}/{yemot_filename}: {data}")
    current = get_yemot_dir_files(extension)
    if current is not None and any(name.lower() == yemot_filename.lower() for _, name in current):
        print(f"  Upload appears on Yemot despite response; treating as successful: {yemot_filename}")
        return True
    return False

def _remember_processed_post(ch_state, seen_ids, post_id, state):
    ch_state["last_post_id"] = max(int(ch_state.get("last_post_id", 0) or 0), int(post_id))
    seen_ids.add(int(post_id))
    ch_state["seen_post_ids"] = sorted(seen_ids)[-200:]
    save_state(state)


def _upload_lines_for_post(channel_name, extension, post_id, lines, ch_state):
    next_num = prepare_extension_for_upload(extension, ch_state)
    if next_num is None:
        return False, "directory_preflight_failed"

    safe_channel = re.sub(r"[^A-Za-z0-9_-]+", "_", channel_name)
    local_audio = os.path.join(tempfile.gettempdir(), f"kav_{safe_channel}_{post_id}_{os.getpid()}.wav")
    try:
        ok_audio = generate_structured_audio(lines, local_audio, speed=SPEECH_SPEED)
        if not ok_audio:
            return False, "empty_audio"

        try:
            uploaded = upload_to_yemot(local_audio, extension, next_num)
        except Exception as exc:
            print(f"  Upload exception for {extension}/{next_num:03d}.wav: {exc}")
            return False, "upload_failed"
        if not uploaded:
            return False, "upload_failed"

        ch_state["next_file_num"] = next_num + 1
        # Cleanup after every upload if the folder rose above the target.
        # At worst the count can briefly be 501, never anywhere near 800.
        if not enforce_file_limit(extension, ch_state, target=SOFT_FILE_LIMIT):
            print(f"  WARNING: uploaded to {extension}, but post-upload cleanup needs another check.")
        print(f"  Uploaded {next_num:03d}.wav (post #{post_id})")
        return True, "ok"
    finally:
        if os.path.exists(local_audio):
            try:
                os.remove(local_audio)
            except OSError:
                pass


def parse_telegram_posts(html):
    soup = BeautifulSoup(html, "html.parser")
    wraps = soup.find_all("div", class_="tgme_widget_message_wrap")
    posts = []
    for wrap in wraps:
        message = wrap.find("div", class_="tgme_widget_message")
        if not message or not message.get("data-post"):
            continue
        try:
            post_id = int(message["data-post"].split("/")[-1])
        except (TypeError, ValueError):
            continue
        # Keep media-only posts in the page cursor calculation too. Otherwise a
        # page containing only photos/videos could hide older text posts.
        text_div = wrap.find("div", class_="tgme_widget_message_text")
        posts.append((post_id, wrap, text_div))
    return posts


def fetch_telegram_posts(channel_name, last_post_id):
    """Fetch text posts oldest-first; never advance on an incomplete page scan."""
    url = f"https://t.me/s/{channel_name}"
    collected = {}
    before_id = None
    seen_page_oldest = set()

    for page_index in range(MAX_TELEGRAM_PAGES):
        page_url = url if before_id is None else f"{url}?before={before_id}"
        try:
            response = SESSION.get(page_url, timeout=TELEGRAM_TIMEOUT)
        except Exception as exc:
            print(f"  Telegram request failed for {channel_name} (page {page_index + 1}): {exc}")
            return None

        if response.status_code != 200:
            print(f"  Telegram HTTP {response.status_code} for {channel_name} (page {page_index + 1})")
            return None

        page_posts = parse_telegram_posts(response.text)
        if not page_posts:
            if page_index == 0:
                print(f"  No public Telegram posts visible for {channel_name}; channel may be private, unavailable, or media-only.")
            break

        for item in page_posts:
            collected[item[0]] = item

        page_oldest = min(item[0] for item in page_posts)
        if last_post_id <= 0 or page_oldest <= last_post_id:
            break
        if page_oldest in seen_page_oldest:
            print(f"  Telegram pagination repeated post {page_oldest} for {channel_name}; cursor preserved.")
            return None
        seen_page_oldest.add(page_oldest)
        before_id = page_oldest
    else:
        # Do not process a newer partial batch: that could advance last_post_id
        # past older posts we have not fetched yet.
        print(f"  Telegram backlog for {channel_name} exceeds {MAX_TELEGRAM_PAGES} pages; cursor preserved without skipping posts.")
        return None

    posts = [collected[key] for key in sorted(collected) if collected[key][2] is not None]
    if last_post_id > 0:
        posts = [item for item in posts if item[0] > last_post_id]
    else:
        posts = posts[-INITIAL_FETCH:]

    if len(posts) > MAX_POSTS_PER_CHANNEL_PER_RUN:
        print(f"  {channel_name}: {len(posts)} pending posts; processing {MAX_POSTS_PER_CHANNEL_PER_RUN} this run and continuing next run.")
        posts = posts[:MAX_POSTS_PER_CHANNEL_PER_RUN]
    return posts


def _retry_pending_posts(channel_name, extension, ch_state, state, seen_ids):
    pending = ch_state.setdefault("pending_posts", [])
    if not isinstance(pending, list) or not pending:
        return False

    retry_batch = pending[:PENDING_RETRIES_PER_RUN]
    untouched_tail = pending[PENDING_RETRIES_PER_RUN:]
    # Put untried items first; failed attempts are moved to the back of the queue.
    remaining = list(untouched_tail)
    changed = False
    attempted = 0
    # Retry a bounded number per run; failed entries are appended after the
    # untouched tail, so a single bad post cannot starve the queue.
    for item in retry_batch:
        if not isinstance(item, dict):
            changed = True
            continue
        try:
            post_id = int(item.get("post_id", 0))
            lines = item.get("lines", [])
            if post_id <= 0 or not isinstance(lines, list) or not lines:
                changed = True
                continue
            attempted += 1
            ok, reason = _upload_lines_for_post(channel_name, extension, post_id, lines, ch_state)
            if ok:
                fp = item.get("fingerprint")
                if fp:
                    recent = ch_state.setdefault("recent_fingerprints", [])
                    recent.append(fp)
                    ch_state["recent_fingerprints"] = recent[-10:]
                print(f"  Recovered pending post #{post_id} for {channel_name}.")
                changed = True
            else:
                item["attempts"] = int(item.get("attempts", 0)) + 1
                item["last_error"] = reason
                remaining.append(item)
                changed = True
                print(f"  Pending post #{post_id} still waiting ({reason}); retained for retry.")
        except Exception as exc:
            attempted += 1
            item["attempts"] = int(item.get("attempts", 0)) + 1
            item["last_error"] = str(exc)[:500]
            remaining.append(item)
            changed = True
            print(f"  Pending post retry error on {channel_name}: {exc}")

    ch_state["pending_posts"] = remaining[-MAX_PENDING_POSTS:]
    if changed or len(remaining) != len(pending):
        save_state(state)
    return changed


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
        "pending_posts": [],
    })

    seen_ids = set()
    for value in ch_state.setdefault("seen_post_ids", []):
        try:
            seen_ids.add(int(value))
        except (TypeError, ValueError):
            continue
    recent_fps = ch_state.setdefault("recent_fingerprints", [])
    tts_failures = ch_state.setdefault("tts_failures", {})

    try:
        # Verify the target folder before processing a channel. A bad folder read
        # must never be interpreted as an empty folder or trigger deletion.
        if prepare_extension_for_upload(extension, ch_state) is None:
            return None

        _retry_pending_posts(channel_name, extension, ch_state, state, seen_ids)

        posts = fetch_telegram_posts(channel_name, int(ch_state.get("last_post_id", 0) or 0))
        if posts is None:
            return None
        if not posts:
            return False

        state_changed = False
        channel_failed = False
        print(f"Channel {channel_name} ({extension}): {len(posts)} new text posts")

        for post_id, wrap_div, text_div in posts:
            if post_id in seen_ids or post_id <= int(ch_state.get("last_post_id", 0) or 0):
                continue

            if has_inline_button(wrap_div):
                print(f"  Skipping post #{post_id} (inline Telegram button detected)")
                _remember_processed_post(ch_state, seen_ids, post_id, state)
                state_changed = True
                continue

            raw_full_text, lines = extract_clean_lines_from_html(text_div)
            is_ad, ad_reason = is_advertisement(raw_full_text)
            if is_ad:
                print(f"  Skipping post #{post_id} (ad filter: {ad_reason})")
                _remember_processed_post(ch_state, seen_ids, post_id, state)
                state_changed = True
                continue

            if not lines:
                _remember_processed_post(ch_state, seen_ids, post_id, state)
                state_changed = True
                continue

            lines = apply_and_update_ending_learning(lines, ch_state, channel_name)
            state_changed = True
            if not lines or count_real_words(" ".join(lines)) < 2:
                _remember_processed_post(ch_state, seen_ids, post_id, state)
                continue

            post_fingerprint = normalize_for_compare(" ".join(lines))
            if is_similar_to_recent(post_fingerprint, recent_fps):
                print(f"  Skipping post #{post_id} (edited/duplicate content detected)")
                _remember_processed_post(ch_state, seen_ids, post_id, state)
                continue

            expanded_lines = [expand_acronyms(line, acronyms_db) for line in lines]
            try:
                ok, reason = _upload_lines_for_post(channel_name, extension, post_id, expanded_lines, ch_state)
                if ok:
                    ch_state["last_post_id"] = post_id
                    seen_ids.add(post_id)
                    ch_state["seen_post_ids"] = sorted(seen_ids)[-200:]
                    recent_fps.append(post_fingerprint)
                    ch_state["recent_fingerprints"] = recent_fps[-10:]
                    tts_failures.pop(str(post_id), None)
                    save_state(state)
                    state_changed = True
                    continue

                if reason == "upload_failed" or reason == "directory_preflight_failed":
                    # Keep the cursor here. The same post will be fetched/retried
                    # next run; advancing would lose it.
                    print(f"  Post #{post_id} not advanced because {reason}.")
                    save_state(state)
                    channel_failed = True
                    break
                raise RuntimeError(reason)

            except Exception as exc:
                failures = int(tts_failures.get(str(post_id), 0)) + 1
                tts_failures[str(post_id)] = failures
                print(f"  Audio/TTS error on post #{post_id} ({failures}/{MAX_TTS_RETRIES}): {exc}")

                if failures < MAX_TTS_RETRIES:
                    save_state(state)
                    channel_failed = True
                    break

                # Preserve the article text and move the channel cursor forward;
                # later posts can continue while this item remains in a retry queue.
                pending = ch_state.setdefault("pending_posts", [])
                pending_ids = {int(p.get("post_id", 0)) for p in pending if isinstance(p, dict)}
                if post_id not in pending_ids:
                    if len(pending) >= MAX_PENDING_POSTS:
                        print(f"  Pending queue is full for {channel_name}; keeping post #{post_id} at the cursor for the next run.")
                        save_state(state)
                        channel_failed = True
                        break
                    pending.append({
                        "post_id": post_id,
                        "lines": expanded_lines,
                        "fingerprint": post_fingerprint,
                        "attempts": failures,
                        "last_error": str(exc)[:500],
                    })
                tts_failures.pop(str(post_id), None)
                _remember_processed_post(ch_state, seen_ids, post_id, state)
                state_changed = True
                continue

        ch_state["seen_post_ids"] = sorted(seen_ids)[-200:]
        if state_changed:
            save_state(state)
        return None if channel_failed else state_changed

    except Exception as exc:
        print(f"Error syncing {channel_name} ({extension}): {type(exc).__name__}: {exc}")
        # Preserve anything already committed during this channel's run.
        try:
            save_state(state)
        except Exception as save_exc:
            print(f"  State save also failed: {save_exc}")
        return None


def main():
    if not PHONE_NUMBER or not PASSWORD:
        raise RuntimeError("Missing required environment secrets: NAME and PASS")

    if should_skip_for_shabbat():
        print("Shabbat interval active. Skipping run.")
        return

    if shutil.which("ffmpeg") is None:
        raise RuntimeError("ffmpeg is not installed or not available in PATH")

    acronyms_db = load_or_build_acronyms()
    state = load_state()
    success_count = 0
    failed_count = 0

    for channel, extension in CHANNELS.items():
        try:
            result = sync_channel(channel, extension, state, acronyms_db)
            if result is None:
                failed_count += 1
            elif result:
                success_count += 1
            save_state(state)
        except Exception as exc:
            failed_count += 1
            print(f"FATAL channel loop error for {channel} ({extension}): {exc}")
            try:
                save_state(state)
            except Exception:
                pass
        # A small gap reduces bursts against Telegram/Yemot without slowing the job materially.
        time.sleep(0.12)

    print(f"Run finished. Channels with updates: {success_count}; channel errors: {failed_count}; configured channels: {len(CHANNELS)}")


if __name__ == "__main__":
    main()
