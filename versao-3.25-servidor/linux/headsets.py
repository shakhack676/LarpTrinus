"""User-editable headset profiles. IPD is a software setting in millimeters."""
import json
import math
import os
from pathlib import Path
import tempfile

BUILTIN={'Padrão':64.,'Estreito':60.,'Largo':68.}

def path():
    return Path(os.environ.get('XDG_CONFIG_HOME',str(Path.home()/'.config')))/'larp-trinus/headsets.json'

def validate(name,ipd):
    if not isinstance(name,str) or not name.strip() or '\0' in name or len(name.strip().encode('utf-8'))>31:
        raise ValueError('Nome deve ter de 1 a 31 bytes UTF-8')
    if isinstance(ipd,bool): raise ValueError('IPD inválido')
    try: ipd=float(ipd)
    except (ValueError,TypeError): raise ValueError('IPD inválido')
    if not math.isfinite(ipd) or not 50<=ipd<=80: raise ValueError('IPD deve estar entre 50 e 80 mm')
    return name.strip(),ipd

def load():
    try:
        raw=json.loads(path().read_text(encoding='utf-8'))
        profiles=BUILTIN.copy()
        for n,v in raw.get('profiles',{}).items():
            n,v=validate(n,v); profiles[n]=v
        active=raw.get('active','Padrão')
        if active not in profiles: active='Padrão'
        return profiles,active
    except (OSError,ValueError,TypeError,AttributeError): return BUILTIN.copy(),'Padrão'

def current():
    profiles,active=load()
    return {'name':active,'ipd_mm':profiles[active]}

def save(name,ipd,activate=True):
    name,ipd=validate(name,ipd)
    profiles,active=load()
    profiles[name]=ipd
    if activate: active=name
    p=path(); p.parent.mkdir(parents=True,exist_ok=True)
    fd,tmp=tempfile.mkstemp(dir=p.parent)
    try:
        with os.fdopen(fd,'w',encoding='utf-8') as f:
            json.dump({'profiles':profiles,'active':active},f,ensure_ascii=False,indent=2)
        os.replace(tmp,p)
    finally:
        if os.path.exists(tmp): os.unlink(tmp)
    return profiles,active
