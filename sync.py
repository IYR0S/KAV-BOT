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
SPEECH_SPEED = 1.3
MAX_FILES_PER_EXT = 990
KEEP_ON_ROLLOVER = 50
MAX_TTS_CHARS = 2500
MAX_TTS_RETRIES = 3
STATE_FILE = "channels_state.json"
SHABBAT_STATE_FILE = "last_shabbat_run.txt"
ACRONYMS_DB_FILE = "acronyms_db.json"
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
NIQQUD_RE = re.compile(r'[\u0591-\u05C7]')
INLINE_BTN_CLASS_RE = re.compile(r'tgme_widget_message_inline_(?:keyboard|button|row)')
NUMERIC_AUDIO_FILE_RE = re.compile(r'^(\d{3})\.(wav|mp3)$', re.IGNORECASE)

CORE_ACRONYMS = {
    'רה"מ': 'ראש הממשלה',
    'ח"כ': 'חבר כנסת',
    'ח"כים': 'חברי כנסת',
    'ח"כית': 'חברת כנסת',
    'יו"ר': 'יושב ראש',
    'מנכ"ל': 'מנהל כללי',
    'מנכ"לית': 'מנהלת כללית',
    'מזכ"ל': 'מזכיר כללי',
    'סמנכ"ל': 'סגן מנהל כללי',
    'יועמ"ש': 'היועץ המשפטי לממשלה',
    'יועמ"שית': 'היועצת המשפטית לממשלה',
    'בג"ץ': 'בית המשפט הגבוה לצדק',
    'בימ"ש': 'בית משפט',
    'בימ"ש השלום': 'בית משפט השלום',
    'בימ"ש המחוזי': 'בית המשפט המחוזי',
    'עו"ד': 'עורך דין',
    'עוה"ד': 'עורך הדין',
    'רו"ח': 'רואה חשבון',
    'ד"ר': 'דוקטור',
    'פרופ\'': 'פרופסור',
    'מ"מ': 'ממלא מקום',
    'ועדת חו"ב': 'ועדת החוץ והביטחון',
    'חו"ב': 'חוץ וביטחון',
    'הלמ"ס': 'הלשכה המרכזית לסטטיסטיקה',
    'למ"ס': 'הלשכה המרכזית לסטטיסטיקה',
    'צה"ל': 'צבא הגנה לישראל',
    'רמטכ"ל': 'ראש המטה הכללי',
    'הרמטכ"ל': 'הרמטכ"ל',
    'שב"כ': 'שירות הביטחון הכללי',
    'שב"ס': 'שירות בתי הסוהר',
    'מפכ"ל': 'המפקח הכללי של המשטרה',
    'המפכ"ל': 'המפקח הכללי של המשטרה',
    'מג"ב': 'משמר הגבול',
    'אמ"ן': 'אגף המודיעין',
    'אט"ל': 'אגף הטכנולוגיה והלוגיסטיקה',
    'אכ"א': 'אגף כוח האדם',
    'מתפ"ש': 'מתאם פעולות הממשלה בשטחים',
    'פקע"ר': 'פיקוד העורף',
    'חה"א': 'חיל האוויר',
    'חה"י': 'חיל הים',
    'חטמ"ר': 'חטיבה מרחבית',
    'מג"ד': 'מפקד גדוד',
    'מח"ט': 'מפקד חטיבה',
    'מ"פ': 'מפקד פלוגה',
    'מזל"ט': 'מטוס זעיר ללא טייס',
    'כטב"ם': 'כלי טיס בלתי מאויש',
    'כטב"מ': 'כלי טיס בלתי מאויש',
    'כטב"מים': 'כלי טיס בלתי מאוישים',
    'מל"ט': 'מטוס ללא טייס',
    'רק"ם': 'רכב קרבי משוריין',
    'נגמ"ש': 'נושא גייסות משוריין',
    'נגמ"שים': 'נושאי גייסות משוריינים',
    'נ"ט': 'נגד טנקים',
    'נ"מ': 'נגד מטוסים',
    'מטע"ח': 'מטען חבלה',
    'אמל"ח': 'אמצעי לחימה',
    'שב"ח': 'שוהה בלתי חוקי',
    'שב"חים': 'שוהים בלתי חוקיים',
    'מח"ש': 'המחלקה לחקירות שוטרים',
    'להב 433': 'להב ארבע שלוש שלוש',
    'ימ"ר': 'יחידה מרכזית',
    'יס"מ': 'יחידת סיור מיוחדת',
    'ימ"מ': 'יחידה מרכזית מיוחדת',
    'מד"א': 'מגן דוד אדום',
    'כב"ה': 'כבאות והצלה',
    'זק"א': 'זיהוי קורבנות אסון',
    'ארה"ב': 'ארצות הברית',
    'או"ם': 'האומות המאוחדות',
    'אונר"א': 'סוכנות הסעד של האו"ם',
    'נאט"ו': 'ברית נאט"ו',
    'בריה"מ': 'ברית המועצות',
    'אש"ף': 'הארגון לשחרור פלסטין',
    'הרש"פ': 'הרשות הפלסטינית',
    'רש"פ': 'הרשות הפלסטינית',
    'יו"ש': 'יהודה ושומרון',
    'איו"ש': 'אזור יהודה ושומרון',
    'ת"א': 'תל אביב',
    'י-ם': 'ירושלים',
    'ב"ש': 'באר שבע',
    'פ"ת': 'פתח תקווה',
    'ראשל"צ': 'ראשון לציון',
    'ר"ג': 'רמת גן',
    'ב"ב': 'בני ברק',
    'ק"ש': 'קריית שמונה',
    'נתב"ג': 'נמל התעופה בן גוריון',
    'סה"כ': 'סך הכל',
    'ש"ח': 'שקלים חדשים',
    'מע"מ': 'מס ערך מוסף',
    'קופ"ח': 'קופת חולים',
    'בי"ח': 'בית חולים',
    'ביה"ח': 'בית החולים',
    'בי"ס': 'בית ספר',
    'ביה"ס': 'בית הספר',
    'אוני\'': 'אוניברסיטת',
    'גל"צ': 'גלי צה"ל',
    'כאן 11': 'כאן אחת עשרה',
    'ערוץ 12': 'ערוץ שתים עשרה',
    'ערוץ 13': 'ערוץ שלוש עשרה',
    'ערוץ 14': 'ערוץ ארבע עשרה',
    'ע"פ': 'על פי',
    'עפ"י': 'על פי',
    'כ"כ': 'כל כך',
    'בד"כ': 'בדרך כלל',
    'בע"ה': 'בעזרת השם',
    'ב"ה': 'ברוך השם',
    'אי"ה': 'אם ירצה השם',
    'ז"ל': 'זכרונו לברכה',
    'הי"ד': 'השם ייקום דמו',
    'שליט"א': 'שיחיה לאורך ימים טובים אמן',
    'וכו\'': 'וכולי',
    'וכד\'': 'וכדומה',
    'מס\'': 'מספר',
    'רח\'': 'רחוב',
    'עמ\'': 'עמוד',
    'סע\'': 'סעיף',
    'קמ"ש': 'קילומטר לשעה',
    'ק"מ': 'קילומטר',
    'מ"ר': 'מטר רבוע',
    'ס"מ': 'סנטימטר',
    'ק"ג': 'קילוגרם',
    'מ"ג': 'מיליגרם',
    'לפנה"ס': 'לפני הספירה',
    'אחה"צ': 'אחר הצהריים',
    'לפנה"צ': 'לפני הצהריים',
    'מוצ"ש': 'מוצאי שבת',
    'ער"ש': 'ערב שבת',
    'יוה"כ': 'יום הכיפורים',
    'ר"ה': 'ראש השנה',
    'מכבי ת"א': 'מכבי תל אביב',
    'הפועל ת"א': 'הפועל תל אביב',
    'הפועל ב"ש': 'הפועל באר שבע',
    'מכבי פ"ת': 'מכבי פתח תקווה',
    'הפועל פ"ת': 'הפועל פתח תקווה',
    'עירוני ק"ש': 'עירוני קריית שמונה',
    'צ\'מפיונס': 'ליגת האלופות',
    'AI': 'בינה מלאכותית',
    'AGI': 'בינה מלאכותית כללית',
    'GPT': 'ג\'י פי טי',
    'LLM': 'מודל שפה גדול',
    'API': 'איי פי איי',
    'CEO': 'מנכ"ל',
    'CTO': 'סמנכ"ל טכנולוגיות',
    'CFO': 'סמנכ"ל כספים',
    'VP': 'סגן נשיא',
    'VIP': 'אח"מים',
    'NBA': 'אן בי איי',
    'WNBA': 'דבליו אן בי איי',
    'MVP': 'השחקן המצטיין',
    'DPOY': 'שחקן ההגנה של העונה',
    'ROTY': 'רוקי העונה',
    'GM': 'מנהל מקצועי',
    'VAR': 'מערכת הוואר',
    'UEFA': 'אופ"א',
    'FIFA': 'פיפ"א',
    'UCL': 'ליגת האלופות',
    'UEL': 'הליגה האירופית',
    'EPL': 'הפרמייר ליג',
    'NFL': 'אן אף אל',
    'NHL': 'אן אייץ\' אל',
    'MLB': 'אם אל בי',
    'UFC': 'יו אף סי',
    'F1': 'פורמולה אחת',
    'IDF': 'צבא הגנה לישראל',
    'UN': 'האומות המאוחדות',
    'EU': 'האיחוד האירופי',
    'USA': 'ארצות הברית',
    'UK': 'בריטניה',
    'FBI': 'אף בי איי',
    'CIA': 'סי איי איי',
    'DOJ': 'משרד המשפטים האמריקאי',
    'SEC': 'רשות ניירות הערך האמריקאית',
    'FDA': 'מינהל המזון והתרופות האמריקאי',
    'NASA': 'נאס"א',
    'NATO': 'נאט"ו',
    'GDP': 'תוצר מקומי גולמי',
    'IPO': 'הנפקה ראשונית',
    'R&D': 'מחקר ופיתוח',
    'PR': 'יחסי ציבור',
    'PC': 'מחשב אישי',
    'OS': 'מערכת הפעלה',
    'iOS': 'איי או אס',
    'UI': 'ממשק משתמש',
    'UX': 'חוויית משתמש',
    'VR': 'מציאות מדומה',
    'AR': 'מציאות רבודה',
    'EV': 'רכב חשמלי',
    'IT': 'טכנולוגיית מידע',
    'HR': 'משאבי אנוש',
    'DNA': 'די אן איי',
    'RNA': 'אר אן איי',
}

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
SESSION.headers.update({"User-Agent": "TelegramToYemotBot/1.0"})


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


