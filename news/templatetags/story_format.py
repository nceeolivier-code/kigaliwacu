"""Formatting for article bodies: paragraphs plus safe, clickable links.

Editors write a link as [link text](https://example.com). A bare web address
(https://... or www....) also becomes a link. Everything else is escaped, so
HTML typed into a story is shown as text, never run.
"""
import re

from django import template
from django.utils.html import escape
from django.utils.safestring import mark_safe

register = template.Library()

# [text](url) or a bare address. Only http, https and mailto are allowed.
LINK_RE = re.compile(
    r"\[(?P<text>[^\[\]\n]+)\]\((?P<url>(?:https?://|mailto:|www\.)[^\s()<>]+)\)"
    r"|(?P<bare>(?:https?://|www\.)[^\s<>]+)",
    re.IGNORECASE,
)
TRAILING_PUNCTUATION = ".,;:!?'\")]"


DOUBLED_SCHEME_RE = re.compile(r"^(https?://)+(?=https?://)", re.IGNORECASE)


def _anchor(url, text):
    # Fix a common typo: "https://https://site" becomes "https://site".
    url = DOUBLED_SCHEME_RE.sub("", url)
    href = url if not url.lower().startswith("www.") else f"https://{url}"
    attrs = ""
    if not href.lower().startswith("mailto:"):
        attrs = ' target="_blank" rel="noopener nofollow"'
    return f'<a href="{escape(href)}"{attrs}>{escape(text)}</a>'


def _linkify(text):
    out, pos = [], 0
    for m in LINK_RE.finditer(text):
        out.append(escape(text[pos : m.start()]))
        if m.group("bare"):
            url = m.group("bare")
            tail = ""
            while url and url[-1] in TRAILING_PUNCTUATION:
                tail = url[-1] + tail
                url = url[:-1]
            out.append(_anchor(url, url) + escape(tail))
        else:
            out.append(_anchor(m.group("url"), m.group("text")))
        pos = m.end()
    out.append(escape(text[pos:]))
    return "".join(out)


@register.filter
def story_body(value):
    """Like |linebreaks, but turns links into clickable <a> tags."""
    text = str(value or "").replace("\r\n", "\n").replace("\r", "\n")
    paragraphs = [p for p in re.split(r"\n{2,}", text.strip()) if p.strip()]
    html = "\n\n".join(
        "<p>" + _linkify(p).replace("\n", "<br>") + "</p>" for p in paragraphs
    )
    return mark_safe(html)
