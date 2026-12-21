"""Empty form layout shared by print and browser exports. No character data."""
from dataclasses import dataclass
from html import escape
from io import BytesIO

from PySide6.QtCore import QBuffer, QIODevice, QSaveFile
from PySide6.QtGui import QColor, QPageSize, QPainter, QPdfWriter
from app.models import SKILLS
from app.ui.pdf_navigation import Navigation
from app.ui.stats_pdf import Reference, TEAL, PAPER


@dataclass(frozen=True)
class BlankSheet:
    companion: bool = False


def pages(companion):
    stats = [
        ("Abilities • score / modifier", "STR DEX CON INT WIS CHA", 2),
        ("Health & defense", "HP Max-HP Temp Nonlethal AC Touch Flat-footed", 1),
        ("Combat", "Fort Ref Will Initiative BAB CMB CMD Speed", 1),
        ("Attacks", "Weapon:3 To-hit Damage:2 Critical Range Notes:2", 4),
    ]
    yield "Character", [
        ("Identity", "Name:3 Race:2 Class:3 Level", 1),
        ("Background", "Alignment Size Deity:2 Languages:4", 1),
        *stats,
        ("Resources", "Pool:3 Current Max Pool:3 Current Max", 3),
        ("Notes", "Notes", 2),
    ]
    yield "Skills & training", [
        ("Skills", "Skill:5 Class Rank Misc Total", 0),
        ("Feats & traits", "Name:2 Effect:5", 7),
    ]
    yield "Abilities & magic", [
        ("Class features", "Feature:2 Effect:5", 6),
        ("Martial talents", "Sphere:2 Talent:3 Effect:4", 6),
        ("Spells & magic talents", "Spell-or-talent:3 Level/SP Action Duration Effect:4", 9),
    ]
    yield "Equipment", [
        ("Money", "Copper Silver Gold Platinum", 1),
        ("Inventory", "Item:4 Qty Weight Slot:2 Notes:3", 18),
        ("Notes", "Notes", 4),
    ]
    if companion:
        yield "Animal Companion", [
            ("Companion", "Name:3 Species:3 Size Level HD", 1),
            *stats,
            ("Skills", "Skill:3 Ranks Total Skill:3 Ranks Total", 3),
            ("Training & abilities", "Feat-or-trick:2 Effect:5", 5),
        ]


def export_blank(filename, options, *, mobile=False):
    from pypdf import PdfWriter
    from pypdf.generic import ArrayObject, DictionaryObject, NameObject, TextStringObject, RectangleObject, NumberObject

    buffer = QBuffer()
    buffer.open(QIODevice.OpenModeFlag.WriteOnly)
    writer = QPdfWriter(buffer)
    writer.setPageSize(QPageSize(QPageSize.PageSizeId.A4))
    writer.setResolution(288)
    painter = QPainter(writer)
    painter.setWindow(-20, -20, 575, 822)
    nav = Navigation(painter, writer)
    sheet = Reference(writer, painter, "Character")
    fields = []
    html = ["""<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width">
<title>Blank character sheet</title><style>
body{background:#e8eeed;color:#172f38;font:14px system-ui;margin:0}
section{margin:1em auto;background:white;padding:3%;max-width:810px;break-after:page}
h1{background:#172f38;color:white;border-left:5px solid #ebba75;padding:.55em;margin:0}
h2{background:#14665f;color:white;font-size:1em;padding:.35em}
div{display:grid;align-items:center;font-size:clamp(10px,1.7vw,14px)}
input{min-width:0;border:1px solid white;background:#eff4f1;font:inherit;padding:.45em}
@media print{section{margin:0;padding:0}input{border-bottom:1px solid #789;padding:2px}}
</style>"""]
    try:
        for page, (title, groups) in enumerate(pages(options.companion)):
            sheet.start(title)
            html.append(f"<section><h1>{title}</h1>")
            y = 62
            for heading, columns, rows in groups:
                sheet.band(0, y, 535, heading)
                html.append(f"<h2>{heading}</h2>")
                y += 22
                skills = not rows
                count = (len(SKILLS)+1)//2 if skills else rows
                height = 17 if skills else 21
                cols = [c.partition(":") for c in columns.split()]
                if skills:
                    cols *= 2
                weights = [int(w or 1) for _, _, w in cols]
                grid = " ".join(f"{w}fr" for w in weights)
                for row in range(-1, count):
                    html.append(f'<div style="grid-template-columns:{grid}">')
                    x = 0
                    for i, (label, _, _) in enumerate(cols):
                        right = round(535*sum(weights[:i+1])/sum(weights))
                        width = right-x
                        skill = row + (i//5)*count
                        if skills and skill >= len(SKILLS):
                            break
                        if row < 0 or (skills and i%5 == 0):
                            text = label.replace("-", " ") if row < 0 else SKILLS[skill].name
                            if label == "Flat-footed":
                                text = label
                            sheet.text(x+2, y+12, text, 8, TEAL, row < 0)
                            html.append(f"<span>{escape(text)}</span>")
                        else:
                            sheet.p.fillRect(x, y, width-1, height-1, QColor(PAPER))
                            sheet.p.fillRect(x, y+height-1, width-1, 1, QColor("#b6c9c4"))
                            name = f"{title} {heading} {row+1} {i} {label}"
                            fields.append((page, name, (*nav.point(x,y+height-1), *nav.point(right-1,y))))
                            html.append(f'<input aria-label="{escape(name)}">')
                        x = right
                    html.append("</div>")
                    y += 16 if row < 0 else height
                y += 6
            html.append("</section>")
        total = sheet.number
    finally:
        painter.end()
    del sheet, painter, writer
    buffer.close()
    if mobile:
        html.append("""<script>
const inputs=document.querySelectorAll('input');
for(const field of inputs){
 const key='blank:'+location.pathname+':'+field.getAttribute('aria-label');
 try{field.value=localStorage.getItem(key)||''}catch{}
 field.oninput=()=>{try{localStorage.setItem(key,field.value)}catch{}};
}
</script>""")
        data = "".join(html).encode()
    else:
        pdf = PdfWriter(clone_from=BytesIO(bytes(buffer.data())))
        def obj(**values):
            return DictionaryObject({NameObject("/"+k): v for k,v in values.items()})
        font = pdf._add_object(obj(Type=NameObject("/Font"), Subtype=NameObject("/Type1"),
                                   BaseFont=NameObject("/Helvetica")))
        refs = ArrayObject()
        pdf.root_object[NameObject("/AcroForm")] = obj(
            Fields=refs, DR=obj(Font=obj(Helv=font)), DA=TextStringObject("/Helv 0 Tf 0 g"))
        for index, name, rect in fields:
            widget = obj(Type=NameObject("/Annot"), Subtype=NameObject("/Widget"),
                         FT=NameObject("/Tx"), T=TextStringObject(name), F=NumberObject(4),
                         Rect=RectangleObject(rect), P=pdf.pages[index].indirect_reference)
            ref = pdf._add_object(widget)
            refs.append(ref)
            pdf.pages[index].setdefault(NameObject("/Annots"), ArrayObject()).append(ref)
        stream = BytesIO()
        pdf.write(stream)
        data = stream.getvalue()
    output = QSaveFile(str(filename))
    if not output.open(QIODevice.OpenModeFlag.WriteOnly) or output.write(data) != len(data) or not output.commit():
        raise OSError(output.errorString())
    return total
