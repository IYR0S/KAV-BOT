from array import array
import asyncio
import concurrent.futures
import hashlib
import math
import socket
import threading
import uuid
import wave
import sys
import os
import re
import json
import time
import subprocess
import requests
from difflib import SequenceMatcher
from datetime import datetime, timezone, timedelta
from zoneinfo import ZoneInfo
from bs4 import BeautifulSoup
from gtts import gTTS

try:
    import aiohttp
except ImportError:
    aiohttp = None

try:
    import edge_tts
except ImportError:
    edge_tts = None

PHONE_NUMBER = os.environ.get("NAME", "")
PASSWORD = os.environ.get("PASS", "")
INITIAL_FETCH = 5
SPEECH_SPEED = 1.3529
STATE_FILE = "channels_state.json"
SHABBAT_STATE_FILE = "last_shabbat_run.txt"
ACRONYMS_DB_FILE = "acronyms_db.json"
SHABBAT_INTERVAL_SECONDS = 5 * 3600

ROLLOVER_THRESHOLD = 950
KEEP_RECENT_FILES = 200
MAX_TTS_RETRIES = 3  # Escalated retry warning, never discard a real post.
MAX_HISTORY_PAGES_PER_RUN = 5
MAX_POSTS_PER_ROUTE_RUN = 20

ENDING_WINDOW_SIZE = 20
ENDING_LEARN_THRESHOLD = 5
CONSECUTIVE_INLINE_THRESHOLD = 5

GTTS_API_MAX_CHARS = 200
GTTS_CHUNK_MAX_CHARS = 195
PCM_SAMPLE_RATE = 24000
SENTENCE_PAUSE_MS = 200
COMMA_PAUSE_MS = 100
WORD_STITCH_MS = 0

USE_EDGE_TTS = False
EDGE_TTS_VOICE = "he-IL-HilaNeural"
EDGE_TTS_RATE = "+15%"
EDGE_TTS_MAX_PAUSE_MS = 360
EDGE_TTS_MAX_RETRIES = 3
EDGE_TTS_RETRY_DELAY = 0.3
EDGE_TTS_CONNECT_TIMEOUT = 8
EDGE_TTS_RECEIVE_TIMEOUT = 22
EDGE_TTS_CIRCUIT_BREAKER_LIMIT = 3
EDGE_TTS_CONCURRENCY = 5
EDGE_TTS_LONG_SPLIT_THRESHOLD = 360
EDGE_TTS_LONG_PART_CHARS = 260

TELEPHONY_TARGET_LUFS = -18.5
TELEPHONY_PEAK_LIMIT = 0.75
TELEGRAM_FETCH_WORKERS = 6
AUDIO_MASTER_WORKERS = 4

CHANNEL_ENTRIES = [
    ("N12_news_Israel", "2/1/0"),
    ("Moshepargod", "2/1/1/1"),
    ("GbmMDm", "2/1/1/2"),
    ("amitsegal", "2/1/2/1/1"),
    ("yinonews", "2/1/2/1/2"),
    ("lieldaphna", "2/1/2/1/3"),
    ("MichaelShemesh", "2/1/2/1/4"),
    ("barakravid1", "2/1/2/1/5"),
    ("kastelmoti14", "2/1/2/1/6"),
    ("moriahdoron", "2/1/2/1/7"),
    ("abualiexpress", "2/1/2/2/1"),
    ("HallelBittonRosen", "2/1/2/2/2"),
    ("amirbohbot", "2/1/2/2/3"),
    ("Doron_Kadosh", "2/1/2/2/4"),
    ("yosiyehoshua", "2/1/2/2/5"),
    ("tzap1", "2/1/3/1"),
    ("ZiratNews", "2/1/3/2"),
    ("merkaz", "2/1/3/3"),
    ("newsonlineils", "2/1/3/4"),
    ("Newsssssss11", "2/1/3/5"),
    ("merega_lerega", "2/1/3/6"),
    ("idofootball", "2/2/1/0"),
    ("barcamaniail", "2/2/1/1"),
    ("BarcaOnlineChannel", "2/2/1/2"),
    ("TikiTachles1", "2/2/1/3"),
    ("madrid_behind", "2/2/1/5"),
    ("realmadrid_il", "2/2/1/6"),
    ("madridismoISR", "2/2/1/7"),
    ("israelrealmadrid", "2/2/1/8"),
    ("la_masiafcb", "2/2/1/9"),
    ("antony4u", "2/2/2/0"),
    ("neto_sport", "2/2/2/1"),
    ("OlamoShelHacadur1", "2/2/2/2"),
    ("israellivegoal", "2/2/2/3"),
    ("Net_Football_on_Telegram", "2/2/2/4"),
    ("Kaduregeland", "2/2/2/5"),
    ("tfdchannel", "2/2/3/1"),
    ("vilensikur", "2/2/3/2"),
    ("HoleAlKaduregel", "2/2/3/3"),
    ("sport5israel", "2/2/3/4"),
    ("bengoldfriend_n12", "2/2/3/5"),
    ("NBAstatistics1", "2/2/4/0"),
    ("Nbalifetime", "2/2/4/1"),
    ("deni_avdija_israel", "2/2/4/2"),
    ("BasketballzoneIL", "2/2/4/3"),
    ("basketballdell", "2/2/4/4"),
    ("euroleageisraelgiboy", "2/2/4/5"),
    ("IsraeliBasketbal", "2/2/4/6"),
    ("pointsinthepaint", "2/2/4/7"),
    ("DeniAvdijaUpdates", "2/2/4/8"),
    ("OsimNBA", "2/2/4/9"),
    ("AI_tg_il", "2/3/1/1"),
    ("aiilnews", "2/3/1/2"),
    ("ai_hebrew", "2/3/1/3"),
    ("AI_Trick", "2/3/1/4"),
    ("TechNewsHeb", "2/3/2/1"),
    ("TechIL", "2/3/2/2"),
    ("Y4PCfriends", "2/3/2/3"),
    ("hitech_news_il", "2/3/2/4"),
    ("RoyGsystem", "2/3/2/5"),
    ("TGleaks_IL", "2/3/2/6"),
    ("DT_Spotlight", "2/3/2/7"),
    ("danielamram3", "2/4/1"),
    ("Bidur", "2/4/2"),
    ("checkpointheb", "2/4/3"),
    ("CelebIL", "2/4/4"),
    ("OvadiaTubul", "2/4/5"),
    ("pushiya_com", "3/1/0"),
    ("SportiyaNews", "3/2/0"),
    ("SportiyaNews", "2/2/0"),
]

DROP_POST_PATTERNS_BY_TARGET = {
    ("SportiyaNews", "2/2/0"): [re.compile(r'פוש\s+של')],
}

STRIP_LINE_PATTERNS_BY_TARGET = {
    ("pushiya_com", "3/1/0"): [
        re.compile(r'כל\s+הפושים\s+בזמן\s+אמת'),
    ],
    ("SportiyaNews", "3/2/0"): [
        re.compile(r'כל\s+הפושים\s+בזמן\s+אמת'),
    ],
    ("SportiyaNews", "2/2/0"): [
        re.compile(r'כל\s+הפושים\s+בזמן\s+אמת'),
    ],
}

STRIP_TEXT_PATTERNS_BY_TARGET = {
    ("pushiya_com", "3/1/0"): [
        re.compile(r'פוש\s+של\s*'),
        re.compile(r'\s*\|\s*קרא\s+עוד[.\s…]*$'),
    ],
    ("SportiyaNews", "3/2/0"): [
        re.compile(r'פוש\s+של\s*'),
        re.compile(r'\s*\|\s*קרא\s+עוד[.\s…]*$'),
    ],
    ("SportiyaNews", "2/2/0"): [
        re.compile(r'\s*\|\s*קרא\s+עוד[.\s…]*$'),
    ],
}

BIDI_CONTROL_PATTERN = re.compile(r'[\u200b-\u200f\u202a-\u202e\u2066-\u2069\ufeff\ufe0f]')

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
    'בג"צ': "בית המשפט הגבוה לצדק",
    'ז"ל': "זכרונו לברכה",
    'ע"י': "על ידי",
    'ב"ה': "בעזרת השם",
    'בע"ה': "בעזרת השם",
    'ק"מ': "קילומטר",
    'ס"מ': "סנטימטר",
    'מ"ר': "מטר רבוע",
    'ק"ג': "קילוגרם",
    'ש"ס': "שס",
    'ע"מ': "על מנת",
    'כ"כ': "כל כך",
    'ב"ב': "בני ברק",
    'אחה"צ': "אחרי הצהריים",
    'לפנה"צ': "לפני הצהריים",
    'מוצ"ש': "מוצאי שבת",
    'מוצש"ק': "מוצאי שבת",
    'ת"ז': "תעודת זהות",
    'ד"ש': "דרישת שלום",
    'ר"מ': "ראש ממשלה",
    'רה"ע': "ראש העיר",
    'מזכ"ל': "מזכיר כללי",
    'סא"ל': "סגן אלוף",
    'אל"ם': "אלוף משנה",
    'אל"מ': "אלוף משנה",
    'תא"ל': "תת אלוף",
    'רס"ן': "רב סרן",
    'רס"ר': "רב סמל ראשון",
    'שב"ס': "שירות בתי הסוהר",
    'רש"פ': "הרשות הפלסטינית",
    'מו"ל': "מוציא לאור",
    'בינ"ל': "בינלאומי",
    'חו"ל': "חוץ לארץ",
    'ביה"ח': "בית החולים",
    'ביה"ס': "בית הספר",
    'ביהמ"ש': "בית המשפט",
    'נק\'': "נקודות",
    'רב\'': "ריבאונדים",
    'ריב\'': "ריבאונדים",
    'אס\'': "אסיסטים",
    'חט\'': "חטיפות",
    'חס\'': "חסימות",
    'דק\'': "דקות",
    'שנ\'': "שניות",
    'איב\'': "איבודים",
    'עב\'': "עבירות",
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

HEBREW_MONTHS_ORDINAL = {
    1: "לראשון",
    2: "לשני",
    3: "לשלישי",
    4: "לרביעי",
    5: "לחמישי",
    6: "לשישי",
    7: "לשביעי",
    8: "לשמיני",
    9: "לתשיעי",
    10: "לעשירי",
    11: "לאחד עשר",
    12: "לשנים עשר",
}

HEBREW_PREFIXES = ["ול", "וה", "וב", "ומ", "וש", "וכ", "מה", "שה", "כש", "לה", "בה", "ב", "ל", "ה", "מ", "ש", "כ", "ו"]

