import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtPdf import QPdfDocument
from PySide6.QtGui import QFontDatabase
from PySide6.QtWidgets import QApplication

from app.database import CharacterRepository
from app.ui.stats_pdf import export_stats_pdf


def test_oracle_export_slots_choices_and_sphere_replacement(tmp_path):
    from pypdf import PdfReader
    from app.class_choice_rules import resolve_class_choice_slots, class_choice_selection_record
    from app.class_granted_spells import synchronize_class_granted_spells

    app = pdf_application()
    repo = CharacterRepository(tmp_path / "oracle.db")
    cid = repo.create_character("Iris", "Pathfinder 1e")
    owner = repo.add_class_level(cid,"Oracle",5,"3/4","Poor","Poor","Good",
                                 "pathfinder-class:oracle",8,30)
    repo.update_ability_score(cid,"charisma",18)
    for slot in resolve_class_choice_slots(repo,cid):
        for choice in slot.options:
            if choice.name in {"Flame Mystery","Haunted Curse","Cure"}:
                repo.save_class_feature_selection(class_choice_selection_record(cid,slot,(choice.key,)))
    synchronize_class_granted_spells(repo,cid)
    repo.set_spontaneous_slot_uses(cid,owner,1,2)
    path = tmp_path / "oracle.pdf"
    export_stats_pdf(repo,cid,path,interactive=True,rules={"Spell","Classes"})
    pdf = PdfReader(path)
    fields = pdf.get_fields()
    assert fields["OracleDC1"]["/V"] == "DC 15"
    assert fields["PoolOracle1"]["/V"] == "Slots 5/7"
    assert fields["PoolOracle1_5"]["/V"] == "/Yes"
    assert fields["PoolOracle1_6"]["/V"] == "/Off"
    page = pdf.pages[1]
    assert "Flame Mystery" in page.extract_text().replace("\t"," ")
    assert any("/Dest" in a.get_object() for a in page["/Annots"])
    phone = tmp_path / "oracle.html"
    export_stats_pdf(repo,cid,phone,mobile=True,rules=set())
    markup = phone.read_text(encoding="utf-8")
    assert 'data-key="PoolOracle1_5"' in markup and 'data-key="OracleDC1"' in markup
    repo.set_class_archetype_keys(cid,owner,("spheres-archetype:pathfinder-class:oracle:sphere-oracle",))
    sphere = tmp_path / "sphere.pdf"
    export_stats_pdf(repo,cid,sphere,interactive=True,rules={"Spell"})
    assert not any(key.startswith("PoolOracle") for key in PdfReader(sphere).get_fields())
    repo.close()


def test_export_picker_without_character_does_not_assume_prodigy(monkeypatch):
    from PySide6.QtWidgets import QDialog
    from app.ui.stats_pdf import RULE_SECTIONS, choose_rules

    app = QApplication.instance() or QApplication([])
    monkeypatch.setattr(QDialog, "exec", lambda self: QDialog.DialogCode.Accepted)
    assert choose_rules(None) == set(RULE_SECTIONS) - {"Skills", "Sequence", "Moldable"}


def test_export_options_follow_character_in_both_formats(tmp_path, monkeypatch):
    from PySide6.QtWidgets import QCheckBox, QDialog, QPushButton, QTabWidget, QWidget
    from app.ui.stats_pdf import choose_rules
    from app.ui.blank_sheet import BlankSheet

    app = pdf_application()
    repo = CharacterRepository(tmp_path / "options.db")
    parent = QWidget()
    parent.repository = repo
    cid = repo.create_character("Iris", "Spheres")
    character = repo.list_characters()[0]

    def select_all(dialog):
        assert not dialog.findChild(QCheckBox, "referenceSkills").isChecked()
        assert not dialog.findChild(QCheckBox, "referenceMoldable")
        next(b for b in dialog.findChildren(QPushButton) if b.text() == "Select all").click()
        return QDialog.DialogCode.Accepted

    monkeypatch.setattr(QDialog, "exec", select_all)
    for mobile in (True, False):
        assert choose_rules(parent, character=character, mobile=mobile) == {"Skills"}
    repo.add_class_level(cid, "Prodigy", 3, "3/4", "Poor", "Good", "Good", "prodigy", 8, 18)
    assert "Sequence" in choose_rules(parent, character=character)

    def blank(dialog):
        dialog.findChild(QTabWidget).setCurrentIndex(1)
        return QDialog.DialogCode.Accepted

    monkeypatch.setattr(QDialog, "exec", blank)
    assert choose_rules(parent, character=character, mobile=True) == BlankSheet()
    repo.close()


