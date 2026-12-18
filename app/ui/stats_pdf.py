"""Print-first A4 character reference, independent of widget geometry."""
from PySide6.QtCore import QIODevice, QSaveFile
from PySide6.QtGui import QColor, QFont, QPageSize, QPainter, QPdfWriter, QTextDocumentFragment
from app.content import feat_entry, trait_entry, magic_entry, martial_entry, magic_entries, martial_entries
from app.reference_rules import FEAT_REFERENCE_TEXT, sequence_reference

from app.models import ABILITIES
from app.rules import total_bab, prodigy_level
from app.drawback_rules import sphere_package_access
from app.exploitant_rules import exploitant_level
from app.prodigy_content import SPHERE_IMBUES, sphere_imbues
from app.services.character_calculations import CharacterCalculationService
from app.services.sheet_presentation import build_character_sheet_snapshot

INK, TEAL, PAPER, GOLD = "#172f38", "#14665f", "#eff4f1", "#ebba75"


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


def description(record, lookup, fallback=()):
    entry = lookup(record.catalog_key) if record.catalog_key else None
    if not entry and not record.notes:
        matches = [e for e in fallback if e["name"].split(" (")[0].casefold() == record.name.casefold()]
        if len(matches) == 1:
            entry = matches[0]
    entry = entry or {}
    body = entry.get("description") or record.notes or "No description recorded."
    if entry.get("full_rules") is False:
        body = FEAT_REFERENCE_TEXT.get(record.catalog_key, "Catalog summary: " + body) + "\n" + record.source_url
    prereq = entry.get("prerequisites") or record.prerequisites
    if prereq:
        yield f"Prerequisites: {prereq}"
    lines = iter(body.splitlines())
    for line in lines:
        yield line
        if line == "Table: Practitioner Unarmed Damage":
            for _ in range(7):
                yield "    /    ".join(next(lines, "") for _ in range(4))


