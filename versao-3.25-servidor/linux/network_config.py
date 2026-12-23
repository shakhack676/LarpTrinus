"""Validated local network configuration."""
import json
import os
from pathlib import Path
import tempfile

DEFAULT={'discovery':4241,'orientation':4242,'video':4243,'pose':4244}

def path():
    return Path(os.environ.get('XDG_CONFIG_HOME',str(Path.home()/'.config')))/'larp-trinus/ports.json'

def validate(values):
    if not isinstance(values,dict): raise ValueError('Configuração inválida')
    result={k:values.get(k,v) for k,v in DEFAULT.items()}
    if any(type(v) is not int or not 1024<=v<=65535 for v in result.values()):
        raise ValueError('Portas devem estar entre 1024 e 65535')
    if len(set(result.values()))!=len(result): raise ValueError('Use portas distintas')
    return result

def load():
    try: return validate(json.loads(path().read_text(encoding='utf-8')))
    except (OSError,ValueError,TypeError): return DEFAULT.copy()

def save(values):
    values=validate(values)
    p=path(); p.parent.mkdir(parents=True,exist_ok=True)
    fd,tmp=tempfile.mkstemp(dir=p.parent)
    try:
        with os.fdopen(fd,'w') as f: json.dump(values,f,indent=2)
        os.replace(tmp,p)
    finally:
        if os.path.exists(tmp): os.unlink(tmp)
    return values
