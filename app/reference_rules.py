"""Shared, read-only rules reference for Codex and character Details.

New reference families belong in the versioned JSON catalog; presentation and
runtime calculations never scrape web pages or reinterpret rules prose.
"""
from functools import lru_cache
from html import escape
import json
import re
from app.catalog_versions import active_catalog_root, BUNDLED_CATALOG_ROOT

# Reference text only, for catalog records with abbreviated descriptions.
FEAT_REFERENCE_PREREQUISITES = {
    "aon:client": (
        "Own a business able to supply a Keleshite house with bulk goods of one kind worth at least "
        "10 gp, or donate a rare, unique item chosen by the patron each month."
    ),
    "aon:colleague": (
        "Level 4+, Client for a year or more, all house contacts made and kept helpful, "
        "and a valuable, unique gift to the house (which can be a service)."
    ),
    "aon:partner": (
        "Level 9+, Colleague for at least three years, and a service that changed a house member’s life."
    ),
    "aon:enemy-cult": (
        "Encounter a cult opposed to you on an alignment axis or threatening your beliefs or way of life. "
        "Alternatively: Angelic Encounter, False Witness, The Omen or Terrible Secret background."
    ),
    "aon:ghost-guide": (
        "Encounter a haunt or ghost, or have the Bones, Died, Raised Among the Dead or The Dead One background."
    ),
    "aon:protector-of-the-people": (
        "Your persecuted community needs substantial protection, or you have the Raiders, Righting a Wrong, "
        "The War or The Way Things Work background."
    ),
    "aon:twisted-love": (
        "A challenging evil foe mistakes you for a lost love reborn, or a former lover turned evil wants "
        "you back. The unwanted relationship conflicts with your alignment or long-term goals."
    ),
}

# https://aonprd.com/FeatDisplay.aspx?ItemName=Combat%20Reflexes
FEAT_REFERENCE_TEXT = {
    # Qadira, Jewel of the East: merchant house benefits.
    "aon:client": (
        "Each month choose 500 gp, one guard for a day, or an emissary who improves an influential "
        "person’s attitude from indifferent to friendly or from friendly to helpful."
    ),
    "aon:colleague": (
        "Each month choose 1,000 gp, four guards for a day, an emissary as for Client, or legal counsel "
        "and bail. On promotion, receive a custom magic item worth up to 4,500 gp."
    ),
    "aon:partner": (
        "The house offers adoption and Keleshite citizenship. Receive 1,000 gp monthly, Colleague’s "
        "noncash benefits and a custom magic item worth up to 12,000 gp on promotion. Borrow up to "
        "50,000 gp per year interest-free, repayable within a year."
    ),
    # Story feat summaries. The linked Archives of Nethys entry has the full rules.
    "aon:child-of-two-worlds": (
        "Benefit: Aquatic characters gain a 10 ft. land speed. Others gain +4 racial to Swim, "
        "which does not stack with the swim speed bonus.\n"
        "Goal: Live among your other parent’s people and earn acceptance through real bonds and rites of passage.\n"
        "Completion: Breathe in air and water. As a swift action, switch between fins (swim 40 ft.) and feet (land 30 ft.)."
    ),
    "aon:city-locked": (
        "Benefit: +1 to Bluff, Diplomacy and Sense Motive when dealing with local residents.\n"
        "Goal: Resolve the obligation keeping you in town so you can leave honorably.\n"
        "Completion: +1 to Will saves and to skill and ability checks based on Dexterity or Intelligence."
    ),
    "aon:embrace-of-the-dark-fey": (
        "Benefit: +2 to Intimidate (+4 at 10 ranks) and a +2 circumstance bonus to confirm critical hits.\n"
        "Goal: Demoralize enough creatures using Intimidate.\n"
        "Completion: Damaging attacks inflict 1 bleed on enemies still shaken by your demoralization. This bleed does not stack with itself."
    ),
    "aon:fascinated-by-the-mundane": (
        "Benefit: +2 to Charisma checks and Charisma-based skills except Diplomacy.\n"
        "Goal: Save against five different emotion spells or attempts to fascinate you.\n"
        "Completion: Include Diplomacy in the bonus. You may increase morale bonuses you receive by 1."
    ),
    "aon:combat-reflexes": (
        "Normally you get one attack of opportunity per round and cannot make one "
        "while flat-footed. Combat Reflexes adds your Dexterity bonus to that "
        "per-round allowance and lets you take these attacks while flat-footed. "
        "A rogue's Opportunist ability remains limited to once each round."
    ),
}

@lru_cache(maxsize=1)
def reference_catalog():
    path = active_catalog_root() / "reference_rules.json"
    if not path.exists():
        path = BUNDLED_CATALOG_ROOT / "reference_rules.json"
    document = json.loads(path.read_text(encoding="utf-8"))
    gizmos = active_catalog_root() / 'gizmo_rules.json'
    if not gizmos.exists():
        gizmos = BUNDLED_CATALOG_ROOT / 'gizmo_rules.json'
    document['gizmos'] = json.loads(gizmos.read_text(encoding='utf-8'))['entries']
    from app.item_creation_rules import item_creation_catalog
    document['crafting'] = item_creation_catalog()['entries']
    return document


