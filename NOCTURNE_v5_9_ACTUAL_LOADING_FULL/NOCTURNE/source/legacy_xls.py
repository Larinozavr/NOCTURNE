"""Reader for legacy Excel 97-2003 BIFF8 .xls, using only Python stdlib.

Reads cell values of worksheet data, including SST strings across CONTINUE records.
No macros are evaluated, no external links are loaded and the source is never modified.
"""
from __future__ import annotations
import collections
import struct
from pathlib import Path

END = 0xFFFFFFFE
FAT_END = 0xFFFFFFFA

def _u16(b, i=0): return struct.unpack_from('<H', b, i)[0]
def _u32(b, i=0): return struct.unpack_from('<I', b, i)[0]

class XlsFormatError(ValueError): pass

def _ole_stream(path):
    raw = Path(path).read_bytes()
    if raw[:8] != b'\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1':
        raise XlsFormatError('Это не двоичный Excel .xls (OLE2).')
    sector_size = 1 << _u16(raw, 30)
    if sector_size not in (512, 4096): raise XlsFormatError('Неизвестный размер сектора XLS')
    def sector(n):
        lo = 512+n*sector_size
        if lo<512 or lo+sector_size>len(raw): raise XlsFormatError('Повреждена цепочка секторов')
        return raw[lo:lo+sector_size]
    nfat = _u32(raw, 44)
    difat = list(struct.unpack_from('<109I',raw,76))
    next_difat = _u32(raw,68)
    seen_difat = set()
    while next_difat < FAT_END and next_difat not in seen_difat:
        seen_difat.add(next_difat)
        block = sector(next_difat)
        difat.extend(struct.unpack_from('<%dI'%(sector_size//4-1), block))
        next_difat = _u32(block,sector_size-4)
    fat=[]
    for n in (x for x in difat if x<FAT_END):
        if len(fat)>=nfat*(sector_size//4): break
        fat.extend(struct.unpack('<%dI'%(sector_size//4),sector(n)))
    def chain(start, size=None, table=None, blob_sector=None):
        table = fat if table is None else table
        blob_sector = sector if blob_sector is None else blob_sector
        fragments=[];seen=set();cur=start
        while cur<FAT_END and cur not in seen:
            if cur>=len(table): raise XlsFormatError('Некорректная FAT XLS')
            seen.add(cur);fragments.append(blob_sector(cur));cur=table[cur]
            if size is not None and sum(map(len,fragments)) >= size:break
        result=b''.join(fragments)
        return result if size is None else result[:size]
    entries=[]
    ddata=chain(_u32(raw,48))
    for p in range(0,len(ddata),128):
        e=ddata[p:p+128]
        if len(e)<128:continue
        n = _u16(e,64)
        if n<4 or n>64:continue
        entries.append((e[:n-2].decode('utf-16le','replace'), e[66], _u32(e,116), struct.unpack_from('<Q',e,120)[0]))
    for name, kind, start, size in entries:
        if name.lower() in ('workbook','book') and kind==2:
            if size>=4096:return chain(start,size)
            root=next((e for e in entries if e[1]==5),None)
            if root is None:raise XlsFormatError('Нет корневого хранилища XLS')
            mini=chain(root[2],root[3])
            mini_fat_raw=chain(_u32(raw,60),_u32(raw,64)*sector_size)
            mini_fat=struct.unpack('<%dI'%(len(mini_fat_raw)//4),mini_fat_raw)
            mini_sector_size=1<<_u16(raw,32)
            return chain(start,size,mini_fat,lambda n:mini[n*mini_sector_size:(n+1)*mini_sector_size])
    raise XlsFormatError('В XLS не найден поток Workbook')

class _Chunks:
    def __init__(self,chunks):self.parts=chunks;self.idx=0;self.pos=0
    def take(self,n):
        out=bytearray()
        while len(out)<n:
            if self.idx>=len(self.parts):raise XlsFormatError('SST обрывается')
            if self.pos>=len(self.parts[self.idx]):self.idx+=1;self.pos=0;continue
            step=min(n-len(out),len(self.parts[self.idx])-self.pos)
            out.extend(self.parts[self.idx][self.pos:self.pos+step]);self.pos+=step
        return bytes(out)
    def chars(self,count,wide):
        text=[]
        while count:
            if self.pos>=len(self.parts[self.idx]):
                self.idx+=1;self.pos=0
                wide=bool(self.take(1)[0]&1) # BIFF8 CONTINUE encoding flag
            char_width=2 if wide else 1
            count_here=(len(self.parts[self.idx])-self.pos)//char_width
            n=min(count,count_here)
            if not n:raise XlsFormatError('Неполный Unicode символ в SST')
            text.append(self.take(n*char_width).decode('utf-16le' if wide else 'latin1','replace'))
            count-=n
        return ''.join(text)

def _sst(chunks):
    if not chunks:return []
    c=_Chunks(chunks)
    _,unique=struct.unpack('<II',c.take(8))
    if unique>200000:raise XlsFormatError('Слишком большой SST')
    values=[]
    for _ in range(unique):
        count,flags=struct.unpack('<HB',c.take(3))
        rich=_u16(c.take(2)) if flags&8 else 0
        ext=_u32(c.take(4)) if flags&4 else 0
        values.append(c.chars(count,bool(flags&1)))
        if rich:c.take(rich*4)
        if ext:c.take(ext)
    return values

def read_sheets(path):
    data=_ole_stream(path)
    sheets=[];sst_chunks=[];p=0;on_sst=False
    while p+4<=len(data):
        tag, size=struct.unpack_from('<HH',data,p)
        val=data[p+4:p+4+size]
        if len(val)<size:raise XlsFormatError('Усечённый BIFF8')
        if tag==0x85:
            off=_u32(val);n=val[6];unicode=val[7]&1
            name=val[8:8+n*(2 if unicode else 1)].decode('utf-16le' if unicode else 'latin1','replace')
            sheets.append((off,name,val[5]))
        if tag==0xfc:sst_chunks=[val];on_sst=True
        elif tag==0x3c and on_sst:sst_chunks.append(val)
        else:on_sst=False
        p+=4+size
        if sheets and p>=min(x[0] for x in sheets):break
    strings=_sst(sst_chunks)
    result={}
    for offset,name,typ in sheets:
        if typ!=0:continue # charts are not worksheets
        rows=collections.defaultdict(dict)
        p=offset
        while p+4<=len(data):
            tag,size=struct.unpack_from('<HH',data,p);value=data[p+4:p+4+size];p+=4+size
            if tag==0x0a:break
            if tag==0xfd and len(value)>=10:
                row,col,_,sid=struct.unpack_from('<HHHI',value)
                if sid<len(strings):rows[row][col]=strings[sid]
            elif tag==0x204 and len(value)>=8:
                row,col,_,n=struct.unpack_from('<HHHH',value)
                rows[row][col]=value[8:8+n].decode('cp1251','replace')
            elif tag==0x203 and len(value)>=14:
                row,col,_,num=struct.unpack_from('<HHHd',value)
                rows[row][col]=num
            elif tag==0x27e and len(value)>=10: # RK compact numeric
                row,col,_,rk=struct.unpack_from('<HHHI',value)
                if rk&2: num=struct.unpack('<i',struct.pack('<I',rk))[0]>>2
                else:num=struct.unpack('<d',struct.pack('<Q',(rk & 0xfffffffc)<<32))[0]
                if rk&1:num/=100
                rows[row][col]=num
        result[name]=dict(rows)
    return result