DANGLING_HEBREW_WORDS = {
    "של", "את", "על", "עם", "אל", "מן", "עד", "בין", "לפני", "אחרי",
    "תחת", "נגד", "בעד", "כדי", "לשם", "כי", "ש", "אשר", "אבל", "אך",
    "או", "גם", "רק", "לא", "אין", "יש", "כל", "מול", "לעבר", "בתוך",
    "לקראת", "במהלך", "בעקבות", "למרות", "בזמן", "כאשר", "מפני", "בגלל",
    "עקב", "לפי", "עבור", "אצל", "כמו", "הוא", "היא", "הם", "הן", "זה",
    "זו", "זאת", "אלה", "היה", "הייתה", "היו", "יהיה", "תהיה", "יהיו",
    "שבו", "שבה", "שבהם", "בו", "בה", "בהם", "לו", "לה", "להם",
    "בני", "חברי", "יושב", "ראש", "שר", "נשיא", "מפקד", "דובר",
}

SESSION = requests.Session()
SESSION.headers.update({"User-Agent": "Mozilla/5.0"})


def get_israel_now():
    try:
        return datetime.now(ZoneInfo("Asia/Jerusalem"))
    except Exception:
        return datetime.now(timezone(timedelta(hours=2)))


def is_shabbat_now():
    now_il = get_israel_now()
    weekday = now_il.weekday()
    if weekday == 4 and now_il.hour >= 16:
        return True
    if weekday == 5 and now_il.hour < 21:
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

    pattern = re.compile(r'(?:[\u0590-\u05FF]+["״][\u0590-\u05FF]+|[\u0590-\u05FF]+[\'׳]|[\u0590-\u05FF]*י-ם|\b[A-Z]{2,5}\b)')
    return pattern.sub(replace_token, text)


def load_state():
    if not os.path.exists(STATE_FILE):
        if os.environ.get("GITHUB_ACTIONS") == "true":
            raise RuntimeError("Missing persistent Telegram state; refusing bootstrap replay")
        return {}
    with open(STATE_FILE, "r", encoding="utf-8") as f:
        data = json.load(f)
    if not isinstance(data, dict):
        raise RuntimeError("Invalid Telegram state; refusing bootstrap replay")
    return data


def save_state(state):
    import tempfile
    directory = os.path.dirname(os.path.abspath(STATE_FILE))
    fd, temp_path = tempfile.mkstemp(prefix=".kav-state-", dir=directory)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(state, f, ensure_ascii=False, indent=2)
            f.flush()
            os.fsync(f.fileno())
        os.replace(temp_path, STATE_FILE)
    finally:
        if os.path.exists(temp_path):
            os.remove(temp_path)


def checkpoint_publication(state):
    """Commit the reservation before upload; never rebase a contested claim."""
    save_state(state)
    if os.environ.get("GITHUB_ACTIONS") != "true":
        return
    if os.environ.get("KAV_DURABLE_CLAIMS") != "1":
        raise RuntimeError("Durable Telegram publication checkpoint is not configured")
    subprocess.run(["git", "add", "--", STATE_FILE], check=True, timeout=30)
    changed = subprocess.run(["git", "diff", "--cached", "--quiet"], timeout=30).returncode
    if changed == 1:
        subprocess.run(["git", "commit", "-m", "Checkpoint exact Telegram publication [skip ci]"], check=True, timeout=30)
        subprocess.run(["git", "push", "origin", "HEAD:main"], check=True, timeout=90)
    elif changed != 0:
        raise RuntimeError("Could not check persistent Telegram publication state")


def parse_source_post(value, channel_name):
    match = re.fullmatch(r"([A-Za-z0-9_]+)/(\d+)", str(value or ""))
    if not match or match.group(1).casefold() != channel_name.casefold():
        return None
    post_id = int(match.group(2))
    return post_id if post_id > 0 else None


def _wav_digest(path):
    digest = hashlib.sha256()
    with open(path, "rb") as source:
        for buf in iter(lambda: source.read(65536), b""):
            digest.update(buf)
    return digest.hexdigest()


def _reserved_audio_matches(extension, reservation):
    """Check only a previously reserved, owner-generated speech WAV, bounded by saved size."""
    try:
        expected_size = int(reservation["size"])
        if not 44 <= expected_size <= 16 * 1024 * 1024:
            return False
        filename = f"{int(reservation['slot']):03d}.wav"
        with SESSION.get("https://www.call2all.co.il/ym/api/DownloadFile",
                         params={"token": f"{PHONE_NUMBER}:{PASSWORD}", "path": f"ivr2:{extension}/{filename}"},
                         stream=True, timeout=(6, 30), allow_redirects=False) as response:
            if response.status_code != 200:
                return False
            digest, count = hashlib.sha256(), 0
            for buf in response.iter_content(65536):
                count += len(buf)
                if count > expected_size:
                    return False
                digest.update(buf)
            return count == expected_size and digest.hexdigest() == reservation["sha256"]
    except Exception:
        return False


def _finish_publication(state, ch_state, post_id, slot):
    seen = set(ch_state.get("seen_post_ids", []))
    seen.add(post_id)
    ch_state["seen_post_ids"] = sorted(seen)[-50:]
    ch_state["last_post_id"] = max(ch_state.get("last_post_id", 0), post_id)
    ch_state["next_file_num"] = slot + 1
    ch_state.setdefault("tts_failures", {}).pop(str(post_id), None)
    ch_state.setdefault("tts_retry_after", {}).pop(str(post_id), None)
    ch_state.pop("pending_publication", None)
    checkpoint_publication(state)


def _note_verification_failure(state, reservation):
    tries = int(reservation.get("verification_attempts", 0)) + 1
    reservation["verification_attempts"] = tries
    # Rare provider failures are checked at most hourly after five attempts,
    # without creating another upload or advancing the exact source identity.
    delay = min(900, 60 * 2 ** min(tries - 1, 4)) if tries < 5 else 3600
    reservation["verification_retry_after"] = time.time() + delay
    if tries >= 5:
        print(f"  Exact file verification requires review for post #{reservation['post_id']}; no resend.", flush=True)
    checkpoint_publication(state)


def _resolve_reservation(state, ch_state, channel, extension):
    """Reconcile crash/timeout, never blindly upload to a second file slot."""
    p = ch_state.get("pending_publication")
    if not p:
        return "none"
    if p.get("channel") != channel.casefold() or p.get("extension") != extension:
        print("  Publication reservation route mismatch; stopped.", flush=True)
        return "blocked"
    slot, post_id = int(p["slot"]), int(p["post_id"])
    if time.time() < float(p.get("verification_retry_after", 0)):
        return "blocked"
    listing = get_yemot_dir_files(extension)
    if listing is None:
        return "blocked"
    if any(num == slot for num, _ in listing):
        if _reserved_audio_matches(extension, p):
            _finish_publication(state, ch_state, post_id, slot)
            print(f"  Reconciled already uploaded post #{post_id}", flush=True)
            return "confirmed"
        print(f"  Reserved slot {slot:03d} contains audio with unverified identity; not overwritten or republished.", flush=True)
        _note_verification_failure(state, p)
        return "blocked"
    if p.get("upload_acknowledged"):
        print(f"  Acknowledged post #{post_id} not yet visible in the directory; no resend.", flush=True)
        _note_verification_failure(state, p)
        return "blocked"
    # If directory structure changed since the reservation, an independent tool
    # might have renumbered/deleted the original file. Fail closed, no duplicate.
    if [list(x) for x in listing] != p.get("directory"):
        print(f"  Reserved slot {slot:03d} missing after directory change; no blind retry.", flush=True)
        return "blocked"
    # Let a timed-out server upload settle before retrying even the same slot.
    if time.time() - float(p.get("attempt_epoch", 0)) < 60:
        return "blocked"
    return "retry"


def strip_emojis_and_symbols(text):
    text = BIDI_CONTROL_PATTERN.sub("", text)
    text = re.sub(r'[^\u0590-\u05FFa-zA-Z0-9\s.,?!:;"\'״׳“”„‟«»‘’′″()\-–—־|•·%/$₪€\n]', ' ', text)
    return text


def normalize_for_compare(text):
    text = LINK_PATTERN.sub(" ", text)
    text = TAG_PATTERN.sub(" ", text)
    text = strip_emojis_and_symbols(text)
    text = re.sub(r'[.,?!:;"\'״׳“”„‟«»‘’′″()\-–—־|•·%/$₪€]', ' ', text)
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
    clean_raw = BIDI_CONTROL_PATTERN.sub("", raw_text)
    lower_text = clean_raw.lower()
    for phrase in DEFINITE_AD_PHRASES:
        if phrase in lower_text:
            return True, f"definite phrase: {phrase}"
    matched_categories = 0
    for pat in AD_CATEGORY_PATTERNS:
        if pat.search(clean_raw):
            matched_categories += 1
    if matched_categories >= 2:
        return True, f"commercial categories matched: {matched_categories}"
    return False, ""


def should_drop_post_for_target(raw_text, channel_name, extension):
    patterns = DROP_POST_PATTERNS_BY_TARGET.get((channel_name, extension), [])
    if not patterns:
        return False
    clean_raw = BIDI_CONTROL_PATTERN.sub("", raw_text)
    return any(pat.search(clean_raw) for pat in patterns)


def _has_bullet_or_emoji_prefix(orig_line):
    if not orig_line:
        return False
    first = orig_line[0]
    if first in "•·▪▸►▶●○◆◇★☆-–—־*":
        return True
    return bool(re.match(r'^[^\u05D0-\u05EAa-zA-Z0-9"\'״׳“”„«»‘’()\[\]\s]', orig_line))


def extract_clean_lines_from_html(msg_text_div, channel_name=None, extension=None):
    soup_copy = BeautifulSoup(str(msg_text_div), "html.parser")
    for br in soup_copy.find_all("br"):
        br.replace_with("\n")

    raw_full_text = soup_copy.get_text()
    raw_lines = raw_full_text.split("\n")

    target_strip_patterns = STRIP_LINE_PATTERNS_BY_TARGET.get((channel_name, extension), [])
    target_strip_text_patterns = STRIP_TEXT_PATTERNS_BY_TARGET.get((channel_name, extension), [])

    anchor_texts_with_href = set()
    for a in soup_copy.find_all("a", href=True):
        href = a.get("href", "")
        a_txt = a.get_text().strip()
        if href and a_txt:
            anchor_texts_with_href.add(a_txt)

    processed_lines = []
    line_meta = []
    saw_blank_since_last = False

    for line in raw_lines:
        orig_line = BIDI_CONTROL_PATTERN.sub("", line).strip()
        if not orig_line:
            saw_blank_since_last = True
            continue

        if any(pat.search(orig_line) for pat in target_strip_patterns):
            saw_blank_since_last = True
            continue

        for pat in target_strip_text_patterns:
            orig_line = pat.sub("", orig_line).strip()
        if not orig_line:
            continue

        # Drop lines consisting exclusively of hashtags/mentions before stripping '#'
        if not TAG_PATTERN.sub("", orig_line).strip(" .,?!:;|-–—•·"):
            saw_blank_since_last = True
            continue

        bullet_prefix = _has_bullet_or_emoji_prefix(orig_line)

        line_has_link = bool(LINK_PATTERN.search(orig_line))
        working = LINK_PATTERN.sub(" ", orig_line)

        if not line_has_link:
            for a_txt in anchor_texts_with_href:
                clean_a_txt = BIDI_CONTROL_PATTERN.sub("", a_txt).strip()
                if clean_a_txt and clean_a_txt in orig_line:
                    line_has_link = True
                    if count_real_words(orig_line.replace(clean_a_txt, " ")) <= 4:
                        working = working.replace(clean_a_txt, " ")

        working = strip_emojis_and_symbols(working)
        working = re.sub(r'[ \t]+', ' ', working).strip()

        if line_has_link and count_real_words(working) <= 4:
            continue

        if working:
            processed_lines.append(working)
            line_meta.append({
                "blank_before": saw_blank_since_last,
                "bullet_prefix": bullet_prefix,
            })
            saw_blank_since_last = False

    while processed_lines:
        last_no_tags = TAG_PATTERN.sub("", processed_lines[-1]).strip(" .,?!:;|-–—•·")
        if not last_no_tags:
            processed_lines.pop()
            line_meta.pop()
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
                line_meta.pop()
                removed_sig = True
                break
        if not removed_sig:
            break

    return raw_full_text, processed_lines, line_meta


