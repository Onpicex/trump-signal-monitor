from __future__ import annotations

import re
from dataclasses import dataclass

from bs4 import BeautifulSoup


SPEAKER_RE = re.compile(
    r"^(?P<speaker>The President|President Trump|President Donald J\. Trump|Q|Audience members?|Participants?|Reporter|The Vice President|Vice President [^.]+)\.\s*(?P<body>.*)",
    re.IGNORECASE,
)
METADATA_MARKER_RE = re.compile(
    r"(?i)\b(?:N\s*O\s*T\s*E|NOTE)\s*:|\b(?:Categories|Locations|Names|Subjects|DCPD Number)\s*:"
)


@dataclass
class Segment:
    speaker: str
    text: str
    index: int


def html_to_segments(html: str) -> list[Segment]:
    soup = BeautifulSoup(html, "html.parser")
    for tag in soup(["script", "style", "nav", "footer", "header"]):
        tag.decompose()
    paragraphs = []
    for node in soup.find_all(["p", "li"]):
        text = re.sub(r"\s+", " ", node.get_text(" ", strip=True)).strip()
        if text:
            paragraphs.append(text)
    return paragraphs_to_segments(paragraphs)


def text_to_segments(text: str) -> list[Segment]:
    parts = [part.strip() for part in re.split(r"(?<=[.!?])\s+(?=(?:The President|President Trump|Q|Audience|Reporter)\.)", text) if part.strip()]
    if len(parts) <= 1:
        parts = [line.strip() for line in text.splitlines() if line.strip()]
    return paragraphs_to_segments(parts)


def paragraphs_to_segments(paragraphs: list[str]) -> list[Segment]:
    segments: list[Segment] = []
    current_speaker: str | None = None
    current_parts: list[str] = []
    index = 0

    def flush() -> None:
        nonlocal index, current_speaker, current_parts
        if current_speaker and current_parts:
            text = " ".join(current_parts).strip()
            if text:
                segments.append(Segment(current_speaker, text, index))
                index += 1
        current_parts = []

    for paragraph in paragraphs:
        match = SPEAKER_RE.match(paragraph)
        if match:
            flush()
            current_speaker = normalize_speaker(match.group("speaker"))
            body = strip_metadata_tail(match.group("body").strip())
            current_parts = [body] if body else []
            continue
        if current_speaker and has_metadata_marker(paragraph):
            trimmed = strip_metadata_tail(paragraph)
            if trimmed:
                current_parts.append(trimmed)
            flush()
            current_speaker = None
            continue
        if current_speaker and is_section_heading(paragraph):
            flush()
            current_speaker = None
            continue
        if current_speaker:
            current_parts.append(strip_metadata_tail(paragraph))

    flush()
    return segments


def normalize_speaker(speaker: str) -> str:
    speaker = speaker.strip()
    if re.search(r"president", speaker, re.IGNORECASE):
        return "The President"
    if speaker.upper() == "Q":
        return "Q"
    return speaker


def is_section_heading(text: str) -> bool:
    cleaned = text.strip()
    if not cleaned:
        return False
    if cleaned.startswith("The President's "):
        return True
    if len(cleaned) > 120:
        return False
    if cleaned.endswith((".", "?", "!", ":", ";", ",")):
        return False
    words = cleaned.split()
    if len(words) > 12:
        return False
    title_like = sum(1 for word in words if word[:1].isupper() or word.isupper())
    return bool(words) and title_like / len(words) >= 0.6


def has_metadata_marker(text: str) -> bool:
    return bool(METADATA_MARKER_RE.search(text))


def strip_metadata_tail(text: str) -> str:
    match = METADATA_MARKER_RE.search(text)
    if not match:
        return text.strip()
    return text[: match.start()].strip()
