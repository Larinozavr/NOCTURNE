"""NOCTURNE DXF map: faithful Y direction, geometric hover and scalable lettering.

All geometry, including bunker plates and spiral POLYLINEs, comes from the DXF.
The interaction regions are the real bunker/plate polygons rather than artificial
rectangles extending from the label toward the center of the conveyor.
"""
from __future__ import annotations

import json
from pathlib import Path

from PySide6.QtCore import Qt, QRectF, QPoint, Signal
from PySide6.QtGui import QPainterPath, QPen, QBrush, QColor, QFont, QPainter, QLinearGradient
from PySide6.QtWidgets import (
    QApplication, QGraphicsObject, QGraphicsPathItem, QGraphicsItem,
    QGraphicsScene, QGraphicsView, QFrame,
)

DATA = Path(__file__).resolve().parent / 'dxf_geometry.json'


def geometry_path(points, closed=False, center=None):
    """Build a Qt path; subtract `center` for use inside a moved graphics item."""
    path = QPainterPath()
    if not points:
        return path
    ox, oy = center or (0.0, 0.0)
    path.moveTo(points[0][0] - ox, points[0][1] - oy)
    for x, y in points[1:]:
        path.lineTo(x - ox, y - oy)
    if closed:
        path.closeSubpath()
    return path


class ActualLoadingBadge(QGraphicsObject):
    """Small, screen-readable status plaque attached to a real DXF bunker.

    This only communicates the operator's last confirmed observation.
    It does NOT change the catalog or turn into an assignment target.
    """
    def __init__(self, parent):
        super().__init__(parent)
        self.state = 'unchecked'
        self.office = False
        self.forest = False
        self.is_loading_badge = True
        self.setAcceptedMouseButtons(Qt.MouseButton.NoButton)
        self.setAcceptHoverEvents(False)
        self.setZValue(60)
        rect = parent._body.boundingRect()
        # Like the original DXF letters, the plaque scales with the map.
        self.setPos(rect.right() - 95, rect.top() + 125)

    def boundingRect(self):
        return QRectF(-108, -88, 216, 176)

    def set_state(self, status):
        if status not in ('unchecked', 'loaded', 'empty'):
            status = 'unchecked'
        if self.state != status:
            self.state = status
            self.update()

    def paint(self, painter, option, widget=None):
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        if self.forest:
            bg, fg, glyph = {
                'loaded': ('#315B3D', '#FFFFFF', '✓'),
                'empty': ('#DFE8D4', '#315640', '∅'),
                'unchecked': ('#EEE4CD', '#655137', '?'),
            }[self.state]
        elif self.state == 'loaded':
            bg, fg, glyph = '#1F9955', '#FFFFFF', '✓'
        elif self.state == 'empty':
            bg, fg, glyph = ('#D5E7F7' if self.office else '#27435A'), ('#235276' if self.office else '#D1E8FC'), '∅'
        else:
            bg, fg, glyph = ('#EEF0F3' if self.office else '#392D38'), ('#78808B' if self.office else '#A6A0A8'), '?'
        border = '#AA9975' if self.forest else ('#CFDBE6' if self.office else '#655367')
        painter.setPen(QPen(QColor(border), 10))
        painter.setBrush(QColor(bg))
        painter.drawRoundedRect(self.boundingRect().adjusted(4, 4, -4, -4), 43, 43)
        painter.setPen(QColor(fg))
        font = QFont('Segoe UI')
        font.setPixelSize(132)
        font.setBold(True)
        painter.setFont(font)
        painter.drawText(self.boundingRect(), Qt.AlignmentFlag.AlignCenter, glyph)