def is_valid_learnable_ending(norm_text):
    if not norm_text or norm_text in GENERIC_SAFE_PHRASES:
        return False
    words = norm_text.split()
    if not 2 <= len(words) <= 14 or len(norm_text) < 7:
        return False
    if norm_text in {normalize_for_compare(sig) for sig in CHANNEL_SIGNATURES}:
        return True
    # Repetition alone is not evidence of a signature. Limit adaptive cleanup
    # to recognizable footer calls-to-action, never arbitrary article endings.
    prefixes = ("הצטרפו לערוץ", "להצטרפות לערוץ", "לכל העדכונים", "לעדכונים נוספים",
                "לכתבה המלאה", "לקריאה נוספת", "לצפייה בכתבה", "עקבו אחרינו")
    return any(norm_text == p or norm_text.startswith(p + " ") for p in prefixes)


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


def apply_and_update_ending_learning(lines, ch_state, target_label, *, learn=True):
    if sum(len(line) for line in lines) >= 1000:
        return lines  # Long article content is never cut by adaptive footer heuristics.
    learned_blocks = ch_state.setdefault("learned_endings", [])
    learned_inline = ch_state.setdefault("learned_inline_endings", [])
    ending_window = ch_state.setdefault("ending_window_20", [])
    last_lines_5 = ch_state.setdefault("last_lines_5", [])

    if not lines:
        return lines

    if learn:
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

        for cand in standalone_candidates:
            if cand in learned_blocks:
                continue
            occurrences = sum(1 for item in ending_window if cand in item)
            if occurrences >= ENDING_LEARN_THRESHOLD:
                learned_blocks.append(cand)
                print(f"  Learned permanent block ending (5/20) for {target_label}: {cand}")

        last_line_norm = normalize_for_compare(lines[-1])
        last_lines_5.append(last_line_norm)
        if len(last_lines_5) > CONSECUTIVE_INLINE_THRESHOLD:
            del last_lines_5[:-CONSECUTIVE_INLINE_THRESHOLD]

        if len(last_lines_5) == CONSECUTIVE_INLINE_THRESHOLD:
            common_suf = longest_common_word_suffix(last_lines_5)
            if is_valid_learnable_ending(common_suf) and common_suf not in learned_inline:
                if any(len(t.split()) > len(common_suf.split()) + 1 for t in last_lines_5):
                    learned_inline.append(common_suf)
                    print(f"  Learned permanent inline ending (5/5) for {target_label}: {common_suf}")

    changed = True
    while changed and len(lines) >= 2:
        changed = False
        if len(lines) >= 3:
            two_norm = normalize_for_compare(lines[-2] + " " + lines[-1])
            if two_norm in learned_blocks and is_valid_learnable_ending(two_norm):
                lines.pop()
                lines.pop()
                changed = True
                continue
        one_norm = normalize_for_compare(lines[-1])
        if one_norm in learned_blocks and is_valid_learnable_ending(one_norm):
            lines.pop()
            changed = True

    if lines and learned_inline:
        for suf in sorted(learned_inline, key=len, reverse=True):
            if is_valid_learnable_ending(suf) and normalize_for_compare(lines[-1]).endswith(suf):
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


def _replace_full_date(match):
    day = int(match.group(1))
    sep = match.group(2)
    month = int(match.group(3))
    year_str = match.group(4)
    if not (1 <= day <= 31 and 1 <= month <= 12):
        return match.group(0)
    if len(year_str) == 2:
        if sep == "-":
            return match.group(0)
        year_num = int(year_str)
        year_str = f"20{year_str}" if year_num <= 49 else f"19{year_str}"
    elif not (1900 <= int(year_str) <= 2099):
        return match.group(0)
    return f"{day} {HEBREW_MONTHS_ORDINAL[month]} {year_str}"


def normalize_numbers_and_dates(text):
    if not text:
        return text

    text = re.sub(
        r'(?<!\d)(\d{1,2})([./\-])(\d{1,2})\2(\d{4}|\d{2})(?!\d)',
        _replace_full_date,
        text,
    )

    def _replace_short_date(match):
        raw = match.group(0)
        if raw == "24/7":
            return "עשרים וארבע שבע"
        day = int(match.group(1))
        month = int(match.group(2))
        if not (1 <= day <= 31 and 1 <= month <= 12):
            return raw
        if match.group(2) in ("2", "3", "4") and day < month:
            return raw
        return f"{day} {HEBREW_MONTHS_ORDINAL[month]}"

    text = re.sub(
        r'(?<!\d)(\d{1,2})/(\d{1,2})(?![\d/])',
        _replace_short_date,
        text,
    )

    text = re.sub(r'\b(1)[-–—־]([78]00)[-–—־](\d{3})[-–—־](\d{3})\b', r'\1 \2 \3 \4', text)
    text = re.sub(r'\b(0\d{1,2})[-–—־](\d{7})\b', r'\1 \2', text)
    text = re.sub(r'\b(0\d{1,2})[-–—־](\d{3})[-–—־](\d{4})\b', r'\1 \2 \3', text)

    # Time ranges like 09:45-15:00 read naturally as "עד"
    text = re.sub(r'(\b\d{1,2}:\d{2})\s*[-–—־]\s*(\d{1,2}:\d{2}\b)', r'\1 עד \2', text)

    # Model/version tags like Qwen3.5-9B should not get a comma or spoken dash
    text = re.sub(r'(?<=\d)\s*[-–—־]\s*(?=\d+[A-Za-z])', ' ', text)

    # Numeric scores/ranges like 126 - 88 or 108–70
    text = re.sub(r'(?<=\d)\s*[-–—־]\s*(?=\d)', ', ', text)

    def _replace_score_colon(match):
        left, right = int(match.group(1)), int(match.group(2))
        if left > 23 or right > 59:
            return f"{left}, {right}"
        return match.group(0)

    text = re.sub(r'(?<!\d)(\d{1,3}):(\d{1,3})(?!\d)', _replace_score_colon, text)

    return text


def sanitize_text_for_tts(text):
    """Strip all symbols/quotes/dashes/brackets so gTTS never speaks symbol names
    and only pauses at commas or periods."""
    if not text:
        return ""

    text = BIDI_CONTROL_PATTERN.sub("", text).strip()
    if not text:
        return ""

    text = normalize_numbers_and_dates(text)

    # Protect valid clock times (HH:MM) before stripping colons
    clock_times = []

    def _hold_clock(match):
        idx = len(clock_times)
        clock_times.append(match.group(0))
        return f"\x01T{idx}\x01"

    text = re.sub(r'(?<!\d)(?:[01]?\d|2[0-3]):[0-5]\d(?!\d)', _hold_clock, text)

    # Strip all double quotes and paired double single-quotes (prevents spoken quotes & pauses)
    text = re.sub(r"''|׳׳|‘‘|’’", "", text)
    text = re.sub(r'["״“”„‟«»″]', "", text)

    # Normalize single quote variants and keep ONLY valid Hebrew consonant geresh or English contractions
    text = re.sub(r"[׳‘’′]", "'", text)
    text = re.sub(r"(?<![\u05D0-\u05EAa-zA-Z])'+", "", text)
    text = re.sub(r"([גזצץדת])'(?=[\u05D0-\u05EA])", "\\1\x02", text)
    text = re.sub(r"([גזצץ])'(?=[\s.,?!:;|]|$)", "\\1\x02", text)
    text = re.sub(r"(?<=[A-Za-z])'(?=[A-Za-z])", "\x02", text)
    text = text.replace("'", "")
    text = text.replace("\x02", "'")

    # Strip leading bullet dashes/symbols
    text = re.sub(r'^[\s\-–—־‒―•·*|]+', '', text)

    # Clean Hebrew prefixes joined with a dash before numbers or Hebrew words (no spoken "מקף" or "מינוס")
    text = re.sub(r'(?<![\u05D0-\u05EA])מה[-–—־](?=\d)', 'מ', text)
    text = re.sub(r'(?<![\u05D0-\u05EA])([בכלמושה]|[מולש][כה])[-–—־](?=\d)', r'\1', text)
    text = re.sub(r'(?<![\u05D0-\u05EA])([בכלמושה]|[מולש][כה])[-–—־](?=[\u05D0-\u05EA])', r'\1', text)

    # Repeated dashes (-- / ---) are decorative dividers, not clause pauses
    text = re.sub(r'[-–—־‒―]{2,}', ' ', text)
    # Single spaced dash acts as a clause comma; all other dashes become spaces (e.g., GPT-6.3 -> GPT 6.3, תל-אביב -> תל אביב)
    text = re.sub(r'\s+[-–—־‒―]\s+', ', ', text)
    text = re.sub(r'[-–—־‒―]+', ' ', text)

    # Remove parentheses and brackets completely (prevents artificial mid-sentence pauses)
    text = re.sub(r'[()\[\]{}]', ' ', text)

    # Convert visual separators (pipes, bullets, middle dots, semicolons, non-clock colons) to commas
    text = re.sub(r'\s*[|•·;:]+\s*', ', ', text)

    # Replace any remaining slashes with spaces so gTTS never says "קו נטוי"
    text = re.sub(r'\s*/\s*', ' ', text)

    # Collapse ellipses and repeated punctuation
    text = re.sub(r'\.{2,}|…', '.', text)
    text = re.sub(r'[!?]+', lambda m: '?' if '?' in m.group(0) else '!', text)

    # Keep % only immediately after a digit; keep currency only when adjacent to a digit (allowing one space, e.g. 12,000 ₪ or $500)
    text = re.sub(r'(?<!\d)%', ' ', text)
    text = re.sub(
        r'[$₪€]',
        lambda m: m.group(0) if (
            text[max(0, m.start() - 2):m.start()].rstrip().endswith(tuple("0123456789"))
            or text[m.end():m.end() + 2].lstrip().startswith(tuple("0123456789"))
        ) else ' ',
        text,
    )

    # Final strict whitelist: only Hebrew letters, ASCII letters, digits, spaces, commas, periods, ?!, protected tokens, %, currency, and valid '
    text = re.sub(r"[^\u05D0-\u05EAa-zA-Z0-9\s.,?!'%$₪€\x01]", ' ', text)

    # Restore clock times
    for idx, val in enumerate(clock_times):
        text = text.replace(f"\x01T{idx}\x01", val)

    # Punctuation hygiene: no space before punctuation, collapse duplicates, space after punctuation before letters
    text = re.sub(r'\s+([,.?!])', r'\1', text)
    text = re.sub(r'[,.?!]*([.?!])[,.?!]*', r'\1', text)
    text = re.sub(r',{2,}', ',', text)
    text = re.sub(r'^[,.?!\s]+', '', text)
    text = re.sub(r'([,.?!])(?=[^\s0-9])', r'\1 ', text)
    text = re.sub(r'\s+', ' ', text).strip()
    return text


