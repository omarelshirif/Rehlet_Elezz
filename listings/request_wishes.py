"""What a customer wrote in a request's note about rooms, living rooms and bathrooms.

DealApp sends no such fields, only the note, so the counts are read from it when they are
written plainly ("4 غرف", "غرفتين وصالة"). Anything unclear is left for the staff to fill in.
"""
import re

from .matcher import norm_text

NUMBER_WORDS = {
    "ثلاث": 3, "ثلاثه": 3, "اربع": 4, "اربعه": 4, "خمس": 5, "خمسه": 5,
    "ست": 6, "سته": 6, "سبع": 7, "سبعه": 7, "ثمان": 8, "ثمانيه": 8,
}
COUNT = r"(\d{1,2}|" + "|".join(sorted(NUMBER_WORDS, key=len, reverse=True)) + r")\s*"
# (field, counted plural, the dual form, a single one written so it can't be a maid's or driver's room)
WISHES = (
    ("min_rooms", r"غرف(?!ه|ت)", r"غرفتين", r"غرفه\s+(?:نوم|و\s*صال)"),
    ("min_livings", r"صالات", r"صالتين", r"صاله"),
    ("min_bathrooms", r"(?:دورات\s+مياه|حمامات)", r"(?:دورتين\s+مياه|حمامين)", r"(?:دوره\s+مياه|حمام(?!ات|ين))"),
)
MOST = 15


def _number(text):
    digits = "".join(str(int(char)) if char.isdecimal() else char for char in text)
    return int(digits) if digits.isdigit() else NUMBER_WORDS.get(text)


def wishes_from_note(note):
    """{"min_rooms": 4, ...} with only what the note says plainly."""
    text = norm_text(note)
    found = {}
    for field, plural, dual, single in WISHES:
        counted = re.search(COUNT + plural, text)
        if counted:
            value = _number(counted.group(1))
        elif re.search(dual, text):
            value = 2
        elif re.search(single, text):
            value = 1
        else:
            continue
        if value and 1 <= value <= MOST:
            found[field] = value
    return found
