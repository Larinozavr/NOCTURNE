"""Regression checks for the drawing-space map and accurate bunker highlights.

These run without PySide6 on the builder; Qt rendering needs a Windows smoke test.
"""
import ast
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GEO = json.loads((ROOT / 'dxf_geometry.json').read_text(encoding='utf8'))
SOURCE = (ROOT / 'visual_map.py').read_text(encoding='utf8')
TREE = ast.parse(SOURCE)


def extents(points):
    xs=[p[0] for p in points]
    ys=[p[1] for p in points]
    return min(xs), min(ys), max(xs), max(ys)


def test_dxf_right_side_up_no_flipped_names():
    # Original AutoCAD top row M0102 and bottom row M0101, in Qt screen y-down.
    assert GEO['labels']['M0102']['pos'][1] < GEO['labels']['M0101']['pos'][1]
    assert GEO['labels']['M1102']['pos'][1] < GEO['labels']['M1101']['pos'][1]
    assert 'Qt: Y axis down' in GEO['coordinate_system']
    assert len(GEO['labels']) == 34


def test_exact_bunker_and_label_plates_from_dxf():
    assert len(GEO['bunker_regions']) == 34
    assert set(GEO['bunker_regions']) == set(GEO['labels'])
    all_bodies=set(); all_plates=set()
    for code,region in GEO['bunker_regions'].items():
        body=GEO['paths'][region['body_path_id']]
        plate=GEO['paths'][region['label_path_id']]
        all_bodies.add(region['body_path_id'])
        all_plates.add(region['label_path_id'])
        assert body['closed'] and plate['closed']
        x1,y1,x2,y2=extents(body['points'])
        assert 540 < x2-x1 < 560 and 540 < y2-y1 < 560
        a,b,c,d=extents(plate['points'])
        assert 540 < c-a < 560 and 175 < d-b < 190
        cx,cy=GEO['labels'][code]['pos']
        assert abs((a+c)/2-cx)<2
        assert abs((b+d)/2-cy)<2
        # Every path referenced in region is a real DXF path.
        assert set(region['block_path_ids']) >= {region['body_path_id'],region['label_path_id']}
    assert len(all_bodies) == len(all_plates) == 34


def test_the_34_spiral_polylines_are_now_included_and_associated():
    assert GEO['spirals_restored'] == 34
    spiral_ids=[]
    for code,region in GEO['bunker_regions'].items():
        assert len(region['spiral_path_ids']) == 1
        sp=region['spiral_path_ids'][0]
        spiral_ids.append(sp)
        spiral=GEO['paths'][sp]
        assert spiral['type']=='POLYLINE'
        assert len(spiral['points']) >= 400  # DXF 3D polyline, not a faked circle.
    assert len(set(spiral_ids)) == 34
    assert sum(p['type']=='POLYLINE' for p in GEO['paths'])==34


def test_manual_polygon_was_mirrored_with_original_path():
    control=GEO['manual_control']
    assert control['points']==GEO['paths'][control['geometry_path_id']]['points']
    assert control['closed']


def test_no_hover_tooltip_but_right_click_inspect_still_connected():
    cls=next(n for n in TREE.body if isinstance(n,ast.ClassDef) and n.name=='BunkerHotspot')
    method={n.name:n for n in cls.body if isinstance(n,ast.FunctionDef)}
    assert 'inspect' in SOURCE
    assert 'self.inspect.emit(self.code)' in SOURCE
    assert 'self.setToolTip(\'\')' in SOURCE
    assert 'self.setToolTip(self.code' not in SOURCE
    assert 'def update_tooltip' in SOURCE
    assert 'self.dropped.emit(part, self.code)' in SOURCE
    assert 'geometry_path(body_points' in SOURCE
    assert 'geometry_path(plate_points' in SOURCE
    assert 'painter.drawPath(self._body)' in SOURCE
    assert 'painter.drawPath(self._plate)' in SOURCE


def test_text_resizes_with_dxf_and_office_lines_are_black():
    # No item has IgnoreTransformations set in executable source code.
    assert 'setFlag(QGraphicsItem.GraphicsItemFlag.ItemIgnoresTransformations' not in SOURCE
    assert 'font.setPixelSize(75)' in SOURCE
    assert 'font.setPixelSize(65)' in SOURCE
    assert "QColor('#080808')" in SOURCE
    assert 'self._office_pen.setCosmetic(True)' in SOURCE