class BunkerHotspot(QGraphicsObject):
    """One bunker: exact DXF body + numberplate, with spiral linework.

    Text is deliberately painted in DXF/scene coordinates; it zooms together
    with the diagram instead of staying fixed-size on the screen.
    """

    selected = Signal(str)
    inspect = Signal(str)
    dropped = Signal(str, str)
    transferred = Signal(str, str, str, bool)

    def __init__(self, code, record, body_points, plate_points, details):
        super().__init__()
        self.code = code
        self.caption_text = record.get('original_label') or code
        self.setPos(*record['pos'])
        self._body = geometry_path(body_points, True, record['pos'])
        self._plate = geometry_path(plate_points, True, record['pos'])
        self._shape = QPainterPath()
        self._shape.addPath(self._body)
        self._shape.addPath(self._plate)
        self._details = [geometry_path(p['points'], p.get('closed', False), record['pos']) for p in details]
        # Aux contours may extend toward the conveyor; the paint bounds must
        # contain them even though click/drop remains on body + plate only.
        bounds = self._shape.boundingRect()
        for detail in self._details:
            bounds = bounds.united(detail.boundingRect())
        self._bounds = bounds.adjusted(-4, -4, 4, 4)
        self._plate_rect = self._plate.boundingRect()

        self.setZValue(20)
        self.setAcceptDrops(True)
        self.setAcceptHoverEvents(True)
        self.setAcceptedMouseButtons(Qt.MouseButton.LeftButton | Qt.MouseButton.RightButton)
        self.setToolTip('')  # Only right-click pinned cards show bunker contents.
        self.hover = False
        self.marked = False
        self.occupied = False
        self.conflict = False
        self.matched = False
        self.office = False
        self.forest = False
        self.assigned = ''
        self.parts = []
        self.label_item = None  # Compatibility with older UI theme tests.
        self.actual_badge = ActualLoadingBadge(self)

    def boundingRect(self):
        return self._bounds

    def shape(self):
        # Both the main bunker and its label plate are mouse/drop targets.
        return self._shape

    def state_color(self):
        if self.forest:
            if self.conflict: return QColor('#973A2D')
            if self.marked: return QColor('#805017')
            if self.matched: return QColor('#23633D')
            if self.occupied: return QColor('#66513C')
            return QColor('#33472F')
        if self.office:
            if self.conflict: return QColor('#8F1F1F')
            if self.marked: return QColor('#111111')
            if self.matched: return QColor('#176E37')
            if self.occupied: return QColor('#333333')
            return QColor('#080808')
        if self.conflict: return QColor('#F36B83')
        if self.marked: return QColor('#F4C879')
        if self.matched: return QColor('#60DA7A')
        if self.occupied: return QColor('#D0A3BD')
        return QColor('#E6ECF4')

    def paint(self, painter, option, widget=None):
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        color = self.state_color()
        if self.hover:
            # Recolor the actual bunker and the actual numberplate. No fake
            # hover rectangle or oversized row selection overlay.
            if self.forest:
                color = QColor('#315B3D')
                brush_color = QColor(142, 174, 112, 105)
            elif self.office:
                color = QColor('#006EAB')
                brush_color = QColor(86, 169, 238, 126)
            else:
                color = QColor('#FF629C')
                brush_color = QColor(216, 46, 110, 122)
            outline_pen = QPen(color, 4.0)
            outline_pen.setCosmetic(True)
            painter.setPen(outline_pen)
            painter.setBrush(QBrush(brush_color))
            painter.drawPath(self._body)
            painter.drawPath(self._plate)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            # Includes the newly restored 432-vertex DXF spiral in this bunker.
            for detail in self._details:
                painter.drawPath(detail)
        elif self.conflict or self.marked or self.matched or self.occupied:
            # The actual DXF body and nameplate are tinted, not a fake label
            # rectangle. Thick cosmetic contour stays visible in full-plan view.
            emphasis = (self.conflict or self.marked or self.matched)
            alpha = 76 if emphasis else 30
            tint = QColor(color)
            tint.setAlpha(alpha)
            state_pen = QPen(color, 3.4 if emphasis else 2.0)
            state_pen.setCosmetic(True)
            painter.setPen(state_pen)
            painter.setBrush(QBrush(tint))
            painter.drawPath(self._body)
            painter.drawPath(self._plate)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            # Restore the spiral linework above the tinted body.
            if emphasis:
                for detail in self._details:
                    painter.drawPath(detail)

        # Using a scene-space font is intentional: no
        # ItemIgnoresTransformations on bunker labels.
        painter.setPen(color)
        font = QFont('Segoe UI')
        font.setPixelSize(75)  # DXF world units, close to original MTEXT 70.
        font.setBold(not self.office)
        painter.setFont(font)
        painter.drawText(self._plate_rect, Qt.AlignmentFlag.AlignCenter, self.caption_text)

    def update_tooltip(self, parts):
        # Keep the old public method for the rest of NOCTURNE, but never show
        # a hover tooltip. The right-click popup reads parts from the catalog.
        self.parts = list(parts)
        self.setToolTip('')

    def hoverEnterEvent(self, event):
        self.hover = True
        self.update()
        super().hoverEnterEvent(event)

    def hoverLeaveEvent(self, event):
        self.hover = False
        self.update()
        super().hoverLeaveEvent(event)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.selected.emit(self.code)
        elif event.button() == Qt.MouseButton.RightButton:
            self.inspect.emit(self.code)
        event.accept()

    def dragEnterEvent(self, event):
        if event.mimeData().hasFormat('application/x-nocturne-part'):
            event.setDropAction(Qt.DropAction.CopyAction)
            event.accept()
            self.hover = True
            self.update()
        else:
            event.ignore()

    def dragMoveEvent(self, event):
        if event.mimeData().hasFormat('application/x-nocturne-part'):
            event.setDropAction(Qt.DropAction.CopyAction)
            event.accept()
        else:
            event.ignore()

    def dragLeaveEvent(self, event):
        self.hover = False
        self.update()
        super().dragLeaveEvent(event)

    def dropEvent(self, event):
        try:
            part = bytes(event.mimeData().data('application/x-nocturne-part')).decode('utf8').strip()
        except UnicodeError:
            part = ''
        self.hover = False
        self.update()
        if part:
            try:
                origin=bytes(event.mimeData().data('application/x-nocturne-source-code')).decode('utf-8').strip()
            except UnicodeError:
                origin=''
            if origin:
                move=bool(event.modifiers() & Qt.KeyboardModifier.ShiftModifier)
                self.transferred.emit(part, origin, self.code, move)
            else:
                self.dropped.emit(part, self.code)
            event.setDropAction(Qt.DropAction.CopyAction)
            event.accept()
        else:
            event.ignore()


