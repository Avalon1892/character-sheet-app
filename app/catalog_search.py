"""Shared matching for catalogs, sheet navigation, and small in-place filters."""
from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
import re
import unicodedata

SEARCH_MODES = ("name", "description", "both")
ALIASES = {
    "hp": ("hit points", "health", "temporary hp"),
    "ac": ("armor class", "armour class", "touch ac", "flat footed"),
    "bab": ("base attack bonus",), "cmb": ("combat maneuver bonus",),
    "cmd": ("combat maneuver defense",), "sp": ("spell points",),
    "cl": ("caster level",), "mf": ("martial focus",),
    "pet": ("familiar", "animal companion"),
    "money": ("currency", "gold", "wealth", "coins"),
    "speed": ("movement",), "backpack": ("inventory", "equipment", "container", "bag of holding"),
    "healing": ("cure", "life sphere", "heal"),
    "str": ("strength",), "dex": ("dexterity",), "con": ("constitution",),
    "int": ("intelligence",), "wis": ("wisdom",), "cha": ("charisma",),
    "armor": ("armour",), "defense": ("defence",),
}
FIELDS = {"price": "price_gp", "cr": "cr_value", "sphere": "sphere", "action": "casting_time",
          "focus": "focus_usage", "level": "level", "cost": "costs", "school": "school",
          "type": "type", "category": "category", "source": "source_group"}
_WORD = re.compile(r"[^\W_]+|\+\d+", re.UNICODE)
_PART = re.compile(r'(?:[^\s"]|"[^"]*")+')
_RANGE = re.compile(r"(<=|>=|<|>|=)?(\d+(?:\.\d+)?)(?:-(\d+(?:\.\d+)?))?$")


def normalize(value):
    text = str(value or "").casefold().replace("’", "").replace("'", "")
    if not text.isascii():
        text = unicodedata.normalize("NFKD", text)
        text = "".join(c for c in text if not unicodedata.combining(c))
    return " ".join(_WORD.findall(text))


def _one_edit(a, b):
    """One insertion, deletion, substitution, or neighboring transposition."""
    if abs(len(a)-len(b)) > 1:
        return False
    if len(a) > len(b):
        a,b = b,a
    for i, (x,y) in enumerate(zip(a,b)):
        if x != y:
            if len(a) < len(b):
                return a[i:] == b[i+1:]
            return a[i+1:] == b[i+1:] or (a[i:i+2] == b[i:i+2][::-1] and a[i+2:] == b[i+2:])
    return True


@lru_cache(maxsize=512)
def alternatives(term):
    return tuple(word for alias, values in ALIASES.items() if term in (alias, *values)
                 for word in (alias, *values) if word != term)


def _contains(text, term):
    if term.startswith("+") or term.isdigit() or term in ALIASES and len(term) <= 3:
        return (" "+term+" ") in (" "+text+" ")
    return term in text


def _field_match(value, wanted):
    if isinstance(value, (tuple, list, set)):
        return any(_field_match(v, wanted) for v in value)
    if value is None or value == "":
        return False
    match = _RANGE.fullmatch(wanted)
    if match:
        try:
            number = float(value)
        except (ValueError, TypeError):
            return False
        op, low, high = match.groups()
        low = float(low)
        if high:
            return low <= number <= float(high)
        return {"<": number < low, "<=": number <= low, ">": number > low,
                ">=": number >= low}.get(op, number == low)
    return bool(normalize(wanted)) and normalize(wanted) in normalize(value)


@dataclass(frozen=True, slots=True)
class Query:
    phrase: str
    terms: tuple
    excluded: tuple
    filters: tuple

    def accepts(self, record, field=None):
        for key, wanted, negative in self.filters:
            value = field(record, key) if field else record.get(FIELDS[key], record.get(key))
            if _field_match(value, wanted) == negative:
                return False
        return True

    def score(self, name, description="", category="", *, fuzzy=True, search_category=True):
        if self.excluded and any(_contains(name+" "+category, word) or _contains(description, word)
                                 for word in self.excluded):
            return None
        if not self.terms:
            return 0
        if name == self.phrase or name == self.phrase+" sphere":
            return 0
        if name.startswith(self.phrase) and not self.phrase[-1].isdigit() and self.phrase not in ALIASES:
            return 1
        if name and (" "+self.phrase+" ") in (" "+name+" "):
            return 2
        rank = 3
        for term in self.terms:
            if _contains(name, term):
                continue
            if any(_contains(name, v) for v in alternatives(term)):
                rank = max(rank, 4)
            elif search_category and _contains(category, term):
                rank = max(rank, 5)
            elif term in description and _contains(description,term):
                rank = max(rank, 6)
            elif fuzzy and len(term) >= 5 and term.isalpha() and any(
                    _one_edit(term,w) for w in name.split()):
                rank = 7
            else:
                return None
        return rank