def test_drawback_and_full_sequence_text():
    from app.models import Spell, SequenceOption
    from app.ui.stats_pdf import drawback_summary, sequence_paragraphs
    warp = Spell(1, "Personal Warp", "Sphere", catalog_key="warp:drawback:personal-warp")
    assert "targeting others" in drawback_summary(warp, lambda _: None)
    action = SequenceOption(2, "Arcane Apocalypse", "Finisher", built_in=True, notes="Fast casting")
    lines = sequence_paragraphs(action)
    assert len(lines) == 3
    assert all(f"{n} link finisher" in line for n,line in zip((5,7,9),lines))
    assert "1 standard action" in lines[-1]


def test_sphere_ranges_with_drawbacks():
    from app.models import Spell
    from app.spell_rules import sphere_effect_range
    from app.ui.stats_pdf import magic_fields
    from dataclasses import replace

    teleport = Spell(1, "Teleport", "Sphere", school_or_sphere="Warp")
    personal = replace(teleport, name="Personal Warp", catalog_category="Drawback")
    short = replace(personal, name="Short Teleport")
    assert sphere_effect_range(teleport, [personal], "Close") == "Self: Close / Medium"
    assert sphere_effect_range(teleport, [short], "Close") == "10 ft + 5 ft/4 CL"
    assert magic_fields(teleport, [short])[0] == "0"
    blast = replace(teleport, name="Destructive Blast", school_or_sphere="Destruction")
    touch = replace(blast, name="Destructive Touch", catalog_category="Drawback")
    assert sphere_effect_range(blast, [touch], "Close") == "Touch"
    assert sphere_effect_range(blast, [replace(touch, enabled=False)], "Close") == "Close"
    strike = replace(blast, name="Energy Strike (blast shape) [strike]")
    assert sphere_effect_range(strike, [touch], "/") == "Melee reach"


def test_magic_costs_and_action_for_legacy_beacon():
    from app.models import Spell
    from app.ui.stats_pdf import magic_fields
    beacon = Spell(1, "Teleport Beacon", "Sphere", school_or_sphere="Warp", casting_time="Standard")
    assert magic_fields(beacon, [beacon]) == ("1", "Standard")


