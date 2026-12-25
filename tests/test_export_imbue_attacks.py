import json

from bs4 import BeautifulSoup
from pypdf import PdfReader

from app.database import CharacterRepository
from app.models import ProdigySequence
from app.ui.imbue_attacks import EDGE
from app.ui.stats_pdf import export_stats_pdf
from tests.test_alteration_export import pdf_runtime
from tests.test_stats_pdf import pdf_application


def test_destructive_edge_from_inactive_export(tmp_path):
    app = pdf_application()
    repo = CharacterRepository(tmp_path / "edge.db")
    cid = repo.create_character("Iris", "Spheres")
    repo.add_class_level(cid, "Prodigy", 5, "3/4", "Poor", "Good", "Good", "prodigy", 8, 37)
    repo.update_ability_score(cid, "dexterity", 22)
    repo.update_prodigy_sequence(ProdigySequence(cid, maximum=5))
    for sphere in ("Destruction", "Warp"):
        repo.add_spell(cid, sphere + " Sphere", "Sphere", 0, sphere,
                       catalog_key=sphere.lower()+":base", catalog_category="Base Sphere")
    repo.add_spell(cid, "Energy Strike (blast shape) [strike]", "Sphere", 0,
                   "Destruction", catalog_category="Blast Shape Talent")
    for suffix in ("", ".active"):
        ident = repo.add_attack(cid, "Strike"+suffix, "Melee", "dexterity", 1, "1d6",
                                "dexterity", 1, 0, "20/x2", "",
                                visibility_condition="prodigy.imbue."+EDGE+suffix)
        expr = ("=IF(talent.destruction.energy_strike_blast_shape_strike.enabled,"
                "1d6*ceil(prodigy.sequence.effective_caster_level/2),0)+character.level"
                if not suffix else "=IF(prodigy.imbue."+EDGE+".active,character.level,0)")
        repo.set_numeric_formula(cid, "attack", ident, "damage_bonus", expr)
    before = repo.get_prodigy_sequence(cid)
    from app.ui.imbue_attacks import edge_values
    trait_id = repo.add_trait(cid, "Gift for Magic", catalog_key="spheres-power:gift-for-magic",
                              choice="Destruction")
    for links, expected in ((1, "1d6+12+3d6"), (5, "1d6+13+3d6")):
        assert edge_values(repo, cid, 1, links, repo.list_attacks(cid))["Damage1"] == expected
    repo.set_trait_enabled(cid, trait_id, False)
    for ext in ("pdf", "html"):
        export_stats_pdf(repo, cid, tmp_path / ("sheet."+ext), interactive=True,
                         mobile=ext=="html", rules=set())
    assert repo.get_prodigy_sequence(cid) == before
    repo.close()

    pdf = PdfReader(tmp_path / "sheet.pdf")
    widgets = {a["/T"]: a for page in pdf.pages for ref in page.get("/Annots", [])
               if (a := ref.get_object()).get("/T")}
    html = BeautifulSoup((tmp_path / "sheet.html").read_text(encoding="utf-8"), "html.parser")
    for key in ("Attack0_0", "Attack1_0", "Hit1", "Damage1", "Hit2", "Damage2"):
        assert widgets[key]["/F"] == 2
        assert html.select_one(f'[data-key="{key}"]').has_attr("hidden")
    _, run = pdf_runtime(widgets)
    script = html.script.string
    payload = script.split("const m=", 1)[1].split(";\nlet f=", 1)[0]
    run(script.split("const m=", 1)[0] + "var model=" + payload)

    def click(key, checked=True):
        run(f"event.target=widgets['{key}']")
        if key.startswith("Imbue:"):
            run(f"event.target.checkThisBox(0,{json.dumps(checked)})")
        run(str(widgets[key]["/A"]["/JS"]))

    run("widgets.Attack2_0.value='Bow';widgets.AdjustHitBlank0.value='5'")
    click("Imbue:"+EDGE)
    for n, damage in ((1, ["1d6+12+2d6", "1d6+12"]), (5, ["1d6+13+3d6", "1d6+13"])):
        if n == 5:
            click("Link1_5")
        assert run("widgets.Attack0_0.display") == "0"
        assert run("widgets.Attack2_0.value") == "Bow"
        assert run("widgets.HitBlank0.value") == ("+6" if n == 1 else "+7")
        assert [run(f"widgets.Damage{i}.value") for i in (1, 2)] == damage
        run(f"var row=attackState(model,model.f,{n},'{EDGE}')")
        assert [run(f"row.Damage{i}") for i in (1, 2)] == damage
    click("Imbue:warp_step_between")
    assert run("widgets.Hit1.display") == "1"
    assert run("attackState(model,model.f,5,'warp_step_between').Hit1") == "-"
    click("Imbue:"+EDGE)
    click("Rest")
    assert run("widgets.HitBlank0.value") == "5"
    assert run("widgets.Damage2.display") == "1"
