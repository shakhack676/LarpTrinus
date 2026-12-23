"""Local presets for image conversion; no injection or game execution."""
import json
import os
from pathlib import Path
import tempfile

LAYOUTS=('flat','mono','sbs','fake')

def path():
    return Path(os.environ.get('XDG_CONFIG_HOME',str(Path.home()/'.config'))) / 'larp-trinus/conversion-profiles.json'

def validate(name,layout):
    name=str(name).strip()
    if not name or len(name)>80 or any(ord(c)<32 for c in name) or layout not in LAYOUTS:
        raise ValueError('Nome ou formato inválido')
    return name,layout

def load():
    try:
        raw=json.loads(path().read_text())
        return dict(validate(k,v) for k,v in raw.items())
    except (OSError,ValueError,TypeError,AttributeError): return {}

def save(items):
    items=dict(validate(k,v) for k,v in items.items())
    p=path();p.parent.mkdir(parents=True,exist_ok=True)
    fd,tmp=tempfile.mkstemp(dir=p.parent)
    try:
        with os.fdopen(fd,'w') as f: json.dump(items,f,indent=2,ensure_ascii=False)
        os.replace(tmp,p)
    finally:
        if os.path.exists(tmp): os.unlink(tmp)
    return items