def test_pdf_skill_roundtrip(tmp_path, monkeypatch):
    from pypdf import PdfReader
    from app.ui import stats_pdf
    app = pdf_application()
    repo = CharacterRepository(tmp_path / "links.db")
    cid = repo.create_character("Iris", "Spheres")
    path = tmp_path / "links.pdf"
    lookup = stats_pdf.skill_reference
    monkeypatch.setattr(stats_pdf, "skill_reference", lambda key: lookup(key) if key == "acrobatics" else None)
    export_stats_pdf(repo, cid, path, interactive=True)
    pdf = PdfReader(path)
    target = pdf.pages[0]["/Annots"][0].get_object()["/Dest"][0].get_object()
    assert "Acrobatics" in pdf.pages[pdf.get_page_number(target)].extract_text()
    assert pdf.get_page_number(target["/Annots"][0].get_object()["/Dest"][0].get_object()) == 0
    minimal = tmp_path / "without-skills.pdf"
    count = export_stats_pdf(repo, cid, minimal, interactive=True, rules={"Magic", "Feat"})
    assert count < len(pdf.pages)
    reader = PdfReader(minimal)
    assert not any(a.get_object()["/Subtype"] == "/Link" for a in reader.pages[0]["/Annots"])
    assert reader.get_fields()["Temp"]["/V"] == ""
    assert reader.get_fields()["Focus"]["/FT"] == "/Btn"
    assert reader.get_fields()["Speed"]["/V"].endswith(" ft")
    assert all(any("/Dest" in a.get_object() for a in page.get("/Annots", []))
               for page in pdf.pages if "BACK TO SHEET" in page.extract_text())
    phone = tmp_path / "phone.html"
    export_stats_pdf(repo, cid, phone, mobile=True, rules={"Skills"})
    markup = phone.read_text(encoding="utf-8")
    assert '<header>' not in markup
    assert 'data-key="HP"' in markup and 'class="return"' in markup
    assert 'Read-only preview' in markup
    assert '<nav>' not in markup and 'resetSheet' not in markup
    assert 'value="' in markup.split('data-key="HP"',1)[1].split('>',1)[0]
    assert 'history.back()' not in markup
    assert 'data-key="CoinGP"' in markup and 'data-key="Gear' in markup
    assert 'data-key="HitBlank0"' in markup and 'data-key="Skill' in markup
    assert 'data-key="HitBlank2"' in markup
    assert "CoinGP" in reader.get_fields()
    assert "Heart39" in reader.get_fields()
    assert reader.get_fields()["HealthDivider"]["/Ff"] & 1
    assert "/" not in reader.get_fields()["MaxHP"]["/V"]
    assert '<output aria-label="HealthDivider"' in markup
    from app.ui.live_sheet import marker_art
    for key in ("SP1","Pool0_1","Link1_1","Imbue:example"):
        assert marker_art(key,True) != marker_art(key,False)
        assert "BT " not in marker_art(key,True)
    assert not reader.get_fields()["Statac"].get("/Ff",0) & 1
    assert any(k.startswith("Ranks") for k in reader.get_fields())
    assert 'data-key="Scoredexterity"' in markup
    score = next(a.get_object() for a in reader.pages[0]["/Annots"]
                 if a.get_object().get("/T") == "Scoredexterity")
    assert not score["/Ff"] & 1
    assert "adjusted(" in score["/AA"]["/V"]["/JS"]
    repo.close()


def test_export_existing_items_attacks_and_free_row(tmp_path):
    from pypdf import PdfReader
    app = pdf_application()
    repo = CharacterRepository(tmp_path / "gear.db")
    cid = repo.create_character("Iris", "Spheres")
    repo.add_equipment(cid,"Rope","Gear",2,3.5,False,0,"armor",None,"",value_gp=4)
    for name in ("Bite","Claw"):
        repo.add_attack(cid,name,"Melee","strength",1,"1d6","strength",1,2,"20/x2","")
    path = tmp_path / "gear.pdf"
    export_stats_pdf(repo,cid,path,interactive=True,rules=set())
    fields = PdfReader(path).get_fields()
    assert [fields[f"Item0_{i}"]["/V"] for i in (0,2,3,4)] == ["Rope","2","7","8.00"]
    assert fields["Attack0_0"]["/V"] == "Bite"
    assert fields["Attack2_0"]["/V"] == fields["HitBlank0"]["/V"] == ""
    for key,field in fields.items():
        if key.startswith(("Item","Attack","Hit","Damage")):
            assert not field["/Ff"] & 1
    repo.close()


