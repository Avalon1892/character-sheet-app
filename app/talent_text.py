"""Read-only talent presentation. Catalog descriptions also drive calculations;
never replace their content on a character or in a rules service.
"""
from functools import lru_cache
from html import escape
import re

from app.feat_trait_text import clean_text, _paragraphs
from app.sphere_reference_notes import ASSOCIATED, RESTORE, introduction, supplement


# The source import stores one table cell per line. Dimensions include headers;
# never consume the prose following a table as if it were another row.
_TABLES = {
    "Atavism Heritages": (3, 14), "Practitioner Unarmed Damage": (4, 7),
    "Settlement Size Modifiers": (3, 9), "Miscellaneous Modifiers": (2, 13),
    "Cohort": (8, 22), "Merchant Equivalent Settlement Size": (3, 8),
    "Elemental Infuser": (2, 3), "Lifter Type": (4, 5), "Translator Fluency": (4, 5),
    "Portable Wall": (4, 5), "Power Plants": (7, 7), "Advanced Lifter Type": (4, 5),
    "Prosthetic Natural Weapons": (4, 6), "Turrets": (7, 8), "Distant Teleport": (5, 5),
    "Size and Reach": (3, 7), "Whirlwind Trait Sizes": (2, 7), "Transformation Materials": (2, 5),
    "Imperfect Recreation Alignment": (2, 10), "Alchemical Creation": (10, 5),
    "Rare Materials": (2, 5), "Gaseous Generation": (2, 5),
    "Familiarity (Spirit)": (2, 5), "Connection (Spirit)": (2, 4), "Time Deceased": (2, 5),
    "Piecemeal Undead": (2, 5), "Conflagrant Cluster Variant Dice": (3, 18),
    "Astore’s Erratic Blast": (2, 7), "Divine Identity": (3, 6),
    "Familiarity (Scrying)": (2, 5), "Connection (Scrying)": (2, 4),
    "Divine Treasure values and auras": (3, 5), "Animate Object": (5, 11),
    "Lighten Object": (8, 9), "Spectral Enhancement": (3, 11), "Enemy CR": (2, 6),
    "The Wheel": (2, 5), "Enmity": (2, 5), "Perfect (word)": (2, 7),
    "Phantom Mind Illusion Realism": (2, 7), "Overwhelming Sensations": (2, 6),
    "Prismatic Radiance": (3, 9), "Zoetic Geomancy": (3, 8), "Sandstone": (5, 8),
    "Age Categories": (2, 7), "Structure": (3, 8), "Mishap": (5, 6),
    "Improvised Weapon Damage": (3, 7),
}


def _table(title, lines):
    width, length = _TABLES[title]
    cells = lines[:width * length]
    original_size = len(cells)
    # Expand merged cells from the original HTML. Keep the consumed count
    # separate from the reconstructed row length.
    if title == "Cohort" and cells[9:10] == ["+1"]:
        for n in range(3):
            cells.insert(9 + 8*n, str(n + 1))
    elif title == "Size and Reach" and cells[11:12] == ["Medium"]:
        for pos in (11, 14, 17, 20):
            cells.insert(pos, cells[pos-1])
    elif title == "Mishap" and cells[27:28] == ["81–92"]:
        cells.insert(27, "—")
    elif title == "Portable Wall" and cells[6:7] == ["Fence"]:
        cells[6:6] = ["Yes", "Yes"]
        cells.insert(11, "No")
    elif title == "Prosthetic Natural Weapons" and cells[21:22] == ["1d4"]:
        cells.insert(21, "Wing")
    elif title == "Lighten Object" and cells[11:12] == ["-"]:
        cells = cells[:8]
        for i, level in enumerate(("1", "3", "5", "8", "11", "15", "20", "25")):
            cells.extend([level] + (["Float"]*i + ["Weightless", "1/2 weight"] + ["-"]*7)[:7])
    used = width*length - (len(cells) - original_size)
    if len(cells) < width*length:
        return 0, []
    rows = [tuple(cells[i:i+width]) for i in range(0, width*length, width)]
    if title == "Practitioner Unarmed Damage":
        rows[0] = ("Talents", "Small", "Medium", "Large")
    if title == "Cohort":
        rows[0] = ("Diplomacy", "HD", "BAB", "Feats", "Good", "Poor", "Talents", "Special")
    if title == "Alchemical Creation":
        rows = [rows[0][:2]] + [row[i:i+2] for i in range(0, width, 2) for row in rows[1:]]
    return used, rows


