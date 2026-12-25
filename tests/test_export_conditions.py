from bs4 import BeautifulSoup
from pypdf import PdfReader

from app.database import CharacterRepository
from app.models import HitPoints
from app.ui.stats_pdf import export_stats_pdf
from tests.test_alteration_export import pdf_runtime
from tests.test_stats_pdf import pdf_application


def test_conditions_in_both_exports(tmp_path):
    app = pdf_application()
    repo = CharacterRepository(tmp_path / "conditions.db")
    try:
        cid = repo.create_character("Iris", "Pathfinder 1e")
        repo.update_hit_points(HitPoints(cid, 38, 30))
        repo.update_ability_score(cid, "strength", 16)
        repo.update_ability_score(cid, "dexterity", 14)
        repo.add_attack(cid, "Sword", "Melee", "strength", 0, "1d6", "strength", 1, 0, "20/x2", "")
        repo.add_attack(cid, "Crossbow", "Ranged", "dexterity", 0, "1d8", None, 1, 0, "20/x2", "")
        repo.add_condition(cid, "Battered")
        repo.add_condition(cid, "Fatigued")
        before = repo.list_conditions(cid)
        for ext in ("pdf", "html"):
            export_stats_pdf(repo, cid, tmp_path / ("sheet."+ext), interactive=True, mobile=ext=="html", rules=set())
        assert before == repo.list_conditions(cid)
    finally:
        repo.close()

    pdf = PdfReader(tmp_path / "sheet.pdf")
    fields = pdf.get_fields()
    widgets = {a["/T"]: a for page in pdf.pages for ref in page.get("/Annots", [])
               if (a := ref.get_object()).get("/T")}
    html = BeautifulSoup((tmp_path / "sheet.html").read_text(encoding="utf-8"), "html.parser")
    assert len(html.select("select")) == 4
    clear = html.select_one("button#clearConditions")
    assert clear["aria-label"] == "Clear all conditions" and not clear.text
    assert fields["ClearConditions"]["/FT"] == "/Btn"
    for i, initial in enumerate(["Battered", "Fatigued", "None", "None"]):
        key = f"Condition{i}"
        select = html.select_one(f"select[data-key={key}]")
        field, widget = fields[key], widgets[key]
        options = [opt.text for opt in select.select("option")]
        assert len(set(options)) == 36 and options == widget["/Opt"]
        assert field["/FT"] == "/Ch" and field["/Ff"] & (1<<26)
        assert widget["/AP"]["/N"].get_data()
        assert field["/V"] == widget["/V"] == select.select_one("[selected]").text == initial
    assert fields["Scorestrength"]["/V"] == "14"
    assert fields["Statcmd"]["/V"] == "11"
    assert html.select_one("[data-key=Statcmd]")["value"] == "11"
    props, run = pdf_runtime(widgets)

    def set_field(key, value):
        name = f"Condition{key}" if isinstance(key, int) else key
        run(f"event={{name:'Validate',target:widgets.{name},value:'{value}'}}")
        run(str(widgets[name]["/AA"]["/V"]["/JS"]))
        run("event.target.value=event.value")

    def get(*names):
        return [run(f"widgets.{key}.value") for key in names]

    set_field(2, "Exhausted")
    assert get("Scorestrength", "Scoredexterity", "Run") == ["10", "8", "-"]
    set_field(2, "None")
    set_field(1, "None")
    assert get("Scorestrength", "Statcmd") == ["16", "13"]
    set_field(2, "Battered")
    assert get("Statcmd") == ["13"]
    set_field(2, "None")
    set_field(0, "None")
    assert get("Statcmd", "Statac") == ["15", "12"]
    set_field(0, "Prone")
    assert get("Hit1", "Hit2", "Cue0") == ["-1", "+2", "AC 8 melee / 16 ranged"]
    set_field(0, "Blinded")
    assert get("Statac", "Stattouch_ac", "Statflat_footed_ac") == ["8", "8", "8"]
    set_field(0, "Pinned")
    set_field(1, "Grappled")
    assert get("Statac", "Scoredexterity", "Speed") == ["6", "14", "0 ft"]
    set_field(0, "Sickened")
    set_field(1, "Shaken")
    assert get("Hit1", "Damage1", "Damage2", "Statwill") == ["-1", "1d6+1", "1d8-2", "-4"]
    set_field(0, "Energy Drained")
    set_field(1, "Energy Drained")
    assert get("HP", "MaxHP", "Statcmd") == ["20", "28", "13"]
    set_field("HP", "17")
    set_field(2, "Battered")
    set_field(3, "Sickened")
    run("event={target:widgets.ClearConditions,name:'Mouse Up'}")
    run(str(widgets["ClearConditions"]["/A"]["/JS"]))
    assert get(*(f"Condition{i}" for i in range(4))) == ["None"]*4
    assert get(*(f"Cue{i}" for i in range(4))) == [""]*4
    assert get("HP", "MaxHP", "Hit1", "Statcmd") == ["27", "38", "+3", "15"]
    for condition in options:
        set_field(0, condition)
    assert get("Statcmd") == ["8"]  # unconscious
    set_field(0, "None")
    assert get("Statcmd") == ["15"]
    set_field("MaxHP", "45")
    set_field(0, "Energy Drained")
    run("widgets.Temp.value='9'; widgets.Nonlethal.value='7'; event={target:widgets.Rest,name:'Mouse Up'}")
    run(str(widgets["Rest"]["/A"]["/JS"]))
    assert get("HP", "MaxHP", "Temp", "Nonlethal", "Condition0") == ["45", "45", "", "", "None"]
    assert html.select_one("#rest")["aria-label"] == "Full rest"
