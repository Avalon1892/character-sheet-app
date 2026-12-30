"""Print-first A4 character reference, independent of widget geometry."""
from PySide6.QtCore import QIODevice, QSaveFile, QPointF, Qt
from PySide6.QtGui import QPen, QPolygonF, QPainterPath
from app.martial_book import focus_markers, FOCUS_MAINTAIN, FOCUS_EXPEND, FOCUS_NONE, FOCUS_REGAIN
from PySide6.QtGui import QColor, QFont, QPageSize, QPainter, QPdfWriter, QTextDocumentFragment
from app.content import feat_entry, trait_entry, magic_entry, martial_entry, magic_entries, martial_entries
from app.reference_rules import sequence_reference
from app.feat_trait_text import display_name, rule_lines, saved_entry
from app.talent_text import blocks, heading, plain_lines

from PySide6.QtCore import QBuffer
from dataclasses import replace
from app.models import ABILITIES
from app.skill_specializations import base_skill_key
from app.rules import effect_class_skills
from app.reference_rules import skill_reference
from app.flexible_talent_rules import project_flexible_magic_record, project_flexible_martial_record
from app.spell_rules import spell_record_presentation, sphere_effect_range
from app.sphere_rules import granted_sphere_abilities
from app.content import magic_spheres, martial_spheres
from app.item_containers import ordered_inventory_items
from app.item_effects import effective_item_state
from app.item_enchantments import item_price_breakdown
from app.rules import total_bab, prodigy_level
from app.text_cleanup import repair_mojibake
from app.drawback_rules import sphere_package_access
from app.exploitant_rules import (
    exploitant_level, moldable_talent_capacity, moldable_talent_kinds,
)
from app.prodigy_content import SPHERE_IMBUES, sphere_imbues
from app.services.character_calculations import CharacterCalculationService
from app.services.sheet_presentation import build_character_sheet_snapshot
from app.ui.export_options import RULE_SECTIONS, choose_rules, moldable_slots

INK, TEAL, PAPER, GOLD = "#172f38", "#14665f", "#eff4f1", "#ebba75"
SPHERE_COLORS = {"Martial": ("#964421", "#fcf0e5"), "Magic": ("#285882", "#ebf3fb")}


def drawback_summary(record, lookup):
    from textwrap import shorten
    brief = {
        "life:drawback:slow-recovery": "Cure only works through Revitalize.",
        "warp:drawback:limited-warp": "Both origin and destination must meet your chosen condition.",
        "warp:drawback:personal-warp": "Teleport only yourself. No talents targeting others.",
    }
    entry = (lookup(record.catalog_key) if record.catalog_key else None) or {}
    raw = entry.get("description") or record.notes or "See sphere rules."
    text = next((line for line in plain_lines(blocks(raw)) if not line.startswith("Source: ")), raw)
    summary = brief.get(record.catalog_key) or shorten(text.split(". ")[0], width=105, placeholder="…")
    if record.choice and record.choice.casefold() not in summary.casefold():
        return f"{summary} ({record.choice})"
    return summary


def sphere_groups(s):
    for kind, records in (("Martial", s.martial_talents),
                          ("Magic", (a for a in s.spells if a.system == "Sphere"))):
        groups = {}
        for a in records:
            sphere = (a.sphere if kind == "Martial" else a.school_or_sphere).strip() or "Other"
            groups.setdefault(sphere, []).append(a)
        for sphere in sorted(groups, key=str.casefold):
            def order(a):
                base = a.catalog_category == "Base Sphere" or a.name.casefold() == (sphere+" Sphere").casefold()
                return not base, a.name.casefold()
            yield kind, sphere, sorted(groups[sphere], key=order)


def catalog_record(record, lookup, fallback=()):
    entry = lookup(record.catalog_key) if record.catalog_key else None
    if not entry and not record.notes:
        matches = [e for e in fallback if e["name"].split(" (")[0].casefold() == record.name.casefold()]
        if len(matches) == 1:
            entry = matches[0]
    return entry or {}


def magic_fields(record, spells):
    if record.catalog_category == "Drawback":
        return "-", "Drawback"
    if not record.notes and record.catalog_category != "Sphere Ability":
        entry = catalog_record(record, magic_entry, magic_entries(record.school_or_sphere))
        record = replace(record, notes=entry.get("description", ""))
    info = spell_record_presentation(record, spells)
    if record.school_or_sphere == "Warp" and record.name == "Teleport":
        names = {s.name for s in spells if s.enabled and s.school_or_sphere == "Warp"}
        if "Short Teleport" in names:
            return "0", info.action
        if "Taxing Teleport" in names:
            return "1", info.action
    if getattr(record, "catalog_key", "") == "life:talent:revitalize":
        return "1", record.casting_time or "Standard (Cure)"
    if getattr(record, "catalog_key", "") == "warp:talent:pouncing-teleport":
        return "+0 / +1", "Teleport + 1 step or +1 SP"
    if info.action in ("", "/"):
        return ("-" if info.cost == "0" else info.cost), "See rules"
    return (info.cost if record.notes else "-"), info.action


def description(record, lookup, fallback=()):
    if lookup in (feat_entry, trait_entry):
        entry = saved_entry(record)
        yield from rule_lines(entry)
        if entry.get("full_rules") is False and entry.get("source_url"):
            yield entry["source_url"]
        return
    entry = catalog_record(record, lookup, fallback)
    body = entry.get("description") or record.notes or "No description recorded."
    if entry.get("full_rules") is False:
        body = "Catalog summary: " + body + "\n" + record.source_url
    prereq = entry.get("prerequisites") or record.prerequisites
    if prereq:
        yield f"Prerequisites: {prereq}"
    yield from plain_lines(blocks(body, entry.get("sphere", ""), record.name, prereq,
                                  entry.get("category") == "Base Sphere", record.choice,
                                  record.catalog_category == "Sphere Ability"))


def focus_for(record, lookup):
    entry = (lookup(record.catalog_key) if record.catalog_key else None) or {}
    explicit = (entry.get("automation") or {}).get("focus_usage")
    return focus_markers("\n".join(filter(None, (
        record.prerequisites, getattr(record, "activation_note", ""),
        record.notes, entry.get("description")))), explicit=explicit or "")


def sequence_body(a):
    if getattr(a, "built_in", True):
        ref = sequence_reference(a.name, a.sphere)
        if ref:
            return QTextDocumentFragment.fromHtml(ref["html"]).toPlainText()
    return getattr(a, "description", None) or getattr(a, "notes", "")


def sequence_paragraphs(action):
    """Keep the complete imported entry and separate each link threshold."""
    import re
    body = sequence_body(action)
    return re.split(r"(?<=[.!?])\s+(?=As a \d+ link finisher|If the sequence)|\n+", body)


def feature_focus(feature):
    # The sequence overview also contains the rules of its individual actions.
    if feature.name.casefold().startswith("sequence ("):
        return FOCUS_NONE
    return focus_markers(feature.description)


def export_sequence_options(state, saved):
    """Rebuild sphere grants even when exporting before the sheet has refreshed."""
    from app.prodigy_content import sphere_options
    from app.models import SequenceOption

    owned = {a.school_or_sphere for a in state.spells if a.catalog_category == "Base Sphere"}
    owned.update(a.sphere for a in state.martial_talents if a.catalog_category == "Base Sphere")
    grants = sphere_options(owned, sphere_package_access(state.spells),
                            {a.name for a in state.martial_talents if a.enabled})
    return [a for a in saved if not (a.built_in and a.sphere)] + [
        SequenceOption(-i, *grant.database_tuple(), built_in=True)
        for i, grant in enumerate(grants, 1)
    ]


def sequence_groups(options):
    sources = {s["name"].casefold(): family for family, catalog in
               (("Martial", martial_spheres), ("Magic", magic_spheres)) for s in catalog()}
    groups = {"Opener": [], "Link": [], "Finisher": []}
    order = {"Prodigy": 0, "Martial": 1, "Magic": 2, "Custom": 3}
    for option in options:
        source = sources.get(option.sphere.casefold(), "Custom") if option.sphere else "Prodigy"
        groups.setdefault(option.option_type, []).append((source, option))
    for kind, actions in groups.items():
        if actions:
            yield kind, sorted(actions, key=lambda pair: (
                order[pair[0]], pair[1].sphere.casefold(), pair[1].name.casefold()))


