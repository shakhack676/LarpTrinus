"""MJPEG conversion for Cardboard. Packed stereo is passed through unchanged."""
import json
import os
from pathlib import Path


def mask_path():
    return Path(os.environ.get('XDG_CONFIG_HOME',str(Path.home()/'.config'))) / 'larp-trinus/conversion.json'


def validate_mask(data):
    if not isinstance(data,dict): raise ValueError('Máscara inválida')
    if not data.get('enabled'): return {'enabled':False}
    path=Path(str(data.get('path',''))).expanduser().resolve()
    if not path.is_file() or path.suffix.lower() not in ('.png','.jpg','.jpeg'):
        raise ValueError('Selecione uma máscara PNG ou JPEG existente')
    rect=data.get('rect',())
    dest=data.get('dest',())
    if not isinstance(rect,(list,tuple)) or len(rect)!=4 or not isinstance(dest,(list,tuple)) or len(dest)!=2:
        raise ValueError('Área de máscara inválida')
    x,y,w,h=map(int,rect); dx,dy=map(int,dest)
    if min(x,y,dx,dy)<0 or min(w,h)<1 or x+w>100 or y+h>100 or dx+w>100 or dy+h>100:
        raise ValueError('As áreas devem caber em 100% da imagem')
    return dict(enabled=True,path=str(path),rect=[x,y,w,h],dest=[dx,dy])


def load_mask():
    try: return validate_mask(json.loads(mask_path().read_text()))
    except (OSError,ValueError,TypeError): return {'enabled':False}


def save_mask(data):
    data=validate_mask(data)
    p=mask_path(); p.parent.mkdir(parents=True,exist_ok=True)
    import tempfile
    fd,tmp=tempfile.mkstemp(dir=p.parent)
    try:
        with os.fdopen(fd,'w') as f: json.dump(data,f,indent=2)
        os.replace(tmp,p)
    finally:
        if os.path.exists(tmp): os.unlink(tmp)
    return data


def conversion_command(opts):
    """Return a second FFmpeg command, or None for already-packed stereo."""
    layout=opts.get('layout','sbs')
    mask=validate_mask(opts.get('mask',{}))
    if layout=='flat' and not mask['enabled']: return None
    w=int(opts['width']); h=w*9//16; half=w//2
    args=['ffmpeg','-nostdin','-hide_banner','-loglevel','error',
          '-f','image2pipe','-framerate',str(opts['fps']),'-c:v','mjpeg','-i','pipe:0']
    filt=f'[0:v]scale={w}:{h}:force_original_aspect_ratio=decrease,pad={w}:{h}:(ow-iw)/2:(oh-ih)/2,setsar=1[base];'
    base='base'
    if mask['enabled']:
        x,y,mw,mh=mask['rect']; dx,dy=mask['dest']
        x=x*w//100; y=y*h//100; mw=max(2,mw*w//100); mh=max(2,mh*h//100)
        dx=dx*w//100; dy=dy*h//100
        args+=['-loop','1','-framerate',str(opts['fps']),'-i',mask['path']]
        filt+=(f'[base]split[main][part];[part]crop={mw}:{mh}:{x}:{y},format=rgba[rgba];'
               f'[1:v]scale={mw}:{mh},format=gray[alpha];[rgba][alpha]alphamerge[patch];'
               f'[main][patch]overlay={dx}:{dy}:shortest=1[masked];')
        base='masked'
    if layout=='flat':
        filt+=f'[{base}]null[out]'
    else:
        filt+=(f'[{base}]scale={half}:{h}:force_original_aspect_ratio=decrease,'
               f'pad={half}:{h}:(ow-iw)/2:(oh-ih)/2,setsar=1,split=2[l][r];')
        if layout=='fake':
            filt+=('[l]crop=iw-16:ih:16:0,pad=iw+16:ih:0:0[ll];'
                   '[r]crop=iw-16:ih:0:0,pad=iw+16:ih:16:0[rr];[ll][rr]hstack[out]')
        else: filt+='[l][r]hstack[out]'
    return args+['-filter_complex_threads','1','-filter_complex',filt,'-map','[out]',
                 '-c:v','mjpeg','-threads','2','-q:v',str(opts['quality']),'-f','image2pipe','pipe:1']
