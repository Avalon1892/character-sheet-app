"""Shared portrait and Alteration layout for the two interactive exports."""
from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QImage, QPainter
from app.presentation_storage import SheetStyleStore
from app.ui.portraits import image_from

BLUE = "#285882"
TINT = "#ebf3fb"
INK = "#172f38"
GOLD = "#ebba75"
PORTRAIT = (10, 4, 44, 44)


def portraits(repo, cid, forms):
    store = SheetStyleStore(repo)
    images = store.get(cid, "form_portraits")
    result = {}
    for key in [""] + list(forms):
        data = images.get(key) if key else store.get(cid, "portrait").get("png")
        src = image_from(data)
        if src.isNull():
            continue
        tile = QImage(240, 240, QImage.Format.Format_RGB888)
        tile.fill(QColor(INK))
        p = QPainter(tile)
        pic = src.scaled(240, 240, Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                         Qt.TransformationMode.SmoothTransformation)
        p.drawImage((240-pic.width())//2, (240-pic.height())//2, pic)
        p.end()
        result[key] = tile
    return result


def portrait_header(sheet):
    if sheet.art:
        x, y, w, h = PORTRAIT
        sheet.p.fillRect(x-1, y-1, w+2, h+2, QColor(GOLD))
        sheet.p.fillRect(x, y, w, h, QColor(INK))
        if "" in sheet.art:
            sheet.p.drawImage(QRectF(*PORTRAIT), sheet.art[""])
        else:
            sheet.centered(x+w//2, y+28, sheet.name[:1].upper(), 17, "white", True)


def controls(sheet):
    nav = sheet.nav
    spec = nav.shift
    if not spec:
        return
    sheet.start("Alteration")
    nav.targets["forms"] = (sheet.number-1, 0)
    sheet.text(365, 31, "‹   FIELD SHEET", 12, GOLD, True)
    sheet.link("front", 350, 4, 168, 44)
    sheet.p.fillRect(0, 62, 535, 86, QColor(TINT))
    for j, (label, key) in enumerate((("FORM", "BodyForm"), ("MOVEMENT", "BodyMove"),
                                      ("DEFENSE", "BodyAC"), ("TRAITS", "BodyTraits"))):
        sheet.text(8, 77+20*j, label, 9, BLUE, True)
        sheet.field(key, 81, 64+j*20, 446, 19)
    sheet.y = 156
    sheet.band(0, sheet.y, 535, "Natural attacks & special actions", INK)
    for i in range(4):
        for j in range(2):
            x, y = j*270, 176+i*19
            if not i%2:
                sheet.p.fillRect(x,y,265,19,QColor("#eff4f1"))
            sheet.field(f"BodyStrike{i*2+j}", x+4, y, 258, 18)
    sheet.y = 260
    sheet.text(4, sheet.y+10, "Select a form or trait. Tap it again to remove it. Track spell point costs separately.", 10, INK)
    sheet.y += 19
    for group, keys in spec["groups"].items():
        forms = group == "Forms"
        columns = 2 if forms else 3
        width = 540 // columns
        for start in range(0, len(keys), columns):
            new_page = sheet.y + (46 if not start else 26) > 745
            if new_page:
                sheet.start("Alteration")
                sheet.link("front", 350, 4, 168, 44)
                sheet.text(365, 31, "‹   FIELD SHEET", 12, GOLD, True)
                sheet.p.fillRect(0, sheet.y, 535, 19, QColor(TINT))
                sheet.field("BodyPage"+str(sheet.number), 4, sheet.y, 527, 19)
                sheet.y += 23
            if not start or new_page:
                sheet.band(0, sheet.y, 535, group if forms else "Traits   /   " + group, BLUE if forms else "#14665f")
                if group in spec["known"]:
                    sheet.link(("Magic", spec["known"][group]), 0, sheet.y, 535, 19)
                sheet.y += 21
            for j, key in enumerate(keys[start:start+columns]):
                x = width*j
                sheet.p.fillRect(x, sheet.y, width-5, 23, QColor(TINT if forms else "#eff4f1"))
                sheet.field(key,x+1,sheet.y+1,width-7,21)
            sheet.y += 25
        sheet.y += 5


def pdf_overlays(pdf, nav, fields):
    """Image appearances live in the file; Acrobat only toggles visibility."""
    from pypdf.generic import (ArrayObject, DictionaryObject, NameObject as N, NumberObject as I,
                               TextStringObject, RectangleObject, DecodedStreamObject, FloatObject)

    def overlay(key, page, area, resources, commands, visible):
        x,y,w,h = area
        ap = DecodedStreamObject()
        ap[N("/Subtype")] = N("/Form")
        ap[N("/BBox")] = RectangleObject((0,0,w,h))
        ap[N("/Resources")] = resources
        ap.set_data(commands.encode())
        widget = DictionaryObject({
            N("/Type"):N("/Annot"), N("/Subtype"):N("/Widget"), N("/FT"):N("/Tx"),
            N("/T"):TextStringObject(key), N("/F"):I(4 if visible else 2), N("/Ff"):I(1),
            N("/P"):pdf.pages[page].indirect_reference,
            N("/Rect"):RectangleObject((*nav.point(x,y+h),*nav.point(x+w,y))),
            N("/AP"):DictionaryObject({N("/N"):pdf._add_object(ap)})})
        ref = pdf._add_object(widget)
        fields.append(ref)
        pdf.pages[page].setdefault(N("/Annots"), ArrayObject()).append(ref)

    for i, (name, image) in enumerate(nav.art.items(), 1):
        stream = DecodedStreamObject()
        stream.update({N("/Type"):N("/XObject"), N("/Subtype"):N("/Image"),
                       N("/Width"):I(240), N("/Height"):I(240), N("/ColorSpace"):N("/DeviceRGB"),
                       N("/BitsPerComponent"):I(8)})
        stream.set_data(bytes(image.constBits()))
        res = DictionaryObject({N("/XObject"):DictionaryObject({N("/Pic"):pdf._add_object(stream.flate_encode())})})
        overlay("Photo"+str(i),0,PORTRAIT,res,"q 44 0 0 44 0 0 cm /Pic Do Q",not name)
    fade = DictionaryObject({N("/ca"):FloatObject(.72)})
    res = DictionaryObject({N("/ExtGState"):DictionaryObject({N("/Fade"):fade})})
    for page,x,y,w,h,ident in nav.attack_areas:
        overlay("Meld"+ident,page,(x,y,w,h),res,f"/Fade gs .84 g 0 0 {w} {h} re f",False)
