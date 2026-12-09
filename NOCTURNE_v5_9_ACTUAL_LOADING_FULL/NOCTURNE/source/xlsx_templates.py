"""Populate predesigned XLSX templates without Excel, COM or optional Excel packages.

Template files were authored with artifact_tool and are stored in ./templates.
Only permitted cell values are replaced; all original formatting is kept.
"""
from __future__ import annotations
from datetime import date, datetime
from pathlib import Path
import copy
import re
import zipfile
import xml.etree.ElementTree as ET

NS = 'http://schemas.openxmlformats.org/spreadsheetml/2006/main'
ET.register_namespace('', NS)
ET.register_namespace('r','http://schemas.openxmlformats.org/officeDocument/2006/relationships')

def excel_number(value):
    from datetime import datetime
    if isinstance(value,(datetime,date)):
        return (datetime(value.year,value.month,value.day)-datetime(1899,12,30)).days
    return value

def letter(index):
    col='';index+=1
    while index:
        index,r=divmod(index-1,26);col=chr(65+r)+col
    return col

def _patch_sheet(content, changes):
    root=ET.fromstring(content)
    data=root.find(f'{{{NS}}}sheetData')
    if data is None:raise ValueError('Повреждён шаблон XLSX: нет sheetData')
    rows={int(r.get('r')):r for r in data.findall(f'{{{NS}}}row')}
    cache={}
    for addr,value in changes.items():
        m=re.fullmatch(r'([A-Z]+)([0-9]+)',addr)
        if not m:raise ValueError('Неверный адрес ячейки: '+addr)
        rownum=int(m.group(2))
        row=rows.get(rownum)
        if row is None:
            row=ET.Element(f'{{{NS}}}row',{'r':str(rownum)})
            # Borrow format from neighboring sample row for dynamic audit sheets.
            sample=rows.get(2)
            if sample is not None:
                for attr in ('ht','customHeight','s','customFormat'):
                    if attr in sample.attrib:row.set(attr,sample.get(attr))
            pos=next((i for i,r in enumerate(data) if int(r.get('r'))>rownum),len(data))
            data.insert(pos,row);rows[rownum]=row
        cell=next((c for c in row.findall(f'{{{NS}}}c') if c.get('r')==addr),None)
        if cell is None:
            cell=ET.Element(f'{{{NS}}}c',{'r':addr})
            # Reuse style of body cell in this column if available.
            sample=next((c for c in rows.get(2,[]) if c.get('r')==f'{m.group(1)}2'),None)
            if sample is not None and sample.get('s'):cell.set('s',sample.get('s'))
            colnum=0
            for ch in m.group(1):colnum=colnum*26+ord(ch)-64
            insert=len(row)
            for i,other in enumerate(row):
                cm=re.match(r'([A-Z]+)',other.get('r',''))
                if not cm:continue
                othcol=0
                for ch in cm.group(1):othcol=othcol*26+ord(ch)-64
                if othcol>colnum:insert=i;break
            row.insert(insert,cell)
        for child in list(cell):cell.remove(child)
        if value is None or value=='':
            cell.attrib.pop('t',None)
            continue
        if isinstance(value,(datetime,date,int,float)) and not isinstance(value,bool):
            cell.attrib.pop('t',None)
            ET.SubElement(cell,f'{{{NS}}}v').text=str(excel_number(value))
        else:
            cell.set('t','inlineStr')
            inline=ET.SubElement(cell,f'{{{NS}}}is')
            t=ET.SubElement(inline,f'{{{NS}}}t')
            t.text=str(value)
            if value!=str(value).strip() or '\n' in str(value):t.set('{http://www.w3.org/XML/1998/namespace}space','preserve')
    dimension=root.find(f'{{{NS}}}dimension')
    if dimension is not None and rows:
        # Extend dimension to contain inserted rows.
        rmax=max(rows)
        first='A1';old=dimension.get('ref','A1')
        end=old.split(':')[-1]
        width=re.match(r'[A-Z]+',end)
        dimension.set('ref',f'{first}:{width.group(0) if width else "A"}{rmax}')
    return ET.tostring(root,encoding='utf-8',xml_declaration=True)

def fill_template(template, target, sheet_changes):
    template=Path(template);target=Path(target);target.parent.mkdir(parents=True,exist_ok=True)
    with zipfile.ZipFile(template,'r') as src, zipfile.ZipFile(target,'w') as dst:
        for item in src.infolist():
            blob=src.read(item.filename)
            mat=re.fullmatch(r'xl/worksheets/sheet([0-9]+)\.xml',item.filename)
            if mat:
                idx=int(mat.group(1))
                if idx in sheet_changes:
                    blob=_patch_sheet(blob,sheet_changes[idx])
            dst.writestr(item,blob)
