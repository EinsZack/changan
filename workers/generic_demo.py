"""Reference registered application used for generic-task smoke acceptance."""
import json, os, zipfile
from pathlib import Path
p=json.loads(Path('/run/task/payload.json').read_text())
inputs=Path('/work/input')
source=next(iter(inputs.glob('*')),None)
entries=[]
if source and zipfile.is_zipfile(source):
    with zipfile.ZipFile(source) as z: entries=[x.filename for x in z.infolist() if not x.is_dir()]
else:
    entries=[source.name] if source else []
threshold=p.get('parameters',{}).get('threshold',0)
result={'application':'generic-python-demo','input_files':len(entries),'selected_files':[x for x in entries if len(x)>=int(threshold)],'threshold':threshold}
out=Path('/work/output');out.mkdir(parents=True,exist_ok=True)
(out/'result.json').write_text(json.dumps(result,ensure_ascii=False,indent=2))
import hashlib
raw=(out/'result.json').read_bytes()
(out/'manifest.json').write_text(json.dumps({'files':[{'name':'result.json','bytes':len(raw),'sha256':hashlib.sha256(raw).hexdigest()}]}))
