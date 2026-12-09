"""Nocturne / Комбинаторика комплектовки v4.0 — PDF/ZIP -> Excel.

Hard rules:
  - only PDF packages containing the label МАШИННАЯ СБОРКА;
  - one physical bunker holds one type of part within a package;
  - packages are solved independently (maximum bipartite matching);
  - unknown items OR unavoidable collisions block ALL Excel generation.
"""
from __future__ import annotations
from collections import Counter,defaultdict
from datetime import datetime
from pathlib import Path
import csv
import io
import json
import os
import re
import shutil
import tempfile
import zipfile

# New PyMuPDF import name avoids the deprecated fitz alias warning.
try:
    import pymupdf as fitz
except ImportError:  # Older compatible versions
    import fitz

from legacy_xls import read_sheets
from xlsx_templates import fill_template
from catalog_store import load_catalog, candidate_map

CODES=[f'M01{i:02d}' for i in range(1,33)]+['M1101','M1102']
PROJECT=Path(__file__).resolve().parent
TEMPLATES=PROJECT/'templates'

class InputError(ValueError):pass

class CatalogGapError(InputError):
    def __init__(self,missing,conflicts):
        self.missing=missing;self.conflicts=conflicts
        parts=['НАЙДЕНЫ ПРОБЛЕМЫ В РАЗБИВКЕ ПО БУНКЕРАМ','',
               'Ни одной Excel-программы не создано. Дополните справочник и перезапустите приложение.','']
        if missing:
            parts.append(f'ДЕТАЛЕЙ БЕЗ ДОПУСТИМОГО БУНКЕРА: {len(missing)}')
            for part,occurrences in missing.items():
                context='; '.join(f'{c[0]} / пакет {c[1]} — {c[2]} шт.' for c in occurrences)
                parts.extend((f'  • {part}',f'    Где встречается: {context}'))
            parts.append('')
        if conflicts:
            parts.append(f'КОНФЛИКТОВ ЗАНЯТОСТИ: {len(conflicts)}')
            for model,pack,items in conflicts:
                parts.append(f'  • {model} / пакет {pack}: '+', '.join(items))
            parts.append('')
        parts.append('Исправление: перетащите неразмещённую позицию в допустимый бункер, сохраните черновик и повторите проверку. Если все подходящие бункеры заняты, требуется дополнительное допустимое назначение.')
        super().__init__('\n'.join(parts))

def normalize(s):
    s=str(s).lower().replace('ё','е').replace('х','x').replace('×','x')
    s=s.replace('‐','-').replace('–','-').replace('—','-').replace('п_р','п/р')
    s=re.sub(r'\bmoon\b','',s)
    return ' '.join(re.sub('[^a-zа-я0-9]+',' ',s).split())

def _catalog_from_rows(rows):
    catalog={code:[] for code in CODES}
    for rownum, cells in sorted(rows.items()):
        for codecol, valuecols in ((1,(2,3)), (5,(6,7,8,9))):
            code=str(cells.get(codecol,'')).strip().upper()
            if not re.fullmatch('M[0-9]{4}',code):continue
            if code not in catalog:catalog[code]=[]
            for column in valuecols:
                val=cells.get(column,'')
                if isinstance(val,str):
                    for phrase in val.splitlines():
                        phrase=phrase.strip()
                        if phrase and phrase not in catalog[code]:catalog[code].append(phrase)
    missing_codes=[code for code in CODES if not catalog.get(code)]
    if missing_codes:raise InputError('В файле разбивки пустые или отсутствуют бункеры: '+', '.join(missing_codes))
    return {code:catalog[code] for code in CODES}

def read_catalog(path):
    path=Path(path)
    if path.suffix.lower()=='.json':
        obj=json.loads(path.read_text(encoding='utf-8'))
        entries=obj.get('bunkers',[]) if isinstance(obj,dict) else obj
        raw={row['code']:row['variants'] for row in entries}
        missing=set(CODES)-set(raw)
        if missing:raise InputError('В JSON недостаёт кодов бункеров: '+', '.join(sorted(missing)))
        return {code:list(raw[code]) for code in CODES}
    if path.suffix.lower()=='.xlsx':
        data=load_catalog(path)
        return {code:list(b.parts) for code,b in data.bunkers.items()}
    if path.suffix.lower()!='.xls':raise InputError('Справочник должен быть в формате .xls, .xlsx или .json')
    sheets=read_sheets(path)
    if 'Лист2' not in sheets:raise InputError('В файле XLS не найден лист «Лист2» со справочником')
    return _catalog_from_rows(sheets['Лист2'])

