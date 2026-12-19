"""Interactive overlays shared by the printable reference and offline phone sheet."""
import base64
import json
from io import BytesIO

from app.bonded_companion_rules import (
    bonded_companion_grants, bonded_companion_progression, calculate_familiar_statistics,
    familiar_entry,
)
from app.rules import prodigy_level, total_bab, total_base_save


def render_familiar(sheet, s, calc):
    repo, cid = calc.repository, calc.character_id
    grant = bonded_companion_grants(repo, cid).get("familiar")
    if not grant:
        return
    pet = repo.get_bonded_companion(cid, "familiar")
    details = json.loads(pet.details_json or "{}")
    master = dict(maximum_hp=calc.hit_point_maximum(), bab=total_bab(s.classes),
                  character_level=sum(c.level for c in s.classes),
                  base_saves={k: total_base_save(s.classes, k) for k in ("fortitude", "reflex", "will")})
    stats = calculate_familiar_statistics(
        familiar_entry(details.get("familiar_key", "")),
        bonded_companion_progression("familiar", grant.level, grant.variant),
        master, variant=grant.variant, details=details, ability_overrides=details.get("abilities", {}))
    lines = [f"{pet.name}   {pet.species}    /    Level {grant.level}".strip()]
    if stats:
        lines.extend([f"HP {pet.current_hp}/{stats.maximum_hp}     AC {stats.armor_class}    Touch {stats.touch_ac}    Flat-footed {stats.flat_footed_ac}    Init {stats.initiative:+}",
                      f"Fort {stats.saves['fortitude']:+}    Ref {stats.saves['reflex']:+}    Will {stats.saves['will']:+}    Speed {stats.speed}",
                      "    ".join(f"{k.upper()} {v}" for k,v in stats.abilities.items())])
        lines.extend(str(v) for v in (stats.senses, stats.special_qualities, stats.familiar_special) if v)
    sheet.section("Familiar", lines, prose=True)


def finish(data, nav, repo, cid, s, sequence, mobile):
    from app.ui.play_pdf import combat_state
    limit = sequence.maximum if prodigy_level(s.classes) else 0
    focus = s.martial_focus
    if (limit+1)*(focus.maximum+1) > 160:
        raise ValueError("Too many combat states for interactive export.")
    states, names = {}, {}
    for f in range(focus.maximum+1):
        for n in range(limit+1):
            snap, attacks = combat_state(repo, cid, f, n)
            row = {"CL": snap.casting.caster_level, "DC": snap.casting.save_dc,
                   "Focus": f"Martial focus   {f} / {focus.maximum}"}
            for a in attacks:
                key = str(a.record.id)
                names[key] = a.record.name
                row["Hit"+key] = f"{a.result.attack_bonus:+}"
                row["Damage"+key] = a.result.damage_display
            for key in nav.fields:
                if key.startswith("Count"):
                    row[key] = f"Links {n}/{limit}"
                elif key.startswith("Link"):
                    row[key] = "X" if int(key.split("_")[1]) <= n else ""
                elif key.startswith(("Hit","Damage")):
                    row.setdefault(key, "-")
            states[f"{f}:{n}"] = row
    hp = s.hit_points
    model = dict(name=s.summary.name, states=states, names=names, limit=limit, maximum=focus.maximum,
                 f=focus.current, n=min(sequence.current, limit) if sequence.active else 0,
                 health=dict(HP=str(hp.current), Temp=str(hp.temporary or ""), Nonlethal=str(hp.nonlethal or "")),
                 maxHP=s.displayed_hit_point_maximum)
    return phone(data, nav, model) if mobile else forms(data, nav, model)