class Reference:
    def __init__(self, writer, painter, name):
        self.writer, self.p, self.name = writer, painter, name
        self.number = 0
        self.nav = None
        self.live_controls = False
        self.art = {}
        self.in_rules = False

    def link(self, key, x, y, width, height):
        if self.nav and key:
            self.nav.sources.append((key, self.number-1, x, y, width, height))

    def text(self, x, y, value, size=10, color=INK, bold=False, serif=False):
        font = QFont("Georgia" if serif else "Segoe UI")
        font.setPixelSize(size)
        font.setBold(bold)
        self.p.setFont(font)
        self.p.setPen(QColor(color))
        self.p.drawText(x, y, str(value))

    def skill_marker(self, x, y, color):
        self.p.save()
        self.p.setRenderHint(QPainter.RenderHint.Antialiasing)
        self.p.setPen(Qt.PenStyle.NoPen)
        self.p.setBrush(QColor(color))
        self.p.drawPolygon(QPolygonF([QPointF(x+dx, y+dy) for dx, dy in
                                      ((0,-3.5),(3.5,0),(0,3.5),(-3.5,0))]))
        self.p.restore()

    def band(self, x, y, width, title, color=TEAL):
        self.p.fillRect(x, y, width, 20, QColor(color))
        self.text(x+7, y+14, title.upper(), 10, "white", True)

    def start(self, title):
        if self.number and not self.writer.newPage():
            raise OSError("Unable to create the next PDF page.")
        self.number += 1
        self.p.fillRect(0, 0, 535, 52, QColor(PAPER))
        heading = self.name if self.number == 1 else title
        inset = 14
        if self.number == 1 and self.art:
            from app.ui.alteration_export import portrait_header
            portrait_header(self)
            inset = 64
        self.p.fillRect(0, 50, 535, 2, QColor(TEAL))
        self.p.fillRect(0, 50, 58, 2, QColor(GOLD))
        self.text(inset, 14, "CHARACTER" if self.number == 1 else
                  ("REFERENCE" if self.in_rules else "FIELD GUIDE") + f"    /    {self.number:02}", 8, TEAL, True)
        size = 22
        while size > 9:
            self.text(0, 0, "", size, "white", True, True)
            if self.p.fontMetrics().horizontalAdvance(heading) <= (296 if self.live_controls and self.number==1 else 329)-inset:
                break
            size -= 1
        self.text(inset, 39, heading, size, INK, True, True)
        self.p.fillRect(0, 752, 535, 1, QColor(TEAL))
        self.text(479, 768, f"PAGE   {self.number:02}", 10, TEAL, True)
        if self.nav and self.in_rules:
            if self.live_controls:
                self.nav.returns.add(self.number-1)
            self.text(0, 768, "<  BACK TO SHEET", 10, TEAL, True)
        self.y = 62

    def focus_icon(self, x, y, usage, dark=False, *, gate_left=None):
        if usage == FOCUS_NONE:
            return
        usage, _, recovery = usage.partition("+")
        gated = usage in (FOCUS_MAINTAIN, FOCUS_EXPEND)
        if gated and self.live_controls and not self.in_rules and x != 351:
            left = 271 if x == 522 and getattr(self, "feature_row", False) else 0
            self.nav.gates.append((self.number-1, left if gate_left is None else gate_left, y-8,
                                   x+13-(left if gate_left is None else gate_left), 16))
        p = self.p
        p.save()
        p.translate(x, y)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        if recovery:
            p.translate(-4, 0)
            p.scale(.74, .74)
        if usage == FOCUS_MAINTAIN:
            color = QColor("#b0fff1" if dark else TEAL)
            p.setBrush(color)
            p.drawEllipse(QPointF(), 2.5, 2.5)
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(QPen(color, 1.65))
            p.drawEllipse(QPointF(), 5.5, 5.5)
        elif usage == FOCUS_EXPEND:
            p.setBrush(QColor(GOLD if dark else "#b54414"))
            p.drawPolygon(QPolygonF([QPointF(x, y) for x, y in (
                (0,-7), (5,-7), (1,-1), (6,-1), (-4,7), (-1,1), (-6,1))]))
        if usage == FOCUS_REGAIN or recovery:
            if recovery:
                p.translate(12, 0)
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(QPen(QColor("#adffc8" if dark else "#18763f"), 1.55))
            p.drawEllipse(QPointF(), 5.7, 5.7)
            p.drawLine(QPointF(-3, 0), QPointF(3, 0))
            p.drawLine(QPointF(0, -3), QPointF(0, 3))
        p.restore()

    def stat_badge(self, x, label, value):
        p = self.p
        p.save()
        p.translate(x, self.y+27)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(TEAL))
        def polygon(points):
            p.drawPolygon(QPolygonF([QPointF(*point) for point in points]))

        color, width = "white", 42
        if label == "Hit points":
            heart = QPainterPath(QPointF(0, 25))
            heart.cubicTo(-78, -8, -24, -40, 0, -17)
            heart.cubicTo(24, -40, 78, -8, 0, 25)
            p.fillPath(heart, QColor("#402738" if self.nav else "#943747"))
            width = 59
        elif label == "Armor class":
            polygon([(-31,-20),(-13,-25),(-9,-17),(0,-14),(9,-17),(13,-25),(31,-20),
                     (25,-9),(21,-6),(23,16),(0,25),(-23,16),(-21,-6),(-25,-9)])
            p.setPen(QPen(QColor(GOLD), 2))
            for side in (-1, 1):
                p.drawLine(0, 19, side*19, 12)
                p.drawLine(side*23, -18, side*17, -8)
            width = 36
        elif label in ("Touch", "Flat-footed"):
            color = TEAL
            p.setPen(QPen(QColor(TEAL), 1.6))
            p.setBrush(QColor(PAPER))
            polygon([(-24,-17),(0,-22),(24,-17),(22,7),(15,16),(0,24),(-15,16),(-22,7)])
        elif label == "Initiative":
            p.setBrush(QColor(INK))
            polygon([(0,-26),(11,-14),(32,0),(11,14),(0,26),(-11,14),(-32,0),(-11,-14)])
            width = 32
        else:
            color, width = INK, 58
            p.setPen(QPen(QColor(TEAL), 2))
            for i in range(3):
                p.drawLine(-30+i*5, 13+i*4, 25-i*5, 13+i*4)
        size = 17
        while size > 7:
            self.text(0, 0, "", size, color, True)
            if p.fontMetrics().horizontalAdvance(str(value)) <= width:
                break
            size -= 1
        if not self.live_controls:
            self.centered(0, 2 if label == "Hit points" else 5, value, size, color, True)
        self.centered(0, 39, label.upper(), 10, INK, True)
        p.restore()

    def centered(self, x, y, value, size=10, color=INK, bold=False):
        self.text(0, 0, "", size, color, bold)
        self.p.drawText(x - self.p.fontMetrics().horizontalAdvance(str(value))//2, y, str(value))

    def table(self, headers, edges, rows, height=18, *, sequence=False, keys=(), attacks=False, inventory=False):
        first = True
        last_group = None
        for index, row in enumerate(rows):
            cells, usage, family = row if sequence else (*row, None)
            color, tint = SPHERE_COLORS.get(family, (TEAL, PAPER))
            group = None
            if len(cells) > len(headers):
                group, *cells = cells
            self.text(0, 0, "", 11)
            metrics = self.p.fontMetrics()
            columns = []
            for value, left, right in zip(cells, edges, edges[1:]):
                lines = []
                while value:
                    n = min(len(value), 100)
                    while n > 1 and metrics.horizontalAdvance(value[:n]) > right-left-12:
                        n -= 1
                    if n < len(value):
                        n = max(0, value.rfind(" ", 0, n+1)) or n
                    lines.append(value[:n])
                    value = value[n:].lstrip()
                columns.append(lines)
            # Each editable row owns a single set of fields; long values scroll on focus.
            line_count = 1 if self.nav and (attacks or inventory) else max(1, max(map(len, columns)))
            for line in range(line_count):
                if self.y + height + (20 if first else 0) + (16 if group and group != last_group else 0) > 745:
                    self.start(headers[0])
                    first = True
                    last_group = None
                if first:
                    self.band(0, self.y, 535, headers[0], INK if sequence else TEAL)
                    for j, label in enumerate(headers[1:], 1):
                        self.centered((edges[j]+edges[j+1])//2, self.y+14, label.upper(), 10, "white", True)
                    self.y += 20
                    first = False
                if group and group != last_group:
                    self.p.fillRect(0, self.y, 535, 16, QColor("#dae6e3"))
                    self.text(7, self.y+12, group.upper(), 10, TEAL, True)
                    self.y += 16
                    last_group = group
                if not index % 2 or sequence:
                    self.p.fillRect(0, self.y, 535, height, QColor(tint))
                if sequence:
                    self.p.fillRect(0, self.y, 3, height, QColor(color))
                    self.p.fillRect(3, self.y, 532, 1, QColor("white"))
                if keys:
                    if attacks and self.nav:
                        if not line and keys[index][0]=="attack" and "Attacks" in self.rules:
                            if str(keys[index][1]) not in self.nav.edge_rows:
                                self.text(4,self.y+height//2+4,"›",13,TEAL,True)
                            self.link(keys[index],0,self.y,15,height)
                    else:
                        self.link(keys[index], 0, self.y, 535, height)
                    if attacks and not line and self.nav:
                        if self.nav.shift and keys[index][0] == "attack":
                            self.nav.attack_areas.append((self.number-1, 0, self.y, 512, height, str(keys[index][1])))
                        for k, prefix in ((2, "Hit"), (3, "Damage")):
                            self.field(prefix+str(keys[index][1]), edges[k], self.y, edges[k+1]-edges[k], height)
                if attacks:
                    self.p.fillRect(edges[2], self.y, edges[3]-edges[2], height, QColor(TEAL))
                    self.p.fillRect(edges[3], self.y, edges[4]-edges[3], height, QColor("#f8eadd"))
                for j, values in enumerate(columns):
                    if self.nav and (attacks or inventory):
                        if attacks and j in (2,3):
                            continue
                        if not line:
                            prefix = "Item" if inventory else "Attack"
                            inset = 0 if j else 7 if inventory else 16
                            self.entry(f"{prefix}{index}_{j}", cells[j], edges[j]+inset,self.y,
                                       edges[j+1]-edges[j]-inset, height)
                        continue
                    if line < len(values):
                        y = self.y + height//2 + 4
                        if j:
                            accent = attacks and j in (2, 3)
                            self.centered((edges[j]+edges[j+1])//2, y, values[line], 11,
                                          "white" if attacks and j == 2 else INK, accent)
                        else:
                            self.text(7, y, values[line], 11, color if sequence else INK)
                if not line:
                    self.focus_icon(522, self.y+height//2, usage)
                self.y += height
        if not first:
            self.y += 5 if attacks else 9

    def section(self, title, rows, height=18, *, prose=False, focus=FOCUS_NONE, color=TEAL, checkbox=False, key=None):
        # Wrap even unbroken custom names. Repeat the heading on overflow.
        first = True
        if prose:
            rows = [repair_mojibake(r) if isinstance(r, str) else r for r in rows]
            # Keep short entries (especially finishers) with their heading.
            if self.y <= 745 and all(isinstance(r, str) for r in rows):
                lines = sum(1 for r in rows for _ in self.wrapped(r, 518))
                if 0 < lines <= 12 and self.y + 20 + height*lines > 745:
                    self.y = 746
        for index, row in enumerate(rows):
            row, usage = row if isinstance(row, tuple) else (row, FOCUS_NONE)
            remaining = row.strip()
            sphere_rules = prose and key and key[0] in ("Martial", "Magic", "Moldable")
            subheading = bool(sphere_rules and heading(remaining))
            if subheading and self.y + height * 2 > 745:
                self.y = 746
            while remaining:
                if self.y + height + (20 if first else 0) > 745:
                    self.start("Rules appendix" if prose else "Reference")
                    first = True
                if first:
                    if self.nav and key:
                        if self.in_rules:
                            self.nav.targets.setdefault(key, (self.number-1, self.y))
                        else:
                            self.link(key, 0, self.y, 535, 20)
                    self.band(0, self.y, 535, title, color)
                    if checkbox:
                        self.p.fillRect(6, self.y+4, 12, 12, QColor("white"))
                        if self.live_controls and key and key[0] == "Imbue":
                            self.field("Imbue:"+self.imbue_key, 4, self.y+2, 16, 16)
                    self.focus_icon(522, self.y+10, focus, dark=True)
                    self.y += 20
                    first = False
                if subheading or (not index % 2 and (not prose or (sphere_rules and "  |  " in row))):
                    self.p.fillRect(0, self.y, 535, height, QColor(PAPER))
                self.text(7, self.y+13, "", 11, bold=subheading)
                metrics = self.p.fontMetrics()
                n = min(len(remaining), 130)
                while n > 1 and metrics.horizontalAdvance(remaining[:n]) > (500 if usage != FOCUS_NONE else 518):
                    n -= 1
                if n < len(remaining):
                    n = max(0, remaining.rfind(" ", 0, n+1)) or n
                self.text(7, self.y+height//2+4, remaining[:n], 11, color if subheading else INK, bold=subheading)
                self.focus_icon(522, self.y+height//2, usage)
                usage = FOCUS_NONE
                remaining = remaining[n:].lstrip()
                self.y += height
        if not first:
            self.y += 9

    def appendix(self, s, calc, imbues):
        self.in_rules = True
        self.y = 746
        flexible = {}
        if "Moldable" in self.rules:
            for index, slot in sorted(self.moldable.items()):
                kind = slot.talent_kind.title()
                lookup, project = ((magic_entry, project_flexible_magic_record) if kind == "Magic"
                                   else (martial_entry, project_flexible_martial_record))
                for record in project(slot, lookup(slot.catalog_key) or {}):
                    flexible[kind, record.catalog_key] = ("Moldable", index)
                    title = "   /   ".join(filter(None, (f"Moldable {index+1}", slot.sphere, record.name)))
                    lines = [f"Choice: {slot.choice}"] if slot.choice else []
                    lines.extend(description(record, lookup))
                    self.section(title, lines, 15, prose=True, focus=focus_for(record, lookup),
                                 color=SPHERE_COLORS[kind][0], key=("Moldable", index))
        for kind, records in (("Oracle",self.oracle_rules), ("Spell",self.spell_rules)):
            if ("Classes" if kind == "Oracle" else kind) in self.rules:
                for key,(title,body) in records.items():
                    self.section(title,body.splitlines(),15,prose=True,key=(kind,key))
        for kind, sphere, records in sphere_groups(s):
            if kind not in self.rules:
                continue
            if self.nav and kind == "Magic" and not getattr(self, "_magic_started", False):
                self._magic_started = True
                self.y = 746
            lookup, entries = (magic_entry, magic_entries) if kind == "Magic" else (martial_entry, martial_entries)
            for a in records:
                target = flexible.get((kind, a.catalog_key))
                if target and a.id < 0:
                    if self.nav and target in self.nav.targets:
                        self.nav.targets[kind, a.id] = self.nav.targets[target]
                    continue
                self.section(f"{sphere}   /   {a.name}", description(a, lookup, entries(sphere)), 15,
                             prose=True, focus=focus_for(a, lookup), color=SPHERE_COLORS[kind][0], key=(kind, a.id))
        for family, records, lookup in (("Feat", s.feats, feat_entry), ("Trait", s.traits, trait_entry)):
            if family not in self.rules:
                continue
            if self.nav and family == "Feat" and self.y > 595:
                self.y = 746
            for a in records:
                self.section(f"{family}   /   {display_name(a.name)}", description(a, lookup), 15, prose=True, focus=focus_for(a, lookup), key=(family, a.id))
        if "Sequence" not in self.rules or not prodigy_level(s.classes):
            return
        self.start("Sequence rules")
        options = self.sequence_options
        prefixes = tuple(o.name.casefold() + ":" for o in options if o.built_in and not o.sphere)
        seen = {}
        for feature in s.class_features:
            if "sequence" not in feature.name.casefold():
                continue
            key = ("class", feature.name.casefold())
            if feature.description in seen:
                previous = seen[feature.description]
                if self.nav and previous in self.nav.targets:
                    self.nav.targets[key] = self.nav.targets[previous]
                continue
            seen[feature.description] = key
            body = feature.description
            if feature.name.casefold() == "imbue sequence":
                body = body.split("\n\n")[0]
            lines = body.splitlines()
            if feature.name.casefold().startswith("sequence ("):
                lines = [line for line in lines if not line.casefold().startswith(prefixes)]
            self.section(feature.name, lines, 14, prose=True, focus=feature_focus(feature), key=("class", feature.name.casefold()))
        for kind, actions in [("Imbue", [("Magic", a) for a in imbues]), *sequence_groups(options)]:
            if self.nav and kind == "Imbue":
                self.y = 746
            for source, a in actions:
                paragraphs = sequence_paragraphs(a)
                title = "   /   ".join(filter(None, (kind, a.sphere, a.name)))
                self.section(title, paragraphs if any(paragraphs) else ["No description recorded."], 14, prose=True,
                             focus=focus_markers(" ".join(paragraphs)), color=SPHERE_COLORS.get(source, (TEAL, PAPER))[0],
                             key=(kind, a.name, a.sphere))

    def sequence_spread(self, imbues, groups):
        """Use parallel lanes only when the text fits without abbreviation."""
        from PySide6.QtCore import QRect, Qt
        if not all(groups.get(k) for k in ("Opener", "Link", "Finisher")):
            return False
        self.text(0, 0, "", 10)
        metrics = self.p.fontMetrics()
        wrap = Qt.TextFlag.TextWordWrap | Qt.AlignmentFlag.AlignLeft
        cards = []
        for a in imbues:
            rect = metrics.boundingRect(QRect(0, 0, 247, 200), wrap, a.description)
            if rect.width() > 247 or metrics.horizontalAdvance(a.name + a.sphere) > 193:
                return False
            cards.append(max(51, 26 + rect.height()))
        heights = [max(cards[i:i+2]) for i in range(0, len(cards), 2)]
        lanes = [groups["Opener"], groups["Link"]]
        for lane in lanes:
            for family, a in lane:
                width = metrics.horizontalAdvance(a.name) + metrics.horizontalAdvance(a.action)
                if width > 208 or metrics.horizontalAdvance(a.sphere) > 108:
                    return False
        line_height = 21
        lane_height = max(map(len, lanes))*line_height
        end = self.y + sum(h+5 for h in heights) + 60 + lane_height
        if end + 16*len(groups["Finisher"]) > 745:
            return False
        blue, tint = SPHERE_COLORS["Magic"]
        for i, a in enumerate(imbues):
            x, y, h = (i%2)*272, self.y, heights[i//2]
            self.p.fillRect(x, y, 263, h, QColor(tint))
            self.p.fillRect(x, y, 3, h, QColor(blue))
            if self.live_controls:
                self.nav.imbues[a.key] = a.name
                self.field("Imbue:"+a.key, x+6, y+3, 16, 16)
            else:
                self.p.setPen(QColor(blue))
                self.p.drawRect(x+8, y+5, 12, 12)
            self.text(x+27, y+15, a.name, 11, blue, True)
            self.centered(x+210, y+14, a.sphere.upper(), 8, blue, True)
            self.text(0, 0, "", 10)
            self.p.drawText(QRect(x+9, y+21, 247, h-21), wrap, a.description)
            self.link(("Imbue", a.name, a.sphere), x+25, y, 238, h)
            self.focus_icon(x+250, y+11, focus_markers(sequence_body(a)), gate_left=x)
            if i%2 or i == len(imbues)-1:
                self.y += h+5
        self.y += 4
        for col, lane in enumerate(lanes):
            x = col*272
            self.band(x, self.y, 263, ("01    Openers", "02    Links")[col], INK)
            self.text(x+198, self.y+14, "ACTION", 9, GOLD, True)
            y = self.y+20
            for family, a in lane:
                color, bg = SPHERE_COLORS.get(family, (TEAL, PAPER))
                self.p.fillRect(x, y, 263, line_height-1, QColor(bg))
                self.p.fillRect(x, y, 3, line_height-1, QColor(color))
                self.text(x+8, y+(10 if a.sphere else 14), a.name, 10, color, True)
                if a.sphere:
                    self.text(x+8, y+18, a.sphere.upper(), 8, color)
                self.text(x+240-metrics.horizontalAdvance(a.action), y+14, a.action, 10)
                self.focus_icon(x+250, y+10, focus_markers(sequence_body(a)), gate_left=x)
                self.link((a.option_type, a.name, a.sphere), x, y, 263, line_height)
                y += line_height
            if lane_height-len(lane)*line_height >= 40:
                self.text(x+8, y+16, "SOURCE", 8, INK, True)
                for j, (name, color) in enumerate((("Prodigy", TEAL), ("Martial", SPHERE_COLORS["Martial"][0]), ("Magic", blue))):
                    self.skill_marker(x+13+j*84, y+30, color)
                    self.text(x+23+j*84, y+33, name, 10, color, True)
        self.y += 28 + lane_height
        return True

    def sequence_page(self, s, calc, sequence):
        level = prodigy_level(s.classes)
        if not level:
            return
        self.start("Prodigy   /   Sequence")
        owned = {a.school_or_sphere for a in s.spells if a.catalog_category == "Base Sphere"}
        imbues = sphere_imbues(owned, sphere_package_access(s.spells)) if level >= 2 else ()
        imbues = tuple(imbues)
        status = "Active" if sequence.active else "Inactive"
        self.tracker(f"{status}   /   Links", sequence.current, sequence.maximum, 0, 265, TEAL)
        if imbues:
            blue = SPHERE_COLORS["Magic"][0]
            if self.live_controls:
                self.field("Selected", 362, self.y, 171, 20)
            self.text(275, self.y+16, "ACTIVE IMBUE", 10, blue, True)
            self.p.fillRect(362, self.y+20, 171, 1, QColor(blue))
            if sequence.active and not self.live_controls:
                selected = next((a.name for a in imbues if a.key == sequence.imbue_key), "")
                self.text(366, self.y+15, selected, 11, INK, True)
        self.y += 30
        self.sequence_options = export_sequence_options(s, calc.repository.list_sequence_options(calc.character_id))
        options = self.sequence_options
        groups = dict(sequence_groups(options))
        spread = self.sequence_spread(imbues, groups)
        for a in () if spread else imbues:
            if self.live_controls:
                self.imbue_key = a.key
                self.nav.imbues[a.key] = a.name
            if self.y+38 > 745:
                self.start("Imbues")
            self.section(f"      {a.sphere}   /   {a.name}", [a.description], 15, prose=True,
                         color=blue, focus=focus_markers(sequence_body(a)), checkbox=True, key=("Imbue", a.name, a.sphere))
        magic = {a.sphere.casefold() for a in SPHERE_IMBUES}
        exploitant = exploitant_level(calc.repository, calc.character_id)
        for kind, actions in groups.items():
            if spread and kind in ("Opener", "Link"):
                continue
            rows = []
            for family, a in actions:
                source = a.sphere or family
                if kind == "Finisher" and source.casefold() in magic:
                    source += " imbue"
                cost = ""
                if kind == "Finisher":
                    cost = f"{a.minimum_links} links" if a.minimum_links else ""
                    if exploitant:
                        cost = f"Spend {cost}" if cost else "All links"
                cells = (a.name, source, a.action)
                if kind == "Finisher":
                    cells += (cost,)
                rows.append((cells, focus_markers(sequence_body(a)), family))
            headers = (("03    " if spread and kind == "Finisher" else "") + kind + "s", "Source", "Action")
            finishing = kind == "Finisher"
            self.table(headers + (("Links",) if finishing else ()),
                       (0, 140, 260, 418, 512) if finishing else (0, 175, 295, 512),
                       rows, height=16 if spread else 13, sequence=True, keys=[(kind, a.name, a.sphere) for _, a in actions])
        return imbues

    def combat_panel(self, combat, bab):
        values = (f"{combat['fortitude']:+}", f"{combat['reflex']:+}", f"{combat['will']:+}",
                  f"{bab:+}", f"{combat['cmb']:+}", str(combat["cmd"]))
        self.combat_badges(values)

    def combat_badges(self, values=None):
        groups = (("Saving throws", TEAL, ("Fortitude", "Reflex", "Will")),
                  ("Combat maneuvers", INK, ("BAB", "CMB", "CMD")))
        self.p.save()
        self.p.setRenderHint(QPainter.RenderHint.Antialiasing)
        for i, (title, color, stats) in enumerate(groups):
            x = i*271
            self.p.fillRect(x, self.y+6, 264, 1, QColor(color))
            self.p.fillRect(x+69, self.y, 126, 14, QColor("white"))
            self.centered(x+132, self.y+10, title.upper(), 10, color, True)
            for j, label in enumerate(stats):
                cx, cy = x+44+88*j, self.y+31
                self.p.setPen(Qt.PenStyle.NoPen)
                self.p.setBrush(QColor(color))
                self.p.save()
                self.p.translate(cx, cy)
                if values is None:
                    self.p.scale(1.16, 1.16)
                def shape(points):
                    self.p.drawPolygon(QPolygonF([QPointF(*point) for point in points]))
                if label == "Fortitude":
                    shape([(-18,-16),(-10,-16),(-10,-11),(-4,-11),(-4,-16),(4,-16),(4,-11),
                           (10,-11),(10,-16),(18,-16),(18,-7),(15,-7),(18,14),(-18,14),(-15,-7),(-18,-7)])
                elif label == "Reflex":
                    shape([(-25,7),(-9,-15),(16,-15),(10,-8),(25,-8),(6,16),(-13,16),(-8,7)])
                elif label == "Will":
                    eye = QPainterPath(QPointF(-26,0))
                    eye.cubicTo(-9,-20,9,-20,26,0)
                    eye.cubicTo(9,20,-9,20,-26,0)
                    self.p.fillPath(eye, QColor(color))
                    self.p.setPen(QPen(QColor(GOLD), 1))
                    self.p.drawEllipse(QPointF(), 12, 12)
                elif label == "BAB":
                    shape([(-30,-4),(-23,-4),(-23,-11),(-19,-11),(-19,-8),(16,-8),(30,0),
                           (16,8),(-19,8),(-19,11),(-23,11),(-23,4),(-30,4)])
                elif label == "CMB":
                    shape([(-22,-13),(6,-13),(20,0),(6,13),(-22,13),(-13,0)])
                    shape([(11,-13),(18,-13),(32,0),(18,13),(11,13),(25,0)])
                else:
                    shape([(-19,-12),(0,-16),(19,-12),(17,5),(0,17),(-17,5)])
                self.p.restore()
                if values is not None and (not self.nav or label=="BAB"):
                    value = values[i*3+j]
                    self.centered(cx, cy+5, value, 14 if len(value)<4 else 11, "white", True)
                if values is not None and self.nav and label!="BAB":
                    self.field("Stat"+label.lower(),cx-12,cy-8,24,16)
                self.centered(cx, cy+(31 if values is None else 27), label.upper(), 10, color, True)
        self.p.restore()
        self.y += 65

    def wrapped(self, text, width, size=11):
        self.text(0, 0, "", size)
        metrics = self.p.fontMetrics()
        text = " ".join(text.split())
        while text:
            n = min(len(text), 120)
            while n > 1 and metrics.horizontalAdvance(text[:n]) > width:
                n -= 1
            if n < len(text):
                n = max(0, text.rfind(" ", 0, n+1)) or n
            yield text[:n]
            text = text[n:].lstrip()

    def feature_columns(self, s):
        features = {}
        for a in s.class_features:
            if a.name == a.class_name == "Sacred Huntsmaster" and a.description.startswith("Source "):
                continue
            features.setdefault((a.level, a.name.casefold()), a)
        left, right = [], []
        for (level, _), a in sorted(features.items(), key=lambda pair: pair[0][0]):
            name = a.name[:1].upper() + a.name[1:]
            for i, line in enumerate(self.wrapped(name, 204)):
                left.append(("Class features", line, f"{level}" if not i else "", feature_focus(a) if not i else FOCUS_NONE, ("class", a.name.casefold())))
        for title, items, lookup in (("Feats", s.feats, feat_entry), ("Traits", s.traits, trait_entry)):
            for a in items:
                for i, line in enumerate(self.wrapped(display_name(a.name), 232)):
                    right.append((title, line, "", focus_for(a, lookup) if not i else FOCUS_NONE, (title[:-1], a.id)))
                detail = "   /   ".join(filter(None, (a.catalog_category, a.choice)))
                for line in self.wrapped(detail, 232, 10):
                    right.append((title, "", line, FOCUS_NONE, (title[:-1], a.id)))
        if len(left) > len(right)+1:
            cut = (len(left)+len(right)+1)//2
            while cut < len(left) and not left[cut][2]:
                cut += 1
            left, right = left[:cut], left[cut:]+right
        if not left or not right:
            left, right = left or right, []
        while left or right:
            if self.y > 690:
                self.start("Abilities")
            bottom = self.y
            for x, rows in ((0, left), (271, right)):
                y, previous, index = self.y, None, 0
                while rows:
                    title, name, tag, focus, key = rows[0]
                    is_class = title == "Class features"
                    height = 20 if is_class else 17 if name else 14
                    needed = height + (22 if title != previous else 0)
                    if name and len(rows)>1 and not rows[1][1]:
                        needed += 14
                    if y + needed > 745:
                        break
                    rows.pop(0)
                    if title != previous:
                        self.band(x, y, 264, title, INK if is_class else TEAL if title == "Feats" else "#725236")
                        if is_class:
                            self.text(x+205, y+14, "LEVEL", 9, GOLD, True)
                        previous = title
                        y += 22
                    if is_class:
                        if index % 2 == 0:
                            self.p.fillRect(x, y, 264, height, QColor(PAPER))
                        if tag:
                            self.p.fillRect(x+207, y+2, 23, 16, QColor(INK))
                            self.centered(x+218, y+14, tag, 10, "white", True)
                        self.text(x+6, y+14, name, 11)
                    else:
                        accent = TEAL if title == "Feats" else "#925d29"
                        self.p.fillRect(x, y, 3, height-1, QColor(accent))
                        self.text(x+9, y+(13 if name else 10), name or tag, 11 if name else 10,
                                  INK if name else accent, bool(name))
                    self.feature_row = True
                    self.focus_icon(x+251, y+height//2, focus)
                    self.feature_row = False
                    self.link(key, x, y, 264, height)
                    y += height
                    index += 1
                bottom = max(bottom, y)
            self.y = bottom+10
            if left or right:
                self.start("Abilities")

    def moldable_slots(self, calc):
        self.moldable = {}
        repo, cid = calc.repository, calc.character_id
        capacity = moldable_talent_capacity(repo, cid)
        if not capacity:
            return
        kinds = moldable_talent_kinds(repo, cid)
        slots = moldable_slots(repo, cid, capacity, kinds)
        self.moldable = slots
        if self.y + 24 + capacity*48 > 745:
            self.start("Flexible training")
        self.band(0, self.y, 535, "Moldable talents", "#57426d")
        if self.nav:
            self.text(440, self.y+14, f"{capacity} SLOTS", 10, "white", True)
        else:
            self.text(425, self.y+14, f"{len(slots)} / {capacity}   FILLED", 10, "white", True)
        self.y += 22
        for i in range(capacity):
            item = slots.get(i)
            label = " / ".join(k.title() for k in kinds)
            value = ""
            if item:
                label = item.talent_kind.title()
                value = "   /   ".join(filter(None, (item.sphere, item.name, item.choice)))
            lines = [value] if self.nav else list(self.wrapped(value, 387)) or [""]
            for line in lines:
                if self.y+48 > 745:
                    self.start("Moldable talents")
                color = SPHERE_COLORS.get(label, ("#57426d", ""))[0]
                self.p.fillRect(0, self.y, 535, 45, QColor("#f6f3f8"))
                self.p.fillRect(0, self.y, 30, 45, QColor(color))
                self.centered(15, self.y+27, i+1, 13, "white", True)
                self.text(38, self.y+26, label, 10, color, True)
                if item and "Moldable" in self.rules:
                    self.link(("Moldable", i), 0, self.y, 132, 45)
                    if self.nav:
                        self.p.fillRect(38, self.y+30, 40, 1, QColor(color))
                if self.nav:
                    self.entry(f"Detail_Moldable_{i+1}",line,136,self.y+5,390,32)
                else:
                    self.text(136, self.y+14, line, 11)
                self.p.fillRect(136, self.y+37, 390, 1, QColor("#a79ab2"))
                self.y += 48
        self.y += 6

    def sphere_band(self, kind, color, s):
        self.band(0, self.y, 535, kind, color)
        if kind == "Martial":
            if self.nav:
                self.field(f"MartialDC{self.number}_{self.y}",75,self.y,195,20)
            else:
                from app.ui.live_sheet import martial_dc_label
                self.centered(173,self.y+14,martial_dc_label(s),10,"white",True)
        if kind == "Magic":
            for x, label in ((300,"SP"),(364,"ACTION"),(467,"DURATION / RANGE")):
                self.centered(x, self.y+14, label, 9 if x == 467 else 10, "white", True)
            label = f"CL {s.casting.caster_level}    SP {s.casting_profile.spell_points_current}/{s.casting.spell_points_maximum}    DC {s.casting.save_dc}"
            if not self.nav:
                self.centered(173,self.y+14,label,10,"white",True)
            if self.nav:
                self.field(f"Casting{self.number}_{self.y}",75,self.y,195,20)

    def spheres(self, s):
        previous = None
        groups = list(sphere_groups(s))
        grants = granted_sphere_abilities(s.spells)
        for kind, sphere, records in groups:
            magic = kind == "Magic"
            if magic:
                records = [row for a in records for row in
                           (a, *(g for g in grants if g.source_id == a.id))]
            if previous != kind:
                needed = 20 + sum(16*len(items)+2 for family, _, items in groups if family == kind)
                if 745-self.y < needed <= 683:
                    self.start("Spheres")
            color, tint = SPHERE_COLORS[kind]
            lookup = magic_entry if kind == "Magic" else martial_entry
            sidebar = []
            for item in records:
                if item.catalog_category == "Drawback":
                    lines = [(line, True) for line in self.wrapped(item.name, 103, 11)]
                    lines.extend((line, False) for line in self.wrapped(drawback_summary(item, lookup), 111, 10))
                    sidebar.append((item.id, lines))
            records = [a for a in records if a.catalog_category != "Drawback"]
            side_height = 18 + sum(len(lines)*12+6 for _, lines in sidebar)
            if self.y + max(min(len(records), 6)*16, side_height) + (20 if previous != kind else 0) > 745:
                self.start("Spheres")
                previous = None
            if previous != kind:
                self.sphere_band(kind, color, s)
                self.y += 20
                previous = kind
            side_end = 0
            if sidebar:
                top = self.y
                self.p.fillRect(0, top, 125, 18, QColor(tint))
                self.text(7, top+13, sphere, 10, color, True)
                if magic and sphere == "Alteration" and self.live_controls and self.nav.shift:
                    self.text(76, top+13, "Forms ›", 10, color, True)
                    self.link("forms", 68, top, 56, 16)
                self.y += 18
                for ident, lines in sidebar:
                    height = len(lines)*12+6
                    if self.y+height > 745:
                        self.start("Spheres")
                        self.band(0, self.y, 535, sphere, color)
                        self.y += 20
                        top = self.y
                    self.link((kind, ident), 0, self.y, 125, height)
                    self.p.fillRect(0, self.y, 125, height-1, QColor("#fff1ee"))
                    self.p.fillRect(0, self.y, 3, height-1, QColor("#9d3031"))
                    for line, bold in lines:
                        self.text(7, self.y+12, line, 10, "#94282c" if bold else "#582e30", bold)
                        self.y += 12
                    self.y += 6
                side_end = self.y
                self.y = top
            for index, record in enumerate(records):
                granted = record.catalog_category == "Sphere Ability"
                cost = action = ""
                if magic:
                    if record.catalog_category == "Base Sphere" and any(g.source_id == record.id for g in grants):
                        cost, action = "-", "Base sphere"
                    else:
                        cost, action = magic_fields(record, s.spells)
                self.text(0, 0, "", 11)
                metrics = self.p.fontMetrics()
                name = record.name
                sphere_stats = None
                if magic and action == "Base sphere":
                    stats = s.sphere_statistics.get(sphere)
                    if stats and (stats.caster_level, stats.save_dc) != (s.casting.caster_level, s.casting.save_dc):
                        sphere_stats = stats
                if not magic and record.choice and record.id >= 0:
                    name += "   /   " + record.choice
                names = list(self.wrapped(name, 132 if magic else 376)) or ["-"]
                costs = list(self.wrapped(cost, 49, 10))
                actions = list(self.wrapped(action, 77, 10))
                duration = ""
                if magic and action != "Base sphere":
                    info = spell_record_presentation(record, s.spells)
                    duration = {"1 minute/level": "1 min/CL", "1 round/level": "1 rd/CL",
                                "1 hour/level": "1 hr/CL"}.get(info.duration.casefold(), info.duration)
                    if not record.duration and "as long as you concentrate" in record.notes.lower():
                        duration = "Concentration"
                        if "1 minute per caster level without concentration" in record.notes.lower():
                            duration += " / 1 min per CL"
                    distance = sphere_effect_range(record, s.spells, info.range)
                    duration = " / ".join(v for v in (duration, distance) if v and v not in ("/", "-", "—"))
                has_focus = not granted and focus_for(record, lookup) != FOCUS_NONE
                durations = list(self.wrapped(duration, 100 if has_focus else 112, 10))
                for line in range(max(len(names), len(costs), len(actions), len(durations))):
                    if self.y+16 > 745:
                        side_end = 0
                        self.start("Spheres")
                        previous = None
                    if previous != kind:
                        self.sphere_band(kind, color, s)
                        self.y += 20
                    first = index == 0 and not line or previous != kind
                    if self.y >= side_end:
                        self.p.fillRect(0, self.y, 125, 16, QColor(tint))
                    if first and self.y >= side_end:
                        self.p.fillRect(0, self.y, 535, 1, QColor(tint))
                        self.text(7, self.y+13, sphere, 10, color, True)
                        if magic and sphere == "Alteration" and self.live_controls and self.nav.shift:
                            self.text(76, self.y+13, "Forms ›", 10, color, True)
                            self.link("forms", 68, self.y, 56, 16)
                    previous = kind
                    if line < len(names):
                        self.text(144 if granted else 134, self.y+12, names[line], 11, color if not index or granted else INK)
                    if line < len(costs):
                        self.centered(300, self.y+12, costs[line], 10, color, True)
                    if line < len(actions):
                        self.centered(364, self.y+12, actions[line], 10)
                    if line < len(durations):
                        self.centered(459 if has_focus else 467, self.y+12, durations[line], 10)
                    if not line and sphere_stats:
                        if self.nav:
                            field = f"SphereStats{self.number}_{self.y}"
                            self.nav.sphere_headers[field] = sphere
                            self.field(field, 410, self.y, 104, 16)
                        else:
                            self.centered(462, self.y+12, f"CL {sphere_stats.caster_level}   DC {sphere_stats.save_dc}", 10, color, True)
                    self.link((kind, record.source_id if granted else record.id), 125, self.y, 410, 16)
                    gates = len(self.nav.gates) if self.live_controls else 0
                    if not line and not granted:
                        self.focus_icon(522, self.y+8, focus_for(record, lookup))
                    if self.live_controls and len(self.nav.gates) > gates:
                        self.nav.gates[-1] = (self.number-1,125,self.y,410,16)
                    self.y += 16
            self.y = max(self.y, side_end) + 2
        if previous:
            self.y += 6

    def inventory(self, s, calc):
        if self.y > 410:
            self.start("Inventory & equipment")
        else:
            self.band(0, self.y, 535, "Inventory & equipment", INK)
            self.y += 22
        c = s.currency
        load = calc.encumbrance()
        cap = load.capacity
        prices = {a.id: item_price_breakdown(a, calc.state.item_enchantments).total_gp*a.quantity
                  for a in calc.resolved_equipment()}
        self.p.fillRect(0, self.y, 535, 57, QColor(PAPER))
        for i, (coin, amount) in enumerate((("PP", c.platinum), ("GP", c.gold), ("SP", c.silver), ("CP", c.copper))):
            self.centered(28+55*i, self.y+14, coin, 10, TEAL, True)
            if not self.nav:
                self.centered(28+55*i, self.y+30, amount, 12, INK, True)
            self.entry("Coin"+coin,amount,2+55*i,self.y+15,52,19)
        self.text(9, self.y+48, f"Gear value    {sum(prices.values()):,.2f} gp", 11)
        self.text(240, self.y+16, f"{load.load.title()} load    /    {load.weight:g} lb", 12, INK, True)
        self.p.fillRect(240, self.y+23, 280, 6, QColor("#cbdad6"))
        if cap.heavy:
            self.p.fillRect(240, self.y+23, int(280*min(1, load.weight/cap.heavy)), 6, QColor(TEAL))
            for limit in (cap.light, cap.medium):
                self.p.fillRect(240+int(280*limit/cap.heavy), self.y+21, 1, 10, QColor(INK))
        self.text(240, self.y+47, f"Light {cap.light:g}     /     Medium {cap.medium:g}     /     Heavy {cap.heavy:g} lb")
        self.y += 65
        groups = {"Worn": [], "Wielded": [], "Carried": [], "Stored": []}
        placements = calc.repository.list_inventory_placements(calc.character_id)
        for item, parent, depth in ordered_inventory_items(s.equipment, placements):
            state = effective_item_state(item)
            if not parent:
                group = {"stored": "Stored", "carried": "Carried", "wielded": "Wielded"}.get(state, "Worn")
            label = ("    " * depth + "›  " if depth else "") + item.name
            cells = (group, label, item.slot or item.category, str(item.quantity),
                     f"{item.weight*item.quantity:g}", f"{prices[item.id]:,.2f}")
            groups[group].append((cells, FOCUS_NONE))
        self.table(("Item", "Slot / type", "Qty", "Stack lb", "Total gp"), (0,235,337,382,446,532),
                   (row for rows in groups.values() for row in rows), height=14, inventory=True)
        while self.y+20 <= 745:
            for x,end in zip((0,235,337,382,446),(235,337,382,446,532)):
                self.entry(f"Gear{self.number}_{self.y}_{x}", "", x,self.y,end-x-4,17)
                self.p.fillRect(x,self.y+17,end-x-4,1,QColor("#b7c4c2"))
            self.y += 20

    def tracker(self, title, current, maximum, x, width, color, pool=None):
        interactive = self.nav and "link" in title.lower()
        if interactive:
            title = "Links"
            self.field("Count"+str(self.number), x, self.y, 66, 21)
        self.p.save()
        self.p.setRenderHint(QPainter.RenderHint.Antialiasing)
        label = f"{title.upper()}   {current}/{maximum}"
        live = self.nav and (interactive or pool or title == "Spell points")
        self.text(x+4, self.y+16, "" if live else label, 10, color, True)
        start = x+14+self.p.fontMetrics().horizontalAdvance(label)
        self.p.setPen(QPen(QColor(color), 1.15))
        self.p.setBrush(QColor("white"))
        per_row = max(1, (x+width-start)//16)
        if pool and self.nav:
            self.nav.pools[pool] = [title,current,maximum]
            self.field(pool,x,self.y,start-x-1,23)
        if self.live_controls and title == "Spell points":
            self.field("Points", x, self.y, start-x-1, 23)
        if maximum > per_row and (width < 500 or maximum > per_row*4):
            self.p.drawRoundedRect(start, self.y+3, x+width-start-3, 18, 3, 3)
        else:
            for n in range(maximum):
                if n and n % per_row == 0:
                    self.y += 17
                cx = start+7+(n % per_row)*16
                if "link" in title.lower():
                    if interactive:
                        self.field(f"Link{self.number}_{n+1}", cx-6, self.y+6, 12, 12)
                    else:
                        self.p.drawRoundedRect(cx-6, self.y+6, 12, 12, 2, 2)
                else:
                    if pool and self.nav:
                        self.field(f"{pool}_{n+1}",cx-7,self.y+5,14,14)
                    if self.live_controls and title == "Spell points":
                        self.field(f"SP{n+1}", cx-7, self.y+5, 14, 14)
                    if not self.nav and pool and pool.startswith("PoolOracle") and n < current:
                        self.p.setBrush(QColor(color))
                    else:
                        self.p.setBrush(QColor("white"))
                    self.p.drawEllipse(QPointF(cx, self.y+12), 6, 6)
        self.p.restore()

    def movement_resources(self, s, moves, sequence):
        values = [("Unarmored", f"{moves['unrestricted_land']} ft")]
        values.extend((k[:-6].title(), f"{v} ft") for k,v in moves.items()
                      if k.endswith("_speed") and k not in {"land_speed", "armor_speed"} and v)
        casting = s.casting
        magic = casting.spell_points_maximum or any(t.system == "Sphere" for t in s.spells)
        if magic:
            values.extend([("CL", casting.caster_level), ("DC", casting.save_dc),
                           ("MSB", f"{casting.magic_skill_bonus:+}"), ("MSD", casting.magic_skill_defense)])
        if self.y + 180 > 745:
            self.start("Movement & resources")
        for offset in range(0, len(values), 6):
            part = values[offset:offset+6]
            width = 535//len(part)
            for j, (name, value) in enumerate(part):
                x = j*width
                color, tint = SPHERE_COLORS["Magic"] if name in ("CL","DC","MSB","MSD") else (TEAL,PAPER)
                self.p.fillRect(x, self.y, width-2, 29, QColor(tint))
                if name == "Unarmored":
                    self.centered(x+width//2, self.y+11, "Speed without armor", 7, color, True)
                else:
                    self.centered(x+width//2, self.y+11, name.upper(), 9, color, True)
                if not self.nav or name not in ("CL","DC","Unarmored","Run","Fly","Swim","Climb","Burrow","Teleport"):
                    self.centered(x+width//2, self.y+25, value, 12, INK, True)
                if self.nav and name in ("CL","DC"):
                    self.field(name, x+2, self.y+12, width-6, 17)
                if self.live_controls and name in ("Unarmored","Run","Fly","Swim","Climb","Burrow","Teleport"):
                    self.field(name, x+2, self.y+12, width-6, 17)
            self.y += 31
        prodigy = prodigy_level(s.classes)
        separate = prodigy and (casting.spell_points_maximum > 13 or sequence.maximum > 7)
        if magic:
            self.tracker("Spell points", s.casting_profile.spell_points_current, casting.spell_points_maximum,
                         0, 333 if prodigy and not separate else 535, SPHERE_COLORS["Magic"][0])
            if separate:
                self.y += 24
        if prodigy:
            shared = magic and not separate
            self.tracker("Links", sequence.current, sequence.maximum, 338 if shared else 0, 197 if shared else 535, TEAL)
        if magic or prodigy:
            self.y += 27
        if self.live_controls:
            from app.ui.export_conditions import panel
            panel(self)
        else:
            self.section("Conditions", (c.name for c in s.conditions if c.enabled))

    def interactive_rules(self, s, attacks):
        from bs4 import BeautifulSoup
        from PySide6.QtCore import QSizeF, QRectF
        from PySide6.QtGui import QTextDocument
        if not self.in_rules or self.y > 595:
            self.y = 746
        for attack in attacks if "Attacks" in self.rules else ():
            a, result = attack.record, attack.result
            lines = [f"{a.attack_type}   /   Hit {result.attack_bonus:+} ({a.ability})   /   Damage {result.damage_display}   /   Critical {a.critical}",
                     f"Damage ability: {a.damage_ability or 'None'}", *a.notes.splitlines()]
            if str(a.id) in self.nav.edge_rows:
                lines[0] = f"{a.attack_type}   /   Destructive Edge   /   Critical {a.critical}"
                lines.insert(1, "See Attacks for current link and imbue damage.")
            self.section(a.name, lines, 15, prose=True, key=("attack", a.id))
        if self.y > 595:
            self.y = 746
        for a in s.class_features if "Classes" in self.rules else ():
            key = ("class", a.name.casefold())
            if prodigy_level(s.classes) and "sequence" in a.name.casefold():
                continue
            if key not in self.nav.targets and a.description:
                self.section(a.name, a.description.splitlines(), 15, prose=True, key=key)
        for skill in s.skills if "Skills" in self.rules else ():
            name = base_skill_key(skill.definition.key)
            entry = skill_reference(name)
            key = ("skill", name)
            if not entry or key in self.nav.targets:
                continue
            canonical = ("skill", entry["key"])
            if canonical in self.nav.targets:
                self.nav.targets[key] = self.nav.targets[canonical]
                continue
            doc = QTextDocument()
            font = QFont("Segoe UI")
            font.setPixelSize(11)
            doc.setDefaultFont(font)
            doc.setDefaultStyleSheet("body {color:#172f38;} h1,h2,h3,b {color:#14665f;} th {background:#dcebe7;} td {background:#eff4f1;} a {color:#285882;text-decoration:none;}")
            html = BeautifulSoup(entry["html"], "html.parser")
            for anchor in html.find_all("a"):
                anchor.unwrap()
            doc.setHtml("<body>" + str(html) + "</body>")
            doc.setPageSize(QSizeF(535, 675))
            for page in range(doc.pageCount()):
                if page and page == doc.pageCount()-1:
                    from PySide6.QtGui import QImage
                    probe = QImage(535, 675, QImage.Format.Format_RGB32)
                    probe.fill(Qt.GlobalColor.white)
                    blank = probe.copy()
                    preview = QPainter(probe)
                    preview.translate(0, -page*675)
                    doc.drawContents(preview, QRectF(0, page*675, 535, 675))
                    preview.end()
                    if probe == blank:
                        continue
                self.start("Skills   /   " + entry["name"])
                if page == 0:
                    self.nav.targets[key] = self.nav.targets[canonical] = (self.number-1, 0)
                self.p.save()
                self.p.setClipRect(0, 62, 535, 675)
                self.p.translate(0, 62-page*675)
                doc.drawContents(self.p, QRectF(0, page*675, 535, 675))
                self.p.restore()

    def ability_band(self):
        for j, (_, _, short) in enumerate(ABILITIES):
            x = j*89
            self.p.fillRect(x, self.y, 87, 33, QColor(INK))
            self.text(x+5, self.y+21, short, 10, GOLD, True)

    def entry(self, key, value, x, y, w, h):
        if self.nav:
            self.nav.entries[key] = str(value)
            self.field(key,x,y,w,h)

    def field(self, name, x, y, w, h):
        self.nav.fields[name] = (self.number-1, x, y, w, h)

    def render(self, s, calc, sequence, appendix):
        from app.ui.alteration_export import portraits, controls
        from app.alteration import alteration_model
        shift = alteration_model(s, calc) if self.live_controls else None
        self.art = portraits(calc.repository, calc.character_id, shift["forms"] if shift else ())
        if self.nav:
            self.nav.art, self.nav.shift, self.nav.attack_areas = self.art, shift, []
            self.nav.targets["front"] = (0, 0)
            self.nav.skill_names = {}
        self.start("Field sheet")
        classes = "  /  ".join(f"{c.class_name} {c.level}" for c in s.classes)
        identity = "   ·   ".join(filter(None, (s.details.race, "" if shift else s.details.size, s.details.alignment, classes)))
        if shift:
            self.field("BodySize", 449, self.y-4, 85, 16)
        if len(identity) < (58 if shift else 70):
            x = 4
            for label, value in (("RACE", s.details.race), ("SIZE", "" if shift else s.details.size),
                                 ("ALIGNMENT", s.details.alignment), ("CLASS", classes)):
                if not value:
                    continue
                self.text(x, self.y+3, label, 8, TEAL, True)
                width = self.p.fontMetrics().horizontalAdvance(label)
                self.text(x, self.y+16, value, 11, INK, True)
                x += max(90, max(width, self.p.fontMetrics().horizontalAdvance(value))+18)
            self.y += 23
        else:
            if shift:
                self.y += 17
            self.section("Character", [identity])
        if self.y > 580:
            self.start("Field sheet")
        hp = s.hit_points
        combat = {key: val.total for key, val in s.combat.items()}
        groups = [
            ("Hit points", f"{hp.current}/{s.displayed_hit_point_maximum}"),
            ("Armor class", combat["ac"]), ("Touch", combat["touch_ac"]),
            ("Flat-footed", combat["flat_footed_ac"]), ("Initiative", f"{combat['initiative']:+}"),
            ("Speed", f"{s.base_speed} ft"),
        ]
        for j, (label, value) in enumerate(groups):
            self.stat_badge(45+j*89, label, value)
        if self.nav:
            self.field("HP", 12, self.y+10, 29, 19)
            self.field("HealthDivider",41,self.y+10,8,19)
            self.field("MaxHP",49,self.y+10,29,19)
            for j,k in enumerate(("ac","touch_ac","flat_footed_ac","initiative"),1):
                self.field("Stat"+k,31+j*89,self.y+16,28,21)
            if self.live_controls:
                self.field("Speed", 465, self.y+11, 50, 23)
            self.nav.heart = (self.number-1,5,self.y,80,54)
        self.y += 74
        for x, label, key, value in ((5,"Temporary HP","Temp",hp.temporary),(168,"Nonlethal","Nonlethal",hp.nonlethal)):
            self.text(x, self.y+10, label, 11)
            if not self.nav:
                self.text(x+85, self.y+10, str(value or "______"), 11)
            else:
                self.p.fillRect(x+84,self.y+14,50,1,QColor(TEAL))
            if self.nav:
                self.field(key, x+84, self.y-4, 50, 18)
        if shift:
            self.p.fillRect(334, self.y-4, 199, 19, QColor("#ebf3fb"))
            self.field("BodyBadge", 335, self.y-4, 118, 19)
            self.text(463, self.y+9, "ALTERATION", 8, TEAL, True)
            self.text(516, self.y+10, "›", 14, TEAL, True)
            self.link("forms",454,self.y-4,79,19)
        self.y += 21
        self.ability_band()
        for j, (key, _, _) in enumerate(ABILITIES):
            a = s.abilities[key]
            x = j*89
            if not self.nav:
                self.text(x+32, self.y+22, a.total, 14, "white", True)
                self.text(x+58, self.y+22, f"{a.ability_modifier:+}", 13, "white")
            if self.nav:
                self.entry("Score"+key,a.total,x+29,self.y+6,25,22)
                self.field("Mod"+key,x+54,self.y+6,31,22)
        self.y += 39
        self.combat_panel(combat, total_bab(s.classes))
        moves = calc.movement_results()
        if s.martial_talents or (self.nav and s.martial_focus.maximum):
            focus = s.martial_focus
            self.p.fillRect(303 if self.live_controls else 335, 11, 154 if self.live_controls else 188, 30, QColor(PAPER))
            if not self.nav:
                self.focus_icon(351, 26, FOCUS_MAINTAIN if focus.current else FOCUS_EXPEND)
                self.text(364, 30, f"MARTIAL FOCUS   {focus.current} / {focus.maximum}", 11, INK, True)
            if self.nav:
                self.field("Focus", 303, 11, 154, 30)
        if self.live_controls:
            self.p.fillRect(463, 11, 60, 30, QColor(GOLD))
            self.centered(493, 30, "Rest", 13, INK, True)
            self.field("Rest", 463, 11, 60, 30)
        self.movement_resources(s, moves, sequence)
        from app.ui.imbue_attacks import edge_records
        edge = edge_records(s, calc) if self.live_controls else ()
        edge_ids = {a.id for a in edge}
        attacks = [a for a in s.attacks if a.record.id in edge_ids or calc.attack_is_visible(a.record)]
        if self.live_controls:
            self.nav.edge_records = edge
            self.nav.edge_rows = {
                str(a.record.id): [f"Attack{i}_0", f"Attack{i}_1", f"Attack{i}_4",
                                   f"Hit{a.record.id}", f"Damage{a.record.id}"]
                for i, a in enumerate(attacks) if a.record.id in edge_ids
            }
        attack_rows = [
            ((a.record.name, a.record.attack_type, f"{a.result.attack_bonus:+}", a.result.damage_display, a.record.critical),
             focus_markers(a.record.notes))
            for a in attacks]
        attack_keys = [("attack", a.record.id) for a in attacks]
        for i in range(max(1,3-len(attacks)+len(edge_ids))):
            attack_rows.append((("", "", "", "", ""), FOCUS_NONE))
            attack_keys.append(("manual",f"Blank{i}"))
        self.table(("Attacks", "Type", "To hit", "Damage", "Critical"), (0, 167, 229, 291, 412, 512),
                   attack_rows, height=16, attacks=True, keys=attack_keys)
        if shift:
            if self.y+20 > 745:
                self.start("Attacks")
            self.p.fillRect(0,self.y,535,18,QColor("#ebf3fb"))
            self.field("BodyQuick", 4,self.y,477,18)
            self.text(486,self.y+12,"FORMS  ›",9,TEAL,True)
            self.link("forms",482,self.y,53,18)
            self.y += 21
        class_skills = calc.resolved_class_skills() | effect_class_skills(calc.state.all_rule_features)
        abbreviations = {key: short for key, _, short in ABILITIES}
        ranks = calc.effective_skill_ranks()
        skills = list(s.skills)
        long_names = []
        while skills:
            minimum = 13 if self.live_controls else 15
            if self.y+20+minimum*((len(skills)+1)//2) > 745 and self.y > 62:
                self.start("Skills")
            row_height = max(minimum, min(17, (745-self.y-20)//((len(skills)+1)//2)))
            count = min((745-self.y-20)//row_height, (len(skills)+1)//2)
            for column in range(2):
                x = column*271
                self.band(x, self.y, 264, "Skill")
                self.skill_marker(x+49, self.y+10, GOLD)
                self.text(x+57, self.y+14, "CLASS", 9, GOLD, True)
                for cx, label in ((162, "STAT"), (199, "RANKS"), (242, "TOTAL")):
                    self.centered(x+cx, self.y+14, label, 9, "white", True)
                for j, skill in enumerate(skills[:count]):
                    y = self.y+20+j*row_height
                    if j % 2 == 0:
                        self.p.fillRect(x, y, 264, row_height, QColor(PAPER))
                    name = skill.definition.name
                    key = skill.definition.key
                    is_class = skill.state.class_skill_override
                    if is_class is None:
                        is_class = skill.state.class_skill or key in class_skills or base_skill_key(key) in class_skills
                    if is_class:
                        self.skill_marker(x+8, y+row_height/2, TEAL)
                    self.link(("skill", base_skill_key(key)), x, y, 180 if self.nav else 264, row_height)
                    if self.nav:
                        field=f"Skill{self.number}_{x}_{y}"
                        self.nav.skill_names[field] = base_skill_key(key)
                        self.nav.skills[field]=(skill.ability,skill.result.total if skill.result.usable else None,
                                                int(ranks.get(key, skill.state.ranks)),bool(is_class),skill.result.total)
                        self.field(field,x+221,y,43,row_height-1)
                    if self.nav:
                        self.entry(f"Ranks{self.number}_{x}_{y}", ranks.get(key, skill.state.ranks), x+180,y,38,row_height-1)
                    baseline = y + row_height//2 + 3
                    self.text(x+6, baseline, "", 9)
                    if self.p.fontMetrics().horizontalAdvance(name) > 123:
                        long_names.append(name)
                        name = f"[{len(long_names)}] {name[:14]}..."
                    self.text(x+16, baseline, name, 9)
                    self.centered(x+162, baseline, abbreviations.get(skill.ability, skill.ability[:3].upper()), 9, TEAL, True)
                    if not self.nav:
                        self.centered(x+199, baseline, ranks.get(key, skill.state.ranks))
                    self.p.fillRect(x+221, y, 43, row_height-1, QColor("#dcebe7"))
                    if not self.nav:
                        self.centered(x+242, baseline, f"{skill.result.total:+}" if skill.result.usable else "-", 11, INK, True)
                del skills[:count]
            self.y += 30+count*row_height

        if s.martial_talents or any(a.system == "Sphere" for a in s.spells):
            self.start("Spheres")
        self.moldable_slots(calc)
        self.spheres(s)
        from app.traditional_spellcasting import traditional_spellbook_blocked_by_archetype
        from app.ui.oracle_export import render_oracle
        self.oracle_rules = {}
        blocked = traditional_spellbook_blocked_by_archetype(calc.repository, calc.character_id)
        self.spell_rules = {
            a.id: (a.name, a.notes) for a in s.spells
            if not blocked and a.system != "Sphere" and a.notes
        }
        if not render_oracle(self,s,calc) and not blocked:
            self.section("Spells", ((f"Lv {a.level}   /   {a.name}   /   {a.system}", focus_markers(a.notes))
                                    for a in s.spells if a.system != "Sphere"))
        if shift:
            controls(self)
        imbues = self.sequence_page(s, calc, sequence)
        from app.ui.inquisitor_pdf import render_inquisitor
        inquisitor = render_inquisitor(self,s,calc)
        if not inquisitor:
            self.start("Abilities & equipment")
        self.section("Skill key", (f"[{i}] {name}" for i, name in enumerate(long_names, 1)))
        self.feature_columns(s)
        if inquisitor:
            from app.ui.inquisitor_pdf import huntsmaster_notes
            huntsmaster_notes(self,s)
            self.y = 745
        self.inventory(s, calc)
        if inquisitor:
            render_inquisitor(self,s,calc,companions=True)
        from app.ui.live_sheet import render_familiar
        render_familiar(self, s, calc)
        if appendix:
            self.appendix(s, calc, imbues)
        if self.nav:
            self.interactive_rules(s, attacks)


def export_stats_pdf(repository, character_id, filename, *, appendix=False, interactive=False, rules=None, mobile=False):
    interactive = interactive or mobile
    if interactive:
        from app.ui.export_conditions import Unconditioned
        conditions = [c.name for c in repository.list_conditions(character_id) if c.enabled]
        if conditions:
            repository = Unconditioned(repository)
    snapshot = build_character_sheet_snapshot(repository, character_id)
    sequence = repository.get_prodigy_sequence(character_id)
    calc = CharacterCalculationService(repository, character_id, sequence_active=sequence.active,
                                       sequence_links=sequence.current)
    output = QSaveFile(str(filename))
    if not output.open(QIODevice.OpenModeFlag.WriteOnly):
        raise OSError(output.errorString())
    if interactive:
        from app.ui.pdf_navigation import Navigation
        buffer = QBuffer()
        buffer.open(QIODevice.OpenModeFlag.WriteOnly)
    writer = QPdfWriter(buffer if interactive else output)
    writer.setTitle(snapshot.summary.name + " | Character reference")
    writer.setPageSize(QPageSize(QPageSize.PageSizeId.A4))
    writer.setResolution(288)
    painter = QPainter(writer)
    if not painter.isActive():
        raise OSError("Unable to start PDF export.")
    try:
        painter.setWindow(-20, -20, 575, 822)
        ref = Reference(writer, painter, snapshot.summary.name)
        ref.rules = set(RULE_SECTIONS) if rules is None else set(rules)
        if interactive:
            nav = ref.nav = Navigation(painter, writer)
            nav.conditions = conditions
            nav.rest_fields = {}
            ref.live_controls = interactive
            nav.gates, nav.imbues, nav.returns = [], {}, set()
            nav.entries, nav.pools = {}, {}
            nav.oracle_dcs = {}
            nav.sphere_headers = {}
            nav.skills = {}
        ref.render(snapshot, calc, sequence, appendix or interactive)
        pages = ref.number
        del ref
    finally:
        painter.end()
    del painter, writer
    if interactive:
        buffer.close()
        from app.ui.live_sheet import finish
        data = finish(nav.write(bytes(buffer.data())), nav, repository, character_id, snapshot, sequence, mobile)
        if output.write(data) != len(data):
            raise OSError(output.errorString())
    if not output.commit():
        raise OSError(output.errorString())
    return pages