class Reference:
    def __init__(self, writer, painter, name):
        self.writer, self.p, self.name = writer, painter, name
        self.number = 0

    def text(self, x, y, value, size=10, color=INK, bold=False, serif=False):
        font = QFont("Georgia" if serif else "Segoe UI")
        font.setPixelSize(size)
        font.setBold(bold)
        self.p.setFont(font)
        self.p.setPen(QColor(color))
        self.p.drawText(x, y, str(value))

    def band(self, x, y, width, title):
        self.p.fillRect(x, y, width, 20, QColor(TEAL))
        self.text(x+7, y+14, title.upper(), 10, "white", True)

    def start(self, title):
        if self.number and not self.writer.newPage():
            raise OSError("Unable to create the next PDF page.")
        self.number += 1
        self.p.fillRect(0, 0, 535, 52, QColor(INK))
        heading = self.name if self.number == 1 else title
        self.p.fillRect(0, 0, 5, 52, QColor(GOLD))
        size = 20
        while size > 9:
            self.text(0, 0, "", size, "white", True, True)
            if self.p.fontMetrics().horizontalAdvance(heading) <= 315:
                break
            size -= 1
        self.text(14, 33, heading, size, "white", True, True)
        self.p.fillRect(0, 752, 535, 1, QColor(TEAL))
        self.text(479, 768, f"PAGE   {self.number:02}", 10, TEAL, True)
        self.y = 62

    def section(self, title, rows, height=18, *, prose=False):
        # Wrap even unbroken custom names. Repeat the heading on overflow.
        first = True
        for index, row in enumerate(rows):
            remaining = row.strip()
            while remaining:
                if self.y + height + (20 if first else 0) > 745:
                    self.start("Rules appendix" if prose else "Reference")
                    first = True
                if first:
                    self.band(0, self.y, 535, title)
                    self.y += 20
                    first = False
                if not prose and not index % 2:
                    self.p.fillRect(0, self.y, 535, height, QColor(PAPER))
                self.text(7, self.y+13, "", 11)
                metrics = self.p.fontMetrics()
                n = min(len(remaining), 130)
                while n > 1 and metrics.horizontalAdvance(remaining[:n]) > 518:
                    n -= 1
                if n < len(remaining):
                    n = max(0, remaining.rfind(" ", 0, n+1)) or n
                self.text(7, self.y+height//2+4, remaining[:n], 11)
                remaining = remaining[n:].lstrip()
                self.y += height
        if not first:
            self.y += 9

    def appendix(self, s, calc, imbues):
        self.start("Rules appendix")
        for kind, sphere, records in sphere_groups(s):
            lookup, entries = (magic_entry, magic_entries) if kind == "Magic" else (martial_entry, martial_entries)
            for a in records:
                self.section(f"{sphere}   /   {a.name}", description(a, lookup, entries(sphere)), 15, prose=True)
        for family, records, lookup in (("Feat", s.feats, feat_entry), ("Trait", s.traits, trait_entry)):
            for a in records:
                self.section(f"{family}   /   {a.name}", description(a, lookup), 15, prose=True)
        if not prodigy_level(s.classes):
            return
        self.start("Sequence rules")
        options = calc.repository.list_sequence_options(calc.character_id)
        prefixes = tuple(o.name.casefold() + ":" for o in options if o.built_in and not o.sphere)
        seen = set()
        for feature in s.class_features:
            if "sequence" not in feature.name.casefold() or feature.description in seen:
                continue
            seen.add(feature.description)
            body = feature.description
            if feature.name.casefold() == "imbue sequence":
                body = body.split("\n\n")[0]
            lines = body.splitlines()
            if feature.name.casefold().startswith("sequence ("):
                lines = [line for line in lines if not line.casefold().startswith(prefixes)]
            self.section(feature.name, lines, 14, prose=True)
        for kind in ("Imbue", "Opener", "Link", "Finisher"):
            for a in imbues if kind == "Imbue" else (o for o in options if o.option_type == kind):
                ref = sequence_reference(a.name, a.sphere)
                if ref and (kind == "Imbue" or a.built_in):
                    body = QTextDocumentFragment.fromHtml(ref["html"]).toPlainText()
                else:
                    body = a.description if kind == "Imbue" else a.notes
                title = "   /   ".join(filter(None, (kind, a.sphere, a.name)))
                self.section(title, (body or "No description recorded.").splitlines(), 14, prose=True)

    def sequence_page(self, s, calc, sequence):
        level = prodigy_level(s.classes)
        if not level:
            return
        self.start("Prodigy   /   Sequence")
        owned = {a.school_or_sphere for a in s.spells if a.catalog_category == "Base Sphere"}
        imbues = sphere_imbues(owned, sphere_package_access(s.spells)) if level >= 2 else ()
        selected = next((a.name for a in imbues if a.key == sequence.imbue_key), "None")
        status = "Active" if sequence.active else "Inactive"
        self.section(f"{status}   /   Links {sequence.current} of {sequence.maximum}   /   Imbue: {selected}",
                     (f"{a.sphere}   /   {a.name}: {a.description}" for a in imbues))
        options = calc.repository.list_sequence_options(calc.character_id)
        magic = {a.sphere.casefold() for a in SPHERE_IMBUES}
        exploitant = exploitant_level(calc.repository, calc.character_id)
        for kind in ("Opener", "Link", "Finisher"):
            rows = []
            for a in options:
                if a.option_type != kind:
                    continue
                source = a.sphere
                if kind == "Finisher" and source.casefold() in magic:
                    source += " imbue"
                cost = ""
                if kind == "Finisher":
                    cost = f"{a.minimum_links} links" if a.minimum_links else ""
                    if exploitant:
                        cost = f"Spend {cost}" if cost else "All links"
                rows.append("   /   ".join(filter(None, (a.name, source, a.action, cost))))
            self.section(kind + "s", rows, height=16)
        return imbues

    def render(self, s, calc, sequence, appendix):
        self.start("Field sheet")
        classes = "  /  ".join(f"{c.class_name} {c.level}" for c in s.classes)
        identity = "   ·   ".join(filter(None, (s.details.race, s.details.size, s.details.alignment, classes)))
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
            x = j*89
            self.p.fillRect(x, self.y, 87, 47, QColor(PAPER))
            self.text(x+6, self.y+14, label.upper(), 10, TEAL, True)
            self.text(x+6, self.y+37, value, 16, INK, True, True)
        self.y += 52
        self.text(5, self.y+10, f"Temporary HP  {hp.temporary}     /     Nonlethal  {hp.nonlethal}", 11)
        self.y += 21
        for j, (key, _, short) in enumerate(ABILITIES):
            a = s.abilities[key]
            x = j*89
            self.p.fillRect(x, self.y, 87, 33, QColor(INK))
            self.text(x+5, self.y+21, short, 10, GOLD, True)
            self.text(x+32, self.y+22, a.total, 14, "white", True)
            self.text(x+58, self.y+22, f"{a.ability_modifier:+}", 13, "white")
        self.y += 39
        self.section("Saving throws   /   Maneuvers", [
            f"Fortitude  {combat['fortitude']:+}       Reflex  {combat['reflex']:+}       Will  {combat['will']:+}             BAB  {total_bab(s.classes):+}       CMB  {combat['cmb']:+}       CMD  {combat['cmd']}"])
        moves = calc.movement_results()
        resources = [f"{k[:-6].title()} {v} ft" for k,v in moves.items()
                     if k.endswith("_speed") and k != "land_speed" and v]
        if s.martial_talents:
            focus = s.martial_focus
            self.p.fillRect(335, 11, 188, 30, QColor(PAPER))
            self.p.fillRect(345, 20, 12, 12, QColor(TEAL if focus.current else "#af4533"))
            self.text(364, 30, f"MARTIAL FOCUS   {focus.current} / {focus.maximum}", 11, INK, True)
        if prodigy_level(s.classes):
            resources.append(f"Links  {sequence.current}/{sequence.maximum}")
        if s.casting.spell_points_maximum or any(t.system == "Sphere" for t in s.spells):
            resources.append(f"SP  {s.casting_profile.spell_points_current}/{s.casting.spell_points_maximum}    CL  {s.casting.caster_level}    DC  {s.casting.save_dc}    MSB  {s.casting.magic_skill_bonus:+}    MSD  {s.casting.magic_skill_defense}")
        resources.extend(c.name for c in s.conditions if c.enabled)
        self.section("Movement & resources", ["  /  ".join(resources)])
        self.section("Attacks   /   Hit   /   Damage   /   Critical", (
            f"{a.record.name}     {a.result.attack_bonus:+}     {a.result.damage_display}     {a.record.critical}"
            for a in s.attacks if calc.attack_is_visible(a.record)))
        ranks = calc.effective_skill_ranks()
        skills = list(s.skills)
        long_names = []
        while skills:
            if self.y > 580:
                self.start("Skills")
            count = min((745-self.y-20)//17, (len(skills)+1)//2)
            for column in range(2):
                x = column*271
                self.band(x, self.y, 264, "Skill")
                self.text(x+170, self.y+14, "RANKS     TOTAL", 10, "white", True)
                for j, skill in enumerate(skills[:count]):
                    y = self.y+20+j*17
                    if j % 2 == 0:
                        self.p.fillRect(x, y, 264, 17, QColor(PAPER))
                    name = skill.definition.name
                    self.text(x+6, y+12, "", 10)
                    if self.p.fontMetrics().horizontalAdvance(name) > 160:
                        long_names.append(name)
                        name = f"[{len(long_names)}] {name[:14]}..."
                    self.text(x+6, y+12, name, 10)
                    self.text(x+183, y+12, ranks.get(skill.definition.key, skill.state.ranks))
                    self.text(x+229, y+12, f"{skill.result.total:+}" if skill.result.usable else "-", 11, TEAL, True)
                del skills[:count]
            self.y += 30+count*17

        if self.y > 480:
            self.start("Reference")
        self.section("Skill key", (f"[{i}] {name}" for i, name in enumerate(long_names, 1)))
        features = {}
        for a in s.class_features:
            features.setdefault((a.level, a.name.casefold()), f"Lv {a.level}   /   {a.name}")
        self.section("Class features", features.values())
        self.section("Feats", (a.name for a in s.feats))
        self.section("Traits", (a.name for a in s.traits))
        for kind, sphere, records in sphere_groups(s):
            if self.y + 29 + min(6, len(records))*18 > 745:
                self.start("Spheres & equipment")
            self.section(f"{kind}   /   {sphere}", (a.name for a in records))
        self.section("Spells", (f"Lv {a.level}   /   {a.name}   /   {a.system}" for a in s.spells if a.system != "Sphere"))
        for worn, title in ((True, "Equipped"), (False, "Inventory")):
            self.section(title, (f"{a.quantity} x    {a.name}" for a in s.equipment if a.equipped == worn))
        c = s.currency
        self.section("Wealth & load", [f"{c.platinum} pp     {c.gold} gp     {c.silver} sp     {c.copper} cp          /          {s.total_weight:g} lb"])
        imbues = self.sequence_page(s, calc, sequence)
        if appendix:
            self.appendix(s, calc, imbues)


def export_stats_pdf(repository, character_id, filename, *, appendix=False):
    snapshot = build_character_sheet_snapshot(repository, character_id)
    sequence = repository.get_prodigy_sequence(character_id)
    calc = CharacterCalculationService(repository, character_id, sequence_active=sequence.active,
                                       sequence_links=sequence.current)
    output = QSaveFile(str(filename))
    if not output.open(QIODevice.OpenModeFlag.WriteOnly):
        raise OSError(output.errorString())
    writer = QPdfWriter(output)
    writer.setTitle(snapshot.summary.name + " | Character reference")
    writer.setPageSize(QPageSize(QPageSize.PageSizeId.A4))
    writer.setResolution(288)
    painter = QPainter(writer)
    if not painter.isActive():
        raise OSError("Unable to start PDF export.")
    try:
        painter.setWindow(-20, -20, 575, 822)
        ref = Reference(writer, painter, snapshot.summary.name)
        ref.render(snapshot, calc, sequence, appendix)
        pages = ref.number
        del ref
    finally:
        painter.end()
    del painter, writer
    if not output.commit():
        raise OSError(output.errorString())
    return pages
