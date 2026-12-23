"""Cursor-free Linux capture for the Cardboard MJPEG transport."""
import os
from pathlib import Path
import re


def command(source,size,fps,quality,width,offset=(0,0),window_id=0):
    if source in ('wayland','wayland-window'):
        return ['/usr/bin/python3',str(Path(__file__).with_name('portal_capture.py')),
                str(fps),str(quality),'2' if source=='wayland-window' else '1',str(width)]
    if source=='test':
        args=['-f','lavfi','-i',f'testsrc2=size=960x540:rate={fps}']
    elif source in ('x11','x11-window'):
        display=os.environ.get('DISPLAY','')
        if not display: raise RuntimeError('DISPLAY indisponível')
        args=['-f','x11grab','-draw_mouse','0','-framerate',str(fps),'-video_size',size]
        if source=='x11-window':
            if not isinstance(window_id,int) or not 0<window_id<=0xffffffff:
                raise ValueError('Janela X11 inválida')
            args+=['-window_id',str(window_id),'-i',display]
        else:
            x,y=offset
            args+=['-i',display+(f'+{x},{y}' if x or y else '')]
    else: raise ValueError('Fonte de captura inválida')
    return ['ffmpeg','-nostdin','-hide_banner','-loglevel','error',*args,'-an',
            '-vf',f'scale={width}:-2','-r',str(fps),'-q:v',str(quality),
            '-c:v','mjpeg','-threads','2','-f','image2pipe','pipe:1']


def units(stream,codec='mjpeg'):
    if codec!='mjpeg': raise ValueError('Somente MJPEG')
    buf=bytearray()
    while True:
        chunk=os.read(stream.fileno(),65536)
        if not chunk: return
        buf.extend(chunk)
        while True:
            start=buf.find(b'\xff\xd8')
            if start<0:
                if len(buf)>1: del buf[:-1]
                break
            end=buf.find(b'\xff\xd9',start+2)
            if end<0:
                if start: del buf[:start]
                break
            yield bytes(buf[start:end+2])
            del buf[:end+2]
        if len(buf)>16*1024*1024: raise ValueError('Quadro JPEG excedeu o limite')