def _fix_zip_name(s):
    try:
        other=s.encode('cp437').decode('utf-8')
        if '�' not in other:return other
    except (UnicodeError,ValueError):pass
    try:
        other=s.encode('cp437').decode('cp866')
        if sum(ch in 'абвгдежзийклмнопрстуфхцчшщьыъэюяАБВГДЕЖЗИЙКЛМНОПРСТУФХЦЧШЩЬЫЪЭЮЯ' for ch in other)>3:return other
    except (UnicodeError,ValueError):pass
    return s

def source_pdfs(path):
    # Explicit selection of multiple PDFs: do not recursively pull unrelated
    # folders, and preserve the full source path to avoid same-name collisions.
    if isinstance(path, (list, tuple)):
        if not path:
            raise InputError('Не выбраны PDF-файлы')
        seen=set()
        for entry in path:
            p=Path(entry).expanduser().resolve()
            if not p.is_file() or p.suffix.lower() != '.pdf':
                raise InputError('В групповом выборе допустимы только PDF: ' + str(p))
            if str(p).casefold() in seen:
                continue
            seen.add(str(p).casefold())
            if p.stat().st_size > 90_000_000:
                raise InputError('PDF слишком большой: ' + str(p))
            yield str(p), p.read_bytes()
        return
    p=Path(path)
    if p.is_dir():
        files=sorted(x for x in p.rglob('*') if x.is_file() and x.suffix.lower()=='.pdf')
        if not files:raise InputError('В папке нет PDF')
        for f in files:yield str(f),f.read_bytes()
    elif p.is_file() and p.suffix.lower()=='.pdf':yield p.name,p.read_bytes()
    elif p.is_file() and p.suffix.lower()=='.zip':
        with zipfile.ZipFile(p) as z:
            items=[i for i in z.infolist() if not i.is_dir() and i.filename.lower().endswith('.pdf')]
            if not items:raise InputError('В архиве нет PDF-файлов')
            for item in sorted(items,key=lambda x:x.filename):
                if item.file_size>90_000_000:raise InputError('PDF в ZIP слишком большой: '+item.filename)
                yield Path(_fix_zip_name(item.filename)).name,z.read(item)
    else:raise InputError('Выберите PDF, ZIP с PDF либо папку PDF')

def parse_pdf(data,filename):
    result=[]
    with fitz.open(stream=data,filetype='pdf') as pdf:
        for i,page in enumerate(pdf):
            t=page.get_text('text')
            m=re.search(r'(?m)^Пакет\s+(\d+)\s*$',t)
            if not m:continue
            number=int(m.group(1));label=f'Пакет {number}'
            lines=t.splitlines()
            try:beg=next(j for j,x in enumerate(lines) if x.strip()==label)+1
            except StopIteration:continue
            if 'МАШИННАЯ СБОРКА' not in t.upper():continue
            model=lines[1].strip() if len(lines)>1 else Path(filename).stem
            dm=re.search(r'Дата\s+(\d{2})\.(\d{2})\.(\d{4})',t)
            when=datetime(int(dm.group(3)),int(dm.group(2)),int(dm.group(1))) if dm else None
            parts=[];words=[]
            for line in lines[beg:]:
                line=line.strip()
                if re.fullmatch(r'Лист\s+\d+',line):break
                count=re.fullmatch(r'(\d+)\s*шт\.?',line,re.I)
                if count:
                    part=' '.join(words).strip()
                    if part and 'МАШИННАЯ СБОРКА' not in part.upper():parts.append((part,int(count.group(1))))
                    words=[]
                elif line:words.append(line)
            if not parts:raise InputError(f'В {filename} на странице {i+1} найден машинный пакет {number}, но детали не извлечены')
            result.append({'source':filename,'model':model,'package':number,'date':when,'parts':parts})
    return result

def gather_packages(path,log=lambda x:None):
    allpackages=[];count=0
    for name,data in source_pdfs(path):
        packages=parse_pdf(data,name);allpackages+=packages;count+=1
        log(f'PDF: {name} — машинных пакетов: {len(packages)}')
    if not allpackages:raise InputError('Не найдено ни одного пакета с пометкой «МАШИННАЯ СБОРКА»')
    return allpackages,count