def format_line_for_tts(line):
    return sanitize_text_for_tts(line)


def _ends_with_dangling_word(text):
    words = re.findall(r'[\u05D0-\u05EA]+', text)
    if not words:
        return False
    return words[-1] in DANGLING_HEBREW_WORDS


def merge_lines_to_prose(lines, line_meta=None):
    """Combine cleaned lines into one smooth prose stream so mid-sentence line wraps
    never introduce artificial pauses, while preserving real paragraph/bullet boundaries."""
    cleaned_items = []
    for idx, raw_ln in enumerate(lines):
        if not raw_ln or not raw_ln.strip():
            continue
        meta = line_meta[idx] if (line_meta and idx < len(line_meta)) else {}
        orig_stripped = raw_ln.strip()
        ended_with_colon = orig_stripped.endswith(":")
        clean = sanitize_text_for_tts(orig_stripped)
        if not clean or count_real_words(clean) == 0:
            continue
        cleaned_items.append({
            "text": clean,
            "blank_before": bool(meta.get("blank_before", False)),
            "bullet_prefix": bool(meta.get("bullet_prefix", False)),
            "ended_with_colon": ended_with_colon,
        })

    if not cleaned_items:
        return ""

    parts = []
    for i, item in enumerate(cleaned_items):
        cur = item["text"]
        if i == len(cleaned_items) - 1:
            if cur[-1] not in ".?!":
                cur = cur.rstrip(",") + "."
            parts.append(cur)
            break

        nxt = cleaned_items[i + 1]
        if cur[-1] in ".?!,":
            parts.append(cur)
        elif item["ended_with_colon"]:
            parts.append(cur + ",")
        elif _ends_with_dangling_word(cur):
            # Clearly mid-sentence wrap: join with space only, zero pause
            parts.append(cur)
        elif nxt["blank_before"] or nxt["bullet_prefix"]:
            # Explicit paragraph break or new bullet/stat item
            parts.append(cur + ".")
        elif count_real_words(cur) <= 4:
            # Short standalone headline / byline before body
            parts.append(cur + ".")
        else:
            # Single newline between two prose lines without terminal punctuation -> continue smoothly
            parts.append(cur)

    prose = " ".join(parts)
    prose = re.sub(r'\s+([,.?!])', r'\1', prose)
    prose = re.sub(r'[,.?!]*([.?!])[,.?!]*', r'\1', prose)
    prose = re.sub(r',{2,}', ',', prose)
    prose = re.sub(r'\s+', ' ', prose).strip()
    if prose and prose[-1] not in ".?!":
        prose = prose.rstrip(",") + "."
    return prose


def split_prose_for_tts(text, limit=GTTS_CHUNK_MAX_CHARS):
    """Split prose into chunks <= limit (safe under Google TTS's true 200-char single-request cap),
    preferring sentence boundaries, then commas, and only splitting on spaces if a single
    unpunctuated clause exceeds limit. Returns list of (chunk_text, boundary_kind)."""
    text = text.strip()
    if not text:
        return []
    if len(text) <= limit:
        return [(text, "end")]

    chunks = []
    while len(text) > limit:
        window = text[:limit + 1]
        cut = 0
        boundary_kind = "word"

        # 1. Prefer sentence boundary (. ! ?) followed by whitespace (never splits decimals like 3.5)
        sent_matches = [m for m in re.finditer(r'[.!?](?=\s)', window) if m.end() <= limit]
        if sent_matches:
            cut = sent_matches[-1].end()
            boundary_kind = "sentence"
        else:
            # 2. Next prefer comma boundary followed by whitespace (never splits 12,000)
            comma_matches = [m for m in re.finditer(r',(?=\s)', window) if m.end() <= limit]
            if comma_matches:
                cut = comma_matches[-1].end()
                boundary_kind = "comma"
            else:
                # 3. Rare fallback: single unpunctuated clause > 195 chars -> cut at space & zero-gap stitch
                cut = window.rfind(" ", 0, limit + 1)
                if cut <= 0:
                    cut = limit
                boundary_kind = "word"

        part = text[:cut].strip()
        text = text[cut:].lstrip()
        if part and count_real_words(part) > 0:
            chunks.append((part, boundary_kind))

    if text and count_real_words(text) > 0:
        chunks.append((text, "end"))
    elif chunks:
        last_text, _ = chunks[-1]
        chunks[-1] = (last_text, "end")

    return chunks


def tokenize_for_speech(text):
    return [chunk for chunk, _ in split_prose_for_tts(text)]


def decode_mp3_to_pcm24k(mp3_path):
    res = subprocess.run(
        [
            "ffmpeg", "-y", "-nostdin", "-hide_banner", "-loglevel", "error",
            "-i", mp3_path,
            "-ar", str(PCM_SAMPLE_RATE), "-ac", "1", "-f", "s16le", "-",
        ],
        capture_output=True,
        check=True,
        timeout=60,
    )
    samples = array("h")
    samples.frombytes(res.stdout)
    if sys.byteorder != "little":
        samples.byteswap()
    return samples


