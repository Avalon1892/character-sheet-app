"""Print live Inquisitor trackers and the Sacred Huntsmaster's companion."""
import json
from app.animal_companion_rules import (
    companion_entry, companion_progression, calculate_companion_statistics,
)
from app.class_feature_systems import resolve_class_feature_modules
from app.content import archetype_entry
from app.martial_book import FOCUS_NONE


def saved(text, default):
    try:
        value = json.loads(text)
    except (ValueError, TypeError):
        return default
    return value if isinstance(value, type(default)) else default


def companion_data(repo, cid, owner):
    record = repo.get_animal_companion(cid)
    entry = companion_entry(record.species_key)
    details = saved(record.details_json, {})
    feats = saved(record.feats_json, [])
    level = record.effective_level_override
    if level is None:
        level = max(1, owner.level + record.effective_level_adjustment)
    stats = calculate_companion_statistics(
        entry, companion_progression(level),
        ability_overrides=saved(record.ability_overrides_json, {}),
        ability_increases=details.get("ability_increases") or {},
        skill_ranks=saved(record.skill_ranks_json, {}), details=details, feats=feats,
    )
    species = (entry or {}).get("name") or details.get("custom_species_name") or "Custom animal"
    return record, stats, species, feats


def phone_companion(repo, cid, snapshot):
    keys = repo.list_class_archetype_keys(cid)
    for owner in snapshot.classes:
        if any(k.endswith(":sacred-huntsmaster") for k in keys.get(owner.id, ())):
            return companion_data(repo, cid, owner)