def candidates_for(catalog,packages):
    lookup=defaultdict(dict)
    for code,variations in catalog.items():
        for rank,s in enumerate(variations):
            canonical=normalize(s)
            if canonical:lookup[canonical][code]=min(rank,lookup[canonical].get(code,rank))
    details=sorted({part for p in packages for part,n in p['parts']})
    return {part:dict(lookup.get(normalize(part),{})) for part in details}

def assign_one(package,candidates):
    """Minimum-cost maximum bipartite matching among allowed bunkers."""
    quantities=Counter()
    for part,n in package['parts']: quantities[part]+=n
    parts=sorted([p for p in quantities if candidates.get(p)],key=lambda p:(len(candidates[p]),-quantities[p],p))
    codes=sorted({code for p in parts for code in candidates[p]})
    if not parts:return {}
    total=2+len(parts)+len(codes);start=0;target=total-1
    graph=[[] for _ in range(total)];code_idx={v:i for i,v in enumerate(codes)}
    def edge(a,b,cap,cost):
        graph[a].append([b,len(graph[b]),cap,cost]);graph[b].append([a,len(graph[a])-1,0,-cost])
    for i,p in enumerate(parts):
        edge(start,1+i,1,0)
        for code,cost in candidates[p].items():edge(1+i,1+len(parts)+code_idx[code],1,cost)
    for i,code in enumerate(codes):edge(1+len(parts)+i,target,1,0)
    for _ in range(min(len(parts),len(codes))):
        dist=[float('inf')]*total;dist[start]=0;prev=[None]*total
        for _pass in range(total):
            changed=False
            for u in range(total):
                if dist[u]==float('inf'):continue
                for j,e in enumerate(graph[u]):
                    v,rev,cap,cost=e
                    if cap>0 and dist[u]+cost<dist[v]:
                        dist[v]=dist[u]+cost;prev[v]=(u,j);changed=True
            if not changed:break
        if prev[target] is None:break
        v=target
        while v!=start:
            u,j=prev[v];e=graph[u][j];e[2]-=1
            graph[v][e[1]][2]+=1;v=u
    assignment={}
    for i,p in enumerate(parts):
        for e in graph[1+i]:
            v,_,cap,_cost=e
            if 1+len(parts)<=v<target and cap==0:
                assignment[p]=codes[v-(1+len(parts))];break
    return assignment

def preflight(catalog,packages,log=lambda x:None,eligible=None):
    if eligible is None:candidates=candidates_for(catalog,packages)
    else:
        candidates={part:dict(eligible.get(normalize(part),{})) for part in
                    {part for p in packages for part,n in p['parts']}}
    missing=defaultdict(list);conflicts=[];assignments=[]
    for p in packages:
        assigned=assign_one(p,candidates);assignments.append(assigned)
        c=Counter()
        for part,n in p['parts']:c[part]+=n
        for part,n in c.items():
            if not candidates[part]:missing[part].append((p['model'],p['package'],n))
        blocked=[part for part in c if candidates[part] and part not in assigned]
        if blocked:
            taken={bunker:detail for detail,bunker in assigned.items()}
            descriptions=[]
            for part in blocked:
                detail=', '.join(f'{code}: занят «{taken.get(code, "не назначен")}»'
                                 for code in sorted(candidates[part]))
                descriptions.append(f'{part} [{detail}]')
            conflicts.append((p['model'],p['package'],descriptions))
    if missing or conflicts:
        log('СТОП: обнаружены отсутствующие детали либо конфликты назначений')
        raise CatalogGapError(dict(sorted(missing.items())),conflicts)
    return candidates,assignments

def safe_name(s):return re.sub(r'[/\\:*?"<>|\x00-\x1f]+','_',s).strip(' .')[:140]

def short_model(model):
    match=re.search(r'(Кбм|К)\s*(\([^)]*\)|\d+)\s*[xх×]\s*200',model,re.I)
    if match:return match.group(1)+' '+match.group(2)+'x200'
    return safe_name(model)[:55]

def _unique_names(packages):
    seen=Counter()
    for p in packages:
        name=safe_name(f'Программа_{short_model(p["model"])}_пакет_{p["package"]}')
        seen[name.lower()]+=1
        yield name+(f'_{seen[name.lower()]}' if seen[name.lower()]>1 else '')+'.xlsx'

