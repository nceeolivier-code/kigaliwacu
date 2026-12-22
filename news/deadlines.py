"""Read application deadlines written in story titles and summaries."""
import re
from datetime import date

MONTHS = {
    name: number
    for number, name in enumerate(
        ("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"), start=1
    )
}
MONTH = r"(?P<month>jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?"
DAY = r"(?P<day>\d{1,2})(?:st|nd|rd|th)?"
YEAR = r"(?P<year>20\d{2})"
DEADLINE_RES = [
    re.compile(rf"deadline\W{{0,5}}(?:is\s+)?{DAY}\s+{MONTH},?\s+{YEAR}", re.IGNORECASE),
    re.compile(rf"deadline\W{{0,5}}(?:is\s+)?{MONTH}\s+{DAY},?\s+{YEAR}", re.IGNORECASE),
]


def find_deadline(*texts):
    """Return the date in "Deadline: 31 December 2026" or "Deadline Dec 24, 2026", or None."""
    for text in texts:
        for pattern in DEADLINE_RES:
            match = pattern.search(text or "")
            if match:
                try:
                    return date(int(match["year"]), MONTHS[match["month"].lower()], int(match["day"]))
                except ValueError:  # e.g. 31 February
                    continue
    return None