class CompanionCard:
    """Shared print geometry and editable fields for both kinds of companion."""

    def __init__(self, sheet, kind, name, level, accent, tint):
        from PySide6.QtGui import QColor
        self.s = sheet
        self.kind = kind
        self.accent = accent
        self.tint = tint
        self.fill = lambda x,y,w,h,c: sheet.p.fillRect(x,y,w,h,QColor(c))
        self.room(150)
        y = sheet.y
        self.fill(0,y,535,42,accent)
        self.fill(0,y,4,42,"#dfb96f")
        sheet.text(13,y+13,kind.upper(),9,"#ffffff",True)
        sheet.text(13,y+34,name,18,"white",True,True)
        sheet.text(444,y+25,"LEVEL",10,"white",True)
        self.value("Badge",level,485,y+8,38,26)
        sheet.y += 42

    def room(self, height):
        if self.s.y + height > 745:
            self.s.start("Companions")

    def value(self, style, value, x, y, w, h):
        key = f"{style}_{self.kind.replace(' ', '')}_{self.s.number}_{x}_{y}"
        self.s.entry(key,value,x,y,w,h)
        if self.s.live_controls and style in ("CurrentLife", "MaximumLife", "PetTemp"):
            self.s.nav.rest_fields.setdefault(self.kind, {})[style] = key
        if not self.s.nav:
            if style == "Detail":
                self.s.text(x,y+12,value,10)
            else:
                self.s.centered(x+w//2,y+h//2+4,str(value),12,"white" if style=="Badge" else "#142e38",True)

    def strip(self, cells, primary=False):
        self.room(39)
        y = self.s.y
        for i,(label,value) in enumerate(cells):
            x = i*535//len(cells)
            w = (i+1)*535//len(cells)-x
            hp = label=="HP"
            self.fill(x,y,w-1,36,"#f8e3e6" if hp else self.tint if primary else "#f5f4ed")
            self.s.centered(x+w//2,y+11,label.upper(),9,"#99354a" if hp else self.accent,True)
            if hp:
                current, maximum = value
                mid = x+w//2
                self.value("CurrentLife",current,x+2,y+12,w//2-6,23)
                self.s.centered(mid,y+28,"/",13,"#99354a",True)
                self.value("MaximumLife",maximum,mid+4,y+12,w//2-6,23)
            else:
                self.value("PetTemp" if label=="Temp" else "Vital" if primary else "PetStat",value,x+2,y+12,w-5,23)
        self.s.y += 38

    def notes(self, rows):
        for label,value in rows:
            for i,line in enumerate(list(self.s.wrapped(str(value),375,11)) or [""]):
                self.room(19)
                y = self.s.y
                self.fill(0,y,122,18,self.tint)
                self.fill(122,y+17,413,1,"#dae3e2")
                if not i:
                    self.s.text(8,y+13,label,10,self.accent,True)
                self.value("Detail",line,130,y,399,17)
                self.s.y += 19

    def combat(self, stats, abilities):
        self.strip(abilities)
        self.strip([*( (k,v) for k,v in stats.saves.items()),("BAB",stats.base_attack_bonus),
                    ("CMB",stats.cmb),("CMD",stats.cmd)],True)

    def attacks(self, stats):
        for i,a in enumerate(stats.attacks):
            if not i or self.s.y+20>745:
                self.room(42)
                self.s.band(0,self.s.y,535,"Natural attacks",self.accent)
                self.s.centered(314,self.s.y+14,"TO HIT",9,"white",True)
                self.s.centered(457,self.s.y+14,"DAMAGE",9,"white",True)
                self.s.y += 20
            y=self.s.y
            self.fill(0,y,535,19,self.tint if not i%2 else "#f6f7f4")
            self.value("Detail",a.name.capitalize(),8,y+1,231,17)
            self.value("PetStat",f"{a.attack_bonus:+}",252,y,124,19)
            self.value("PetStat",a.damage,382,y,150,19)
            self.s.y+=20

    def skills(self, skills):
        for i in range(0,len(skills),3):
            self.room(20)
            y=self.s.y
            for j,a in enumerate(skills[i:i+3]):
                x=j*179
                self.fill(x,y,176,19,self.tint)
                self.s.text(x+7,y+13,a.name,10,self.accent,True)
                self.value("PetStat",f"{a.total:+}",x+131,y,42,19)
            self.s.y+=20


def huntsmaster_notes(ref, snapshot):
    from PySide6.QtGui import QColor

    features = {a.name for a in snapshot.class_features if a.class_name == "Sacred Huntsmaster"}
    rows = [
        ("Animal Companion", "Use your inquisitor level as your hunter level for companion progression."),
        ("Hunter Tactics", "Your companion gains your teamwork feats without needing their prerequisites."),
        ("Animal Focus", "Swift action: take on an animal aspect. Use your inquisitor level as your hunter level."),
    ]
    rows = [(name, text) for name, text in rows if name in features]
    if not rows:
        return
    if ref.y + 35 + 48*len(rows) > 745:
        ref.start("Special Abilities")
    ref.y += 8
    ref.band(0,ref.y,535,"Companion bond")
    ref.y += 24
    for name, text in rows:
        lines = list(ref.wrapped(text,382,11))
        height = 16 + 14*len(lines)
        ref.p.fillRect(0,ref.y,535,height,QColor("#f1f6f4"))
        ref.p.fillRect(0,ref.y,132,height,QColor("#dcece7"))
        ref.text(7,ref.y+19,name,11,"#11675f",True)
        for i,line in enumerate(lines):
            ref.text(142,ref.y+19+i*14,line,11)
        ref.y += height+3


def huntsmaster_panel(ref, owner, names, resources, companion):
    from PySide6.QtGui import QColor

    y = ref.y
    ref.p.fillRect(0,y,535,42,QColor("#e2f0ec"))
    ref.p.fillRect(0,y,4,42,QColor("#11675f"))
    ref.text(12,y+17,"Sacred Huntsmaster",15,"#12353b",True,True)
    ref.text(12,y+33,f"INQUISITOR   /   LEVEL {owner.level}",9,"#11675f",True)
    ref.text(277,y+14,"ANIMAL COMPANION",9,"#11675f",True)
    lines = list(ref.wrapped(companion,222,11)) or ["—"]
    for i,line in enumerate(lines):
        ref.text(277,y+30+i*14,line,11,"#12353b",True)
    ref.y = y+34+14*len(lines)
    for name in names:
        if name != "Sacred Huntsmaster":
            ref.text(7,ref.y+12,name,11,"#355779",True)
            ref.y += 19
    ref.band(0,ref.y,535,"Ability trackers","#355779")
    ref.y += 23
    right = False
    for i,a in enumerate(resources):
        label = a.name + (": " + ", ".join(a.choices) if a.choices else "")
        ref.text(0,0,"",10,"#355779",True)
        width = ref.p.fontMetrics().horizontalAdvance(f"{label.upper()}   {a.current}/{a.maximum}")
        wide = not a.tracks_uses or width+18+16*a.maximum > 264
        if wide and right:
            ref.y += 30
            right = False
        x, w = (271 if right else 0), (535 if wide else 264)
        if ref.y > 705:
            ref.start("Special Abilities")
        ref.p.fillRect(x,ref.y,w,26,QColor("#edf3f8"))
        if a.tracks_uses:
            if width > 475:
                for line in ref.wrapped(label,520):
                    ref.text(6,ref.y+14,line,11)
                    ref.y += 17
                label = a.name
            ref.tracker(label,a.current,a.maximum,x,w,"#20558e",f"Pool{i}")
        else:
            ref.text(x+6,ref.y+16,label + ("   /   Active" if a.active else "   /   Inactive"),11)
        right = not (right or wide)
        if not right:
            ref.y += 30
    ref.y += 37 if right else 7


def render_inquisitor(ref, s, calc, companions=False):
    repo, cid = calc.repository, calc.character_id
    owners = [c for c in s.classes if c.preset_key in {"inquisitor", "pathfinder-class:inquisitor"}]
    if not owners:
        return
    by_id = repo.list_class_archetype_keys(cid)
    modules = resolve_class_feature_modules(repo, cid, {
        key: ability.ability_modifier for key, ability in s.abilities.items()
    })
    for owner in owners:
        keys = by_id.get(owner.id, ())
        hunts = any(k.endswith(":sacred-huntsmaster") for k in keys)
        if not hunts and not any(k.endswith(":champion-inquisitor") for k in keys):
            continue
        if not companions:
            names = [(archetype_entry(k) or {}).get("name", k) for k in keys]
            ref.start("Special Abilities")
            if hunts:
                record, _, species, _ = companion_data(repo, cid, owner)
                resources = [a for m in modules if m.class_level_id == owner.id for a in m.resources]
                huntsmaster_panel(ref,owner,names,resources,record.name or species)
                return True
            ref.band(0, ref.y, 535, "    /    ".join(names))
            ref.y += 23
            for i,a in enumerate(a for m in modules if m.class_level_id == owner.id for a in m.resources):
                if a.tracks_uses:
                    label = a.name + (": " + ", ".join(a.choices) if a.choices else "")
                    ref.tracker(label,a.current,a.maximum,0,535,"#14665f",f"Pool{i}")
                    ref.y += 27
                else:
                    ref.section(a.name, ["Active" if a.active else "Inactive"])
                    if a.choices:
                        ref.section("Selected", [", ".join(a.choices)])
            return True
        if not hunts:
            continue
        record, stats, species, feats = companion_data(repo, cid, owner)
        level = stats.progression.level
        ref.start("Companions")
        card = CompanionCard(ref,"Animal companion",record.name or species,level,"#11675f","#e2f0ec")
        speed = " / ".join(f"{mode.title()} {v} ft" for mode,v in stats.speeds.items() if v)
        card.strip([("Species",species),("Size",stats.size),("Hit dice",stats.progression.hit_dice),("Speed",speed)])
        card.strip([("HP",(record.current_hp,stats.maximum_hp)),("Temp",record.temporary_hp),
                    ("AC",stats.armor_class),("Touch",stats.touch_ac),("Flat-footed",stats.flat_footed_ac),
                    ("Natural",stats.natural_armor)],True)
        card.combat(stats,[(k[:3],f"{v} ({stats.ability_modifiers[k]:+})") for k,v in stats.ability_scores.items()])
        card.attacks(stats)
        ref.y+=4
        card.skills(stats.skills)
        ref.y+=5
        training = [
            (f"Feats  {len(feats)} / {stats.progression.feats}",", ".join(feats)),
            ("Tricks",", ".join(saved(record.tricks_json, []))),
            ("Special abilities",", ".join([*stats.progression.special,*saved(record.special_abilities_json, [])])),
            ("Qualities",stats.special_qualities),
        ]
        if owner.level>=3:
            training.append(("Hunter tactics",", ".join(a.name for a in s.feats if "teamwork" in a.catalog_category.casefold())))
        if owner.level>=4:
            training.append(("Animal focus",""))
        if owner.level>=17:
            training.append(("Second aspect",""))
        if record.notes:
            training.append(("Notes",record.notes))
        card.notes(training)