REFERENCE_FAMILIES = (
    ('skills', 'Skills', 'skill'),
    ('prodigy', 'Prodigy Sequence Reference', 'sequence-reference'),
    ('gizmos', 'Gizmos & Tinker Rules', 'gizmo-reference'),
    ('crafting', 'Item Creation Rules', 'crafting-reference'),
)

def skill_reference(key):
    key = str(key).split("__", 1)[0]
    if key.startswith("knowledge_"):
        key = "knowledge"
    return next((e for e in reference_catalog()["skills"] if e["key"] == key), None)

def normalized(value):
    return re.sub(r"[^a-z0-9]", "", value.casefold())

def sequence_reference(name, sphere=""):
    return next((e for e in reference_catalog()["prodigy"]
                 if normalized(e["name"]) == normalized(name)
                 and normalized(e["sphere"]) == normalized(sphere)), None)

def reference_html(entry, *, title="", summary="", show_heading=True, link_color=""):
    if not entry:
        return "<p>No imported reference available.</p>"
    body = entry["html"]
    if body.lstrip().startswith("<li>") and body.rstrip().endswith("</li>"):
        body = body.replace("<li>", "<p>", 1).rsplit("</li>", 1)[0] + "</p>"
    if "kind" in entry:
        # Separate threshold clauses without summarizing or changing any words.
        body = re.sub(r"(?<=[.!?])\s+(?=(?:As a \d+ link finisher|If the sequence))", "</p><p>", body)
    # Skill titles already exist in the imported source; use the specialization
    # label in their place while retaining the original ability/restrictions.
    if title and "<h1" in body:
        body = re.sub(r"<h1[^>]*>.*?</h1>", "", body, count=1, flags=re.S)
    heading = f"<h2>{escape(title or entry['name'])}</h2>" if show_heading and (title or "<h1" not in body) else ""
    optional = ""
    if "Unchained" in body or "Occult" in body:
        optional = ("<p><b>Optional rules:</b> Skill unlocks require an ability such as "
                    "Signature Skill or rogue’s edge. Occult uses require their stated "
                    "access conditions. Ranks alone do not grant these options.</p>")
        match = re.search(r"<h[234][^>]*>.*?(?:Unchained|Occult).*?</h[234]>", body, flags=re.S)
        if match:
            body = body[:match.start()] + optional + body[match.start():]
            optional = ""
    rendered = (heading + summary + "<hr>" + body + optional
                + f"<hr><p><a href='{escape(entry['source_url'], quote=True)}'>Complete rules source</a></p>")
    if link_color:
        rendered = rendered.replace("<a ", f'<a style="color:{escape(link_color, quote=True)}" ')
    return '<div style="font-size:11pt">' + rendered + '</div>'

def reference_index_html(family):
    _, title, prefix = next(row for row in REFERENCE_FAMILIES if row[0] == family)
    entries = sorted(reference_catalog()[family], key=lambda e: (e.get("sphere", ""), e["name"]))
    groups = {}
    for entry in entries:
        groups.setdefault(entry.get("sphere") or ("Skills" if family == "skills" else "Universal"), []).append(entry)
    extra = ''
    if family == 'crafting':
        from app.catalogs import DEFAULT_CATALOG
        from app.item_creation_rules import item_creation_catalog
        keys = {e['key'] for e in item_creation_catalog()['feats']}
        feats = [e for e in DEFAULT_CATALOG.feat_entries() if e['key'] in keys or 'Item Creation' in e.get('categories', ())]
        extra = '<p><a href="codex:skill:craft">Craft skill: mundane crafting, repairs, and salvage</a></p><h2>Item Creation Feats</h2><ul>' + ''.join(
            f"<li><a href='codex:feature:feat:{escape(e['key'], quote=True)}'>{escape(e['name'])}</a> · {escape(e['source_group'])}</li>" for e in feats) + '</ul>'
    return f"<h1>{escape(title)}</h1>" + extra + "".join(
        f"<h2>{escape(group)}</h2><ul>" + "".join(
            f"<li><a href='codex:{prefix}:{e['key']}'>{escape(e['name'])}</a>"
            + (f" · {escape(e['kind'])}" if "kind" in e else "") + "</li>" for e in entries
        ) + "</ul>" for group, entries in groups.items())

def reference_search_records():
    return tuple({"name": e["name"], "category": title + (" · " + e.get('sphere', '') if family != 'skills' else ''),
                  "description": e["description"], "source_url": e["source_url"],
                  "target": prefix + ':' + e["key"]}
                 for family, title, prefix in REFERENCE_FAMILIES for e in reference_catalog()[family])