# --- Safe Yemot Directory Inspection & Smart Rollover ---

def get_yemot_numeric_files(extension):
    """
    Fetches actual 3-digit audio files in the Yemot extension via GetIVR2Dir.
    Returns dict {int_num: filename} or None on API/network error.
    """
    token = f"{PHONE_NUMBER}:{PASSWORD}"
    try:
        resp = SESSION.post(
            "https://www.call2all.co.il/ym/api/GetIVR2Dir",
            data={"token": token, "path": f"ivr2:{extension}"},
            timeout=20,
        )
        data = resp.json()
        if data.get("responseStatus") != "OK":
            print(f"  GetIVR2Dir failed for {extension}: {data.get('responseStatus')}")
            return None

        files_map = {}
        for item in data.get("files", []):
            name = (item.get("name") or "").strip()
            m = NUMERIC_AUDIO_FILE_RE.match(name)
            if m:
                num = int(m.group(1))
                # Prefer .wav if both somehow exist
                if num not in files_map or name.lower().endswith(".wav"):
                    files_map[num] = name
        return files_map
    except Exception as e:
        print(f"  GetIVR2Dir exception for {extension}: {e}")
        return None


def batch_delete_yemot_files(extension, filenames):
    """Deletes a list of filenames in fast batches of 50 using what0..what49."""
    if not filenames:
        return
    token = f"{PHONE_NUMBER}:{PASSWORD}"
    for i in range(0, len(filenames), 50):
        chunk = filenames[i:i + 50]
        payload = {"token": token, "action": "delete"}
        for idx, fname in enumerate(chunk):
            payload[f"what{idx}"] = f"ivr2:{extension}/{fname}"
        try:
            SESSION.post(
                "https://www.call2all.co.il/ym/api/FileAction",
                data=payload,
                timeout=30,
            )
        except Exception as e:
            print(f"  Batch delete warning ({extension} chunk {i}): {e}")


