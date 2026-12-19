"""One place for every alias table. ASSUMPTION: branch codes and header words below are
my best guess for SVNIT-style notices; extend them when real notices show new spellings."""
import unicodedata


def nfc(s: str) -> str:
    return unicodedata.normalize("NFC", s)


# ---- months (English, Hindi, Gujarati) -------------------------------------------------
_MONTHS_RAW = {
    1: ["january", "jan", "जनवरी", "જાન્યુઆરી"],
    2: ["february", "feb", "फरवरी", "फ़रवरी", "ફેબ્રુઆરી"],
    3: ["march", "mar", "मार्च", "માર્ચ"],
    4: ["april", "apr", "अप्रैल", "એપ્રિલ"],
    5: ["may", "मई", "મે"],
    6: ["june", "jun", "जून", "જૂન"],
    7: ["july", "jul", "जुलाई", "જુલાઈ"],
    8: ["august", "aug", "अगस्त", "ઓગસ્ટ"],
    9: ["september", "sept", "sep", "सितंबर", "सितम्बर", "સપ્ટેમ્બર"],
    10: ["october", "oct", "अक्टूबर", "ઓક્ટોબર"],
    11: ["november", "nov", "नवंबर", "नवम्बर", "નવેમ્બર"],
    12: ["december", "dec", "दिसंबर", "दिसम्बर", "ડિસેમ્બર"],
}
MONTHS = {nfc(n.lower()): m for m, names in _MONTHS_RAW.items() for n in names}

# ---- weekdays ----------------------------------------------------------------------------
_WEEKDAYS_RAW = {
    "MON": ["monday", "mon", "सोमवार", "સોમવાર"],
    "TUE": ["tuesday", "tue", "tues", "मंगलवार", "મંગળવાર"],
    "WED": ["wednesday", "wed", "बुधवार", "બુધવાર"],
    "THU": ["thursday", "thu", "thur", "thurs", "गुरुवार", "बृहस्पतिवार", "ગુરુવાર"],
    "FRI": ["friday", "fri", "शुक्रवार", "શુક્રવાર"],
    "SAT": ["saturday", "sat", "शनिवार", "શનિવાર"],
    "SUN": ["sunday", "sun", "रविवार", "રવિવાર"],
}
WEEKDAYS = {nfc(n.lower()): k for k, names in _WEEKDAYS_RAW.items() for n in names}
WEEKDAY_INDEX = {"MON": 0, "TUE": 1, "WED": 2, "THU": 3, "FRI": 4, "SAT": 5, "SUN": 6}

# ---- table header words -> canonical column --------------------------------------------
HEADER_WORDS = {
    "course_code": ["course code", "subject code", "code", "कोर्स कोड", "विषय कोड", "कोड",
                    "કોર્સ કોડ", "વિષય કોડ", "કોડ"],
    "course_name": ["course name", "course title", "subject name", "subject", "course", "title",
                    "कोर्स का नाम", "विषय का नाम", "विषय", "કોર્સનું નામ", "વિષયનું નામ", "વિષય"],
    "date": ["date of exam", "exam date", "date", "दिनांक", "तारीख", "तिथि", "તારીખ", "તા."],
    "day": ["day", "वार", "दिन", "વાર", "દિવસ"],
    "time": ["time", "timing", "समय", "સમય"],
    "start": ["start time", "start", "from", "प्रारंभ", "શરૂ"],
    "end": ["end time", "end", "to", "समाप्ति", "પૂર્ણ"],
    "venue": ["venue", "room", "hall", "location", "स्थान", "कक्ष", "सभागृह", "સ્થળ", "ખંડ", "રૂમ"],
    "branch": ["branch", "programme", "program", "department", "शाखा", "विभाग", "શાખા", "વિભાગ"],
}

# ---- programmes ------------------------------------------------------------------------
PROGRAMMES = [
    ("BTECH", r"b\s*\.?\s*tech|b\.?\s*e\b|बी\s*\.?\s*टेक|બી\s*\.?\s*ટેક"),
    ("MTECH", r"m\s*\.?\s*tech|एम\s*\.?\s*टेक|એમ\s*\.?\s*ટેક"),
    ("MSC", r"m\s*\.?\s*sc|एम\s*\.?\s*एससी|एम\s*\.?\s*एस\s*सी|એમ\s*\.?\s*એસસી"),
    ("MBA", r"\bm\s*\.?\s*b\s*\.?\s*a\b|एम\s*\.?\s*बी\s*\.?\s*ए|એમ\s*\.?\s*બી\s*\.?\s*એ"),
    ("PHD", r"ph\s*\.?\s*d|पी\s*\.?\s*एच\s*\.?\s*डी|પી\s*\.?\s*એચ\s*\.?\s*ડી"),
]

# ---- branches: canonical code -> aliases (lower-case) ----------------------------------
BRANCHES = {
    "CSE": ["cse", "cs", "co", "computer", "computer engineering", "computer science"],
    "ECE": ["ece", "ec", "electronics", "electronics & communication",
            "electronics and communication", "electronics & communication engineering"],
    "EEE": ["ee", "eee", "electrical", "electrical engineering"],
    "ME": ["me", "mech", "mechanical", "mechanical engineering"],
    "CE": ["ce", "cv", "civil", "civil engineering"],
    "CHE": ["che", "ch", "chemical", "chemical engineering"],
    "AM": ["am", "applied mechanics"],
    "MATH": ["math", "maths", "mathematics"],
    "PHY": ["phy", "physics"],
    "CHEM": ["chem", "chemistry"],
}
BRANCH_LOOKUP = {a: k for k, al in BRANCHES.items() for a in al}
ALL_BRANCH_WORDS = ["all branches", "all branch", "all", "common", "सभी शाखाएं", "सभी शाखा", "બધી શાખા"]

# ---- activities ------------------------------------------------------------------------
ACTIVITY_CUES = [
    ("MAKEUP", ["make-up", "makeup", "make up"]),
    ("SUPPLEMENTARY", ["supplementary", "backlog", "reexam", "re-exam"]),
    ("MID_SEM", ["mid semester", "mid-semester", "mid sem", "mid-sem", "midsem"]),
    ("END_SEM", ["end semester", "end-semester", "end sem", "end-sem", "endsem", "odd semester",
                 "even semester", "semester examination", "examination timetable", "exam timetable",
                 "परीक्षा समय", "પરીક્ષા"]),
    ("VIVA", ["viva", "practical exam"]),
    ("DEADLINE", ["last date", "deadline", "registration", "fee payment"]),
]
