"""Read-only presentation of imported feat and trait text, independent of automation."""
from __future__ import annotations

import html
import re

from app.reference_rules import FEAT_REFERENCE_PREREQUISITES, FEAT_REFERENCE_TEXT
from app.text_cleanup import repair_mojibake


_LABELS = re.compile(
    r"^(Prerequisites?|Requirement|Benefits?|Normal|Special|Goal|Completion|Cost|Note|Example|Table|Wiki Note|On your sheet|"
    r"Author's Note|Adaptation note|Suggested Characters|Breakthrough|Summary|"
    r"[^:\n]{1,60} \((?:Ex|Su|Sp)\)|\d+–\d+):\s*(.*)$", re.I
)
_INLINE = re.compile(r"(?<!\S)(Prerequisites?|Benefits?|Normal|Special|Goal|Completion)\s*:\s*")
_SOURCE = re.compile(r"^Source (.+? pg\. \d+)\s+")
_CITATION = re.compile(r"(?<=[a-z])(APG|UCA?|ACG|ARG|OA|UI|UM|ISWG|TG|ISM|B[23]|ISG)\b")


def clean_text(value):
    text = repair_mojibake(str(value or ""))
    # Some exported pages mixed correctly encoded Unicode with broken footnotes.
    text = text.replace("\xc3\x97", "×").replace("\xc3\xa9", "é").replace("\xe2\x80 ", " ")
    text = text.replace("déjÃ vu", "déjà vu").replace("\xa0", " ")
    text = re.sub(r"[ \t]+([,.;:])", r"\1", text)
    return _CITATION.sub(r" [\1]", text).strip()


def display_name(name):
    return re.sub(r"(?:\xe2\x8a\xa4|⊤)+$", "", clean_text(name)).strip()


def _trait_paragraphs(text):
    # The original print column wraps often split a single sentence over five lines.
    text = re.sub(r"\s+", " ", text)
    text = text.replace("d%Effect ", "\nTable: d% · Effect\n")
    text = re.sub(r"\s*(\b\d+–\d+)(?=[A-Z])", r"\n\1: ", text)
    text = re.sub(r" (?=[A-Z][a-z]+ [A-Z][a-z]+ Package Source )", "\n", text)
    text = re.sub(r" (?=Suggested Characters:|Nethys Note:)", "\n", text)
    text = re.sub(r"(?<=[.!?]) (?=[A-Z][a-z]+(?: [A-Z][a-z]+){0,3}: )", "\n", text)
    return re.sub(
        r"(?<=[.!?]) (?=(?:You (?:gain|receive|get|take|can use|may use|can choose)|"
        r"Once per (?:day|week)|Choose one of|Select one of|As a result,)\b)", "\n", text
    )


def _rules_text(markup):
    """Recover line and cell boundaries in the bundled item creation references."""
    text = re.sub(r"<br\s*/?>|</(?:p|tr|li)>", "\n", markup, flags=re.I)
    text = re.sub(r"</t[hd]>\s*<t[hd][^>]*>", "  |  ", text, flags=re.I)
    return html.unescape(re.sub(r"<[^>]*>", "", text))


def _paragraphs(body):
    """Keep table rows intact while breaking up long blocks of prose."""
    for line in body.splitlines():
        if len(line) < 520 or "  |  " in line or re.match(r"^\d+–\d+:", line):
            yield line
            continue
        paragraph = ""
        for sentence in re.split(r"(?<=[.!?]) (?=[A-Z][a-z])", line):
            if len(paragraph) >= 300 and not paragraph.endswith(("ft.", "pg.", "e.g.", "i.e.")):
                yield paragraph
                paragraph = ""
            paragraph = f"{paragraph} {sentence}".strip()
        yield paragraph