def _clean(text):
    text = re.split(r"(?m)^(?:Spheres of (?:Might|Power) by Drop Dead Studios|[^\n]+ Sphere Class Options)$",
                    text, maxsplit=1)[0]
    text = re.sub(r"(?<=\.) (?=Associated (?:Movement Mode|Skill|Feats?):)", "\n", text)
    return clean_text(text)


def _blocks(text, sphere, name, prerequisite, base, choice, granted):
    if text.strip() == "See its entry above." and name.startswith("Hookshot"):
        from app.content import martial_entry
        source = martial_entry("tech:accessory-talent:hookshot-accessory-gadget")
        if source:
            text = source["description"]
    lines = [line.strip() for line in _clean(text).splitlines() if line.strip()]
    if name.startswith("Table: ") and not text.startswith("Table: "):
        lines.insert(0, name)
    if base:
        from app.sphere_rules import base_sphere_choice_options, base_sphere_choice_label
        for kind in ("martial", "magic"):
            options = base_sphere_choice_options(sphere, kind)
            if options:
                label = base_sphere_choice_label(sphere, kind)
                if sphere in ("Equipment", "Tech"):
                    label = "Starting talent"
                if sphere == "Alchemy":
                    options = ("Formulae (select a formula)", "Poison")
                value = choice or (" · ".join(options) if len(options) <= 8 else f"Choose from {len(options)} options")
                yield f"{label}: {value}"
                break
        yield from introduction(sphere, text)
    sources = []
    first_line = lines[0] if lines else ""
    while lines:
        line = lines.pop(0)
        if line == "Associated Feat:" and sphere in ASSOCIATED:
            line += " " + ASSOCIATED[sphere]
        if line.startswith("Prerequisites Illusion sphere"):
            line = line.replace("Prerequisites ", "Prerequisites: ", 1)
        if prerequisite and line.startswith(("Prerequisite:", "Prerequisites:")) and line.partition(":")[2].strip() == clean_text(prerequisite):
            continue
        if not base and line.startswith("Source: ") and (not lines or line == first_line):
            sources.append(line)
            continue
        if base or granted:
            if (line == name and base) or re.fullmatch(r"(?:In addition, )?[Aa]ll practitioners of the .* sphere gain the following abilit(?:y|ies):", line):
                continue
            if sphere == "Life":
                line = RESTORE.get(line, line)
            if sphere == "Conjuration" and line.startswith("Size ") and "; Speed " in line:
                for stat in line.split("; "):
                    label, _, value = stat.partition(" ")
                    yield f"{label}: {value}" if value else label
                continue
        title = line.removeprefix("Table: ")
        if line.startswith("Table: ") and title in _TABLES:
            yield title
            used, rows = _table(title, lines)
            del lines[:used]
            yield from rows
            continue
        if line == "Improvised Weapon Size" and sphere == "Barroom":
            used, rows = _table("Improvised Weapon Damage", [line, *lines])
            if rows:
                del lines[:used-1]
                yield from rows
                continue
        yield from _paragraphs(line)
        if base or granted:
            yield from supplement(sphere, line)
    yield from dict.fromkeys(sources)


