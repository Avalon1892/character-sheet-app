"""Empty form layout shared by print and browser exports. No character data."""
from dataclasses import dataclass
from html import escape
from io import BytesIO

from PySide6.QtCore import QBuffer, QIODevice, QSaveFile, Qt
from PySide6.QtGui import QColor, QPageSize, QPainter, QPdfWriter
from app.models import ABILITIES, SKILLS
from app.ui.pdf_navigation import Navigation
from app.ui.stats_pdf import Reference, TEAL, PAPER, GOLD, INK, SPHERE_COLORS


@dataclass(frozen=True)
class BlankSheet:
    companion: bool = False


def pages(companion):
    stats = [
        ("Statistics", "", 0),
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


class BlankReference(Reference):
    """Use the field guide's artwork, with ink-friendly spaces for handwritten values."""

    def box(self, heading, index, label, x, y, w, h, *, row=1, center=True, size=11, inset=False):
        if inset:
            self.p.save()
            self.p.setRenderHint(QPainter.RenderHint.Antialiasing)
            self.p.setPen(Qt.PenStyle.NoPen)
            self.p.setBrush(QColor("white"))
            self.p.drawRoundedRect(x, y, w, h, 3, 3)
            self.p.restore()
        name = f"{self.title} {heading} {row} {index} {label}"
        self.boxes[name] = (self.number-1, x, y, w, h, center, size)

    def identity(self, heading, columns):
        # Keep the original field keys: the offline HTML stores edits under them.
        offset = 54 if heading == "Companion" else 0
        self.y += offset
        x = 14
        widths = (245, 128, 52, 48, 47) if heading == "Companion" else (227, 97, 148, 48)
        for i, (column, width) in enumerate(zip(columns.split(), widths)):
            label = column.split(":")[0]
            if not offset and not i:
                self.text(x+54, 14, "/   NAME", 8, TEAL, True)
            else:
                self.text(x, offset+14, label.upper(), 8, TEAL, True)
            self.p.fillRect(x, offset+43, width-10, 1, QColor("#a7c7c0"))
            self.box(heading, i, label, x, offset+16, width-10, 26, center=False, size=17 if not i else 12)
            x += width

    def statistics(self):
        y = self.y
        defense = "Health & defense"
        for j, label in enumerate(("Hit points", "Armor class", "Touch", "Flat-footed", "Initiative", "Speed")):
            self.stat_badge(45+j*89, label, "")
        for i, label in enumerate(("HP", "Max-HP")):
            self.box(defense, i, label, 15+33*i, y+13, 27, 16, inset=True)
        self.centered(45, y+25, "/", 11, "white", True)
        for j, label in enumerate(("AC", "Touch", "Flat-footed", "Initiative", "Speed"), 1):
            heading, index = (defense, j+3) if j <= 3 else ("Combat", 3 if j == 4 else 7)
            w = 50 if j == 5 else 30
            self.box(heading, index, label, 45+j*89-w//2, y+17, w, 18, size=13, inset=j in (1, 4))
        for i, label in enumerate(("Temp", "Nonlethal")):
            x = 6+144*i
            self.text(x, y+84, "Temporary HP" if not i else label, 10, INK, True)
            self.p.fillRect(x+76, y+88, 52, 1, QColor(TEAL))
            self.box(defense, i+2, label, x+76, y+71, 52, 17)
        self.text(348, y+84, "ABILITIES    /    SCORE   ·   MODIFIER", 9, TEAL, True)
        self.y += 96
        self.ability_band()
        for i, (_, _, short) in enumerate(ABILITIES):
            for row in (1, 2):
                self.box("Abilities • score / modifier", i, short, i*89+30+(row-1)*27,
                         self.y+6, 24, 21, row=row, size=12, inset=True)
        self.y += 42
        cy = self.y+31
        self.combat_badges()
        for i, (index, label) in enumerate(((0,"Fort"), (1,"Ref"), (2,"Will"), (4,"BAB"), (5,"CMB"), (6,"CMD"))):
            cx = 44+(i//3)*271+(i%3)*88
            self.box("Combat", index, label, cx-11, cy-7, 22, 14, inset=True)
        self.y += 8

    def skills(self):
        count = (len(SKILLS)+1)//2
        for col in range(2):
            x = col*271
            self.band(x, self.y, 264, "Skill")
            self.skill_marker(x+49, self.y+10, GOLD)
            self.text(x+57, self.y+14, "CLASS", 9, GOLD, True)
            for cx, label in ((144, "Stat"), (174, "Rank"), (207, "Misc"), (243, "Total")):
                self.centered(x+cx, self.y+14, label.upper(), 8, "white", True)
            for row, skill in enumerate(SKILLS[col*count:(col+1)*count]):
                y = self.y+20+row*22
                if row % 2 == 0:
                    self.p.fillRect(x, y, 264, 22, QColor(PAPER))
                self.p.fillRect(x+223, y, 41, 21, QColor("#dcebe7"))
                name = skill.name.replace("Knowledge (", "Know. (")
                self.text(x+19, y+14, name, 9)
                self.centered(x+144, y+14, skill.ability[:3].upper(), 9, TEAL, True)
                for i, (label, left, w) in enumerate((("Class", 2, 15), ("Rank", 160, 28),
                                                     ("Misc", 192, 28), ("Total", 224, 39)), 1):
                    self.p.fillRect(x+left, y+19, w, 1, QColor("#a7c7c0"))
                    self.box("Skills", col*5+i, label, x+left, y+2, w, 17, row=row+1)
        self.y += 34+count*22

    def money(self):
        self.p.fillRect(0, self.y, 535, 58, QColor(PAPER))
        for i, coin in ((3, "Platinum"), (2, "Gold"), (1, "Silver"), (0, "Copper")):
            x = (3-i)*134
            self.centered(x+66, self.y+17, coin.upper(), 10, TEAL, True)
            self.p.fillRect(x+10, self.y+46, 112, 1, QColor(GOLD if i == 2 else TEAL))
            self.box("Money", i, coin, x+10, self.y+19, 112, 27, size=14)
        self.y += 72

    def grid(self, heading, columns, rows, height):
        color, tint = TEAL, PAPER
        if heading == "Martial talents":
            color, tint = SPHERE_COLORS["Martial"]
        elif heading == "Spells & magic talents":
            color, tint = SPHERE_COLORS["Magic"]
        elif heading in ("Class features", "Notes", "Resources"):
            color = INK
        cols = [c.partition(":") for c in columns.split()]
        weights = [int(w or 1) for _, _, w in cols]
        background = heading == "Background"
        subhead = heading in ("Martial talents", "Spells & magic talents", "Training & abilities")
        if not background:
            self.band(0, self.y, 535, heading, color)
        if subhead:
            self.y += 15
            self.p.fillRect(0, self.y+5, 535, 15, QColor(tint))
        x = 0
        for i, (label, _, _) in enumerate(cols):
            end = round(535*sum(weights[:i+1])/sum(weights))
            w = end-x
            left = weights[i] >= 2
            title = label.replace("-", " ").upper()
            if background:
                self.text(x+4, self.y+4, title, 8, TEAL, True)
            elif subhead or i:
                ink = color if subhead else "white"
                if left:
                    self.text(x+4, self.y+15, title, 9, ink, True)
                else:
                    self.centered(x+w//2, self.y+15, title, 8, ink, True)
            for row in range(rows):
                y = self.y+(6 if background else 20)+row*height
                if heading == "Attacks" and i in (1, 2):
                    self.p.fillRect(x, y, w, height, QColor("#dcebe7" if i == 1 else "#f8eadd"))
                elif row % 2 == int(subhead) and not background and heading != "Notes":
                    self.p.fillRect(x, y, w, height, QColor(tint))
                self.p.fillRect(x+3, y+height-2, w-6, 1, QColor("#b6c9c4"))
                self.box(heading, i, label, x+3, y+1, w-6, height-3, row=row+1,
                         center=not left and heading != "Notes")
            x = end
        self.y += (16 if background else 36)+height*rows

    def render_blank(self, companion):
        self.boxes = {}
        for title, groups in pages(companion):
            self.title = title
            self.start(title)
            for heading, columns, rows in groups:
                if heading in ("Identity", "Companion"):
                    self.identity(heading, columns)
                elif heading == "Statistics":
                    self.statistics()
                elif not rows:
                    self.skills()
                elif heading == "Money":
                    self.money()
                else:
                    height = {"Character": 35, "Skills & training": 29, "Abilities & magic": 26,
                              "Equipment": 24, "Animal Companion": 24}[title]
                    self.grid(heading, columns, rows, 20 if heading == "Background" else height)


def blank_html(data, nav, fields):
    from app.ui.live_sheet import page_art
    html = ["""<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width">
<title>Blank character sheet</title><style>
body{background:#e8eeed;margin:0 auto;max-width:900px}
section{position:relative;container-type:inline-size;margin-bottom:12px}
img{display:block;width:100%;height:auto}
input{position:absolute;box-sizing:border-box;min-width:0;padding:0;border:0;border-radius:0;
background:transparent;color:#172f38;font:500 var(--size) "Segoe UI",sans-serif}
input:hover{outline:1px solid #c68130}
input:focus{outline:2px solid #c68130;background:white;z-index:1;font-size:max(16px,var(--size));
min-width:48px;min-height:28px}
@page{size:A4;margin:0}
@media print{body{max-width:none}section{margin:0;break-inside:avoid}section+section{break-before:page}}
</style>"""]
    for _, page, region, art in page_art(data, nav):
        html.append(art)
        for name, (index, x, y, w, h, center, size) in fields.items():
            if page == index:
                align = "center" if center else "left"
                html.append(f'<input aria-label="{escape(name)}" style="{region(x,y,w,h)}'
                            f'text-align:{align};--size:{size/5.95:.2f}cqw">')
        html.append("</section>")
    html.append("""<script>
const inputs=document.querySelectorAll('input');
for(const field of inputs){
 const key='blank:'+location.pathname+':'+field.getAttribute('aria-label');
 try{field.value=localStorage.getItem(key)||''}catch{}
 field.oninput=()=>{try{localStorage.setItem(key,field.value)}catch{}};
}
</script>""")
    return "".join(html).encode()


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
    sheet = BlankReference(writer, painter, "")
    try:
        sheet.render_blank(options.companion)
        fields, total = sheet.boxes, sheet.number
    finally:
        painter.end()
    del sheet, painter, writer
    buffer.close()
    if mobile:
        data = blank_html(bytes(buffer.data()), nav, fields)
    else:
        pdf = PdfWriter(clone_from=BytesIO(bytes(buffer.data())))
        def obj(**values):
            return DictionaryObject({NameObject("/"+k): v for k,v in values.items()})
        font = pdf._add_object(obj(Type=NameObject("/Font"), Subtype=NameObject("/Type1"),
                                   BaseFont=NameObject("/Helvetica")))
        refs = ArrayObject()
        pdf.root_object[NameObject("/AcroForm")] = obj(
            Fields=refs, DR=obj(Font=obj(Helv=font)), DA=TextStringObject("/Helv 0 Tf 0 g"))
        for name, (index, x, y, w, h, center, size) in fields.items():
            rect = (*nav.point(x, y+h), *nav.point(x+w, y))
            widget = obj(Type=NameObject("/Annot"), Subtype=NameObject("/Widget"),
                         FT=NameObject("/Tx"), T=TextStringObject(name), F=NumberObject(4),
                         Q=NumberObject(int(center)), DA=TextStringObject("/Helv 0 Tf 0.09 0.18 0.22 rg"),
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