def prepare_entry(entry, *, trait=False):
    """Decorate a catalog copy after its sheet effects have been resolved."""
    raw = entry["description"]
    key = entry["key"]
    entry["name"] = display_name(entry["name"])
    body = clean_text(_rules_text(entry["rules_html"]) if entry.get("rules_html") else raw)
    requirement = clean_text(entry.get("requirement"))
    prerequisite = " ".join(clean_text(entry.get("prerequisites")).split())
    book = clean_text(entry.get("source_book"))
    if trait and entry["source_group"] == "Pathfinder":
        body = re.sub(r"\s+", " ", body)
        prefix = f"Requirement(s) {requirement} "
        if requirement and body.startswith(prefix):
            body = body[len(prefix):]
        else:
            body = body.replace("Requirement(s) ", "Requirement: ", 1)
        body = _trait_paragraphs(body)
    else:
        body = body.partition("\nSpheres of Power by Drop Dead Studios\n")[0]
        if key == "spheres:protokinesis-feats-and-class-features":
            # The imported class feature table swallowed the following feats and archetypes.
            cells = body.partition("\nAggressive Mind Limb (combat, Protokinesis)")[0].splitlines()
            body = "\n".join(f"{a}: {b}" for a, b in zip(cells[::2], cells[1::2]))
            prerequisite = ""
        if match := _SOURCE.match(body):
            book, body = match[1], body[match.end():]
        body = _INLINE.sub(r"\n\1: ", body)
        lines = []
        for line in body.splitlines():
            line = line.strip()
            if line.startswith("Source: "):
                book = line[8:]
            elif line.startswith(("Prerequisite: ", "Prerequisites: ")):
                rule = line.partition(": ")[2]
                if key == "spheres:forge-construct":
                    rule, _, rest = rule.partition(". This feat ")
                    if rest:
                        lines.append("Benefit: This feat " + rest)
                prerequisite = rule or prerequisite
            elif line:
                lines.append(line)
        body = "\n".join(lines)
    if entry.get("full_rules") is False:
        if prerequisite == "See text":
            prerequisite = FEAT_REFERENCE_PREREQUISITES.get(key, prerequisite)
        body = FEAT_REFERENCE_TEXT.get(key, " ".join(body.split()))
        if body and body[-1] not in ".!?…":
            body += "."
    entry["description"] = "\n".join(_paragraphs(body.strip())) or clean_text(raw)
    entry["source_book"] = book
    entry["prerequisites"] = prerequisite
    if requirement:
        entry["requirement"] = requirement
    if raw != entry["description"]:
        entry["original_description"] = raw
    return entry


def saved_entry(record):
    """Use updated text for unchanged imports, never in place of a player's notes."""
    from app.content import feat_entry, trait_entry
    from app.models import Trait

    lookup = trait_entry if isinstance(record, Trait) else feat_entry
    entry = lookup(record.catalog_key) if record.catalog_key else None
    notes = record.notes
    if not entry:
        return {"description": notes, "prerequisites": record.prerequisites}
    if notes and notes not in (entry["description"], entry.get("original_description")):
        return {**entry, "description": notes, "full_rules": None,
                "prerequisites": record.prerequisites or entry["prerequisites"]}
    return entry


def rule_lines(entry):
    for label, value in requirements(entry):
        yield f"{label}: {value}"
    prefix = "Summary: " if entry.get("full_rules") is False else ""
    yield from (prefix + entry["description"]).splitlines()


def mentions_in_prerequisites(entries, selected):
    """Literal mentions, not an eligibility check: alternatives can also qualify."""
    name = selected["name"].rstrip("* ").casefold().replace("’", "'")
    pattern = re.compile(r"(?<![\w-])" + re.escape(name) + r"(?![\w-])")
    return frozenset(
        e["key"] for e in entries if e["key"] != selected["key"]
        and pattern.search(e.get("prerequisites", "").casefold().replace("’", "'"))
    )


def rules_html(text):
    """Render only known headings, with all catalog/user text escaped."""
    paragraphs = []
    for line in text.splitlines():
        if not line.strip():
            continue
        if match := _LABELS.match(line):
            content = f"<b>{html.escape(match[1])}:</b> {html.escape(match[2])}"
            if match[1] in ("Requirement", "Prerequisites"):
                content = "<a name='requirements'></a>" + content
        elif len(line) < 44 and not line.endswith((".", "!", "?")):
            content = f"<b>{html.escape(line)}</b>"
        else:
            content = html.escape(line)
        paragraphs.append(f"<p style='margin: 3px 0 7px 0'>{content}</p>")
    return "".join(paragraphs)


def entry_html(entry):
    body = ("Summary: " if entry.get("full_rules") is False else "") + entry["description"]
    return rules_html(body) + rules_html("\n".join(f"{k}: {v}" for k, v in requirements(entry)))


def requirements(entry):
    return tuple((label, entry[field]) for label, field in (
        ("Requirement", "requirement"), ("Prerequisites", "prerequisites")
    ) if entry.get(field))
