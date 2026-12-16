"""Render an offline wizard and copy the starter inputs. Run from repo root."""
import json
import shutil
from pathlib import Path

here=Path(__file__).parent
out=Path('tmp/intake/AppKit')
out.mkdir(parents=True,exist_ok=True)
samples={p.name:p.read_text() for p in (here/'samples').glob('*.py')}
for file in ['runner.py','Dockerfile','requirements.txt']:
    samples[file]=(here/file).read_text()
samples['photo_bundle.py']=Path('workers/photo_bundle.py').read_text()
html=(here/'wizard.html').read_text().replace('/*__SAMPLES__*/null',json.dumps(samples,ensure_ascii=False).replace('</','<\\/'))
(out/'02-应用打包助手.html').write_text(html)
shutil.copytree(here/'samples',out/'03-code',dirs_exist_ok=True)
shutil.copytree('tmp/sr/kit/03_inputs',out/'04-input',dirs_exist_ok=True)