class ManualAssemblyHotspot(QGraphicsObject):
    """The manually drawn DXF outline remains an exact clickable target."""

    activated = Signal()

    def __init__(self, points):
        super().__init__()
        self._outline = geometry_path(points, closed=True)
        self._bounds = self._outline.boundingRect()
        self._hover = False
        self.office = False
        self.forest = False
        self._manual_count = 0
        self.caption = None
        self.setZValue(30)
        self.setAcceptHoverEvents(True)
        self.setAcceptedMouseButtons(Qt.MouseButton.LeftButton)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip('Ручная докомплектовка — открыть список ручных позиций')

    def boundingRect(self):
        return self._bounds.adjusted(-3, -3, 3, 3)

    def shape(self):
        return self._outline

    def set_count(self, count):
        self._manual_count = count
        self.setToolTip(f'Ручная докомплектовка · позиций: {count}\nНажмите для просмотра и редактирования')
        self.update()
        if self.caption is not None: self.caption.update()

    def paint(self, painter, option, widget=None):
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        if self._hover:
            if self.forest:
                painter.setPen(QPen(QColor('#745437'), 1.4))
                painter.setBrush(QBrush(QColor('#E6D7B5')))
            elif self.office:
                painter.setPen(QPen(QColor('#555555'), 1.4))
                painter.setBrush(QBrush(QColor('#E5E5E5')))
            else:
                painter.setPen(QPen(QColor('#D6DEE9'), 2.4))
                painter.setBrush(QBrush(QColor(156, 57, 91, 60)))
            painter.drawPath(self._outline)

    def hoverEnterEvent(self, event):
        self._hover = True
        self.update()
        if self.caption is not None: self.caption.update()
        super().hoverEnterEvent(event)

    def hoverLeaveEvent(self, event):
        self._hover = False
        self.update()
        if self.caption is not None: self.caption.update()
        super().hoverLeaveEvent(event)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.activated.emit()
            event.accept()
            return
        super().mousePressEvent(event)


