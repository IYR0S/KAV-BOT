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
SPEECH_SPEED = 1.3529  # original approved demo cadence
STATE_FILE = "channels_state.json"
SHABBAT_STATE_FILE = "last_shabbat_run.txt"
ACRONYMS_DB_FILE = "acronyms_db.json"
SHABBAT_INTERVAL_SECONDS = 5 * 3600

ROLLOVER_THRESHOLD = 950
KEEP_RECENT_FILES = 200
MAX_TTS_CHARS = 2500
MAX_TTS_RETRIES = 3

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
EDGE_TTS_RATE = "+0%"  # no artificial speech acceleration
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


def apply_and_update_ending_learning(lines, ch_state, target_label):
    learned_blocks = ch_state.setdefault("learned_endings", [])
    learned_inline = ch_state.setdefault("learned_inline_endings", [])
    ending_window = ch_state.setdefault("ending_window_20", [])
    last_lines_5 = ch_state.setdefault("last_lines_5", [])

    if not lines:
        return lines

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
            if two_norm in learned_blocks:
                lines.pop()
                lines.pop()
                changed = True
                continue
        one_norm = normalize_for_compare(lines[-1])
        if one_norm in learned_blocks:
            lines.pop()
            changed = True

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


def _truncate_prose(prose, max_chars=MAX_TTS_CHARS):
    if len(prose) <= max_chars:
        return prose
    window = prose[:max_chars]
    for pattern in (r'[.!?](?=\s|$)', r',(?=\s)'):
        matches = list(re.finditer(pattern, window))
        if matches and matches[-1].end() >= max_chars // 2:
            cut_text = window[:matches[-1].end()].rstrip(", ")
            return cut_text if cut_text[-1] in ".?!" else cut_text + "."
    cut_text = window.rsplit(" ", 1)[0].rstrip(", ")
    return (cut_text + ".") if cut_text else prose[:max_chars]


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
    return "anull"  # Edge voice uses its native cadence


def _gtts_pre_filter(up48, has_rubberband, speed):
    return f"atempo={max(0.5, min(2.0, float(speed))):.6f}"  # one tempo change, no legacy EQ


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


