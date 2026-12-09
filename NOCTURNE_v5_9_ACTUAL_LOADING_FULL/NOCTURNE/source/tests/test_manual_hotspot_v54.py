from pathlib import Path
import json
import unittest
ROOT = Path(__file__).resolve().parents[1]
class TestManualHotspotGeometry(unittest.TestCase):
    def test_manual_area_matches_real_dxf_outline(self):
        doc = json.loads((ROOT/'dxf_geometry.json').read_text(encoding='utf-8'))
        ctrl = doc['manual_control']
        self.assertEqual(ctrl['title'], 'Ручная докомплектовка')
        self.assertTrue(ctrl['closed'])
        self.assertEqual(ctrl['points'], doc['paths'][ctrl['geometry_path_id']]['points'])
        self.assertGreater(len(ctrl['points']), 20)
        xs=[p[0] for p in ctrl['points']]
        ys=[p[1] for p in ctrl['points']]
        self.assertGreater(max(xs)-min(xs), 300)
        self.assertLess(max(xs), doc['bounds'][2])
        self.assertGreater(min(ys), 0)
        self.assertGreater(max(ys)-min(ys), 100)
    def test_manual_control_uses_no_overlay_button(self):
        app = (ROOT/'vampire_app.py').read_text(encoding='utf-8')
        visual = (ROOT/'visual_map.py').read_text(encoding='utf-8')
        self.assertIn('self.map.manualActivated.connect(self.edit_manual)', app)
        self.assertIn('self.manual_hotspot.activated.connect(self.manualActivated.emit)', visual)
        self.assertNotIn('self.map_manual_btn', app)
        self.assertNotIn('QGraphicsProxyWidget', visual)
if __name__ == '__main__':
    unittest.main()
