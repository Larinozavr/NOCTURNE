"""NOCTURNE v5.7: database-like row-per-part bunker registry.

New: A=slot, B=bunker code, C=one detail per row, D=row note;
special rows 0/Вручную and 100/нет позиции remain distinct from physical bunkers.
The legacy grouped v5 XLSX and old XLS are still accepted and migrated.
"""
from __future__ import annotations
from dataclasses import dataclass, field
from pathlib import Path
from datetime import datetime
from collections import defaultdict
import os, shutil, tempfile, zipfile, re
import xml.etree.ElementTree as ET
from legacy_xls import read_sheets
from xlsx_templates import fill_template

CODES=[f'M01{i:02d}' for i in range(1,33)]+['M1101','M1102']
TEMPLATE=Path(__file__).resolve().parent/'templates'/'catalog_template.xlsx'
DB_TEMPLATE=Path(__file__).resolve().parent/'templates'/'catalog_db_template.xlsx'
NS='http://schemas.openxmlformats.org/spreadsheetml/2006/main'

class CatalogError(ValueError): pass

def split_names(text):
    return [s.strip() for s in str(text or '').replace('\r','').split('\n') if s.strip()]

def normal(s):
    # Late import avoids circular dependencies (engine imports catalog_store).
    from engine import normalize
    return normalize(s)

@dataclass
class Bunker:
    parts:list[str]=field(default_factory=list)
    comment:str=''

@dataclass
class Catalog:
    bunkers:dict[str,Bunker]=field(default_factory=lambda:{x:Bunker() for x in CODES})
    manual:list[str]=field(default_factory=list)
    unassigned:list[str]=field(default_factory=list)
    row_notes:dict=field(default_factory=dict)
    def validate(self):
        if set(self.bunkers)!=set(CODES):raise CatalogError('Справочник должен содержать 34 стандартных M-кода.')
        for code,b in self.bunkers.items():
            keys=[normal(x) for x in b.parts]
            if any(not key for key in keys):raise CatalogError(f'{code}: пустое название детали')
            if len(set(keys))!=len(keys):raise CatalogError(f'{code}: дублируются наименования одной детали')
        keys=[normal(x) for x in self.manual]
        if any(not x for x in keys) or len(keys)!=len(set(keys)):
            raise CatalogError('В ручной докомплектовке есть пустые или повторяющиеся детали')
        keys=[normal(x) for x in self.unassigned]
        if any(not x for x in keys) or len(keys)!=len(set(keys)):
            raise CatalogError('В списке «нет позиции» есть пустые или повторяющиеся детали')
        if set(keys)&{normal(x) for x in self.manual}:
            raise CatalogError('Деталь одновременно помечена «Вручную» и «нет позиции»')
        assigned={normal(x) for b in self.bunkers.values() for x in b.parts}
        if set(keys)&assigned:
            raise CatalogError('Деталь одновременно помечена «нет позиции» и разрешена в физическом бункере')

def from_legacy(path):
    sheets=read_sheets(path)
    if 'Лист2' not in sheets:raise CatalogError('В старом XLS отсутствует лист «Лист2»')
    cat=Catalog()
    for i,row in sorted(sheets['Лист2'].items()):
        for codecol,columns in ((1,(2,3)),(5,(6,7,8,9))):
            code=str(row.get(codecol,'')).strip().upper()
            if code not in cat.bunkers:continue
            for col in columns:
                for name in split_names(row.get(col,'')):
                    if normal(name) not in {normal(x) for x in cat.bunkers[code].parts}:
                        cat.bunkers[code].parts.append(name)
        if i>=36 and row.get(2):cat.manual.append(str(row[2]).strip())
    cat.validate();return cat

def _read_rows(blob,shared):
    root=ET.fromstring(blob);data=root.find(f'{{{NS}}}sheetData');rows={}
    if data is None:return rows
    for r in data.findall(f'{{{NS}}}row'):
        vals={}
        for c in r.findall(f'{{{NS}}}c'):
            m=re.match(r'[A-Z]+',c.get('r',''))
            if not m:continue
            col=0
            for ch in m.group():col=col*26+ord(ch)-64
            if c.get('t')=='inlineStr':
                v=c.find(f'{{{NS}}}is');text=''.join(x.text or '' for x in v.iter(f'{{{NS}}}t')) if v is not None else ''
            else:
                v=c.find(f'{{{NS}}}v');text=v.text or '' if v is not None else ''
                if c.get('t')=='s':
                    try:text=shared[int(text)]
                    except (TypeError,ValueError,IndexError):raise CatalogError('Некорректные sharedStrings')
            vals[col]=text
        rows[int(r.get('r'))]=vals
    return rows