class ManualCaption(QGraphicsObject):
    """DXF-space text: the manual assembly title zooms with the drawing."""

    def __init__(self, hotspot):
        super().__init__()
        self.hotspot = hotspot
        self.setPos(hotspot._bounds.center())
        self.setZValue(24)
        self.setAcceptedMouseButtons(Qt.MouseButton.NoButton)
        self.setAcceptHoverEvents(False)
        # No transformation-ignoring flag. This label is part of the drawing.
        self._rect = QRectF(-hotspot._bounds.width()/2, -hotspot._bounds.height()/2,
                            hotspot._bounds.width(), hotspot._bounds.height())

    def boundingRect(self):
        return self._rect

    def paint(self, painter, option, widget=None):
        h = self.hotspot
        color = QColor('#5D462F' if h.forest else ('#111111' if h.office else '#EBEFF5'))
        painter.setPen(color)
        font = QFont('Segoe UI')
        font.setPixelSize(65)
        font.setBold(not h.office)
        painter.setFont(font)
        center = self._rect.center()
        width = self._rect.width()-40
        painter.drawText(QRectF(center.x()-width/2, center.y()-85, width, 80),
                         Qt.AlignmentFlag.AlignCenter, 'РУЧНАЯ')
        painter.drawText(QRectF(center.x()-width/2, center.y()+5, width, 80),
                         Qt.AlignmentFlag.AlignCenter, 'ДОКОМПЛЕКТОВКА')