def rollover_yemot_extension(extension):
    """
    Safe rollover verified against live Yemot directory:
    1. Checks live files via GetIVR2Dir. If max file < MAX_FILES_PER_EXT - 1 (e.g. after a failed git push),
       skips deletion and simply returns max_num + 1.
    2. Deletes older files, keeping the most recent KEEP_ON_ROLLOVER (50) files.
    3. Moves kept files down to 000..049 using the correct 'what0' parameter.
    4. Re-verifies via GetIVR2Dir and deletes any stray file >= new_idx so nothing blocks new uploads.
    Returns new next_file_num, or None if rollover could not safely run.
    """
    files_map = get_yemot_numeric_files(extension)
    if files_map is None:
        return None

    if not files_map:
        return 0

    max_existing = max(files_map.keys())
    if max_existing < MAX_FILES_PER_EXT - 1:
        synced_next = max_existing + 1
        print(f"  Rollover skipped for {extension}: live max file is {max_existing:03d} (< {MAX_FILES_PER_EXT - 1}). Syncing next_file_num -> {synced_next}.")
        return synced_next

    sorted_items = sorted(files_map.items(), key=lambda x: x[0])
    to_keep = sorted_items[-KEEP_ON_ROLLOVER:]
    to_delete = [fname for _, fname in sorted_items[:-KEEP_ON_ROLLOVER]]

    print(f"  Rolling over {extension}: deleting {len(to_delete)} old files and shifting last {len(to_keep)} files -> 000..")

    # Step 1: Delete old files in batches of 50
    batch_delete_yemot_files(extension, to_delete)

    # Step 2: Move kept files down to 000..049 using 'what0'
    token = f"{PHONE_NUMBER}:{PASSWORD}"
    new_idx = 0
    for old_num, fname in to_keep:
        ext_part = fname.rsplit(".", 1)[-1].lower()
        if old_num == new_idx:
            new_idx += 1
            continue

        src = f"ivr2:{extension}/{fname}"
        dst = f"ivr2:{extension}/{new_idx:03d}.{ext_part}"
        moved = False
        for _ in range(2):
            try:
                resp = SESSION.post(
                    "https://www.call2all.co.il/ym/api/FileAction",
                    data={
                        "token": token,
                        "action": "move",
                        "what0": src,
                        "target": dst,
                    },
                    timeout=20,
                )
                if resp.json().get("responseStatus") == "OK":
                    moved = True
                    break
            except Exception as e:
                print(f"  Move warning ({src} -> {dst}): {e}")
        if moved:
            new_idx += 1

    # Step 3: Verify via GetIVR2Dir that no high-numbered files (>= new_idx) remain to block new messages
    remaining = get_yemot_numeric_files(extension)
    if remaining is not None:
        blockers = [fname for num, fname in remaining.items() if num >= new_idx]
        if blockers:
            print(f"  Cleaning {len(blockers)} leftover high-numbered file(s) in {extension} after rollover...")
            batch_delete_yemot_files(extension, blockers)

    print(f"  Rollover complete for {extension}. Kept {new_idx} recent files; next upload will be {new_idx:03d}.")
    return new_idx