def trim_pcm_edges(samples, sr=PCM_SAMPLE_RATE, threshold=180, keep_head_ms=18, keep_tail_ms=22):
    """Trim pure MP3 encoder/TTS leading and trailing silence while preserving quiet consonants."""
    n = len(samples)
    if n == 0:
        return samples

    win = max(1, int(sr * 0.005))  # 5ms energy window
    start = 0
    for i in range(0, n, win):
        seg = samples[i:i + win]
        if max(abs(x) for x in seg) >= threshold:
            start = max(0, i - int(sr * keep_head_ms / 1000))
            break

    end = n
    for i in range(n, 0, -win):
        seg = samples[max(0, i - win):i]
        if max(abs(x) for x in seg) >= threshold:
            end = min(n, i + int(sr * keep_tail_ms / 1000))
            break

    if end <= start:
        return samples

    trimmed = array("h", samples[start:end])
    fade = min(int(sr * 0.004), len(trimmed) // 4)
    if fade > 1:
        for k in range(fade):
            gain = k / fade
            trimmed[k] = round(trimmed[k] * gain)
            trimmed[-1 - k] = round(trimmed[-1 - k] * gain)
    return trimmed


def soften_phone_audio(output_file):
    with wave.open(output_file, "rb") as source:
        params = source.getparams()
        samples = array("h")
        samples.frombytes(source.readframes(params.nframes))

    if sys.byteorder != "little":
        samples.byteswap()

    fade_in = min(40, len(samples))
    if fade_in > 1:
        denominator = fade_in - 1
        for index in range(fade_in):
            samples[index] = round(samples[index] * index / denominator)

    if sys.byteorder != "little":
        samples.byteswap()
    with wave.open(output_file, "wb") as result:
        result.setparams(params)
        result.writeframes(samples.tobytes())


_FFMPEG_CAPS = None
_EDGE_CONSECUTIVE_FAILURES = 0


def _get_ffmpeg_caps():
    global _FFMPEG_CAPS
    if _FFMPEG_CAPS is not None:
        return _FFMPEG_CAPS
    has_rubberband = False
    has_soxr = False
    try:
        flt = subprocess.run(
            ["ffmpeg", "-hide_banner", "-filters"],
            capture_output=True, text=True, timeout=15,
        )
        has_rubberband = " rubberband " in flt.stdout
        ver = subprocess.run(
            ["ffmpeg", "-version"],
            capture_output=True, text=True, timeout=15,
        )
        has_soxr = "libsoxr" in ver.stdout
    except Exception:
        pass
    _FFMPEG_CAPS = (has_rubberband, has_soxr)
    return _FFMPEG_CAPS


def cap_internal_silences_pcm24k(samples, sr=PCM_SAMPLE_RATE, max_pause_ms=EDGE_TTS_MAX_PAUSE_MS, threshold=80):
    """Trim leading/trailing dead air and cap internal silences > max_pause_ms
    (e.g. Edge-TTS's default ~850ms period pauses -> crisp 360ms radio-news pauses).
    Uses a low -52 dB threshold (80) and 15ms cosine crossfade so soft consonants
    are never cut and shortened pauses have zero click or chop."""
    n = len(samples)
    if n == 0:
        return samples

    win = max(1, int(sr * 0.010))  # 10ms frames
    is_sil = []
    for i in range(0, n, win):
        seg = samples[i:i + win]
        is_sil.append((max(abs(x) for x in seg) if seg else 0) < threshold)

    first = next((idx for idx, s in enumerate(is_sil) if not s), 0)
    last = next((idx for idx in range(len(is_sil) - 1, -1, -1) if not is_sil[idx]), len(is_sil) - 1)
    start_f = max(0, first - 3)
    end_f = min(len(is_sil), last + 4)
    if end_f <= start_f:
        return samples

    max_sil_frames = max(1, int(max_pause_ms / 10))
    xfade = int(sr * 0.015)  # 15ms smooth cosine crossfade
    out = array("h")
    i = start_f
    while i < end_f:
        if not is_sil[i]:
            out.extend(samples[i * win:(i + 1) * win])
            i += 1
        else:
            j = i
            while j < end_f and is_sil[j]:
                j += 1
            run = j - i
            if run <= max_sil_frames:
                out.extend(samples[i * win:j * win])
            else:
                left = max_sil_frames // 2
                right = max_sil_frames - left
                l_seg = samples[i * win:(i + left) * win]
                r_seg = samples[(j - right) * win:j * win]
                cf = min(xfade, len(l_seg) // 2, len(r_seg) // 2)
                if cf > 1:
                    out.extend(l_seg[:-cf])
                    for k in range(cf):
                        t = k / (cf - 1)
                        w_out = 0.5 * (1.0 + math.cos(math.pi * t))
                        w_in = 1.0 - w_out
                        val = round(l_seg[-cf + k] * w_out + r_seg[k] * w_in)
                        out.append(max(-32768, min(32767, val)))
                    out.extend(r_seg[cf:])
                else:
                    out.extend(l_seg)
                    out.extend(r_seg)
            i = j

    fade = min(int(sr * 0.005), len(out) // 4)
    if fade > 1:
        for k in range(fade):
            gain = k / fade
            out[k] = round(out[k] * gain)
            out[-1 - k] = round(out[-1 - k] * gain)
    return out


_EDGE_STATE_LOCK = threading.Lock()


def _hila_pre_filter(up48):
    return (
        f"{up48},"
        "highpass=f=220:p=2,"
        "equalizer=f=240:t=q:w=1.1:g=-4.0,"
        "equalizer=f=540:t=q:w=0.9:g=-5.0,"
        "equalizer=f=1500:t=q:w=1.1:g=2.5,"
        "equalizer=f=2400:t=q:w=1.0:g=4.5,"
        "equalizer=f=3100:t=q:w=1.4:g=2.5,"
        "acompressor=threshold=-19dB:ratio=1.5:attack=20:release=85:makeup=1.0"
    )


def _gtts_pre_filter(up48, has_rubberband, speed):
    stretch_filter = (
        f"rubberband=tempo={speed}:formant=preserved:transients=crisp:window=short:pitchq=consistency"
        if has_rubberband
        else f"atempo={speed}"
    )
    return (
        f"{up48},{stretch_filter},"
        "highpass=f=215:p=2,"
        "equalizer=f=240:t=q:w=1.0:g=-5.5,"
        "equalizer=f=500:t=q:w=1.0:g=-3.5,"
        "equalizer=f=1500:t=q:w=1.1:g=2.5,"
        "equalizer=f=2450:t=q:w=1.0:g=4.5,"
        "equalizer=f=3150:t=q:w=1.4:g=2.0,"
        "acompressor=threshold=-19dB:ratio=1.5:attack=20:release=85:makeup=1.0"
    )


def split_prose_sentences_for_parallel(
    prose,
    threshold=EDGE_TTS_LONG_SPLIT_THRESHOLD,
    max_part_chars=EDGE_TTS_LONG_PART_CHARS,
):
    """For long articles (> threshold chars), split ONLY at full terminal sentence boundaries
    (. ! ? followed by whitespace) so parts synthesize in parallel with zero mid-sentence cuts."""
    prose = prose.strip()
    if len(prose) <= threshold:
        return [prose]
    sents = [s.strip() for s in re.split(r'(?<=[.!?])\s+', prose) if s.strip()]
    if len(sents) <= 1:
        return [prose]
    groups = []
    cur = ""
    for s in sents:
        if cur and len(cur) + 1 + len(s) > max_part_chars:
            groups.append(cur)
            cur = s
        else:
            cur = f"{cur} {s}".strip() if cur else s
    if cur:
        groups.append(cur)
    return groups


def decode_mp3_bytes_to_pcm24k(mp3_bytes):
    res = subprocess.run(
        [
            "ffmpeg", "-y", "-nostdin", "-hide_banner", "-loglevel", "error",
            "-i", "pipe:0",
            "-ar", str(PCM_SAMPLE_RATE), "-ac", "1", "-f", "s16le", "-",
        ],
        input=mp3_bytes,
        capture_output=True,
        check=True,
        timeout=60,
    )
    samples = array("h")
    samples.frombytes(res.stdout)
    if sys.byteorder != "little":
        samples.byteswap()
    return samples


async def _edge_tts_stream_bytes_async(text, connector=None, sem=None):
    async def _run():
        kwargs = {
            "rate": EDGE_TTS_RATE,
            "connect_timeout": EDGE_TTS_CONNECT_TIMEOUT,
            "receive_timeout": EDGE_TTS_RECEIVE_TIMEOUT,
            "max_retries": EDGE_TTS_MAX_RETRIES,
            "retry_delay": EDGE_TTS_RETRY_DELAY,
        }
        if connector is not None:
            kwargs["connector"] = connector
        comm = edge_tts.Communicate(text, EDGE_TTS_VOICE, **kwargs)
        buf = bytearray()
        async for chunk in comm.stream():
            if chunk["type"] == "audio":
                buf.extend(chunk["data"])
        if len(buf) < 256:
            raise RuntimeError("Edge-TTS returned an empty audio stream")
        return bytes(buf)

    if sem is not None:
        async with sem:
            return await _run()
    return await _run()


async def _edge_tts_article_async(prose, connector=None, sem=None):
    parts = split_prose_sentences_for_parallel(prose)
    if len(parts) == 1:
        return [await _edge_tts_stream_bytes_async(parts[0], connector=connector, sem=sem)]
    return list(
        await asyncio.gather(
            *(_edge_tts_stream_bytes_async(p, connector=connector, sem=sem) for p in parts)
        )
    )


async def synthesize_edge_batch_async(prose_map, concurrency=EDGE_TTS_CONCURRENCY):
    """Synthesize all unique articles concurrently over a shared IPv4 TCPConnector."""
    if not prose_map:
        return {}
    connector = (
        aiohttp.TCPConnector(family=socket.AF_INET, limit=max(12, concurrency + 4))
        if aiohttp is not None
        else None
    )
    sem = asyncio.Semaphore(max(1, concurrency))
    results = {}

    async def _one(key, text):
        try:
            mp3_parts = await _edge_tts_article_async(text, connector=connector, sem=sem)
            results[key] = (mp3_parts, None)
        except Exception as e:
            results[key] = (None, f"{type(e).__name__}: {e}")

    try:
        await asyncio.gather(*(_one(k, v) for k, v in prose_map.items()))
    finally:
        if connector is not None:
            await connector.close()
    return results


def assemble_edge_parts_pcm24k(mp3_parts):
    combined = array("h")
    pause_samples = int(PCM_SAMPLE_RATE * EDGE_TTS_MAX_PAUSE_MS / 1000)
    for idx, mp3_bytes in enumerate(mp3_parts):
        raw_pcm = decode_mp3_bytes_to_pcm24k(mp3_bytes)
        clean_pcm = cap_internal_silences_pcm24k(
            raw_pcm,
            sr=PCM_SAMPLE_RATE,
            max_pause_ms=EDGE_TTS_MAX_PAUSE_MS,
        )
        combined.extend(clean_pcm)
        if idx < len(mp3_parts) - 1 and pause_samples > 0:
            combined.extend([0] * pause_samples)
    return combined


def synthesize_edge_tts_pcm24k(prose, temp_files=None):
    async def _single():
        connector = (
            aiohttp.TCPConnector(family=socket.AF_INET, limit=8)
            if aiohttp is not None
            else None
        )
        sem = asyncio.Semaphore(EDGE_TTS_CONCURRENCY)
        try:
            return await _edge_tts_article_async(prose, connector=connector, sem=sem)
        finally:
            if connector is not None:
                await connector.close()

    mp3_parts = asyncio.run(_single())
    return assemble_edge_parts_pcm24k(mp3_parts)


def synthesize_gtts_pcm24k(prose, temp_files, uid=None):
    uid = uid or f"{os.getpid()}_{threading.get_ident()}_{uuid.uuid4().hex[:6]}"
    chunks = split_prose_for_tts(prose, limit=GTTS_CHUNK_MAX_CHARS)
    if not chunks:
        return array("h"), 0

    combined_pcm = array("h")
    for chunk_i, (chunk_text, boundary_kind) in enumerate(chunks):
        seg_file = f"temp_seg_{uid}_{chunk_i}.mp3"
        temp_files.append(seg_file)
        print(
            f"  gTTS chunk {chunk_i + 1}/{len(chunks)} ({len(chunk_text)} chars, next={boundary_kind})",
            flush=True,
        )
        tts = gTTS(
            text=chunk_text,
            lang="iw",
            tokenizer_func=lambda s: [s],
            pre_processor_funcs=[],
        )
        tts.GOOGLE_TTS_MAX_CHARS = GTTS_API_MAX_CHARS
        tts.save(seg_file)
        if not os.path.isfile(seg_file) or os.path.getsize(seg_file) < 128:
            raise RuntimeError(f"Google TTS returned an empty segment for chunk {chunk_i + 1}")

        raw_pcm = decode_mp3_to_pcm24k(seg_file)
        if boundary_kind == "word":
            trimmed_pcm = trim_pcm_edges(raw_pcm, keep_head_ms=14, keep_tail_ms=14)
        else:
            trimmed_pcm = trim_pcm_edges(raw_pcm, keep_head_ms=18, keep_tail_ms=22)
        combined_pcm.extend(trimmed_pcm)

        if chunk_i < len(chunks) - 1:
            if boundary_kind == "sentence":
                pause_ms = SENTENCE_PAUSE_MS
            elif boundary_kind == "comma":
                pause_ms = COMMA_PAUSE_MS
            else:
                pause_ms = WORD_STITCH_MS
            if pause_ms > 0:
                combined_pcm.extend([0] * int(PCM_SAMPLE_RATE * pause_ms / 1000))

    return combined_pcm, len(chunks)


def master_telephony_wav(
    raw_wav_24k,
    output_file,
    pre_filter_chain,
    temp_files,
    target_lufs=TELEPHONY_TARGET_LUFS,
    peak_limit=TELEPHONY_PEAK_LIMIT,
    uid=None,
):
    """Broadcast-telephony 2-pass mastering in 48kHz float (measuring ebur128 inline in Pass 1),
    downsampling to 8kHz s16 LAST for crisp, echo-free, chop-free phone playback at -18.5 LUFS."""
    _, has_soxr = _get_ffmpeg_caps()
    down8 = "aresample=8000:resampler=soxr:precision=28" if has_soxr else "aresample=8000"
    uid = uid or f"{os.getpid()}_{threading.get_ident()}_{uuid.uuid4().hex[:6]}"

    tmp_48k = f"temp_master48_{uid}.wav"
    temp_files.append(tmp_48k)

    # Pass 1 + inline ebur128 measurement (ebur128 is bit-exact pass-through, saves a full ffmpeg spawn)
    pass1 = subprocess.run(
        [
            "ffmpeg", "-y", "-nostdin", "-hide_banner",
            "-i", raw_wav_24k,
            "-filter:a", f"{pre_filter_chain},lowpass=f=3500:p=2,ebur128=framelog=quiet",
            "-ar", "48000", "-ac", "1", "-vn", "-c:a", "pcm_f32le", tmp_48k,
        ],
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
        text=True,
        timeout=180,
    )

    cur_lufs = target_lufs
    for line in pass1.stderr.splitlines():
        if "I:" in line and "LUFS" in line:
            try:
                cur_lufs = float(line.split("I:")[1].split("LUFS")[0].strip())
                break
            except ValueError:
                pass
    gain_db = max(-12.0, min(14.0, target_lufs - cur_lufs))

    post_chain = (
        f"volume={gain_db:.2f}dB,"
        f"alimiter=limit={peak_limit}:attack=5:release=50:level=false,"
        f"lowpass=f=3550:p=2,{down8},"
        "afade=t=in:st=0:d=0.008,apad=pad_dur=0.12"
    )
    subprocess.run(
        [
            "ffmpeg", "-y", "-nostdin", "-hide_banner", "-loglevel", "error",
            "-i", tmp_48k,
            "-filter:a", post_chain,
            "-ar", "8000", "-ac", "1", "-vn", "-c:a", "pcm_s16le", output_file,
        ],
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
        timeout=180,
    )


def _finalize_pcm_to_phone_wav(combined_pcm, output_file, pre_filter, temp_files, uid):
    if len(combined_pcm) < int(PCM_SAMPLE_RATE * 0.1):
        raise RuntimeError("Synthesized PCM audio is unexpectedly short")

    raw_wav = f"temp_joined_{uid}.wav"
    temp_files.append(raw_wav)
    if sys.byteorder != "little":
        combined_pcm.byteswap()
    with wave.open(raw_wav, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(PCM_SAMPLE_RATE)
        wf.writeframes(combined_pcm.tobytes())

    master_telephony_wav(raw_wav, output_file, pre_filter, temp_files, uid=uid)

    with wave.open(output_file, "rb") as result:
        params = result.getparams()
        if (
            params.nchannels != 1
            or params.sampwidth != 2
            or params.framerate != 8000
            or params.nframes < 800
        ):
            raise RuntimeError("Generated WAV is incomplete or has an unexpected format")

    soften_phone_audio(output_file)
    return os.path.exists(output_file) and os.path.getsize(output_file) > 0


def validate_phone_wav(output_file, input_frames, speed):
    """Reject malformed, short/truncated or empty telephone audio before publication."""
    expected_seconds = input_frames / PCM_SAMPLE_RATE / speed
    if expected_seconds <= 0:
        raise RuntimeError("No input speech")
    with wave.open(output_file, "rb") as result:
        params = result.getparams()
        if (params.nchannels, params.sampwidth, params.framerate) != (1, 2, 8000):
            raise RuntimeError("Generated WAV has unexpected format")
        remaining, actual = params.nframes, 0
        while remaining:
            buf = result.readframes(min(remaining, 65536))
            if not buf:
                break
            actual += len(buf)
            remaining -= len(buf) // 2
        if actual != params.nframes * 2 or remaining != 0:
            raise RuntimeError("Generated WAV payload is truncated")
        duration = actual / 16000
        if duration < max(0.1, expected_seconds * 0.95 - 0.5):
            raise RuntimeError("Generated WAV duration is shorter than complete speech")
        if duration > expected_seconds * 1.10 + 0.75:
            raise RuntimeError("Generated WAV duration is longer than expected speech")
    return duration


def _render_original_phone_prose(prose, output_file, speed=SPEECH_SPEED):
    """Original 2026-12-22 audio path; unique temp names for existing parallel batch."""
    if not prose or count_real_words(prose) == 0:
        return False

    # Keep the entire cleaned Telegram post, including text expanded by acronym normalization.
    chunks = split_prose_for_tts(prose, limit=GTTS_CHUNK_MAX_CHARS)
    if not chunks:
        return False

    temp_files = []
    uid = f"{os.getpid()}_{threading.get_ident()}_{uuid.uuid4().hex[:6]}"
    combined_pcm = array("h")

    try:
        for chunk_i, (chunk_text, boundary_kind) in enumerate(chunks):
            seg_file = f"temp_seg_{uid}_{chunk_i}.mp3"
            temp_files.append(seg_file)
            print(
                f"  TTS chunk {chunk_i + 1}/{len(chunks)} ({len(chunk_text)} chars, next={boundary_kind})",
                flush=True,
            )
            tts = gTTS(
                text=chunk_text,
                lang="iw",
                tokenizer_func=lambda s: [s],
                pre_processor_funcs=[],
            )
            tts.GOOGLE_TTS_MAX_CHARS = GTTS_API_MAX_CHARS
            tts.save(seg_file)
            if not os.path.isfile(seg_file) or os.path.getsize(seg_file) < 128:
                raise RuntimeError(f"Google TTS returned an empty segment for chunk {chunk_i + 1}")

            raw_pcm = decode_mp3_to_pcm24k(seg_file)
            if not raw_pcm or not any(raw_pcm):
                raise RuntimeError(f"Google TTS returned no speech PCM for chunk {chunk_i + 1}")
            if boundary_kind == "word":
                trimmed_pcm = trim_pcm_edges(raw_pcm, keep_head_ms=14, keep_tail_ms=14)
            else:
                trimmed_pcm = trim_pcm_edges(raw_pcm, keep_head_ms=18, keep_tail_ms=22)
            combined_pcm.extend(trimmed_pcm)

            if chunk_i < len(chunks) - 1:
                if boundary_kind == "sentence":
                    pause_ms = SENTENCE_PAUSE_MS
                elif boundary_kind == "comma":
                    pause_ms = COMMA_PAUSE_MS
                else:
                    pause_ms = WORD_STITCH_MS
                if pause_ms > 0:
                    combined_pcm.extend([0] * int(PCM_SAMPLE_RATE * pause_ms / 1000))

        if len(combined_pcm) < int(PCM_SAMPLE_RATE * 0.1):
            raise RuntimeError("Combined PCM audio is unexpectedly short")

        raw_wav = f"temp_joined_{uid}.wav"
        temp_files.append(raw_wav)
        if sys.byteorder != "little":
            combined_pcm.byteswap()
        with wave.open(raw_wav, "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(PCM_SAMPLE_RATE)
            wf.writeframes(combined_pcm.tobytes())

        print("  Converting joined speech to phone WAV...", flush=True)
        audio_filter = (
            "afade=t=in:st=0:d=0.005,apad=pad_dur=0.15,aresample=8000,aformat=sample_fmts=s16,"
            "highpass=f=200:p=2,equalizer=f=265:t=q:w=1:g=-4,"
            "afftdn=nr=4:nf=-54:tn=0:gs=5,equalizer=f=320:t=q:w=1.4:g=-1.3,"
            "aformat=sample_fmts=s16,asetpts=PTS-STARTPTS,apad=pad_len=200,"
            f"atempo={speed},aformat=sample_fmts=s16,"
            "highpass=f=240:p=2,lowpass=f=3450:p=2"
        )
        subprocess.run(
            [
                "ffmpeg", "-y", "-nostdin", "-hide_banner", "-loglevel", "error",
                "-i", raw_wav,
                "-filter:a", audio_filter,
                "-ar", "8000", "-ac", "1", "-vn", "-c:a", "pcm_s16le", output_file,
            ],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
            timeout=180,
        )

        validate_phone_wav(output_file, len(combined_pcm), speed)
        soften_phone_audio(output_file)
        validate_phone_wav(output_file, len(combined_pcm), speed)
        print(
            f"  Audio ready: {len(chunks)} chunks, {len(prose)} chars, {os.path.getsize(output_file)} bytes",
            flush=True,
        )
        return os.path.exists(output_file) and os.path.getsize(output_file) > 0
    finally:
        for tf in temp_files:
            if os.path.exists(tf):
                try:
                    os.remove(tf)
                except Exception:
                    pass


def generate_structured_audio(lines, output_file, speed=SPEECH_SPEED, line_meta=None):
    prose = merge_lines_to_prose(lines, line_meta=line_meta)
    return _render_original_phone_prose(prose, output_file, speed=speed)


def prepare_audio_batch(unique_prose_map, speed=SPEECH_SPEED):
    """Preserve the existing deduplicated article batch; render each using the original voice."""
    if not unique_prose_map:
        return {}

    t0 = time.time()
    print(f"Batch TTS: {len(unique_prose_map)} unique article(s), original gTTS telephone filters", flush=True)

    def _master_one(key, prose):
        uid = f"{os.getpid()}_{threading.get_ident()}_{uuid.uuid4().hex[:6]}"
        out_wav = f"temp_batch_{key[:12]}_{uid}.wav"
        try:
            if not _render_original_phone_prose(prose, out_wav, speed=speed):
                raise RuntimeError("Empty audio output")
            return key, (out_wav, "gTTS-original-8k", None)
        except Exception as e:
            if os.path.exists(out_wav):
                try:
                    os.remove(out_wav)
                except Exception:
                    pass
            return key, (None, "", f"{type(e).__name__}: {e}")

    workers = max(1, min(AUDIO_MASTER_WORKERS, len(unique_prose_map)))
    final_map = {}
    with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as ex:
        futs = [ex.submit(_master_one, k, txt) for k, txt in unique_prose_map.items()]
        for fut in concurrent.futures.as_completed(futs):
            k, val = fut.result()
            final_map[k] = val

    ok_total = sum(1 for wav_p, _, _ in final_map.values() if wav_p)
    print(
        f"Batch mastering done | total audio prep {time.time() - t0:.2f}s "
        f"({ok_total}/{len(unique_prose_map)} ready)",
        flush=True,
    )
    return final_map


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
        print(f"  GetIVR2Dir error on {extension}: {type(e).__name__}")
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
    last_exc = None
    for attempt in range(3):
        try:
            resp = SESSION.post("https://www.call2all.co.il/ym/api/FileAction", data=payload, timeout=90)
            return resp.json()
        except Exception as exc:
            last_exc = exc
            if attempt < 2:
                time.sleep(2 * (attempt + 1))
    raise last_exc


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

    for i in range(0, len(to_delete), 30):
        batch = to_delete[i:i + 30]
        try:
            yemot_file_action("delete", batch)
        except Exception as e:
            print(f"  Batch delete warning on {extension}: {e}")

    retained = get_yemot_dir_files(extension)
    if retained is None or retained != to_keep:
        print(f"  Rollover stopped: deletion or directory verification incomplete for {extension}.", flush=True)
        return False  # Do not overwrite an occupied destination after a partial delete.
    new_slot = 0
    all_moved = True
    for old_num, old_name in to_keep:
        ext_suffix = old_name.split(".")[-1]
        src = f"ivr2:{extension}/{old_name}"
        dst = f"ivr2:{extension}/{new_slot:03d}.{ext_suffix}"
        if src != dst:
            moved = False
            for _ in range(3):
                try:
                    res = yemot_file_action("move", [src], target=dst)
                    if res.get("responseStatus") == "OK":
                        moved = True
                        break
                except Exception:
                    pass
            if not moved:
                all_moved = False
                print(f"  WARNING: Move failed for {src} -> {dst}; retaining remaining files intact.")
                break
        new_slot += 1

    verify_files = get_yemot_dir_files(extension)
    expected = [(i, f"{i:03d}.{name.rsplit('.', 1)[-1]}") for i, (_, name) in enumerate(to_keep)]
    if not all_moved or verify_files is None or verify_files != expected:
        print(f"  Rollover stopped: exact retained-file sequence not confirmed for {extension}.", flush=True)
        return False
    ch_state["next_file_num"] = len(expected)
    print(f"  Rollover complete for {extension}. Next file slot: {ch_state['next_file_num']:03d}")
    return True


def upload_to_yemot(local_file, extension, file_num):
    yemot_filename = f"{file_num:03d}.wav"
    try:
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
    except Exception as e:
        print(f"  Upload error on {extension}/{yemot_filename}: {type(e).__name__}")
        return False


_TELEGRAM_TLS = threading.local()


def _get_telegram_session():
    sess = getattr(_TELEGRAM_TLS, "session", None)
    if sess is None:
        sess = requests.Session()
        sess.headers.update({"User-Agent": "Mozilla/5.0"})
        _TELEGRAM_TLS.session = sess
    return sess


def fetch_telegram_channel_html(channel_name, timeout=15, *, before=None):
    """Fetch a single public Telegram channel HTML page using a thread-local session
    with one polite retry on transient network/5xx/429 errors."""
    sess = _get_telegram_session()
    url = f"https://t.me/s/{channel_name}"
    last_err = None
    for attempt in range(2):
        try:
            res = sess.get(url, params={"before": int(before)} if before is not None else None, timeout=timeout)
            if res.status_code == 200:
                return 200, res.text, None
            if res.status_code in (429, 500, 502, 503, 504) and attempt == 0:
                time.sleep(1.0)
                continue
            return res.status_code, None, None
        except Exception as e:
            last_err = e
            if attempt == 0:
                time.sleep(0.8)
    return 0, None, str(last_err)


def fetch_telegram_pages_parallel(channel_names, max_workers=TELEGRAM_FETCH_WORKERS):
    """Fetch all unique Telegram channel pages concurrently without overloading Telegram."""
    unique_channels = list(dict.fromkeys(channel_names))
    if not unique_channels:
        return {}
    t0 = time.time()
    workers = max(1, min(max_workers, len(unique_channels)))
    results = {}
    with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as executor:
        future_map = {
            executor.submit(fetch_telegram_channel_html, ch): ch
            for ch in unique_channels
        }
        for fut in concurrent.futures.as_completed(future_map):
            ch = future_map[fut]
            try:
                results[ch] = fut.result()
            except Exception as e:
                results[ch] = (0, None, str(e))
    ok_cnt = sum(1 for st, html, _ in results.values() if st == 200 and html)
    print(
        f"Fetched {ok_cnt}/{len(unique_channels)} unique Telegram channels in "
        f"{time.time() - t0:.2f}s ({workers} workers)",
        flush=True,
    )
    return results


def _ensure_channel_state(state, state_key):
    return state.setdefault(state_key, {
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


def _page_rows(html_text, channel_name):
    soup = BeautifulSoup(html_text, "html.parser")
    rows = {}
    for wrap in soup.find_all("div", class_="tgme_widget_message_wrap"):
        div = wrap.find("div", class_="tgme_widget_message")
        post_id = parse_source_post(div.get("data-post"), channel_name) if div else None
        if post_id is not None:
            rows.setdefault(post_id, (post_id, wrap, wrap.find("div", class_="tgme_widget_message_text")))
    return rows


def _resume_next_history(ch_state):
    """Move from the oldest proven slice to the next newer, previously seen range."""
    ch_state.pop("history_before", None)
    ch_state.pop("history_ready_high", None)
    ch_state.pop("history_ready_before", None)
    ch_state.pop("history_ready_floor", None)
    ch_state.pop("history_ready_expected", None)
    pending = ch_state.get("history_pending_upper", [])
    if pending:
        upper, floor, ids = pending.pop()
        ch_state["history_ready_before"] = int(upper)
        ch_state["history_ready_floor"] = int(floor)
        ch_state["history_ready_expected"] = ids
    if not pending:
        ch_state.pop("history_pending_upper", None)


def _clear_completed_history(ch_state):
    high = ch_state.get("history_ready_high")
    if high is not None and int(ch_state.get("last_post_id", 0)) >= int(high):
        _resume_next_history(ch_state)
        return True
    return False


def _history_batch(channel_name, ch_state, latest_html):
    """Find older Telegram pages until the settled watermark is observed or crossed.

    Each run is bounded. If a backlog exceeds the page budget, retain just the
    next numeric cursor (no source text in the public Git repository), then
    continue farther back on the next run. Do not publish a newer page until
    the oldest unresolved range has been found. Resume a failed publication
    from the exact upper cursor of its ready range.
    """
    last = int(ch_state.get("last_post_id", 0))
    changed = _clear_completed_history(ch_state)
    if (int(ch_state.get("history_missing_post_id", 0)) > last and
            time.time() < float(ch_state.get("history_missing_retry_after", 0))):
        return None, changed
    bootstrap = last == 0
    before = ch_state.get("history_before") or ch_state.get("history_ready_before")
    if before is not None:
        before = int(before)
    upper = before
    # A saved newer range was already traversed to its recorded lower cursor;
    # after the strictly older range settles, that cursor is a proven boundary.
    ready_floor = int(ch_state.get("history_ready_floor", 0)) if ch_state.get("history_before") is None else 0
    expected = {int(n) for n in ch_state.get("history_ready_expected", []) if int(n) > last}
    collected = {}
    for page_i in range(MAX_HISTORY_PAGES_PER_RUN):
        if before is None:
            status, html_text, err = 200, latest_html, None
        else:
            status, html_text, err = fetch_telegram_channel_html(channel_name, before=before)
        if status != 200 or not html_text or err:
            print(f"  History page unavailable for {channel_name}; watermark retained.", flush=True)
            return None, changed
        page = _page_rows(html_text, channel_name)
        # An empty/unknown response or nonprogressing cursor is not proof of history completeness.
        if not page:
            print(f"  No verifiable history rows for {channel_name}; watermark retained.", flush=True)
            return None, changed
        if before is not None:
            page = {n: row for n, row in page.items() if n < before}
            if not page:
                print(f"  Non-progressing history page for {channel_name}; watermark retained.", flush=True)
                return None, changed
        if upper is None:
            upper = max(page) + 1
        if bootstrap:
            # Keep the existing initial-five-text-post policy, but make the selected
            # range durable so a failed first upload cannot age out of the next page.
            selected = sorted(n for n, row in page.items() if row[2] is not None)[-INITIAL_FETCH:]
            if not selected:
                return [], changed
            last = selected[0] - 1
            ch_state["last_post_id"] = last
            changed = True
        for n, row in page.items():
            if last < n < upper:
                collected.setdefault(n, row)
        if bootstrap or min(page) <= max(last, ready_floor):
            # A fully traversed range may be settled oldest-to-newest.
            if ch_state.pop("history_before", None) is not None:
                changed = True
            missing = expected - set(collected)
            all_ids = sorted(expected | set(collected))
            if all_ids:
                high = all_ids[-1]
                if (ch_state.get("history_ready_before") != upper or
                        ch_state.get("history_ready_high") != high or
                        ch_state.get("history_ready_expected") != all_ids):
                    changed = True
                ch_state["history_ready_before"] = upper
                ch_state["history_ready_high"] = high
                ch_state["history_ready_expected"] = all_ids
                if missing:
                    oldest_missing = min(missing)
                    print(f"  Previously observed post #{oldest_missing} unavailable; newer items held for review.", flush=True)
                    attempts = int(ch_state.get("history_missing_attempts", 0)) + 1
                    ch_state["history_missing_post_id"] = oldest_missing
                    ch_state["history_missing_attempts"] = attempts
                    ch_state["history_missing_retry_after"] = time.time() + (900 if attempts < 5 else 3600)
                    changed = True
                    collected = {n: row for n, row in collected.items() if n < oldest_missing}
                elif ch_state.pop("history_missing_post_id", None) is not None:
                    ch_state.pop("history_missing_attempts", None)
                    ch_state.pop("history_missing_retry_after", None)
                    changed = True
            elif ch_state.get("history_ready_before") or ch_state.get("history_pending_upper"):
                # The boundary may land exactly on a page with no new content.
                # Continue the saved newer ranges instead of repeatedly rescanning.
                _resume_next_history(ch_state)
                changed = True
            return [collected[n] for n in sorted(collected)], changed
        before = min(page)
    # Retain the upper cursor of this discarded-but-known newer slice. It
    # will be refetched in ascending chronology after the older range settles.
    pending = ch_state.setdefault("history_pending_upper", [])
    span = [upper, before, sorted(expected | set(collected))]
    if not pending or pending[-1] != span:
        pending.append(span)
    # Extremely large catchups remain bounded in public state. Dropping only
    # the farthest NEWER cursor does not advance the watermark; after the
    # saved ranges settle the newest page is scanned again.
    if len(pending) > 64:
        del pending[:-64]
    ch_state["history_before"] = before
    ch_state.pop("history_ready_before", None)
    ch_state.pop("history_ready_high", None)
    ch_state.pop("history_ready_floor", None)
    ch_state.pop("history_ready_expected", None)
    print(f"  History backlog for {channel_name} continues before #{before}; no watermark advance.", flush=True)
    return [], True


def _retry_block(ch_state):
    last = int(ch_state.get("last_post_id", 0))
    failures = ch_state.get("tts_failures", {})
    ids = [int(k) for k in failures if str(k).isdigit() and int(k) > last]
    pending = ch_state.get("pending_publication")
    if pending and int(pending["post_id"]) > last:
        ids.append(int(pending["post_id"]))
    return min(ids) if ids else None


def plan_channel_posts(channel_name, extension, state_key, state, acronyms_db, prefetched=None):
    """Parse prefetched Telegram HTML and produce an ordered list of skip/upload actions
    without running TTS or Yemot I/O yet so all audio can be synthesized in parallel."""
    ch_state = _ensure_channel_state(state, state_key)
    seen_ids = set(ch_state.setdefault("seen_post_ids", []))
    target_label = f"{channel_name} ({extension})"

    try:
        if prefetched is not None:
            status_code, html_text, fetch_err = prefetched
            if fetch_err:
                print(f"Fetch error for {target_label}: {fetch_err}")
                return None
            if status_code != 200 or not html_text:
                print(f"HTTP {status_code} for {target_label}")
                return None
        else:
            res = SESSION.get(f"https://t.me/s/{channel_name}", timeout=15)
            if res.status_code != 200:
                print(f"HTTP {res.status_code} for {target_label}")
                return None
            html_text = res.text

        posts, history_changed = _history_batch(channel_name, ch_state, html_text)
        if posts is None:
            if not history_changed:
                return None
            posts = []
        last_post_id = ch_state.get("last_post_id", 0)
        block = _retry_block(ch_state)
        if block is not None:
            # Do not advance across a failed/previously reserved source item even if
            # its current preview is unavailable or has been removed.
            if not any(p[0] == block for p in posts):
                if posts and max(p[0] for p in posts) > block:
                    print(f"  Unresolved post #{block} missing from history; newer items held.", flush=True)
                    posts = [p for p in posts if p[0] < block]
            else:
                due = float(ch_state.get("tts_retry_after", {}).get(str(block), 0))
                posts = [p for p in posts if p[0] < block or (p[0] == block and due <= time.time())]
        new_posts = [p for p in posts if p[0] > last_post_id and p[0] not in seen_ids][:MAX_POSTS_PER_ROUTE_RUN]

        actions = []
        planned_ids = set()
        learned_changed = history_changed
        for post_id, wrap_div, text_div in new_posts:
            if post_id in seen_ids or post_id <= last_post_id or post_id in planned_ids:
                continue
            planned_ids.add(post_id)

            if text_div is None:
                # A valid source message without speech text was intentionally not
                # uploaded before this patch; settle its ID without inventing audio.
                actions.append(("skip", post_id, "no Telegram text"))
                continue

            if has_inline_button(wrap_div):
                actions.append(("skip", post_id, "inline Telegram button detected"))
                continue

            raw_full_text, lines, line_meta = extract_clean_lines_from_html(
                text_div,
                channel_name=channel_name,
                extension=extension,
            )

            if should_drop_post_for_target(raw_full_text, channel_name, extension):
                actions.append(("skip", post_id, f"target drop rule matched for {extension}"))
                continue

            is_ad, ad_reason = is_advertisement(raw_full_text)
            if is_ad:
                actions.append(("skip", post_id, f"ad filter: {ad_reason}"))
                continue

            if not lines:
                actions.append(("skip", post_id, None))
                continue

            should_learn = post_id > int(ch_state.get("last_learning_post_id", 0))
            lines = apply_and_update_ending_learning(lines, ch_state, target_label, learn=should_learn)
            if should_learn:
                ch_state["last_learning_post_id"] = post_id
                learned_changed = True
            line_meta = line_meta[:len(lines)]

            if not lines or count_real_words(" ".join(lines)) < 2:
                actions.append(("skip", post_id, None))
                continue

            post_fingerprint = normalize_for_compare(" ".join(lines))
            expanded_lines = [expand_acronyms(ln, acronyms_db) for ln in lines]
            prose = merge_lines_to_prose(expanded_lines, line_meta=line_meta)
            if not prose or count_real_words(prose) == 0:
                actions.append(("skip", post_id, None))
                continue

            # Hash and render the complete cleaned post; only per-request TTS chunks are bounded.
            prose_key = hashlib.sha256(prose.encode("utf-8")).hexdigest()[:16]
            actions.append(("upload", post_id, prose_key, prose, post_fingerprint))

        if not actions and not learned_changed:
            return None
        return {
            "channel": channel_name,
            "extension": extension,
            "state_key": state_key,
            "target_label": target_label,
            "actions": actions,
            "learned_changed": learned_changed,
        }
    except Exception as e:
        print(f"Error planning {target_label}: {e}")
        return None


def execute_channel_plan(plan, state, audio_batch):
    """Upload pre-generated WAV files sequentially for a single channel and update state."""
    extension = plan["extension"]
    state_key = plan["state_key"]
    target_label = plan["target_label"]
    actions = plan["actions"]

    ch_state = _ensure_channel_state(state, state_key)
    seen_ids = set(ch_state.setdefault("seen_post_ids", []))
    tts_failures = ch_state.setdefault("tts_failures", {})
    state_changed = bool(plan.get("learned_changed"))

    if actions:
        print(f"Channel {target_label}: {len(actions)} new posts", flush=True)

    result = _resolve_reservation(state, ch_state, plan["channel"], extension)
    if result == "blocked":
        return state_changed
    if result == "confirmed":
        seen_ids = set(ch_state.get("seen_post_ids", []))
        state_changed = True

    for action in actions:
        kind = action[0]
        pending = ch_state.get("pending_publication")
        if pending and action[1] != int(pending["post_id"]):
            print("  Waiting for the exact reserved Telegram post; later posts not advanced.", flush=True)
            break
        if pending and kind == "skip":
            print("  Reserved post is now filtered or edited; no automatic resend.", flush=True)
            break
        if kind == "skip":
            _, post_id, reason = action
            if str(post_id) in tts_failures:
                print(f"  Previously failed post #{post_id} is now filtered; held for review.", flush=True)
                break
            if post_id in seen_ids or post_id <= ch_state.get("last_post_id", 0):
                continue
            if reason:
                print(f"  Skipping post #{post_id} ({reason})", flush=True)
            ch_state["last_post_id"] = post_id
            seen_ids.add(post_id)
            state_changed = True
            continue

        _, post_id, prose_key, prose, post_fingerprint = action
        if post_id in seen_ids or post_id <= ch_state.get("last_post_id", 0):
            continue

        wav_path, engine_label, tts_err = audio_batch.get(prose_key, (None, "", "Missing batch audio"))
        if not wav_path or not os.path.exists(wav_path):
            if pending:
                print(f"  Reserved post #{post_id} still needs audio; retaining reservation.", flush=True)
                break
            fails = tts_failures.get(str(post_id), 0) + 1
            tts_failures[str(post_id)] = fails
            delay = min(900, 60 * 2 ** min(fails - 1, 4))
            ch_state.setdefault("tts_retry_after", {})[str(post_id)] = time.time() + delay
            severity = "pending; review if persistent" if fails >= MAX_TTS_RETRIES else "pending retry"
            print(f"  TTS error on post #{post_id} (attempt {fails}, {severity}): {tts_err}", flush=True)
            # The exact source item stays pending; never advance its watermark.
            state_changed = True
            break

        if pending:
            next_num = int(pending["slot"])
            directory = pending["directory"]
        else:
            listing = get_yemot_dir_files(extension)
            if listing is None:
                break
            next_num = listing[-1][0] + 1 if listing else 0
            if next_num >= ROLLOVER_THRESHOLD:
                if not rollover_extension_safely(extension, ch_state):
                    break
                listing = get_yemot_dir_files(extension)
                if listing is None:
                    break
                next_num = listing[-1][0] + 1 if listing else 0
                if next_num >= ROLLOVER_THRESHOLD:
                    break
            directory = [list(x) for x in listing]
        ch_state["pending_publication"] = {"channel": plan["channel"].casefold(), "extension": extension,
            "post_id": post_id, "slot": next_num, "size": os.path.getsize(wav_path),
            "sha256": _wav_digest(wav_path), "directory": directory, "attempt_epoch": time.time()}
        checkpoint_publication(state)  # No upload may start until durable claim.
        if upload_to_yemot(wav_path, extension, next_num):
            ch_state["pending_publication"]["upload_acknowledged"] = True
            # Provider success alone cannot prove that playback bytes are complete.
            # The reserved exact WAV must match the stored file before settling.
            if not _reserved_audio_matches(extension, ch_state["pending_publication"]):
                print(f"  Upload acknowledged but exact WAV verification pending for post #{post_id}; reservation retained.", flush=True)
                _note_verification_failure(state, ch_state["pending_publication"])
                state_changed = True
                break
            print(
                f"  Uploaded {next_num:03d}.wav (post #{post_id}) [{engine_label}, {len(prose)} chars, "
                f"{os.path.getsize(wav_path)} bytes]",
                flush=True,
            )
            _finish_publication(state, ch_state, post_id, next_num)
            seen_ids.add(post_id)
            state_changed = True
        else:
            print(f"  Upload failed for post #{post_id}", flush=True)
            break

    ch_state["seen_post_ids"] = sorted(seen_ids)[-50:]
    return _clear_completed_history(ch_state) or state_changed


def sync_channel(channel_name, extension, state_key, state, acronyms_db, prefetched=None):
    """Standalone single-channel sync helper (backwards-compatible)."""
    plan = plan_channel_posts(channel_name, extension, state_key, state, acronyms_db, prefetched=prefetched)
    if not plan:
        return False
    unique_prose = {
        act[2]: act[3]
        for act in plan["actions"]
        if act[0] == "upload"
    }
    audio_batch = prepare_audio_batch(unique_prose, speed=SPEECH_SPEED)
    try:
        return execute_channel_plan(plan, state, audio_batch)
    finally:
        for wav_p, _, _ in audio_batch.values():
            if wav_p and os.path.exists(wav_p):
                try:
                    os.remove(wav_p)
                except Exception:
                    pass


def main():
    if not PHONE_NUMBER or not PASSWORD:
        raise RuntimeError("Missing required NAME/PASS environment variables")

    if should_skip_for_shabbat():
        print("Shabbat interval active. Skipping run.")
        return

    t_run = time.time()
    acronyms_db = load_or_build_acronyms()
    state = load_state()
    seen_routes = set()
    blocked_routes = set()
    for channel, ext in CHANNEL_ENTRIES:
        key = f"{channel}__{ext.replace('/', '_')}" if channel in seen_routes else channel
        seen_routes.add(channel)
        if key in state and isinstance(state[key], dict) and state[key].get("pending_publication"):
            if _resolve_reservation(state, state[key], channel, ext) == "blocked":
                blocked_routes.add(key)

    # Phase 1: Prefetch all unique Telegram channel HTML pages in parallel
    fetched_pages = fetch_telegram_pages_parallel(
        [channel for channel, _ in CHANNEL_ENTRIES],
        max_workers=TELEGRAM_FETCH_WORKERS,
    )

    # Phase 2a: Plan new posts across all 70 entries and deduplicate identical articles
    plans = []
    unique_prose_map = {}
    seen_channel_names = set()
    for channel, ext in CHANNEL_ENTRIES:
        if channel in seen_channel_names:
            state_key = f"{channel}__{ext.replace('/', '_')}"
        else:
            state_key = channel
            seen_channel_names.add(channel)

        if state_key in blocked_routes:
            continue
        plan = plan_channel_posts(
            channel,
            ext,
            state_key,
            state,
            acronyms_db,
            prefetched=fetched_pages.get(channel),
        )
        if plan:
            plans.append(plan)
            for act in plan["actions"]:
                if act[0] == "upload":
                    unique_prose_map.setdefault(act[2], act[3])

    if not plans:
        print(f"No new posts across {len(CHANNEL_ENTRIES)} channels ({time.time() - t_run:.2f}s).", flush=True)
        return

    # Phase 2b: Synthesize & master all unique articles in parallel (with automatic gTTS fallback)
    audio_batch = prepare_audio_batch(unique_prose_map, speed=SPEECH_SPEED)

    # Phase 3: Upload prebuilt WAVs strictly sequentially to Yemot (respects Yemot account lock)
    try:
        for plan in plans:
            changed = execute_channel_plan(plan, state, audio_batch)
            if changed:
                save_state(state)
    finally:
        for wav_p, _, _ in audio_batch.values():
            if wav_p and os.path.exists(wav_p):
                try:
                    os.remove(wav_p)
                except Exception:
                    pass

    print(f"Sync complete in {time.time() - t_run:.2f}s.", flush=True)


if __name__ == "__main__":
    main()
