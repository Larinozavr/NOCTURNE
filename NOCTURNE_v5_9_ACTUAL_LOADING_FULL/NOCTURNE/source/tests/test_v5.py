from pathlib import Path
from copy import deepcopy
import json,sys,tempfile,unittest,zipfile
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from catalog_store import (CODES,load_catalog,save_catalog,ensure_editable,diff_catalog,split_names)
from engine import (gather_packages,diagnose,execute,preflight,CatalogGapError,normalize)

INPUT=Path('/mnt/data/Кровати которые надо done.zip')
TEMPLATE=ROOT/'templates'/'catalog_template.xlsx'
OLD=Path('/mnt/data/Разбивка_по_бункерам_NOCTURNE.xlsx')
SVG=ROOT/'svg_layout.json'

class TestV5(unittest.TestCase):
    def test_template_data(self):
        cat=load_catalog(TEMPLATE)
        self.assertEqual(len(cat.bunkers),34)
        self.assertEqual(sum(len(b.parts) for b in cat.bunkers.values()),114)
        self.assertEqual(len(cat.manual),5)
        self.assertTrue(any('M8' in p or 'М8' in p for b in cat.bunkers.values() for p in b.parts))
    def test_xls_does_not_read_neighbor_slot_numbers(self):
        from catalog_store import from_legacy
        source=Path('/mnt/data/Разбивка по бункерамЭталон.xls')
        if not source.exists():self.skipTest('legacy input not present')
        cat=from_legacy(source)
        self.assertEqual(sum(len(b.parts) for b in cat.bunkers.values()),114)
        self.assertFalse(any(x.strip().replace('.','').isdigit() for b in cat.bunkers.values() for x in b.parts))

    def test_svg_fidelity(self):
        obj=json.loads(SVG.read_text(encoding='utf8'))
        self.assertEqual(len(obj['anchors']),31)
        self.assertEqual(set(obj['unmapped']),{'M0101','M0127','M0129'})
        self.assertEqual(set(obj['anchors'])|set(obj['unmapped']),set(CODES))
    def test_v4_conversion_non_destructive(self):
        with tempfile.TemporaryDirectory() as td:
            imported=Path(td)/'old.xlsx';imported.write_bytes(OLD.read_bytes())
            old_bytes=imported.read_bytes()
            new,converted=ensure_editable(imported)
            self.assertTrue(converted);self.assertNotEqual(new,imported)
            self.assertEqual(imported.read_bytes(),old_bytes)
            self.assertEqual(sum(len(b.parts) for b in load_catalog(new).bunkers.values()),114)
            again,_=ensure_editable(imported);self.assertEqual(again,new)
    def test_draft_save_roundtrip_and_backup(self):
        with tempfile.TemporaryDirectory() as td:
            dst=Path(td)/'catalog.xlsx'
            cat=load_catalog(TEMPLATE);save_catalog(cat,dst,backup=False)
            edit=deepcopy(cat)
            edit.bunkers['M0105'].parts.append('Тестовая новая деталь X-981')
            self.assertEqual(len(diff_catalog(cat,edit)),1)
            save_catalog(edit,dst)
            after=load_catalog(dst)
            self.assertIn('Тестовая новая деталь X-981',after.bunkers['M0105'].parts)
            self.assertEqual(len(list((dst.parent/'NOCTURNE_резервные_копии').glob('*.xlsx'))),1)
            self.assertEqual(len(diff_catalog(edit,after)),0)
    def test_unknown_and_conflicts_preview(self):
        cat=load_catalog(TEMPLATE)
        packs=[{'source':'test.pdf','model':'test','package':1,'date':None,
               'parts':[('Специальная неизвестная деталь',4)]}]
        report=diagnose(cat,packs)
        self.assertEqual(len(report['issues']),1)
        self.assertEqual(report['issues'][0]['reason'],'Неизвестная')
        cat.bunkers['M0101'].parts.append('Специальная неизвестная деталь')
        self.assertFalse(diagnose(cat,packs)['issues'])
        # Three names share two allowed bunkers, so one must be reported as a conflict.
        a='A-111';b='B-222';c='C-333'
        for code in ('M0101','M0102'):
            cat.bunkers[code].parts.extend([a,b,c])
        packs=[{'source':'test.pdf','model':'test','package':2,'date':None,
               'parts':[(a,1),(b,2),(c,3)]}]
        report=diagnose(cat,packs)
        conflicts=[x for x in report['issues'] if x['reason']=='Конфликт']
        self.assertEqual(len(conflicts),1)
    @unittest.skipUnless(INPUT.exists(),'test sample PDFs are not bundled in installed release')
    def test_actual_pdf_export(self):
        packs,pdfs=gather_packages(INPUT)
        self.assertEqual((len(packs),pdfs),(10,6))
        self.assertEqual(len(diagnose(load_catalog(TEMPLATE),packs)['issues']),0)
        with tempfile.TemporaryDirectory() as td:
            report=execute(INPUT,TEMPLATE,td)
            self.assertEqual(report['package_count'],10)
            self.assertEqual(len(list(Path(report['output_dir']).glob('*.xlsx'))),11)
    @unittest.skipUnless(INPUT.exists(),'test sample PDFs are not bundled in installed release')
    def test_export_refuses_unknown_without_files(self):
        with tempfile.TemporaryDirectory() as td:
            original=load_catalog(TEMPLATE)
            detail='Болт М8х30 DIN607'
            for b in original.bunkers.values():
                b.parts=[p for p in b.parts if normalize(p)!=normalize(detail)]
            catpath=Path(td)/'edited.xlsx';save_catalog(original,catpath,backup=False)
            out=Path(td)/'out';out.mkdir()
            with self.assertRaises(CatalogGapError):execute(INPUT,catpath,out)
            self.assertEqual(list(out.iterdir()),[])
    def test_cli_py_compiles(self):
        for path in (ROOT/'vampire_app.py',ROOT/'visual_map.py',ROOT/'engine.py',ROOT/'catalog_store.py'):
            compile(path.read_text(encoding='utf8'),str(path),'exec')

if __name__=='__main__':unittest.main()