_LABEL = re.compile(r"^([A-Z][^:;.!?]{0,56}): (.+)$")
_HEADING = re.compile(r"^[A-Z][\w ’'&(),/\[\]–-]{0,69}$")
_BULLET = re.compile(r"^A hostile creature\b")
_SECTION = re.compile(r"\b(?:[Tt]alents? Types?|Packages|Features|Archetypes|Clarifications)$")


@lru_cache(maxsize=4096)
def blocks(text, sphere="", name="", prerequisite="", base=False, choice="", granted=False):
    return tuple(_blocks(text, sphere, name, prerequisite, base, choice, granted))


def entry_blocks(entry, choice=""):
    return blocks(entry.get("description", ""), entry.get("sphere", ""), entry.get("name", ""),
                  entry.get("prerequisites", ""), entry.get("category") == "Base Sphere", choice)


def heading(line):
    return isinstance(line, str) and not _BULLET.match(line) and (_HEADING.fullmatch(line) or line in _TABLES)


def plain_lines(parts):
    for line in parts:
        if isinstance(line, tuple):
            yield "  |  ".join(line)
        elif _BULLET.match(line):
            yield "• " + line
        else:
            yield line


def catalog_text(entry):
    return "\n".join(plain_lines(entry_blocks(entry)))


def record_blocks(record):
    sphere = getattr(record, "sphere", "") or getattr(record, "school_or_sphere", "")
    base = record.catalog_category == "Base Sphere" and record.name == f"{sphere} Sphere"
    text = record.notes or ""
    if base and text:
        # A custom note isn't a catalog page. Do not inject extra rules into it.
        from app.content import martial_sphere, magic_sphere
        source = martial_sphere(sphere) or magic_sphere(sphere)
        base = bool(source and source["description"] == text)
    if not base and not getattr(record, "catalog_key", "") and record.catalog_category not in ("Sphere Ability", "Base Ability"):
        return tuple(text.splitlines())
    return blocks(text, sphere, record.name, record.prerequisites, base, record.choice,
                  record.catalog_category == "Sphere Ability")


def _html_table(rows):
    # Split wide tables into related groups with the same leading key.
    for start in range(1, len(rows[0]), 4):
        yield "<table width='98%' cellpadding='4' cellspacing='1' border='1' style='border-collapse:collapse'>"
        for index, row in enumerate(rows):
            tag = "td" if index else "th"
            cells = (row[0], *row[start:start+4])
            yield "<tr>" + "".join(f"<{tag}>{escape(s)}</{tag}>" for s in cells) + "</tr>"
        yield "</table>"


def talent_html(parts, choice="", *, anchors=False):
    """Render headings, stat labels and tables using the reader's theme."""
    out = []
    table = []
    for index, line in enumerate((*parts, "")):
        if isinstance(line, tuple):
            table.append(line)
            continue
        if table:
            out.extend(_html_table(table))
            table.clear()
        if not line:
            continue
        if heading(line):
            anchor = f"<a name='section-{index}'></a>" if anchors else ""
            selected = choice and line.split(" Package")[0] == choice.split(" — ")[0]
            text = escape(line) + ("  ·  Selected" if selected else "")
            if _SECTION.search(line):
                out.append("<hr>")
            out.append(f"<p style='margin:10px 0 3px 0;font-size:12pt'><b>{anchor}{text}</b></p>")
        else:
            if match := _LABEL.match(line):
                text = f"<b>{escape(match[1])}:</b> {escape(match[2])}"
            else:
                text = ("• " if _BULLET.match(line) else "") + escape(line)
            out.append(f"<p style='margin:3px 0 7px 0'>{text}</p>")
    return "".join(out)


def talent_entry_html(entry, choice="", *, title=False, requirements=True):
    head = f"<h2>{escape(entry['name'])}</h2>" if title else ""
    if requirements and entry.get("prerequisites"):
        head += f"<p><b>Prerequisites:</b> {escape(clean_text(entry['prerequisites']))}</p>"
    return head + talent_html(entry_blocks(entry, choice), choice)