def _approved_voice_cleanup(samples, denoised_samples):
    """Local-only restoration matching the accepted Telegram-Voice-Noise-Isolation sample.
    Input/output: mono signed 16-bit PCM at 8 kHz. No network or new speech generation.
    """
    import numpy as np
    from scipy import signal, ndimage
    sr = 8000
    x = np.asarray(samples, dtype=np.float64) / 32768.0
    r = np.asarray(denoised_samples, dtype=np.float64) / 32768.0
    if not len(x):
        raise RuntimeError("Empty audio before voice isolation")
    r = np.pad(r, (0, max(0, len(x) + 80 - len(r))))
    y = r[80:80 + len(x)]  # measured 10 ms FFmpeg anlmdn delay

    def filt(data, kind, hz, order=2):
        return signal.sosfiltfilt(signal.butter(order, hz, btype=kind, fs=sr, output="sos"), data)

    def rms(data, ms):
        return np.sqrt(np.maximum(ndimage.uniform_filter1d(
            data * data, size=max(1, round(sr * ms / 1000)), mode="nearest"), 1e-12))

    # Match the accepted preview's telephone passband and focused speech equalization.
    y = filt(filt(y, "highpass", 95), "lowpass", 3350, 3)
    bass = filt(y, "lowpass", 500)
    mid = filt(y, "lowpass", 2000) - bass
    upper = y - bass - mid
    high_strength = 20 * np.log10(np.maximum(rms(upper, 10), 1e-9)) - 20 * np.log10(np.maximum(rms(mid, 30), .002))
    attenuation = np.clip((high_strength + 15) * .40, 0, 6)
    upper_gain = ndimage.gaussian_filter1d(10 ** (-attenuation / 20), sigma=sr * .012, mode="nearest")
    y = bass * 1.04 + mid * 1.18 + upper * (.74 * upper_gain)
    active = ndimage.maximum_filter1d(rms(y, 65), size=round(sr * .13), mode="nearest")
    level = np.clip((.09 / np.maximum(active, .008)) ** .47, .75, 2.5)
    level = ndimage.gaussian_filter1d(level, sigma=sr * .075, mode="nearest")
    q = ndimage.maximum_filter1d(rms(x, 15), size=round(sr * .13), mode="nearest")
    gate = ndimage.gaussian_filter1d(np.clip((20 * np.log10(np.maximum(q, 1e-10)) + 61) / 15, 0, 1), sigma=sr * .014, mode="nearest")
    y *= level * gate
    n = min(40, len(y) // 2)
    if n:
        y[:n] *= np.linspace(0, 1, n)
        y[-n:] *= np.linspace(1, 0, n)
    energy = np.sqrt(np.mean(y*y))
    if energy < 1e-7:
        raise RuntimeError("No speech energy after voice cleanup")
    y *= min(8.0, 10 ** (-19 / 20) / energy)
    peak = ndimage.maximum_filter1d(abs(y), size=round(sr * .022), mode="nearest")
    limiter = ndimage.minimum_filter1d(np.minimum(1, .69 / np.maximum(peak, .001)), size=round(sr * .025), mode="nearest")
    y *= ndimage.gaussian_filter1d(limiter, sigma=sr * .005, mode="nearest")
    # The preview was quantized once at this intermediate stage.
    y = np.round(np.clip(y, -.99, .99) * 32768).astype(np.int16).astype(np.float64) / 32768

    # Isolate periodic voiced energy; preserve unvoiced consonants and transitions.
    # Pitch detector uses normalized autocorrelation; vectorized per-window for long articles.
    a = filt(x, "bandpass", [85, 1100])
    # Bounded STFT blocks preserve the exact accepted short-demo path and keep large
    # articles from multiplying memory use across the existing worker pool.
    def isolate_block(y, a):
        f, t, Z = signal.stft(y, sr, nperseg=384, noverlap=320, nfft=1024, boundary="zeros", padded=True)
        N = 480
        padded = np.pad(a, N // 2)
        lags = np.arange(22, 108)
        pitches, confidence = [], []
        for tt in t:
            i = round(tt * sr)
            v = padded[i:i+N]
            if len(v) < N:
                v = np.pad(v, (0, N-len(v)))
            v = v - np.mean(v)
            if np.sqrt(np.mean(v*v)) < .002:
                pitches.append(160.0); confidence.append(0.0); continue
            cumulative = np.r_[0., np.cumsum(v*v)]
            lhs = cumulative[N-lags]
            rhs = cumulative[N] - cumulative[lags]
            corr = np.correlate(v, v, mode="full")[N-1+lags] / (np.sqrt(np.maximum(lhs*rhs, 0)) + 1e-10)
            peaks = signal.find_peaks(corr)[0]
            if not len(peaks):
                pitches.append(160.0); confidence.append(0.0); continue
            top = np.max(corr[peaks])
            choices = peaks[corr[peaks] >= max(.58, top*.91)]
            if not len(choices):
                pitches.append(160.0); confidence.append(0.0); continue
            j = choices[0]
            lag = float(lags[j])
            if 0 < j < len(corr)-1:
                q3 = corr[j-1:j+2]
                denom = q3[0] - 2*q3[1] + q3[2]
                if abs(denom) > 1e-7:
                    lag += .5*(q3[0]-q3[2])/denom
            pitches.append(sr/lag); confidence.append(float(corr[j]))
        pitch = np.asarray(pitches)
        conf = np.asarray(confidence)
        voicing = np.clip((conf-.60)/.32, 0, 1)
        pmed = np.where(voicing > .35, ndimage.median_filter(pitch, size=3), pitch)
        ratio = f[:, None] / pmed[None, :]
        dist = abs(ratio - np.round(ratio)) * pmed[None, :]
        width = 24 + f[:, None] * .013
        harmonic = np.exp(-.5 * (dist/width)**2)
        mask = 1 - voicing[None, :] * (1 - (.16 + .84 * harmonic))
        mask = np.maximum(ndimage.gaussian_filter(mask, sigma=(1.2,.7)), .18)
        _, z = signal.istft(Z * mask, sr, nperseg=384, noverlap=320, nfft=1024, boundary=True)
        return z[:len(y)]
    block = 32 * sr
    context = 4096  # 512 ms, aligned to the 64-sample STFT hop
    if len(y) <= block:
        z = isolate_block(y, a)
    else:
        z = np.empty_like(y)
        for lo in range(0, len(y), block):
            hi = min(len(y), lo+block)
            start = max(0, lo-context)
            end = min(len(y), hi+context)
            part = isolate_block(y[start:end],a[start:end])
            z[lo:hi] = part[lo-start:hi-start]
    protected = ndimage.maximum_filter1d(rms(x, 15), size=800, mode="nearest")
    silent_gate = ndimage.gaussian_filter1d(np.clip((20*np.log10(np.maximum(protected,1e-10))+62)/16,0,1), sigma=80)
    z *= silent_gate
    z *= min(1.25, .75/max(np.max(abs(z)),1e-9))
    z = np.r_[np.zeros(1200), z, np.zeros(1200)]
    z = np.round(np.clip(z,-.999,.999)*32768).astype(np.int16).astype(np.float64)
    z = np.round(z * 10**(-.6/20)).astype("<i2")
    return z.tobytes()


def _phone_bass_cleanup(input_file, output_file):
    """Remove the excess bass measured on actual uploaded article WAVs."""
    import numpy as np
    from scipy import signal, ndimage
    sr=8000
    with wave.open(input_file,"rb") as f:
        if (f.getframerate(),f.getnchannels(),f.getsampwidth()) != (sr,1,2):
            raise RuntimeError("Unexpected phone audio format for bass cleanup")
        x=np.frombuffer(f.readframes(f.getnframes()),dtype="<i2").astype(np.float64)/32768
    if len(x)<800:
        raise RuntimeError("Phone audio too short for bass cleanup")
    def filt(y,kind,hz,order=2):
        return signal.sosfiltfilt(signal.butter(order,hz,btype=kind,fs=sr,output="sos"),y)
    y=filt(x,"highpass",240,3)
    low=filt(y,"lowpass",320)
    mid=filt(y,"lowpass",2200)-low
    high=y-low-mid
    y=low*.25+mid*1.12+high*.97
    energy=np.sqrt(np.mean(y*y))
    if energy<1e-7:
        raise RuntimeError("Silent phone audio after bass cleanup")
    y*=min(2.5,10**(-19.5/20)/energy)
    peak=ndimage.maximum_filter1d(abs(y),size=176,mode="nearest")
    limiter=ndimage.minimum_filter1d(np.minimum(1,.70/np.maximum(peak,.001)),size=200,mode="nearest")
    y*=ndimage.gaussian_filter1d(limiter,sigma=40,mode="nearest")
    n=min(80,len(y)//2)
    if n:
        y[:n]*=np.linspace(0,1,n)
        y[-n:]*=np.linspace(1,0,n)
    y=np.r_[np.zeros(1200),y,np.zeros(1200)]
    result=np.round(np.clip(y,-.99,.99)*32768).astype("<i2")
    with wave.open(output_file,"wb") as f:
        f.setnchannels(1); f.setsampwidth(2); f.setframerate(sr)
        f.writeframes(result.tobytes())


def master_telephony_wav(
    raw_wav_24k,
    output_file,
    pre_filter_chain,
    temp_files,
    target_lufs=TELEPHONY_TARGET_LUFS,
    peak_limit=TELEPHONY_PEAK_LIMIT,
    uid=None,
):
    """Phone-ready local processing: clean source resample, click/noise removal,
    smooth level ride, pitch-selective noise isolation, 150 ms silent start/end.
    Retain existing synthesis and caller interface; do not apply legacy speed/EQ.
    """
    uid = uid or f"{os.getpid()}_{threading.get_ident()}_{uuid.uuid4().hex[:6]}"
    _, has_soxr = _get_ffmpeg_caps()
    down8 = "aresample=8000:resampler=soxr:precision=28" if has_soxr else "aresample=8000"
    clean8 = f"temp_clean8_{uid}.wav"
    preclean = f"temp_preclean8_{uid}.wav"
    temp_files.extend([clean8, preclean])
    subprocess.run(
        ["ffmpeg","-y","-nostdin","-hide_banner","-loglevel","error",
         "-i",raw_wav_24k,"-af",down8,"-ar","8000","-ac","1","-vn","-c:a","pcm_s16le",clean8],
        check=True,stdout=subprocess.DEVNULL,stderr=subprocess.PIPE,timeout=180,
    )
    # Pad only the last 10 ms to preserve all original samples through the denoise filter.
    denoise_ok = True
    try:
        subprocess.run(
            ["ffmpeg","-y","-nostdin","-hide_banner","-loglevel","error",
             "-i",clean8,"-af","apad=pad_dur=0.01,adeclick=w=30:o=85:t=6:b=1,anlmdn=s=0.03:p=0.002:r=0.008:m=11",
             "-ar","8000","-ac","1","-vn","-c:a","pcm_s16le",preclean],
            check=True,stdout=subprocess.DEVNULL,stderr=subprocess.PIPE,timeout=180,
        )
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired):
        denoise_ok = False
        print("  AUDIO NOTICE: local FFmpeg denoiser unavailable; retaining PCM for voice isolation.",flush=True)
    def read_pcm(path):
        with wave.open(path,"rb") as w:
            if (w.getframerate(),w.getnchannels(),w.getsampwidth()) != (8000,1,2):
                raise RuntimeError("Unexpected intermediate phone WAV format")
            values=array("h")
            values.frombytes(w.readframes(w.getnframes()))
        if sys.byteorder != "little":
            values.byteswap()
        return values
    try:
        clean_samples = read_pcm(clean8)
        denoised = read_pcm(preclean) if denoise_ok else array("h", [0]*80) + clean_samples
        pcm = _approved_voice_cleanup(clean_samples,denoised)
    except ImportError:
        # Keep existing uploads alive if deployment omitted the two new local packages.
        # Make the difference visible rather than claiming the approved isolation ran.
        print("  AUDIO NOTICE: install numpy and scipy for approved voice isolation; using safe local FFmpeg cleanup.",flush=True)
        subprocess.run(
            ["ffmpeg","-y","-nostdin","-hide_banner","-loglevel","error","-i",clean8,
             "-af",f"{pre_filter_chain or 'anull'},highpass=f=240:p=2,lowpass=f=3350,equalizer=f=270:t=q:w=0.9:g=-8,acompressor=threshold=0.1:ratio=2:attack=18:release=160:makeup=1.7,volume=4dB,alimiter=limit=0.75:level=0:latency=1,adelay=150:all=1,apad=pad_dur=0.15",
             "-ar","8000","-ac","1","-vn","-c:a","pcm_s16le",output_file],
            check=True,stdout=subprocess.DEVNULL,stderr=subprocess.PIPE,timeout=180,
        )
        return
    isolated = f"temp_isolated_{uid}.wav"
    paced = f"temp_paced_{uid}.wav"
    temp_files.extend([isolated,paced])
    with wave.open(isolated,"wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(8000)
        wf.writeframes(pcm)
    subprocess.run(
        ["ffmpeg","-y","-nostdin","-hide_banner","-loglevel","error",
         "-i",isolated,"-af",pre_filter_chain or "anull","-ar","8000","-ac","1","-vn","-c:a","pcm_s16le",paced],
        check=True,stdout=subprocess.DEVNULL,stderr=subprocess.PIPE,timeout=180,
    )
    _phone_bass_cleanup(paced,output_file)
    print("  AUDIO: approved local voice isolation applied (8 kHz PCM). Bass cleanup and demo cadence applied.",flush=True)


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


def generate_structured_audio(lines, output_file, speed=SPEECH_SPEED, line_meta=None):
    global _EDGE_CONSECUTIVE_FAILURES

    prose = merge_lines_to_prose(lines, line_meta=line_meta)
    if not prose or count_real_words(prose) == 0:
        return False

    prose = _truncate_prose(prose, max_chars=MAX_TTS_CHARS)
    temp_files = []
    uid = f"{os.getpid()}_{threading.get_ident()}_{uuid.uuid4().hex[:6]}"
    has_rubberband, has_soxr = _get_ffmpeg_caps()
    up48 = "aresample=48000:resampler=soxr" if has_soxr else "aresample=48000"

    try:
        engine_label = ""
        combined_pcm = None
        pre_filter = ""

        with _EDGE_STATE_LOCK:
            use_edge = USE_EDGE_TTS and edge_tts is not None and _EDGE_CONSECUTIVE_FAILURES < EDGE_TTS_CIRCUIT_BREAKER_LIMIT

        if use_edge:
            try:
                print(f"  TTS Edge-TTS ({EDGE_TTS_VOICE} {EDGE_TTS_RATE}, {len(prose)} chars)...", flush=True)
                combined_pcm = synthesize_edge_tts_pcm24k(prose, temp_files)
                with _EDGE_STATE_LOCK:
                    _EDGE_CONSECUTIVE_FAILURES = 0
                engine_label = f"edge-tts:{EDGE_TTS_VOICE}"
                pre_filter = _hila_pre_filter(up48)
            except Exception as edge_err:
                with _EDGE_STATE_LOCK:
                    _EDGE_CONSECUTIVE_FAILURES += 1
                    fail_cnt = _EDGE_CONSECUTIVE_FAILURES
                print(
                    f"  Edge-TTS failed ({fail_cnt}/{EDGE_TTS_CIRCUIT_BREAKER_LIMIT}): "
                    f"{type(edge_err).__name__}: {edge_err}. Falling back to gTTS Pro...",
                    flush=True,
                )
                combined_pcm = None

        if combined_pcm is None:
            combined_pcm, n_chunks = synthesize_gtts_pcm24k(prose, temp_files, uid=uid)
            if not combined_pcm:
                return False
            engine_label = f"gTTS-pro({n_chunks}ch,demo-cadence)"
            pre_filter = _gtts_pre_filter(up48, has_rubberband, speed)

        print("  Mastering broadcast-telephony 8kHz WAV...", flush=True)
        ok = _finalize_pcm_to_phone_wav(combined_pcm, output_file, pre_filter, temp_files, uid)
        print(
            f"  Audio ready [{engine_label}]: {len(prose)} chars, {os.path.getsize(output_file)} bytes",
            flush=True,
        )
        return ok
    finally:
        for tf in temp_files:
            if os.path.exists(tf):
                try:
                    os.remove(tf)
                except Exception:
                    pass


def prepare_audio_batch(unique_prose_map, speed=SPEECH_SPEED):
    """Synthesize and master all unique new articles in parallel (gTTS Pro by default,
    or Edge-TTS when USE_EDGE_TTS=True with automatic gTTS fallback).
    Returns dict[key -> (wav_path, engine, err)]."""
    if not unique_prose_map:
        return {}

    has_rubberband, has_soxr = _get_ffmpeg_caps()
    up48 = "aresample=48000:resampler=soxr" if has_soxr else "aresample=48000"

    t0 = time.time()
    use_edge = USE_EDGE_TTS and edge_tts is not None
    edge_results = {}
    if use_edge:
        total_parts = sum(len(split_prose_sentences_for_parallel(txt)) for txt in unique_prose_map.values())
        print(
            f"Batch TTS: synthesizing {len(unique_prose_map)} unique article(s) "
            f"({total_parts} Edge-TTS stream(s), concurrency={EDGE_TTS_CONCURRENCY})...",
            flush=True,
        )
        edge_results = asyncio.run(
            synthesize_edge_batch_async(unique_prose_map, concurrency=EDGE_TTS_CONCURRENCY)
        )
        ok_edge = sum(1 for parts, _ in edge_results.values() if parts)
        print(
            f"Batch Edge-TTS done in {time.time() - t0:.2f}s ({ok_edge}/{len(unique_prose_map)} succeeded)",
            flush=True,
        )
    else:
        print(
            f"Batch TTS: synthesizing {len(unique_prose_map)} unique article(s) "
            f"with gTTS Pro (concurrency={AUDIO_MASTER_WORKERS})...",
            flush=True,
        )

    def _master_one(key, prose):
        temp_files = []
        uid = f"{os.getpid()}_{threading.get_ident()}_{uuid.uuid4().hex[:6]}"
        out_wav = f"temp_batch_{key[:12]}_{uid}.wav"
        try:
            mp3_parts, edge_err = edge_results.get(key, (None, None))
            combined_pcm = None
            pre_filter = ""
            engine_label = ""

            if mp3_parts:
                try:
                    combined_pcm = assemble_edge_parts_pcm24k(mp3_parts)
                    engine_label = f"edge-tts:{EDGE_TTS_VOICE}"
                    pre_filter = _hila_pre_filter(up48)
                except Exception as dec_err:
                    print(
                        f"  Edge-TTS decode warning ({key[:8]}): {dec_err}; falling back to gTTS Pro...",
                        flush=True,
                    )
                    combined_pcm = None
            elif use_edge and edge_err:
                print(
                    f"  Edge-TTS failed ({key[:8]}): {edge_err}. Falling back to gTTS Pro...",
                    flush=True,
                )

            if combined_pcm is None:
                combined_pcm, n_chunks = synthesize_gtts_pcm24k(prose, temp_files, uid=uid)
                if not combined_pcm:
                    raise RuntimeError("Empty gTTS output")
                engine_label = f"gTTS-pro({n_chunks}ch,demo-cadence)"
                pre_filter = _gtts_pre_filter(up48, has_rubberband, speed)

            ok = _finalize_pcm_to_phone_wav(combined_pcm, out_wav, pre_filter, temp_files, uid)
            if not ok:
                raise RuntimeError("Empty audio output")
            return key, (out_wav, engine_label, None)
        except Exception as e:
            if os.path.exists(out_wav):
                try:
                    os.remove(out_wav)
                except Exception:
                    pass
            return key, (None, "", f"{type(e).__name__}: {e}")
        finally:
            for tf in temp_files:
                if os.path.exists(tf):
                    try:
                        os.remove(tf)
                    except Exception:
                        pass

    t_m = time.time()
    workers = max(1, min(AUDIO_MASTER_WORKERS, len(unique_prose_map)))
    final_map = {}
    with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as ex:
        futs = [ex.submit(_master_one, k, txt) for k, txt in unique_prose_map.items()]
        for fut in concurrent.futures.as_completed(futs):
            k, val = fut.result()
            final_map[k] = val

    ok_total = sum(1 for wav_p, _, _ in final_map.values() if wav_p)
    print(
        f"Batch mastering done in {time.time() - t_m:.2f}s | total audio prep {time.time() - t0:.2f}s "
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
                print(f"  WARNING: Move failed for {src} -> {dst}; keeping original file intact.")
        new_slot += 1

    verify_files = get_yemot_dir_files(extension)
    if verify_files is not None and all_moved:
        stragglers = [f"ivr2:{extension}/{name}" for num, name in verify_files if num >= new_slot]
        if stragglers:
            for i in range(0, len(stragglers), 30):
                try:
                    yemot_file_action("delete", stragglers[i:i + 30])
                except Exception as e:
                    print(f"  Straggler delete warning on {extension}: {e}")
            refreshed = get_yemot_dir_files(extension)
            if refreshed is not None:
                verify_files = refreshed

    if verify_files is not None:
        ch_state["next_file_num"] = (verify_files[-1][0] + 1) if verify_files else 0
    else:
        ch_state["next_file_num"] = (numbered[-1][0] + 1) if not all_moved else new_slot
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
        print(f"  Upload error on {extension}/{yemot_filename}: {e}")
        return False


_TELEGRAM_TLS = threading.local()


def _get_telegram_session():
    sess = getattr(_TELEGRAM_TLS, "session", None)
    if sess is None:
        sess = requests.Session()
        sess.headers.update({"User-Agent": "Mozilla/5.0"})
        _TELEGRAM_TLS.session = sess
    return sess


def fetch_telegram_channel_html(channel_name, timeout=15):
    """Fetch a single public Telegram channel HTML page using a thread-local session
    with one polite retry on transient network/5xx/429 errors."""
    sess = _get_telegram_session()
    url = f"https://t.me/s/{channel_name}"
    last_err = None
    for attempt in range(2):
        try:
            res = sess.get(url, timeout=timeout)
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


def plan_channel_posts(channel_name, extension, state_key, state, acronyms_db, prefetched=None):
    """Parse prefetched Telegram HTML and produce an ordered list of skip/upload actions
    without running TTS or Yemot I/O yet so all audio can be synthesized in parallel."""
    ch_state = _ensure_channel_state(state, state_key)
    seen_ids = set(ch_state.setdefault("seen_post_ids", []))
    rolling_fps = list(ch_state.setdefault("recent_fingerprints", []))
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

        soup = BeautifulSoup(html_text, "html.parser")
        wraps = soup.find_all("div", class_="tgme_widget_message_wrap")
        if not wraps:
            return None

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
            return None

        posts.sort(key=lambda x: x[0])
        last_post_id = ch_state.get("last_post_id", 0)
        if last_post_id == 0:
            new_posts = posts[-INITIAL_FETCH:]
        else:
            new_posts = [p for p in posts if p[0] > last_post_id and p[0] not in seen_ids]

        if not new_posts:
            return None

        actions = []
        learned_changed = False
        for post_id, wrap_div, text_div in new_posts:
            if post_id in seen_ids or post_id <= last_post_id:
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

            lines = apply_and_update_ending_learning(lines, ch_state, target_label)
            line_meta = line_meta[:len(lines)]
            learned_changed = True

            if not lines or count_real_words(" ".join(lines)) < 2:
                actions.append(("skip", post_id, None))
                continue

            post_fingerprint = normalize_for_compare(" ".join(lines))
            if is_similar_to_recent(post_fingerprint, rolling_fps):
                actions.append(("skip", post_id, "edited/duplicate content detected"))
                continue

            expanded_lines = [expand_acronyms(ln, acronyms_db) for ln in lines]
            prose = merge_lines_to_prose(expanded_lines, line_meta=line_meta)
            if not prose or count_real_words(prose) == 0:
                actions.append(("skip", post_id, None))
                continue

            prose = _truncate_prose(prose, max_chars=MAX_TTS_CHARS)
            prose_key = hashlib.sha256(prose.encode("utf-8")).hexdigest()[:16]
            rolling_fps.append(post_fingerprint)
            if len(rolling_fps) > 10:
                del rolling_fps[:-10]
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
    recent_fps = ch_state.setdefault("recent_fingerprints", [])
    tts_failures = ch_state.setdefault("tts_failures", {})
    state_changed = bool(plan.get("learned_changed"))

    if actions:
        print(f"Channel {target_label}: {len(actions)} new posts", flush=True)

    for action in actions:
        kind = action[0]
        if kind == "skip":
            _, post_id, reason = action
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
            fails = tts_failures.get(str(post_id), 0) + 1
            tts_failures[str(post_id)] = fails
            print(f"  TTS error on post #{post_id} (attempt {fails}/{MAX_TTS_RETRIES}): {tts_err}", flush=True)
            if fails >= MAX_TTS_RETRIES:
                print(f"  Skipping stuck post #{post_id} after {MAX_TTS_RETRIES} failures.", flush=True)
                ch_state["last_post_id"] = post_id
                seen_ids.add(post_id)
                tts_failures.pop(str(post_id), None)
                state_changed = True
                continue
            else:
                break

        next_num = ch_state.get("next_file_num", 0)
        if next_num >= ROLLOVER_THRESHOLD:
            if not rollover_extension_safely(extension, ch_state):
                break
            next_num = ch_state.get("next_file_num", 0)

        if upload_to_yemot(wav_path, extension, next_num):
            print(
                f"  Uploaded {next_num:03d}.wav (post #{post_id}) [{engine_label}, {len(prose)} chars, "
                f"{os.path.getsize(wav_path)} bytes]",
                flush=True,
            )
            ch_state["next_file_num"] = next_num + 1
            ch_state["last_post_id"] = post_id
            seen_ids.add(post_id)
            recent_fps.append(post_fingerprint)
            if len(recent_fps) > 10:
                del recent_fps[:-10]
            tts_failures.pop(str(post_id), None)
            state_changed = True
        else:
            print(f"  Upload failed for post #{post_id}", flush=True)
            break

    ch_state["seen_post_ids"] = sorted(seen_ids)[-50:]
    return state_changed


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