def forms(data, nav, model):
    from pypdf import PdfWriter
    from pypdf.generic import (ArrayObject, DictionaryObject, NameObject, NumberObject,
                               TextStringObject, RectangleObject, DecodedStreamObject)
    def obj(**kwargs):
        return DictionaryObject({NameObject("/"+k): v for k,v in kwargs.items()})

    N, T, I = NameObject, TextStringObject, NumberObject
    pdf = PdfWriter(clone_from=BytesIO(data))
    add = pdf._add_object
    font = add(obj(Type=N("/Font"), Subtype=N("/Type1"), BaseFont=N("/Helvetica-Bold")))
    resources = obj(Font=obj(Helv=font))
    fields = ArrayObject()
    pdf.root_object[N("/AcroForm")] = add(obj(Fields=fields, DR=resources, DA=T("/Helv 11 Tf 0 g")))
    f, n = model["f"], model["n"]
    states = model["states"]
    initial = {**states[f"{f}:{n}"], **model["health"]}
    script = """
var rows = %s;
var f = Number(this.getField("Focus").buttonGetCaption().match(/[0-9]+/)[0]);
var c = this.getField("Count1");
var n = c ? Number(c.valueAsString.match(/[0-9]+/)[0]) : 0;
var k = event.target.name;
if(k=="Focus") f=(f+1)%%%d;
else {var i=Number(k.split("_")[1]); n=i==n?n-1:i;}
var row=rows[f+":"+n];
for(var a in row){var field=this.getField(a);if(field){if(field.type=="button")field.buttonSetCaption(row[a]);else field.value=String(row[a]);}}
""" % (json.dumps(states), model["maximum"]+1)
    count = next((k for k in nav.fields if k.startswith("Count")), "Count1")
    action = add(obj(S=N("/JavaScript"), JS=T(script.replace('"Count1"',json.dumps(count)))))
    for key,(page,x,y,w,h) in nav.fields.items():
        rect = RectangleObject((*nav.point(x,y+h), *nav.point(x+w,y)))
        value = str(initial[key])
        editable = key in model["health"]
        dark = key.startswith(("HP","Hit","Focus")) or key.startswith("Link")
        bg = "0.58 0.21 0.28" if key=="HP" else "0.06 0.34 0.34" if dark else "0.96 0.94 0.89"
        size = min(12, h*.68, (w-2)/(.61*max(1,len(value))))
        da = f"/Helv {size:.2f} Tf {int(bool(dark))} g"
        stream = DecodedStreamObject()
        stream[N("/Resources")] = resources
        stream[N("/Subtype")] = N("/Form")
        stream[N("/BBox")] = RectangleObject((0,0,w,h))
        line = f"0.3 G 1 1 m {w-1} 1 l S" if editable and key!="HP" else ""
        pos = max(1,(w-len(value)*size*.55)/2)
        stream.set_data((f"{bg} rg 0 0 {w} {h} re f {line} BT {da} {pos} {(h-size*.7)/2} Td "
                         f"<{value.encode('latin1','replace').hex()}> Tj ET").encode())
        field = obj(Type=N("/Annot"),Subtype=N("/Widget"),FT=N("/Tx"),T=T(key),V=T(value),
                    Rect=rect, F=I(4), Ff=I(0 if editable else 1), Q=I(1), DA=T(da),
                    MK=obj(BG=ArrayObject([NumberObject(1)] if not dark else [NumberObject(0)])),
                    AP=obj(N=add(stream)), P=pdf.pages[page].indirect_reference)
        if key.startswith(("Link","Focus")):
            field[N("/A")] = action
            field[N("/FT")] = N("/Btn")
            field[N("/Ff")] = I(65536)
            field[N("/MK")][N("/CA")] = T(value)
            del field[N("/V")]
        ref = add(field)
        fields.append(ref)
        pdf.pages[page].setdefault(N("/Annots"), ArrayObject()).append(ref)
    out = BytesIO()
    pdf.write(out)
    return out.getvalue()

def phone(data, nav, model):
    import hashlib
    from PySide6.QtCore import QBuffer, QIODevice, QSize
    from PySide6.QtPdf import QPdfDocument
    from PySide6.QtGui import QImage, QPainter

    source = QBuffer()
    source.setData(data)
    source.open(QIODevice.OpenModeFlag.ReadOnly)
    doc = QPdfDocument()
    doc.load(source)
    parts = []
    for i in range(doc.pageCount()):
        size = doc.pagePointSize(i)
        width, height = size.width(), size.height()

        def region(x,y,w,h):
            l,t = nav.point(x,y)
            r,b = nav.point(x+w,y+h)
            return (f'left:{100*l/width}%;top:{100*(1-t/height)}%;'
                    f'width:{100*(r-l)/width}%;height:{100*(t-b)/height}%')

        canvas = QImage(QSize(1190,1684), QImage.Format.Format_RGB32)
        canvas.fill(0xffffff)
        painter = QPainter(canvas)
        painter.drawImage(0,0,doc.render(i,canvas.size()))
        painter.end()
        buf = QBuffer()
        buf.open(QIODevice.OpenModeFlag.WriteOnly)
        canvas.save(buf,"PNG")
        png = base64.b64encode(bytes(buf.data())).decode()
        parts.append(f'<section id="p{i}"><img alt="Sheet page {i+1}" loading="lazy" src="data:image/png;base64,{png}">')
        for key,page,x,y,w,h in nav.sources:
            if page == i and key in nav.targets:
                target, top = nav.targets[key]
                anchor = f'r{target}-{int(top)}'
                parts.append(f'<a href="#{anchor}" style="{region(x,y,w,h)}"></a>')
        for target,top in set(nav.targets.values()):
            if target == i:
                parts.append(f'<span id="r{i}-{int(top)}" style="{region(0,top,1,1)}"></span>')
        for key,(page,x,y,w,h) in nav.fields.items():
            if page == i:
                parts.append(f'<button data-key="{key}" style="{region(x,y,w,h)}"></button>')
        parts.append('</section>')
    model["id"] = hashlib.sha256(json.dumps(model,sort_keys=True).encode()).hexdigest()[:20]
    return (TEMPLATE.replace("@pages", "".join(parts))
            .replace("@model",json.dumps(model).replace("<",r"\u003c"))).encode()