@lru_cache(maxsize=256)
def parse_query(text):
    words, excluded, filters = [], [], []
    for part in _PART.findall(text.strip().casefold()):
        negative = part.startswith("-") and len(part)>1
        part = part[int(negative):].replace('"', "")
        key, sep, value = part.partition(":")
        if sep and key in FIELDS and value:
            filters.append((key,value,negative))
        elif term := normalize(part):
            (excluded if negative else words).extend(term.split())
    terms = [w for w in words if w not in ("of","the","a","an","and","to")] or words
    return Query(" ".join(words),tuple(terms),tuple(excluded),tuple(filters))


def matches(query, *values, **fields):
    """Lightweight adapter for short, live lists. No saved record is changed."""
    if not query:
        return True
    q = parse_query(query)
    return q.accepts(fields) and q.score(normalize(" ".join(map(str, values)))) is not None


def catalog_field(record, key):
    """Resolve structured filters lazily; use the sheet's existing projections."""
    value = record.get(FIELDS[key], record.get(key))
    if value is not None:
        return value
    if key == "category":
        return record.get("categories")
    if key in ("action","cost","focus") and record.get("description"):
        if "adapter" in record:
            return None
        if "target" in record and not record.get("family_key"):
            return None
        return _derived(key, record.get("description",""), record.get("family_key",""),
                        (record.get("automation") or {}).get("focus_usage",""),
                        str(record.get("category")).endswith("Base Sphere"))


@lru_cache(maxsize=16384)
def _derived(key, text, family, focus, base):
    if key == "action":
        from app.spell_rules import _action_display
        return _action_display("",text)
    if key == "cost" and family == "magic":
        from app.spell_rules import sphere_spell_point_costs
        return sphere_spell_point_costs(text,base)
    if key == "focus" and family != "magic":
        from app.martial_book import martial_focus_usage
        return martial_focus_usage(text,explicit=focus)


@dataclass(frozen=True, slots=True)
class CatalogSearchDocument:
    record: dict
    name: str
    description: str
    category: str


@dataclass(frozen=True, slots=True)
class CatalogSearchResult:
    records: tuple[dict, ...]
    total: int
    limited: bool

class CatalogSearchIndex:
    """Precompute display text once; rank before applying result limits."""

    def __init__(self, records, *, name_field="name", description_fields=("description",)):
        self.documents = tuple(
            CatalogSearchDocument(record, normalize(record.get(name_field, "")),
                " ".join(str(record.get(f, "")) for f in description_fields).casefold(),
                normalize(" ".join(str(record.get(k, "")) for k in ("category","categories","sphere","family"))))
            for record in records
        )

    def search(self, query, mode="name", *, predicate=None, sort_key=None, limit=250,
               field=None, alternatives=(), prioritize_sort=False):
        if mode not in SEARCH_MODES:
            mode = "name"
        queries = tuple(map(parse_query, alternatives or (query,)))
        hits = []
        total = 0
        for doc in self.documents:
            record = doc.record
            if predicate and not predicate(record):
                continue
            best = None
            for q in queries:
                if q.filters and not q.accepts(record, field or catalog_field):
                    continue
                rank = q.score(doc.name if mode != "description" else "",
                               doc.description if mode != "name" else "",
                               doc.category, search_category=mode == "both")
                if rank is not None and (best is None or rank < best):
                    best = rank
            if best is not None:
                total += 1
                hits.append((best, record))
        if sort_key:
            hits.sort(key=lambda hit: (sort_key(hit[1]),hit[0]) if prioritize_sort
                      else (hit[0],sort_key(hit[1])))
        elif query:
            hits.sort(key=lambda hit: hit[0])
        return CatalogSearchResult(tuple(record for _,record in hits[:limit]), total, total > limit)