# --- Massive Acronyms Database Builder & Expander ---

SOFIT_MAP = str.maketrans("ךםןףץ", "כמנפצ")
BAD_WIKTIONARY_MARKERS = [
    "ראו גם", "מקור", "נגזרות", "הגייה", "דקדוק", "שם עצם",
    "תואר", "פועל", "מילה נרדפת", "סלנג", "מיושן", "לשון חז", "ארמית"
]


def normalize_quotes(text):
    return text.replace("״", '"').replace("”", '"').replace("“", '"').replace("''", '"').replace("׳", "'")


def parse_wiktionary_acronym_extract(title, extract):
    clean_ext = NIQQUD_RE.sub("", extract or "")
    lines = [l.strip() for l in clean_ext.splitlines() if l.strip()]
    if not lines:
        return ""

    candidate = ""
    for line in lines[1:6]:
        m = re.search(r'(?:ראשי תיבות של|קיצור של)[:\s]+([^\n.()]+)', line)
        if m:
            candidate = m.group(1).strip(" -–—:.,;\"'")
            break
        m_num = re.match(r'^1\.\s*([^\n.()]+)', line)
        if m_num:
            candidate = m_num.group(1).strip(" -–—:.,;\"'")
            break

    if not candidate:
        return ""

    candidate = re.split(r'[;/]', candidate)[0].strip(" -–—:.,;\"'")

    if any(bad in candidate for bad in BAD_WIKTIONARY_MARKERS):
        return ""

    words = candidate.split()
    if not (2 <= len(words) <= 6):
        return ""
    if not all(re.fullmatch(r'[\u0590-\u05FF\-]+', w) for w in words):
        return ""

    acro_letters = re.sub(r'[^\u0590-\u05FF]', '', title).translate(SOFIT_MAP)
    word_initials = "".join(w[0] for w in words if w).translate(SOFIT_MAP)
    if not acro_letters or not word_initials:
        return ""
    if acro_letters[0] != word_initials[0]:
        return ""

    return candidate


