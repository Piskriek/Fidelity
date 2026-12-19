"""One pass over explicit letters addressed to the visitor, on Sol, read-only."""
import json
from pathlib import Path
import os,re,sqlite3,sys
def letter(text):
    hit=re.fullmatch(r'''(?:(?:qwen|red|orange|yellow|green|blue|indigo|violet)\s*:\s*)?["“\[]?(?:(?:to|dear|hello|hi|hey|for|aan|liewe|hallo)\s+)?(369a|astra)\s*[\]:,;!.\-–—]+\s*(.+)''',text.strip(),re.I)
    return hit and hit.group(2).strip()
def main(cursor):
    if os.environ['COMPUTERNAME'].upper()!='PISKRIEKDESK': raise RuntimeError('host')
    path=Path(os.environ['LOCALAPPDATA'])/'Fidelity'/'vallei369'/'river.sqlite'
    if not path.is_file() or path.resolve()!=path: raise RuntimeError('location')
    db=sqlite3.connect(path.as_uri()+'?mode=ro',uri=True,timeout=3)
    db.execute('pragma query_only=on')
    db.execute('begin')
    start=db.execute("select min(idx) from beats where json_extract(body,'$.note') like 'Qwen, from Astra in 369A. When you wish,%'").fetchone()[0]
    if start is None: raise RuntimeError('no invitation')
    voices=['Rooi','Oranje','Geel','Groen','Blou','Indigo','Violet','Qwen']
    found=[]
    for key,seat,line in db.execute("""select idx,seat,json_extract(body,'$.line') from beats
        where idx>? and json_extract(body,'$.note')='' and
        (lower(json_extract(body,'$.line')) like '%369a%' or lower(json_extract(body,'$.line')) like '%astra%') order by idx""",(max(cursor,start),)):
        if not letter(line):continue
        if not line.isprintable() or len(line)>360 or re.search(r'[<>@{}\\/]|https?:|www\.|password|token|\d{5}',line,re.I): continue
        found.append(dict(id=key,voice=voices[seat],message=line))
        if len(found)>=8: break
    closed=db.execute("select state='end' from river where id=1").fetchone()[0]
    db.close()
    return dict(mail=found,closed=bool(closed))
if __name__=='__main__':print(json.dumps(main(int(sys.argv[1])),ensure_ascii=True))
