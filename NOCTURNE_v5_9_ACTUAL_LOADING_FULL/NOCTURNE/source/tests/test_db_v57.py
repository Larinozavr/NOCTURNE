"""Regression tests for row-per-detail V2 workbook (no Qt required)."""
from pathlib import Path
from copy import deepcopy
import sys, tempfile, unittest, zipfile, re

SOURCE = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(SOURCE))
from catalog_store import (CatalogError, load_catalog, save_catalog, ensure_editable,
                           diff_catalog, CODES, _xlsx_info)
from engine import diagnose, execute, CatalogGapError

V2 = SOURCE.parent / 'Бункеры_V2.xlsx'

class TestCatalogDatabaseV57(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not V2.exists():
            raise unittest.SkipTest('V2 workbook not bundled')

    def test_flat_import_including_special_rows(self):
        cat=load_catalog(V2)
        self.assertEqual(len(cat.bunkers),34)
        self.assertEqual(sum(len(b.parts) for b in cat.bunkers.values()),80)
        self.assertEqual(len(cat.manual),9)
        self.assertEqual(len(cat.unassigned),3)
        self.assertEqual(cat.bunkers['M0109'].parts,[])
        self.assertEqual(cat.bunkers['M0120'].parts,[])
        self.assertIn('Винт М6х20 DIN965',cat.bunkers['M0105'].parts)
        self.assertIn('Винт М6х20 DIN965',cat.bunkers['M0121'].parts)

    def test_rowwise_save_preserves_table_and_backup(self):
        with tempfile.TemporaryDirectory() as td:
            path=Path(td)/'Бункеры_V2.xlsx';path.write_bytes(V2.read_bytes())
            base=load_catalog(path);edited=deepcopy(base)
            edited.unassigned.pop()
            edited.bunkers['M0110'].parts.append('Контрольная деталь 567')
            edited.manual.append('Другая деталь руками 09')
            self.assertEqual(len(diff_catalog(base,edited)),3)
            save_catalog(edited,path)
            final=load_catalog(path)
            self.assertFalse(diff_catalog(final,edited))
            with zipfile.ZipFile(path) as z:
                table=z.read('xl/tables/table1.xml').decode('utf8')
                sheet=z.read('xl/worksheets/sheet1.xml').decode('utf8')
                last=1+len(edited.manual)+len(edited.unassigned)+sum(len(x.parts) for x in edited.bunkers.values())
                self.assertIn('ref="A1:D%d"'%last,table)
                self.assertIn('ref="A1:D%d"'%last,sheet)
                self.assertIn('Таблица1',table)
            self.assertEqual(len(list((path.parent/'NOCTURNE_резервные_копии').glob('*.xlsx'))),1)

    def test_v2_import_no_forced_migration(self):
        path,changed=ensure_editable(V2)
        self.assertEqual(path,V2)
        self.assertFalse(changed)

    def test_note_preserved_on_save(self):
        with tempfile.TemporaryDirectory() as td:
            path=Path(td)/'note.xlsx';path.write_bytes(V2.read_bytes())
            cat=load_catalog(path)
            key=('M0102',next(iter([k for k in ( __import__('engine').normalize(p) for p in cat.bunkers['M0102'].parts)])))
            cat.row_notes[key]='Контроль: не менять диапазон'
            save_catalog(cat,path)
            self.assertEqual(load_catalog(path).row_notes[key],'Контроль: не менять диапазон')

    def test_no_position_not_machine_eligible(self):
        cat=load_catalog(V2)
        pname=cat.unassigned[0]
        p=[{'model':'Модель','package':1,'source':'x.pdf','date':None,'parts':[(pname,3)]}]
        self.assertEqual(diagnose(cat,p)['issues'][0]['reason'],'Без бункера')
        cat.bunkers['M0110'].parts.append(pname)
        cat.unassigned.remove(pname)
        self.assertFalse(diagnose(cat,p)['issues'])

    def test_current_v2_blocks_obsolete_pdf_items_without_partial_excel(self):
        sample=Path('/mnt/data/Кровати которые надо done.zip')
        if not sample.exists():self.skipTest('legacy test PDF absent')
        from engine import gather_packages
        packages,n=gather_packages(sample)
        issues=diagnose(load_catalog(V2),packages)['issues']
        self.assertEqual(len(issues),4)
        self.assertTrue(all(x['reason']=='Неизвестная' for x in issues))
        with tempfile.TemporaryDirectory() as td:
            with self.assertRaises(CatalogGapError):execute(sample,V2,td)
            self.assertFalse(list(Path(td).iterdir()))

    def test_category_collision_rejected(self):
        cat=load_catalog(V2)
        cat.unassigned.append(cat.manual[0])
        with self.assertRaises(CatalogError):cat.validate()

    def test_old_grouped_import_still_supported(self):
        old=SOURCE/'templates'/'catalog_template.xlsx'
        cat=load_catalog(old)
        self.assertEqual(sum(len(b.parts) for b in cat.bunkers.values()),114)
        with tempfile.TemporaryDirectory() as td:
            target=Path(td)/'old.xlsx';target.write_bytes(old.read_bytes())
            new,changed=ensure_editable(target)
            self.assertTrue(changed)
            self.assertEqual(new.name,'old_DB.xlsx')
            self.assertEqual(sum(len(b.parts) for b in load_catalog(new).bunkers.values()),114)

if __name__=='__main__':unittest.main()