def build_or_load_acronyms_db():
    db = {}
    wiktionary_done = False

    if os.path.exists(ACRONYMS_DB_FILE):
        try:
            with open(ACRONYMS_DB_FILE, "r", encoding="utf-8") as f:
                saved = json.load(f)
                db = saved.get("entries", {})
                wiktionary_done = saved.get("wiktionary_complete", False)
        except Exception:
            db = {}

    if not wiktionary_done:
        print("Building massive Hebrew acronyms database from Hebrew Wiktionary...")
        start_time = time.time()
        api_url = "https://he.wiktionary.org/w/api.php"
        titles = []
        cmcontinue = None

        try:
            while True:
                params = {
                    "action": "query",
                    "list": "categorymembers",
                    "cmtitle": "קטגוריה:ראשי_תיבות",
                    "cmnamespace": 0,
                    "cmlimit": 500,
                    "format": "json",
                }
                if cmcontinue:
                    params["cmcontinue"] = cmcontinue
                r = SESSION.get(api_url, params=params, timeout=15)
                data = r.json()
                for item in data.get("query", {}).get("categorymembers", []):
                    t = normalize_quotes(item.get("title", "").strip())
                    if ('"' in t or "'" in t) and 2 <= len(t) <= 12:
                        titles.append(t)
                cmcontinue = data.get("continue", {}).get("cmcontinue")
                if not cmcontinue or len(titles) >= 5000:
                    break

            print(f"  Found {len(titles)} acronym entries in Wiktionary. Fetching definitions...")
            completed_all = True
            for i in range(0, len(titles), 20):
                if time.time() - start_time > 35:
                    completed_all = False
                    print("  Time budget reached for this run; saving partial database.")
                    break

                batch = titles[i:i + 20]
                if all(t in db for t in batch):
                    continue

                params = {
                    "action": "query",
                    "prop": "extracts",
                    "exintro": 1,
                    "explaintext": 1,
                    "exlimit": 20,
                    "titles": "|".join(batch),
                    "format": "json",
                }
                r = SESSION.get(api_url, params=params, timeout=15)
                pages = r.json().get("query", {}).get("pages", {})
                for page in pages.values():
                    t = normalize_quotes(page.get("title", "").strip())
                    ext = page.get("extract", "")
                    parsed = parse_wiktionary_acronym_extract(t, ext)
                    if parsed and t not in db:
                        db[t] = parsed

            wiktionary_done = completed_all
        except Exception as e:
            print(f"  Wiktionary fetch interrupted ({e}), continuing with available entries.")

    for k, v in CORE_ACRONYMS.items():
        db[normalize_quotes(k)] = v

    try:
        with open(ACRONYMS_DB_FILE, "w", encoding="utf-8") as f:
            json.dump(
                {"wiktionary_complete": wiktionary_done, "count": len(db), "entries": db},
                f,
                indent=2,
                ensure_ascii=False,
            )
    except Exception as e:
        print(f"  Could not save {ACRONYMS_DB_FILE}: {e}")

    print(f"Loaded {len(db)} total acronyms into memory.")
    return db


HEBREW_PREFIXES = (
    "וש", "ול", "וב", "ומ", "וכ", "שה", "לה", "בה", "כה", "מה",
    "ו", "ה", "ב", "ל", "כ", "מ", "ש"
)


def combine_hebrew_prefix(prefix, expansion):
    if prefix.endswith("ה") and expansion.startswith("ה"):
        return prefix + expansion[1:]
    if prefix in ("ב", "כ", "ל", "וב", "וכ", "ול") and expansion.startswith("ה"):
        return prefix + expansion[1:]
    return prefix + expansion