def test_sequence_actions_grouped_by_type_then_source():
    from app.models import SequenceOption
    from app.ui.stats_pdf import sequence_groups
    actions = [SequenceOption(1, "Healing Burst", "Finisher", "Life"),
               SequenceOption(2, "Ready for Action", "Opener", "Boxing"),
               SequenceOption(3, "Focus", "Finisher"),
               SequenceOption(4, "Attack", "Opener"),
               SequenceOption(5, "Focus", "Link", "Open Hand"),
               SequenceOption(6, "Hit the Floor", "Finisher", "Open Hand")]
    assert [(kind, [(source, a.id) for source, a in group]) for kind, group in sequence_groups(actions)] == [
        ("Opener", [("Prodigy", 4), ("Martial", 2)]),
        ("Link", [("Martial", 5)]),
        ("Finisher", [("Prodigy", 3), ("Martial", 6), ("Magic", 1)])]


def test_martial_dc_and_choice_in_exports(tmp_path):
    from pypdf import PdfReader
    app = pdf_application()
    repo = CharacterRepository(tmp_path / "dc.db")
    cid = repo.create_character("Iris", "Spheres")
    repo.add_class_level(cid, "Prodigy", 5, "3/4", "Poor", "Good", "Good",
                         preset_key="prodigy", hit_die=8, hp_gained=30)
    repo.add_martial_talent(cid, "Athletics Sphere", "Athletics", catalog_category="Base Sphere",
                            catalog_key="athletics:base", choice="Run")
    path = tmp_path / "dc.pdf"
    export_stats_pdf(repo, cid, path, interactive=True, rules=set())
    pdf = PdfReader(path)
    value, = [v["/V"] for k, v in pdf.get_fields().items() if k.startswith("MartialDC")]
    assert value.startswith("DC 11  (10 + 1 [BAB/2]")
    from tests.test_alteration_export import pdf_runtime
    widgets = {w["/T"]: w for page in pdf.pages for ref in page.get("/Annots", [])
               if (w := ref.get_object()).get("/T")}
    _, run = pdf_runtime(widgets)
    ability = next(k for k in ("wisdom", "charisma", "intelligence") if value.endswith(k[:3].upper()+")"))
    score = "Score"+ability
    run("event={name:'Validate',target:widgets."+score+",value:'18'}")
    run(str(widgets[score]["/AA"]["/V"]["/JS"]))
    header = next(k for k in widgets if k.startswith("MartialDC"))
    assert run(f"widgets.{header}.value").startswith("DC 15  (10 + 1 [BAB/2] + 4")
    assert "Athletics Sphere / Run" in " ".join(pdf.pages[1].extract_text().split())
    phone = tmp_path / "dc.html"
    export_stats_pdf(repo, cid, phone, mobile=True, rules=set())
    assert value in phone.read_text(encoding="utf-8")
    repo.close()


def test_export_rebuilds_both_warp_finishers_without_sheet_refresh():
    from types import SimpleNamespace
    from app.models import SequenceOption
    from app.ui.stats_pdf import export_sequence_options
    state = SimpleNamespace(spells=[SimpleNamespace(school_or_sphere="Warp", catalog_category="Base Sphere")],
                            martial_talents=[])
    custom = SequenceOption(1, "Custom", "Finisher", "Warp")
    saved = [custom, SequenceOption(2, "Sudden Shuffle", "Finisher", "Warp", built_in=True)]
    options = export_sequence_options(state, saved)
    assert sorted(a.name for a in options if a.option_type == "Finisher") == [
        "Custom", "Private Battlefield", "Sudden Shuffle"]


def test_focus_symbols_distinguish_cost_from_recovery():
    from app.models import MartialTalent
    from app.ui.stats_pdf import focus_for, sequence_body
    from app.martial_book import martial_focus_usage
    from types import SimpleNamespace

    talent = MartialTalent(1, "Custom", notes="While you have martial focus, move faster.")
    assert focus_for(talent, None) == "maintain"
    from app.martial_book import focus_markers
    assert focus_markers("Spend a move action to regain your martial focus.") == "regain"
    assert focus_markers("You cannot regain martial focus.") == "none"
    assert focus_markers("Expend martial focus. Then regain martial focus.") == "expend+regain"
    assert focus_markers(sequence_body(SimpleNamespace(name="Focus", sphere="", built_in=True))) == "regain"
    for name, usage in (("Abandon Focus", "expend"), ("Adopt Form", "expend"), ("Focus", "none")):
        action = SimpleNamespace(name=name, sphere="", built_in=True)
        assert martial_focus_usage(sequence_body(action)) == usage


