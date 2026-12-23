"""Windows GDI capture and single-encode MJPEG pipeline."""
import os
from pathlib import Path
import shutil
import sys


def ffmpeg_path():
    roots=[Path(getattr(sys,'_MEIPASS',Path(__file__).resolve().parent)),
           Path(sys.executable).resolve().parent]
    for root in roots:
        for name in ('ffmpeg.exe','ffmpeg'):
            p=root/name
            if p.is_file(): return str(p)
    found=shutil.which('ffmpeg')
    if found: return found
    raise FileNotFoundError('FFmpeg não encontrado. Use o pacote Windows completo.')


def monitors():
    """Return physical pixel rectangles relative to the primary display."""
    if sys.platform!='win32': return []
    import ctypes
    from ctypes import wintypes
    user=ctypes.WinDLL('user32',use_last_error=True)
    try:
        user.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
    except AttributeError:
        try: user.SetProcessDPIAware()
        except AttributeError: pass
    result=[]
    callback_type=ctypes.WINFUNCTYPE(wintypes.BOOL,wintypes.HMONITOR,wintypes.HDC,
                                   ctypes.POINTER(wintypes.RECT),wintypes.LPARAM)
    @callback_type
    def collect(handle,dc,rect,data):
        r=rect.contents
        result.append((r.left,r.top,r.right-r.left,r.bottom-r.top))
        return True
    user.EnumDisplayMonitors.argtypes=(wintypes.HDC,ctypes.POINTER(wintypes.RECT),callback_type,wintypes.LPARAM)
    user.EnumDisplayMonitors.restype=wintypes.BOOL
    if not user.EnumDisplayMonitors(None,None,collect,0):
        raise OSError(ctypes.get_last_error(),'Falha ao listar monitores')
    return sorted(result,key=lambda r:(r[0]!=0 or r[1]!=0,r[0],r[1]))


def desktop_rect(displays):
    if not displays: raise ValueError('Nenhum monitor disponível')
    left=min(r[0] for r in displays);top=min(r[1] for r in displays)
    right=max(r[0]+r[2] for r in displays);bottom=max(r[1]+r[3] for r in displays)
    return left,top,right-left,bottom-top


def commands(opts):
    fps=int(opts['fps']);width=int(opts['width']);quality=int(opts['quality'])
    if not 1<=fps<=120 or not 320<=width<=3840 or not 2<=quality<=31:
        raise ValueError('Parâmetros de vídeo inválidos')
    source=opts['source']
    if source=='test':
        inp=['-f','lavfi','-i',f'testsrc2=size=960x540:rate={fps}']
    elif source in ('desktop','monitor'):
        x,y,w,h=opts['rect']
        if not all(type(v) is int for v in (x,y,w,h)) or w<1 or h<1:
            raise ValueError('Área de captura inválida')
        inp=['-f','gdigrab','-draw_mouse','0','-framerate',str(fps),
             '-offset_x',str(x),'-offset_y',str(y),'-video_size',f'{w}x{h}','-i','desktop']
    elif source=='window':
        title=opts.get('title','').strip()
        if not title or '\x00' in title: raise ValueError('Informe o título da janela')
        inp=['-f','gdigrab','-draw_mouse','0','-framerate',str(fps),'-i','title='+title]
    else: raise ValueError('Fonte de captura inválida')
    # A textura inteira é enviada uma vez. O cliente faz a projeção por olho.
    return None,[ffmpeg_path(),'-nostdin','-hide_banner','-loglevel','error',
                 *inp,'-an','-vf',f'scale={width}:-2,setsar=1',
                 '-fps_mode','passthrough','-c:v','mjpeg','-threads','1',
                 '-q:v',str(quality),'-flush_packets','1','-f','image2pipe','pipe:1']