def _grouped_xlsx_info(path):
    with zipfile.ZipFile(path) as z:
        if len(z.namelist())>3000:raise CatalogError('Слишком большой XLSX')
        shared=[]
        if 'xl/sharedStrings.xml' in z.namelist():
            r=ET.fromstring(z.read('xl/sharedStrings.xml'))
            shared=[''.join(t.text or '' for t in si.iter(f'{{{NS}}}t')) for si in r.findall(f'{{{NS}}}si')]
        try:rows=_read_rows(z.read('xl/worksheets/sheet1.xml'),shared)
        except KeyError as e:raise CatalogError('XLSX: отсутствует первый лист') from e
        manual=[]
        if 'xl/worksheets/sheet2.xml' in z.namelist():
            aux=_read_rows(z.read('xl/worksheets/sheet2.xml'),shared)
            manual=[str(row.get(1,'')) for n,row in sorted(aux.items()) if n>1 and row.get(1)]
    h=rows.get(1,{})
    if 'бункер' not in h.get(1,'').lower() or 'код' not in h.get(2,'').lower():
        raise CatalogError('Ожидается эталон NOCTURNE с заголовками в A и B.')
    # v4 had C normal, D recalibration and E review. v5 merges all in C, D notes.
    legacy_v4=any(s in h.get(4,'').lower() for s in ('перекал','альтернатив')) or h.get(5,'').strip()!=''
    cat=Catalog(manual=manual)
    for index,code in enumerate(CODES,1):
        row=rows.get(index+1,{})
        actual=row.get(2,'').strip().upper()
        if actual!=code:raise CatalogError(f'Строка {index+1}: ожидался {code}, найден {actual!r}')
        parts=split_names(row.get(3,''))
        if legacy_v4:parts+=split_names(row.get(4,''))+split_names(row.get(5,''))
        unique=[];seen=set()
        for part in parts:
            key=normal(part)
            if key not in seen:unique.append(part);seen.add(key)
        cat.bunkers[code]=Bunker(unique,'' if legacy_v4 else str(row.get(4,'')))
    cat.validate();return cat,legacy_v4

def _is_database(path):
    """Excel Table is an unambiguous marker of the flat input layout."""
    with zipfile.ZipFile(path) as z:
        names=set(z.namelist())
        if any(n.startswith('xl/tables/table') and n.endswith('.xml') for n in names):
            return True
        # Also support a valid flat workbook if someone saved it without an Excel Table.
        shared=[]
        if 'xl/sharedStrings.xml' in names:
            root=ET.fromstring(z.read('xl/sharedStrings.xml'))
            shared=[''.join(t.text or '' for t in si.iter(f'{{{NS}}}t')) for si in root.findall(f'{{{NS}}}si')]
        rows=_read_rows(z.read('xl/worksheets/sheet1.xml'),shared)
    codes=[str(row.get(2,'')).strip().upper() for i,row in sorted(rows.items()) if i>1]
    return 'ВРУЧНУЮ' in codes or 'НЕТ ПОЗИЦИИ' in codes or len(codes)!=len(set(codes))

def _database_xlsx_info(path):
    with zipfile.ZipFile(path) as z:
        names=set(z.namelist())
        shared=[]
        if 'xl/sharedStrings.xml' in names:
            root=ET.fromstring(z.read('xl/sharedStrings.xml'))
            shared=[''.join(t.text or '' for t in si.iter(f'{{{NS}}}t')) for si in root.findall(f'{{{NS}}}si')]
        rows=_read_rows(z.read('xl/worksheets/sheet1.xml'),shared)
    head=rows.get(1,{})
    if 'бункер' not in str(head.get(1,'')).lower() or 'код' not in str(head.get(2,'')).lower():
        raise CatalogError('Столбцы A/B справочника имеют неожиданные заголовки')
    cat=Catalog()
    for rowno,row in sorted(rows.items()):
        if rowno==1:continue
        code=str(row.get(2,'')).strip().upper()
        part=str(row.get(3,'')).strip()
        nr=str(row.get(1,'')).strip()
        note=str(row.get(4,'')).strip()
        if not code and not part:continue
        if not code or not part:
            raise CatalogError(f'Строка {rowno}: для каждой записи нужны код и деталь')
        if code=='ВРУЧНУЮ' and nr in ('0','0.0'):
            cat.manual.append(part);kind='[РУЧНАЯ]'
        elif code=='НЕТ ПОЗИЦИИ' and nr in ('100','100.0'):
            cat.unassigned.append(part);kind='[БЕЗ БУНКЕРА]'
        elif code in cat.bunkers:
            expected=CODES.index(code)+1
            if nr not in (str(expected),f'{expected}.0'):
                raise CatalogError(f'Строка {rowno}: для {code} ожидается № {expected}, указан {nr!r}')
            cat.bunkers[code].parts.append(part);kind=code
        else:
            raise CatalogError(f'Строка {rowno}: неподдерживаемый код бункера {code!r}')
        cat.row_notes[(kind,normal(part))]=note
    cat.validate()
    return cat