def pdf_application():
    app = QApplication.instance() or QApplication([])
    for font in ("segoeui", "segoeuib", "georgiab"):
        QFontDatabase.addApplicationFont(f"C:/Windows/Fonts/{font}.ttf")
    return app


def test_searchable_stats_without_opening_sheet(tmp_path):
    app = pdf_application()
    repo = CharacterRepository(tmp_path / "test.db")
    character = repo.create_character("Iris", "Spheres")
    repo.add_equipment(character, "Trail rope", "Gear", 2, 5, True, 0, "untyped", None, "")
    path = tmp_path / "stats.pdf"
    pages = export_stats_pdf(repo, character, path)
    pdf = QPdfDocument(app)
    assert pdf.load(str(path)) == QPdfDocument.Error.None_
    assert pdf.pageCount() == pages
    text = pdf.getAllText(0).text()
    assert all(value in text for value in ("Iris", "Acrobatics", "STR", "ARMOR"))
    assert all(value in text for value in ("FORTITUDE", "REFLEX", "WILL", "BAB", "CMB", "CMD"))
    inventory = " ".join(pdf.getAllText(i).text() for i in range(1, pages))
    assert "CARRIED" in inventory and "Trail rope" in inventory and "WORN" not in inventory
    assert "MOLDABLE TALENTS" not in inventory
    pdf.close()
    repo.sqlite_connection.close()


def test_moldable_slots_show_choice_once_and_reserve_empty_slot(tmp_path, monkeypatch):
    from app.ui import stats_pdf
    from app.exploitant_rules import MOLDABLE_SOURCE_KEY
    app = pdf_application()
    repo = CharacterRepository(tmp_path / "slots.db")
    cid = repo.create_character("Iris", "Spheres")
    repo.replace_flexible_talent_selections(cid, MOLDABLE_SOURCE_KEY, [{
        "catalog_key": "equipment-sphere:base", "talent_kind": "martial",
        "sphere": "Equipment", "name": "Equipment Sphere", "choice": "Armor Training",
    }])
    monkeypatch.setattr(stats_pdf, "moldable_talent_capacity", lambda *_: 2)
    path = tmp_path / "slots.pdf"
    pages = export_stats_pdf(repo, cid, path)
    pdf = QPdfDocument(app)
    assert pdf.load(str(path)) == QPdfDocument.Error.None_
    text = " ".join(pdf.getAllText(i).text() for i in range(pages))
    assert "1 / 2 FILLED" in text and text.count("Armor Training") == 1
    assert "Martial / Magic" in text
    pdf.close()
    repo.close()


def test_spheres_sorted_base_first_and_drawbacks_retained():
    from types import SimpleNamespace
    from app.models import MartialTalent, Spell
    from app.ui.stats_pdf import sphere_groups
    sheet = SimpleNamespace(
        martial_talents=[MartialTalent(1, "Headfake", "Boxing"),
                         MartialTalent(2, "Boxing Sphere", "Boxing"),
                         MartialTalent(3, "Athletics Sphere", "Athletics")],
        spells=[Spell(1, "Limited Warp", "Sphere", school_or_sphere="Warp"),
                Spell(2, "Warp Sphere", "Sphere", school_or_sphere="Warp"),
                Spell(3, "Light")])
    assert [(sphere, [a.name for a in records]) for _, sphere, records in sphere_groups(sheet)] == [
        ("Athletics", ["Athletics Sphere"]), ("Boxing", ["Boxing Sphere", "Headfake"]),
        ("Warp", ["Warp Sphere", "Limited Warp"])]