def _make_program(p,catalog,candidates,assigned,path,calibration=None):
    counts=Counter();occupied={}
    for part,number in p['parts']:
        code=assigned[part]
        if code in occupied and occupied[code]!=part:raise AssertionError('Один бункер назначен двум разным деталям')
        occupied[code]=part;counts[code]+=number
    changes={'B1':p['model'],'B2':f'Пакет {p["package"]} — машинная сборка',
             'B3':p['date'],'B4':'','B5':1}
    for i,code in enumerate(catalog,start=7):
        part=occupied.get(code,'')
        options=[c for c in candidates.get(part,{}) if c!=code] if part else []
        note=('⚠ ПЕРЕКАЛИБРОВКА; ' if part and calibration and (code,normalize(part)) in calibration else '')
        note+=('Альтернативы: '+', '.join(sorted(options)) if options else '')
        for col,value in [('A',code),('B',part),('C',counts[code]),('D','шт.'),('E',1),('F',note)]:
            changes[f'{col}{i}']=value
    fill_template(TEMPLATES/'program_template.xlsx',path,{1:changes})
    if sum(counts.values())!=sum(n for _,n in p['parts']):raise AssertionError('Не сошлось количество деталей!')
    return {'source':p['source'],'model':p['model'],'package':p['package'],
            'filename':path.name,'positions':len(set(x for x,n in p['parts'])),
            'qty':sum(counts.values()),'assignments':assigned}

def _audit(path,catalog,packages,candidates,assignments,programs,calibration=None):
    unique={x for p in packages for x,n in p['parts']}
    s1={'A2':'PDF-спецификаций','B2':len({p['source'] for p in packages}),
        'A3':'Программ машинной сборки','B3':len(packages),
        'A4':'Уникальных деталей','B4':len(unique),
        'A5':'Бункеров в справочнике','B5':len(catalog),
        'A6':'Ошибок/неразмещённых','B6':0,
        'A8':'Статус','B8':'ПРОВЕРЕНО АЛГОРИТМОМ — требуется производственная сверка',
        'A10':'Примечание','B10':'Номер заказа, код и массу необходимо проверить/дозаполнить: они не извлекаются из предоставленных PDF.'}
    s2={};s3={};s4={}
    r=2
    for p,pr in zip(packages,programs):
        vals=[pr['filename'],p['source'],p['model'],p['package'],pr['positions'],pr['qty']]
        for i,v in enumerate(vals):s2[f'{chr(65+i)}{r}']=v
        r+=1
    r=2
    for p,matches in zip(packages,assignments):
        counts=Counter()
        for detail,n in p['parts']:counts[detail]+=n
        for detail,qty in sorted(counts.items()):
            options=sorted(candidates[detail]);mode='ПЕРЕКАЛИБРОВКА' if calibration and (matches[detail],normalize(detail)) in calibration else ('ВЫБРАН ИЗ НЕСКОЛЬКИХ' if len(options)>1 else 'ОДНОЗНАЧНО')
            vals=[p['model'],p['package'],detail,qty,matches[detail],', '.join(options),mode]
            for i,v in enumerate(vals):s3[f'{chr(65+i)}{r}']=v
            r+=1
    r=2
    for code,variations in catalog.items():
        s4[f'A{r}']=code;s4[f'B{r}']='\n'.join(variations);r+=1
    fill_template(TEMPLATES/'audit_template.xlsx',path,{1:s1,2:s2,3:s3,4:s4})

def partition_manual(packages, manual_entries):
    """Return machine-only package views and explicit manual pick list.

    Keeping the original parsed PDF packages untouched makes totals auditable.
    """
    manual_set={normalize(x) for x in manual_entries}
    work=[];manual=[]
    for p in packages:
        machine=[]
        for part,n in p['parts']:
            if normalize(part) in manual_set:
                manual.append({'source':p['source'],'model':p['model'],
                               'package':p['package'],'part':part,'qty':n})
            else:machine.append((part,n))
        work.append({**p,'parts':machine})
    return work,manual