TEMPLATE = """<!doctype html><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Field sheet</title>
<style>
body{margin:auto;max-width:760px;background:#142e38;color:white;font:16px system-ui}
header{padding:16px}label{flex:1;font-size:13px;color:#edca89}
input,button{box-sizing:border-box;font:bold 16px system-ui;border:none;border-radius:6px;
background:#f9f5ea;color:#142e38;padding:0;min-height:44px;text-align:center;width:100%}
button{cursor:pointer;background:#286660;color:white;touch-action:manipulation}
.active{background:#ffcf80;color:#142e38}
div{display:flex;gap:6px;margin:9px 0}
section{position:relative;margin:10px 0;container-type:inline-size}
img{display:block;width:100%}
section>*:not(img){position:absolute;min-height:0;border-radius:0;font-size:1.75cqw}
section a{z-index:1}section button{z-index:2}
[data-key=HP]{background:#943747} [data-key=Temp],[data-key=Nonlethal]{background:#f7efdd;color:#142e38}
nav{display:flex;position:sticky;bottom:0;background:#142e38;padding:8px 10px max(8px,env(safe-area-inset-bottom));gap:10px}
article{display:grid;grid-template-columns:2fr 1fr 1fr;gap:8px}small{color:#edd3ae}
</style>
<header><strong id="title"></strong>
<div><label id="life">HP<input id="HP" inputmode="text"></label>
<label>Temporary<input placeholder="____" id="Temp" inputmode="numeric"></label>
<label>Nonlethal<input placeholder="____" id="Nonlethal" inputmode="numeric"></label></div>
<button data-key="Focus"></button>
<div id="links"></div><article id="combat"></article><small id="status"></small>
</header>@pages<nav><button onclick="scrollTo(0,0)">Play</button>
<button onclick="history.back()">Back</button><button onclick="resetSheet()">Reset</button></nav>
<script>
const m=@model, el=id=>document.getElementById(id);
let f=m.f,n=m.n,health={...m.health};
el('title').textContent=document.title=m.name;
el('life').firstChild.data='HP / '+m.maxHP;
try{
 const saved=JSON.parse(localStorage.getItem(m.id));
 if(saved && m.states[saved.f+':'+saved.n])({f,n,health}=saved);
}catch{}
for(let i=1;i<=m.limit;i++){
 const b=document.createElement('button');b.dataset.key='Link0_'+i;
 b.setAttribute('aria-label',i+' links');el('links').append(b);
}
for(const k in health)el(k).oninput=()=>{health[k]=el(k).value;draw()};
function resetSheet(){if(confirm('Restore exported values?')){f=m.f;n=m.n;health={...m.health};draw()}}
function draw(){
 const row=m.states[f+':'+n];
 for(const k in health)el(k).value=health[k];
 document.querySelectorAll('[data-key]').forEach(b=>{
  const k=b.dataset.key,i=Number(k.split('_')[1]);
  b.textContent=i?(k.startsWith('Link0')?i:i<=n?'◆':'◇'):row[k]??(health[k]||'____');
  b.classList.toggle('active',i<=n||k==='Focus'&&f>0);
  b.onclick=()=>{
   if(i)n=n===i?n-1:i;
   else if(k==='Focus')f=(f+1)%(m.maximum+1);
   else if(k in health){scrollTo(0,0);el(k).focus();el(k).select();return}
   else {scrollTo(0,0);return}
   draw();
  }
 });
 const panel=el('combat');panel.replaceChildren();
 function line(...values){for(const v of values){const b=document.createElement('b');b.textContent=v;panel.append(b)}}
 line(m.limit?'Links '+n+'/'+m.limit:'Casting','CL '+row.CL,'DC '+row.DC);
 for(const id in m.names)line(m.names[id],row['Hit'+id],row['Damage'+id]);
 try{localStorage.setItem(m.id,JSON.stringify({f,n,health}));el('status').textContent='Saved in this browser'}
 catch{el('status').textContent='Session only · storage unavailable'}
}
draw()
</script>"""
