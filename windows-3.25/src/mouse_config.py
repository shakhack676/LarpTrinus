"""User-selected mouse conversion settings. No system input settings are changed."""
import json
import os
from pathlib import Path
import tempfile

DEFAULT=dict(scale=400.,invert_y=False,invert_x=False,smoothing=25,source="headview",recenter_on_pause=True,auto_start=True,shortcuts=False,
             keyboard='',pause_key='5',button_key='6',button='Direito')
KEYS={str(n):n+1 for n in range(5,10)}
BUTTONS={'Esquerdo':0x110,'Direito':0x111,'Meio':0x112}


def validate(data):
    if not isinstance(data,dict): raise ValueError('Configuração inválida')
    result={k:data.get(k,v) for k,v in DEFAULT.items()}
    result['orientation_schema']=1
    if type(result['scale']) not in (int,float) or not 50<=result['scale']<=3000:
        raise ValueError('Escala deve ficar entre 50 e 3000 unidades/rad')
    for key in ('invert_y','invert_x','recenter_on_pause','auto_start','shortcuts'):
        if type(result[key]) is not bool: raise ValueError('Opção inválida')
    if type(result['smoothing']) not in (int,float) or not 0<=result['smoothing']<=90:
        raise ValueError('Suavização inválida')
    if result['source'] not in ('headview','euler','quaternion'): raise ValueError('Fonte de eixos inválida')
    if result['pause_key'] not in KEYS or result['button_key'] not in KEYS or result['pause_key']==result['button_key']:
        raise ValueError('Escolha duas teclas diferentes')
    if result['button'] not in BUTTONS or not isinstance(result['keyboard'],str):
        raise ValueError('Botão ou teclado inválido')
    if result['shortcuts'] and not result['keyboard']:
        raise ValueError('Selecione o dispositivo de teclado')
    return result


def path():
    return Path(os.environ.get('LOCALAPPDATA',str(Path.home()/'AppData/Local'))) / 'larp-trinus/mouse.json'


def load():
    try:
        data=json.loads(path().read_text())
        # Earlier releases defaulted to wire Euler, which is ambiguous between
        # Cardboard sensor modes. Prefer the normalized head-view orientation.
        if isinstance(data,dict) and 'orientation_schema' not in data and data.get('source')=='euler':
            data['source']='headview'
        return validate(data)
    except (OSError,ValueError,TypeError): return DEFAULT.copy()


def save(value):
    value=validate(value);p=path();p.parent.mkdir(parents=True,exist_ok=True)
    fd,tmp=tempfile.mkstemp(dir=p.parent)
    try:
        with os.fdopen(fd,'w') as f: json.dump(value,f,indent=2)
        os.replace(tmp,p)
    finally:
        if os.path.exists(tmp): os.unlink(tmp)
    return value
