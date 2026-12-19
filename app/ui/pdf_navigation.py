"""Translate sheet coordinates to PDF points and add offline GoTo links."""
from io import BytesIO

from pypdf import PdfWriter
from pypdf.annotations import Link
from pypdf.generic import Fit


class Navigation:
    def __init__(self, painter, writer):
        self.sources = []
        self.fields = {}
        self.targets = {}
        self.transform = painter.deviceTransform()
        self.scale = 72 / writer.resolution()
        self.height = writer.pageLayout().fullRectPoints().height()
        self.origin = writer.pageLayout().paintRectPoints().topLeft()

    def point(self, x, y):
        px, py = self.transform.map(float(x), float(y))
        return self.origin.x()+px*self.scale, self.height-self.origin.y()-py*self.scale

    def write(self, data):
        pdf = PdfWriter(clone_from=BytesIO(data))
        returns = {}
        for key, page, x, y, w, h in self.sources:
            if key not in self.targets:
                continue
            target, top = self.targets[key]
            returns.setdefault(target, page)
            pdf.add_annotation(page, Link(
                rect=(*self.point(x, y+h), *self.point(x+w, y)),
                target_page_index=target, fit=Fit.xyz(0, self.point(0, top-6)[1], None)))
        for page in range(min(returns, default=len(pdf.pages)), len(pdf.pages)):
            if page in returns:
                origin = returns[page]
            pdf.add_annotation(page, Link(
                rect=(*self.point(0, 746), *self.point(160, 775)),
                target_page_index=origin, fit=Fit.fit()))
        result = BytesIO()
        pdf.write(result)
        return result.getvalue()
