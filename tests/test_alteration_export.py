"""Exercise the controls actually embedded in the exported document."""
import json

import pytest
from PySide6.QtGui import QImage, QColor
from PySide6.QtQml import QJSEngine
from pypdf import PdfReader

from app.content import magic_entries
from app.database import CharacterRepository
from app.models import CastingProfile
from app.presentation_storage import SheetStyleStore
from app.transfer import export_character, import_character
from app.ui.portraits import PortraitDialog, CustomForm, pick_image
from app.ui.stats_pdf import export_stats_pdf
from tests.test_stats_pdf import pdf_application


@pytest.fixture
def character(tmp_path):
    app = pdf_application()
    repo = CharacterRepository(tmp_path / "test.db")
    try:
        cid = repo.create_character("Iris", "Spheres")
        repo.add_class_level(cid, "Prodigy", 5, "3/4", "Poor", "Good", "Good", "prodigy", 8, 37)
        repo.update_ability_score(cid, "strength", 16)
        repo.update_ability_score(cid, "dexterity", 14)
        repo.update_casting_profile(CastingProfile(cid, caster_level=5))
        repo.add_attack(cid, "Dagger", "Melee", "strength", 0, "1d4", "strength", 1, 0, "19-20/x2", "")
        for e in magic_entries("Alteration"):
            if e["name"].split()[0] in ("Alteration", "Animalistic", "Dragon", "Size", "Agile", "Greater"):
                repo.add_spell(cid, e["name"], "Sphere", 0, "Alteration", catalog_key=e["key"],
                               catalog_category=e["category"], notes=e["description"])
        yield repo, cid
    finally:
        repo.close()


def configure(repo, cid, tmp_path, monkeypatch):
    d = PortraitDialog(repo, cid)
    assert d.keys == ["", "Animalistic", "Dragon"]
    for i, color in enumerate(["#c4762b", "#987380"]):
        d.list.setCurrentRow(i)
        im = QImage(30, 40, QImage.Format.Format_RGB32)
        im.fill(QColor(color))
        path = str(tmp_path / "portrait.png")
        assert im.save(path)
        monkeypatch.setattr("app.ui.portraits.QFileDialog.getOpenFileName", lambda *_: (path, ""))
        d.set_image(pick_image(d))
    form = CustomForm({}, d)
    form.name.setText("Wolf")
    form.numbers["strength"].setValue(4)
    form.numbers["armor"].setValue(3)
    form.actions[0].setText("Bite +7 1d6+4")
    d.custom["custom:wolf"] = form.values()
    return d


def test_cancel_save_transfer_and_validation(character, tmp_path, monkeypatch):
    repo, cid = character
    configure(repo, cid, tmp_path, monkeypatch).reject()
    store = SheetStyleStore(repo)
    assert not repo.export_forms(cid) and not store.get(cid, "portrait")
    configure(repo, cid, tmp_path, monkeypatch).accept()
    path = tmp_path / "iris.json"
    export_character(repo, cid, path)
    copy = import_character(repo, path)
    for k in ("portrait", "form_portraits"):
        assert store.get(copy, k) == store.get(cid, k) != {}
    assert repo.export_forms(copy) == repo.export_forms(cid) != {}
    invalid = repo.export_forms(copy)
    invalid["custom:wolf"]["name"] = "Blank Transformation"
    with pytest.raises(ValueError):
        repo.save_export_forms(copy, invalid)
    assert repo.export_forms(copy) == repo.export_forms(cid)


def pdf_runtime(widgets):
    q = QJSEngine()

    def run(code):
        r = q.evaluate(code)
        assert not r.isError(), (r.toString(), r.property("lineNumber").toInt())
        return r.toString()

    props = {k: dict(value=str(a.get("/V", "")), name=k, cap=str(a.get("/MK", {}).get("/CA", "")),
                     type="button" if a["/FT"]=="/Btn" and a["/Ff"] else "checkbox" if a["/FT"]=="/Btn" else "text")
             for k, a in widgets.items()}
    # Acrobat API stand-in. The action and fields come from the finished PDF.
    run('var widgets='+json.dumps(props)+''';
function getField(k){return widgets[k]}
var event={};
for(var key in widgets){
 var w=widgets[key];
 w.buttonGetCaption=function(){return this.cap};
 w.buttonSetCaption=function(x){this.cap=x};
 w.checkThisBox=function(i,x){this.value=x?'/Yes':'/Off'};
 w.isBoxChecked=function(){return this.value=='/Yes'};
 Object.defineProperty(w,'valueAsString',{get:function(){return String(this.value)}});
}''')
    return props, run


def test_interactive_portraits_and_trait_changes(character, tmp_path, monkeypatch):
    repo, cid = character
    configure(repo, cid, tmp_path, monkeypatch).accept()
    for ext in ("pdf", "html"):
        export_stats_pdf(repo, cid, tmp_path / ("shift." + ext), interactive=True, mobile=ext=="html", rules=set())
    html = (tmp_path / "shift.html").read_text(encoding="utf-8")
    assert 'class="form-art"' in html and 'data-photo="2"' in html
    assert "function shiftState(" in html and 'data-key="Shift0"' in html
    pdf = PdfReader(tmp_path / "shift.pdf")
    widgets = {a["/T"]: a for page in pdf.pages for ref in page.get("/Annots", [])
               if (a := ref.get_object()).get("/T")}
    assert widgets["Photo2"]["/F"] == 2
    assert "/Pic" in widgets["Photo2"]["/AP"]["/N"]["/Resources"]["/XObject"]
    js = str(widgets["Shift0"]["/A"]["/JS"])
    props, run = pdf_runtime(widgets)

    def click(label):
        key = next(k for k, a in props.items() if a["cap"] == label)
        run("event.target=widgets." + key)
        run(js)

    assert not any(a["cap"].startswith("Blank") for a in props.values())
    click("Wolf")
    assert run("widgets.Scorestrength.value") == "20"
    assert run("widgets.BodyStrike0.value") == "Bite +7 1d6+4"
    click("Wolf")
    click("Large")
    assert run("widgets.Damage1.value") == "1d6+4"
    click("Large")
    assert run("widgets.Damage1.value") == "1d4+3"
    click("Gore")
    click("Bite")
    assert "Remove Gore" in run("widgets.BodyTraits.value")
    click("Gore")
    click("Animalistic")
    assert run("widgets.Photo2.display") == "0"
    assert run("widgets.Statac.value") == "15"
    assert run("widgets.Speed.value") == "60 ft"
    click("Claws")
    click("Large")
    click("Dodge")
    assert "Claws" in run("widgets.BodyQuick.value")
    assert run("widgets.BodySize.value") == "Large"
    assert run("widgets.Scorestrength.value") == "18"
    click("Initiative")
    assert "limit reached" in run("widgets.BodyTraits.value")
    click("Dodge")
    assert run("widgets.Statac.value") == "13"
    click("Animalistic")
    assert run("widgets.Photo2.display") == "1"
    assert run("widgets.Statac.value") == "12"
    assert run("widgets.Scorestrength.value") == "16"
    assert run("widgets.BodyStrike0.value") == ""
    click("Animalistic")
    run("event={target:widgets.Condition0,value:'Sickened',name:'Validate'}")
    run(js)
    run("widgets.Condition0.value=event.value; event={}")
    assert "Bite  +4   1d6+2" in run("widgets.BodyQuick.value")
    click("Animalistic")
    assert run("widgets.Hit1.value") == "+4"
    assert run("widgets.Damage1.value") == "1d4+1"