def diagnose(catalog_model,packages):
    """Preview diagnostics, independent of export; includes unknown and conflicts.
    Each record is draggable in the GUI, with source contexts and quantities.
    """
    catalog={c:list(b.parts) for c,b in catalog_model.bunkers.items()}
    unassigned_keys={normalize(x) for x in catalog_model.unassigned}
    packages,manual_rows=partition_manual(packages,catalog_model.manual)
    opts=candidates_for(catalog,packages)
    aggregate={};assignments=[]
    for p in packages:
        assigned=assign_one(p,opts);assignments.append(assigned)
        counts=Counter()
        for name,n in p['parts']:counts[name]+=n
        for name,n in counts.items():
            if not opts[name]:
                reason='Без бункера' if normalize(name) in unassigned_keys else 'Неизвестная'
                why=('Позиция существует в справочнике со статусом «нет позиции» (№ 100); назначьте физический бункер или ручную докомплектовку'
                     if reason=='Без бункера' else 'Нет допустимых бункеров в справочнике')
            elif name not in assigned:
                reason='Конфликт'
                taken={code:detail for detail,code in assigned.items()}
                why='; '.join(f'{code}: {taken.get(code,"свободен")}' for code in sorted(opts[name]))
            else:continue
            key=(normalize(name),reason)
            rec=aggregate.setdefault(key,{'part':name,'reason':reason,'qty':0,'packages':[],'description':why})
            rec['qty']+=n
            rec['packages'].append({'model':p['model'],'package':p['package'],'qty':n,'source':p['source']})
    issues=sorted(aggregate.values(),key=lambda x:({'Без бункера':0,'Неизвестная':1,'Конфликт':2}.get(x['reason'],3),x['part']))
    return {'issues':issues,'assignments':assignments,'candidates':opts,
            'manual_rows':manual_rows,'package_count':len(packages)}


def execute(source,catalog_path,output,log=lambda msg:None,allow_calibration=False):
    """Transactional export; a dirty editor must be saved before calling."""
    model=load_catalog(catalog_path)
    catalog={code:list(b.parts) for code,b in model.bunkers.items()}
    eligible=candidate_map(model)
    log(f'Справочник: {len(catalog)} бункера, допустимых записей: {sum(len(x) for x in catalog.values())}; вручную: {len(model.manual)}; без бункера: {len(model.unassigned)}')
    original_packages,pdf_count=gather_packages(source,log)
    packages,manual_rows=partition_manual(original_packages,model.manual)
    log(f'Машинных пакетов: {len(packages)}; ручных позиций в PDF: {len(manual_rows)}; проверка всех назначений...')
    candidates,assignments=preflight(catalog,packages,log,eligible=eligible)
    log('Полная проверка пройдена. Конфликтов и неизвестных деталей нет.')
    base=Path(output)
    if not base.is_dir():raise InputError('Папка результатов не существует: '+str(base))
    stage=Path(tempfile.mkdtemp(prefix='.__nocturne_',dir=base))
    try:
        results=[]
        for p,assigned,filename in zip(packages,assignments,_unique_names(packages)):
            item=_make_program(p,catalog,candidates,assigned,stage/filename)
            results.append(item)
            log(f'Создана: {filename} ({item["qty"]} шт.)')
        _audit(stage/'Сверка_комплектовки.xlsx',catalog,packages,candidates,assignments,results)
        if manual_rows:
            with (stage/'Ручная_докомплектовка.csv').open('w',encoding='utf-8-sig',newline='') as f:
                w=csv.writer(f,delimiter=';')
                w.writerow(['Исходный PDF','Модель','Пакет','Деталь','Количество, шт.'])
                for item in manual_rows:
                    w.writerow([item['source'],item['model'],item['package'],item['part'],item['qty']])
            log(f'Ручная докомплектовка отдельно: {len(manual_rows)} строк, {sum(x["qty"] for x in manual_rows)} шт.')
        report={'status':'OK','source_count':pdf_count,'package_count':len(packages),
                'manual_positions':len(manual_rows),'manual_quantity':sum(x['qty'] for x in manual_rows),
                'bunker_count':len(catalog),'unique_items':len(candidates),
                'total_quantity':sum(q for p in original_packages for _,q in p['parts']),
                'results':results}
        (stage/'Сверка_комплектовки.json').write_text(json.dumps(report,ensure_ascii=False,indent=2,default=str),encoding='utf-8')
        stamp=datetime.now().strftime('%Y%m%d_%H%M%S')
        dest=base/f'Комбинаторика_{stamp}'
        idx=1
        while dest.exists():idx+=1;dest=base/f'Комбинаторика_{stamp}_{idx}'
        os.replace(stage,dest)
        log('Готово: '+str(dest));report['output_dir']=str(dest)
        return report
    finally:
        if stage.exists():shutil.rmtree(stage,ignore_errors=True)