class BunkerView(QGraphicsView):
    bunkerSelected = Signal(str)
    bunkerLoadingRequested = Signal(str)
    bunkerInspect = Signal(str)
    partDropped = Signal(str, str)
    partTransferred = Signal(str, str, str, bool)
    manualActivated = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        layout = json.loads(DATA.read_text(encoding='utf8'))
        self._scene = QGraphicsScene(self)
        self.setScene(self._scene)
        self.setBackgroundBrush(QColor('#100D12'))
        self.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.TextAntialiasing)
        self.setTransformationAnchor(QGraphicsView.ViewportAnchor.AnchorViewCenter)
        self.setResizeAnchor(QGraphicsView.ViewportAnchor.AnchorViewCenter)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setAcceptDrops(True)
        self.viewport().setAcceptDrops(True)
        self.setMouseTracking(True)
        self._panning = False
        self._pan_armed = False
        self._panpos = QPoint()
        self._presspos = QPoint()
        self._press_item = None
        self._panbutton = None
        self.scale_factor = 1.0
        self._fit_scale = None

        path = QPainterPath()
        for entry in layout['paths']:
            subpath = geometry_path(entry['points'], entry.get('closed', False))
            path.addPath(subpath)
        glow = QGraphicsPathItem(path)
        glow_pen = QPen(QColor(190, 207, 233, 42), 4.2,
                       Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap,
                       Qt.PenJoinStyle.RoundJoin)
        glow_pen.setCosmetic(True)
        glow.setPen(glow_pen)
        glow.setZValue(0)
        self._scene.addItem(glow)
        self._glow = glow

        stroke = QGraphicsPathItem(path)
        dx, dy, dw, dh = layout['bounds']
        grad = QLinearGradient(0, dy + dh * .10, 0, dy + dh * .90)
        grad.setColorAt(0, QColor('#ECF1F7'))
        grad.setColorAt(.43, QColor('#9DAAB9'))
        grad.setColorAt(.64, QColor('#E4E8EF'))
        grad.setColorAt(1, QColor('#BEC8D3'))
        pen = QPen(QBrush(grad), 2.15)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        pen.setCosmetic(True)
        stroke.setPen(pen)
        stroke.setZValue(1)
        self._scene.addItem(stroke)
        self._stroke = stroke
        self._silver_pen = QPen(pen)
        self._office_pen = QPen(QColor('#080808'), 1.7)
        self._office_pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        self._office_pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        self._office_pen.setCosmetic(True)
        self._forest_pen = QPen(self._office_pen)
        self._forest_pen.setColor(QColor('#6C7051'))

        self.tiles = {}
        self._labels = {}  # Deprecated: labels are painted inside their hotspots.
        for code, record in layout['labels'].items():
            region = layout['bunker_regions'][code]
            body = layout['paths'][region['body_path_id']]['points']
            plate = layout['paths'][region['label_path_id']]['points']
            ids = [idx for idx in region['block_path_ids']
                   if idx not in (region['body_path_id'], region['label_path_id'])]
            ids.extend(region['spiral_path_ids'])
            details = [layout['paths'][idx] for idx in ids]
            zone = BunkerHotspot(code, record, body, plate, details)
            self.tiles[code] = zone
            self._scene.addItem(zone)
            zone.selected.connect(self.bunkerSelected.emit)
            zone.inspect.connect(self.bunkerInspect.emit)
            zone.dropped.connect(self.partDropped.emit)
            zone.transferred.connect(self.partTransferred.emit)
        self.codes = set(self.tiles)

        manual_data = layout['manual_control']
        self.manual_hotspot = ManualAssemblyHotspot(manual_data['points'])
        self._scene.addItem(self.manual_hotspot)
        self.manual_caption = ManualCaption(self.manual_hotspot)
        self.manual_hotspot.caption = self.manual_caption
        self._scene.addItem(self.manual_caption)
        self.manual_hotspot.activated.connect(self.manualActivated.emit)

        x, y, w, h = layout['bounds']
        banner = self._scene.addText('NOCTURNE  ·  TRUE DXF MAP', QFont('Segoe UI', 16, QFont.Weight.DemiBold))
        banner.setDefaultTextColor(QColor('#C9D1DB'))
        banner.setPos(x + 18, y + 18)
        banner.setAcceptedMouseButtons(Qt.MouseButton.NoButton)
        self._banner = banner
        self._theme = 'vampire'
        self._scene.setSceneRect(QRectF(x, y, w, h))
        self.setMinimumHeight(355)

    def set_manual_count(self, count):
        self.manual_hotspot.set_count(count)

    def set_theme(self, name):
        """Recolor without modifying geometry, selection or current zoom."""
        office = name == 'office'
        forest = name == 'forest'
        self._theme = name if office or forest else 'vampire'
        if forest:
            background, caption, stroke = '#F8F4E7', '#425942', self._forest_pen
        elif office:
            background, caption, stroke = '#FFFFFF', '#444444', self._office_pen
        else:
            background, caption, stroke = '#100D12', '#C9D1DB', self._silver_pen
        self.setBackgroundBrush(QColor(background))
        self._glow.setVisible(not (office or forest))
        self._stroke.setPen(QPen(stroke))
        self._banner.setDefaultTextColor(QColor(caption))
        self._banner.setPlainText(
            'ПЛАН ЗАГРУЗОЧНЫХ БУНКЕРОВ' if office or forest else 'NOCTURNE  ·  TRUE DXF MAP'
        )
        self.manual_hotspot.office = office
        self.manual_hotspot.forest = forest
        self.manual_hotspot.update()
        self.manual_caption.update()
        for tile in self.tiles.values():
            tile.office = office
            tile.forest = forest
            tile.update()
            badge = getattr(tile, 'actual_badge', None)
            if badge is not None:
                badge.office = office
                badge.forest = forest
                badge.update()
            if tile.label_item is not None: tile.label_item.update()
        self.viewport().update()

    def fit_all(self):
        """Fit DXF regardless of physical units; use the result as zoom baseline."""
        self.resetTransform()
        self.fitInView(self._scene.sceneRect(), Qt.AspectRatioMode.KeepAspectRatio)
        self.scale_factor = self.transform().m11()
        self._fit_scale = self.scale_factor

    def zoom(self, factor):
        if factor <= 0:
            return
        if self._fit_scale is None:
            self.fit_all()
        current = self.transform().m11()
        target = current * factor
        if not (self._fit_scale * 0.80 <= target <= self._fit_scale * 50.0):
            return
        self.scale(factor, factor)
        self.scale_factor = self.transform().m11()

    def wheelEvent(self, event):
        if event.angleDelta().y():
            old_anchor = self.transformationAnchor()
            self.setTransformationAnchor(QGraphicsView.ViewportAnchor.AnchorUnderMouse)
            try:
                self.zoom(1.2 if event.angleDelta().y() > 0 else 1 / 1.2)
            finally:
                self.setTransformationAnchor(old_anchor)
        event.accept()

    def mousePressEvent(self, event):
        if event.button() in (Qt.MouseButton.LeftButton, Qt.MouseButton.MiddleButton):
            pos = event.position().toPoint()
            self._pan_armed = True
            self._panning = event.button() == Qt.MouseButton.MiddleButton
            self._panbutton = event.button()
            self._panpos = pos
            self._presspos = pos
            self._press_item = self.itemAt(pos)
            if self._panning:
                self.viewport().setCursor(Qt.CursorShape.ClosedHandCursor)
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self._pan_armed:
            pos = event.position().toPoint()
            if not self._panning and (pos - self._presspos).manhattanLength() >= QApplication.startDragDistance():
                self._panning = True
                self.viewport().setCursor(Qt.CursorShape.ClosedHandCursor)
            if self._panning:
                d = pos - self._panpos
                self.horizontalScrollBar().setValue(self.horizontalScrollBar().value() - d.x())
                self.verticalScrollBar().setValue(self.verticalScrollBar().value() - d.y())
            self._panpos = pos
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        if self._pan_armed and event.button() == self._panbutton:
            was_panning = self._panning
            original_item = self._press_item
            item = self.itemAt(event.position().toPoint())
            self._panning = False
            self._pan_armed = False
            self._panbutton = None
            self._press_item = None
            self.viewport().unsetCursor()
            if not was_panning and event.button() == Qt.MouseButton.LeftButton and item is original_item:
                if isinstance(item, BunkerHotspot):
                    self.bunkerSelected.emit(item.code)
                elif getattr(item, 'is_loading_badge', False):
                    # Clicking the small status plaque opens the per-bunker
                    # actual-load editor; never auto-confirms an unknown part.
                    self.bunkerLoadingRequested.emit(item.parentItem().code)
                elif isinstance(item, ManualAssemblyHotspot):
                    self.manualActivated.emit()
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def mark(self, selected=None, modified=(), occupied=None, conflicted=(), matched=()):
        modified = set(modified)
        occupied = occupied or {}
        conflicted = set(conflicted)
        matched = set(matched)
        for code, tile in self.tiles.items():
            tile.marked = (code in modified or code == selected)
            tile.occupied = code in occupied
            tile.conflict = code in conflicted
            tile.matched = code in matched
            tile.assigned = occupied.get(code, '')
            tile.update_tooltip(tile.parts)
            tile.update()
            if tile.label_item is not None: tile.label_item.update()

    def set_actual_loading(self, state):
        """Update plaques without affecting hover, hit paths or DXF geometry."""
        bunkers = state.get('bunkers', {}) if state else {}
        for code, tile in self.tiles.items():
            entry = bunkers.get(code, {})
            if entry.get('confirmed'):
                status = 'loaded' if entry.get('part') else 'empty'
            else:
                status = 'unchecked'
            tile.actual_badge.set_state(status)

    def refresh_tooltips(self, catalog):
        for code, tile in self.tiles.items():
            tile.update_tooltip(catalog.bunkers[code].parts)