def expand_acronyms(text, acronyms_db):
    if not text or not acronyms_db:
        return text

    text = normalize_quotes(text)

    multi_word_keys = [k for k in acronyms_db if " " in k]
    for mw in sorted(multi_word_keys, key=len, reverse=True):
        if mw in text:
            text = text.replace(mw, acronyms_db[mw])

    tokens = text.split(" ")
    expanded_tokens = []

    for tok in tokens:
        m = re.match(r'^([(\[{"\']*)([\u0590-\u05FFa-zA-Z0-9"\'&\-]+)([)\]}.,!?:;"\']*)$', tok)
        if not m:
            expanded_tokens.append(tok)
            continue

        lead, core, trail = m.groups()
        if trail.startswith("'") and (core + "'") in acronyms_db:
            core = core + "'"
            trail = trail[1:]

        replacement = None

        if core in acronyms_db:
            replacement = acronyms_db[core]
        elif core.upper() in acronyms_db:
            replacement = acronyms_db[core.upper()]
        else:
            for pref in HEBREW_PREFIXES:
                if core.startswith(pref) and len(core) - len(pref) >= 2:
                    stem = core[len(pref):]
                    if stem in acronyms_db:
                        replacement = combine_hebrew_prefix(pref, acronyms_db[stem])
                        break
                    elif stem.upper() in acronyms_db:
                        replacement = combine_hebrew_prefix(pref, acronyms_db[stem.upper()])
                        break

        if replacement:
            expanded_tokens.append(f"{lead}{replacement}{trail}")
        else:
            expanded_tokens.append(tok)

    return " ".join(expanded_tokens)


# --- Content Filtering & Cleanup ---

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
    normalized = normalize_quotes(normalized)
    normalized = re.sub(r'\s+', ' ', normalized).strip()

    all_hrefs = " ".join((a.get("href") or "") for a in text_div.find_all("a"))
    combined_for_contact = f"{normalized} {all_hrefs}"

    for phrase in DEFINITE_AD_PHRASES:
        if phrase in normalized:
            return True, f"definite phrase '{phrase}'"

    if DEFINITE_AD_HASHTAGS_RE.search(normalized):
        return True, "ad hashtag"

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
        line = re.sub(r'[^\u0590-\u05FFa-zA-Z0-9\s.,!?\'"():\-–—%|@#&]', ' ', line)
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


def generate_fast_audio(text, output_file, speed=SPEECH_SPEED):
    # Safe truncation for very long posts so gTTS never chokes
    if len(text) > MAX_TTS_CHARS:
        cut = text[:MAX_TTS_CHARS].rsplit(" ", 1)[0]
        text = cut if cut else text[:MAX_TTS_CHARS]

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


def sync_channel(channel_name, extension, state, acronyms_db):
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
            if has_inline_button(message_el):
                print(f"  Skipping post #{post_id} (inline Telegram button detected).")
                last_post_id = post_id
                ch_state["last_post_id"] = last_post_id
                save_state(state)
                continue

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

            spoken_text = expand_acronyms(post_text, acronyms_db)

            local_file = f"temp_{channel_name}_{post_id}.mp3"
            if not generate_fast_audio(spoken_text, local_file, SPEECH_SPEED):
                if ch_state.get("tts_fail_post_id") == post_id:
                    fail_count = ch_state.get("tts_fail_count", 0) + 1
                else:
                    fail_count = 1
                ch_state["tts_fail_post_id"] = post_id
                ch_state["tts_fail_count"] = fail_count

                if fail_count >= MAX_TTS_RETRIES:
                    print(f"  Post #{post_id} failed TTS {fail_count} times; skipping permanently so channel won't stall.")
                    last_post_id = post_id
                    ch_state["last_post_id"] = last_post_id
                    ch_state.pop("tts_fail_post_id", None)
                    ch_state.pop("tts_fail_count", None)
                    save_state(state)
                    continue
                else:
                    print(f"  TTS failed for post #{post_id} (attempt {fail_count}/{MAX_TTS_RETRIES}), retrying next run.")
                    save_state(state)
                    break

            # Safe rollover verified against live Yemot directory when approaching 990 files
            if next_file_num >= MAX_FILES_PER_EXT:
                rolled_next = rollover_yemot_extension(extension)
                if rolled_next is None:
                    print(f"  Rollover deferred for {extension} due to API error; retrying next run.")
                    if os.path.exists(local_file):
                        os.remove(local_file)
                    break
                next_file_num = rolled_next
                ch_state["next_file_num"] = next_file_num
                save_state(state)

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
                if ch_state.get("tts_fail_post_id") == post_id:
                    ch_state.pop("tts_fail_post_id", None)
                    ch_state.pop("tts_fail_count", None)
                save_state(state)
            else:
                print(f"  Upload failed for post #{post_id}, stopping channel sync to retry later.")
                break

    except Exception as e:
        print(f"Error syncing {channel_name}: {e}")


def main():
    if should_skip_for_shabbat():
        return

    acronyms_db = build_or_load_acronyms_db()
    state = load_state()
    for channel, ext in CHANNELS.items():
        sync_channel(channel, ext, state, acronyms_db)
    save_state(state)


if __name__ == "__main__":
    main()