def _database_rows(cat):
    """One physical or special assignment per row; all bunker alternatives preserved."""
    rows=[]
    for part in cat.manual:
        rows.append((0,'Вручную',part,cat.row_notes.get(('[РУЧНАЯ]',normal(part)),'')))
    for idx,code in enumerate(CODES,1):
        for part in cat.bunkers[code].parts:
            rows.append((idx,code,part,cat.row_notes.get((code,normal(part)),cat.bunkers[code].comment)))
    for part in cat.unassigned:
        rows.append((100,'нет позиции',part,cat.row_notes.get(('[БЕЗ БУНКЕРА]',normal(part)),'')))
    return rows


def _patch_db_xml(sheet_xml,dbrows):
    """Preserve original worksheet namespaces, tables, styling and other Excel metadata."""
    # We replace only sheetData as XML text; the original root/namespace metadata stays intact.
    import copy
    root=ET.fromstring(sheet_xml)
    original=root.find(f'{{{NS}}}sheetData')
    if original is None:raise CatalogError('XLSX не содержит sheetData')
    templates={}
    for row in original.findall(f'{{{NS}}}row'):
        num=int(row.get('r','0'))
        if num<2:continue
        for cell in row.findall(f'{{{NS}}}c'):
            letter=re.match(r'[A-Z]+',cell.get('r','')).group()
            if letter not in templates:templates[letter]=cell.get('s','2')
        if len(templates)==4:break
    ET.register_namespace('',NS)
    data=ET.Element(f'{{{NS}}}sheetData')
    head=original.find(f'{{{NS}}}row')
    if head is not None:data.append(copy.deepcopy(head))
    for i,(num,code,part,note) in enumerate(dbrows,2):
        row=ET.SubElement(data,f'{{{NS}}}row',{'r':str(i),'spans':'1:4'})
        for col,value in zip('ABCD',(num,code,part,note)):
            cell=ET.SubElement(row,f'{{{NS}}}c',{'r':f'{col}{i}','s':templates.get(col,'2')})
            if col=='A':
                ET.SubElement(cell,f'{{{NS}}}v').text=str(value)
            elif value:
                cell.set('t','inlineStr')
                is_=ET.SubElement(cell,f'{{{NS}}}is')
                t=ET.SubElement(is_,f'{{{NS}}}t')
                t.text=str(value)
    newdata=ET.tostring(data,encoding='unicode')
    # Preserve the workbook's original XML declaration and root, avoiding loss of
    # Excel-specific ignorable namespace bindings or table relations.
    src=sheet_xml.decode('utf8')
    pattern=r'<sheetData(?:\s[^>]*)?>.*?</sheetData>'
    updated,count=re.subn(pattern,lambda _:newdata,src,count=1,flags=re.S)
    if count!=1:raise CatalogError('Не удаётся обновить sheetData нового формата')
    end=max(2,len(dbrows)+1)
    updated=re.sub(r'<dimension ref="[^"]+"',f'<dimension ref="A1:D{end}"',updated,count=1)
    return updated.encode('utf8')


def _patch_db_table(blob,dbrows):
    src=blob.decode('utf8')
    last=max(2,len(dbrows)+1)
    span=f'A1:D{last}'
    # Table and autoFilter ranges should include all newly inserted entries.
    src,count=re.subn(r'(<table\b[^>]*?\bref=")[^"]+("[^>]*>)',lambda m:m[1]+span+m[2],src,count=1)
    if count!=1:raise CatalogError('Не удалось обновить Excel-таблицу')
    src=re.sub(r'(<autoFilter\b[^>]*?\bref=")[^"]+("[^>]*>)',lambda m:m[1]+span+m[2],src,count=1)
    src=re.sub(r'<sortState\b[^>]*>.*?</sortState>','',src,flags=re.S)
    return src.encode('utf8')


def _save_database(cat,source,target):
    data=_database_rows(cat)
    with zipfile.ZipFile(source,'r') as zin,zipfile.ZipFile(target,'w') as zout:
        for item in zin.infolist():
            blob=zin.read(item.filename)
            if item.filename=='xl/worksheets/sheet1.xml':blob=_patch_db_xml(blob,data)
            elif re.fullmatch(r'xl/tables/table\d+\.xml',item.filename):
                blob=_patch_db_table(blob,data)
            zout.writestr(item,blob)

def _xlsx_info(path):
    """Return (catalog, migration_needed); flat V2 files remain editable in place."""
    if _is_database(path):
        return _database_xlsx_info(path),False
    return _grouped_xlsx_info(path)[0],True

def from_xlsx(path):return _xlsx_info(path)[0]

def load_catalog(path):
    path=Path(path)
    if path.suffix.lower()=='.xls':return from_legacy(path)
    if path.suffix.lower()=='.xlsx':return from_xlsx(path)
    raise CatalogError('Нужен XLS либо XLSX.')

def save_catalog(cat,path,backup=True):
    """Write a transactional flat database workbook. On every save, back up old file."""
    cat.validate();path=Path(path)
    if path.suffix.lower()!='.xlsx':raise CatalogError('Редактирование допускается только в XLSX')
    if path.exists() and _xlsx_info(path)[1]:
        raise CatalogError('Старый формат: сначала импортируйте через «Загрузить» (создастся *_DB.xlsx)')
    source=path if path.exists() else DB_TEMPLATE
    if not source.is_file():raise CatalogError('Не найден шаблон Бункеры_V2.xlsx')
    path.parent.mkdir(parents=True,exist_ok=True)
    fd,temp=tempfile.mkstemp(dir=path.parent,prefix='.__noc_db_',suffix='.xlsx');os.close(fd)
    try:
        _save_database(cat,source,temp)
        reread=_database_xlsx_info(temp)
        if _database_rows(reread)!=_database_rows(cat):
            raise CatalogError('Данные изменились при записи — сохранение прервано')
        if backup and path.exists():
            backups=path.parent/'NOCTURNE_резервные_копии';backups.mkdir(exist_ok=True)
            shutil.copy2(path,backups/(f'{path.stem}_{datetime.now():%Y%m%d_%H%M%S_%f}.xlsx'))
        os.replace(temp,path)
    finally:
        if os.path.exists(temp):os.unlink(temp)
    return path


def ensure_editable(path):
    """Modern DB-style workbook is edited in place; old formats are safely migrated."""
    path=Path(path)
    if not path.is_file():raise CatalogError('Не найден файл справочника')
    if path.suffix.lower()=='.xlsx':
        cat,old=_xlsx_info(path)
        if not old:return path,False
    elif path.suffix.lower()=='.xls':cat=from_legacy(path)
    else:raise CatalogError('Нужен XLS либо XLSX')
    target=path.with_name(path.stem+'_DB.xlsx')
    if target.exists():
        _database_xlsx_info(target)
        return target,True
    save_catalog(cat,target,backup=False)
    return target,True

def candidate_map(cat):
    candidates=defaultdict(dict)
    for code,b in cat.bunkers.items():
        for i,name in enumerate(b.parts):
            key=normal(name)
            if key:candidates[key][code]=min(i,candidates[key].get(code,100000))
    return candidates

def diff_catalog(before,after):
    """List of staged edits, for draft display and save confirmation."""
    edits=[]
    for code in CODES:
        old={normal(x):x for x in before.bunkers[code].parts}
        new={normal(x):x for x in after.bunkers[code].parts}
        for key in new.keys()-old.keys():edits.append(('+',code,new[key]))
        for key in old.keys()-new.keys():edits.append(('-',code,old[key]))
        if before.bunkers[code].comment!=after.bunkers[code].comment:
            edits.append(('~',code,'Изменён комментарий'))
    oldm={normal(x):x for x in before.manual}
    newm={normal(x):x for x in after.manual}
    for key in newm.keys()-oldm.keys():edits.append(('+','[РУЧНАЯ]',newm[key]))
    for key in oldm.keys()-newm.keys():edits.append(('-','[РУЧНАЯ]',oldm[key]))
    oldu={normal(x):x for x in before.unassigned}
    newu={normal(x):x for x in after.unassigned}
    for key in newu.keys()-oldu.keys():edits.append(('+','[БЕЗ БУНКЕРА]',newu[key]))
    for key in oldu.keys()-newu.keys():edits.append(('-','[БЕЗ БУНКЕРА]',oldu[key]))
    return sorted(edits,key=lambda x:(x[1],x[0],x[2]))
