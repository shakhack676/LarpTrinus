"""Single-encode low-latency Linux capture for the legacy MJPEG client."""
import os
from pathlib import Path

from cardboard_video import validate_mask


def cardboard_layout(layout='flat'):
    """The Cardboard client receives a single full image for normal desktop.

    Historical mono/sbs settings meant server-side duplication. The client
    may itself project the received texture into both eye viewports.
    Explicit fake conversion remains a separate experimental mode.
    """
    if layout in ('flat','mono','sbs'): return 'flat'
    if layout=='fake': return 'fake'
    raise ValueError('Formato Cardboard inválido')


def filter_spec(opts):
    """Pass one full desktop image; apply optional masks or explicit fake conversion."""
    width=int(opts['width']); height=width*9//16; half=width//2
    layout=cardboard_layout(opts.get('layout','flat'))
    mask=validate_mask(opts.get('mask',{}))
    if layout=='flat' and not mask['enabled']:
        return [],f'[0:v]scale={width}:-2,setsar=1[out]'
    filt=(f'[0:v]scale={width}:{height}:force_original_aspect_ratio=decrease,'
          f'pad={width}:{height}:(ow-iw)/2:(oh-ih)/2,setsar=1[base];')
    extra=[]; base='base'
    if mask['enabled']:
        x,y,mw,mh=mask['rect']; dx,dy=mask['dest']
        x=x*width//100; y=y*height//100
        mw=max(2,mw*width//100); mh=max(2,mh*height//100)
        dx=dx*width//100; dy=dy*height//100
        extra=['-loop','1','-framerate',str(opts['fps']),'-i',mask['path']]
        filt+=(f'[base]split[main][part];[part]crop={mw}:{mh}:{x}:{y},format=rgba[rgba];'
               f'[1:v]scale={mw}:{mh},format=gray[alpha];[rgba][alpha]alphamerge[patch];'
               f'[main][patch]overlay={dx}:{dy}:shortest=1[masked];')
        base='masked'
    if layout=='flat': return extra,filt+f'[{base}]null[out]'
    filt+=(f'[{base}]scale={half}:{height}:force_original_aspect_ratio=decrease,'
           f'pad={half}:{height}:(ow-iw)/2:(oh-ih)/2,setsar=1,split=2[l][r];')
    if layout=='fake':
        filt+=('[l]crop=iw-16:ih:16:0,pad=iw+16:ih:0:0[ll];'
               '[r]crop=iw-16:ih:0:0,pad=iw+16:ih:16:0[rr];[ll][rr]hstack[out]')
    else: raise ValueError('Formato de conversão inválido')
    return extra,filt


def commands(opts):
    """Return one FFmpeg process, or a raw portal producer followed by FFmpeg.

    No intermediate JPEG encode/decode is used. PipeWire's portal producer
    writes raw RGB frames. The final encoder is the only MJPEG encoder.
    """
    source=opts['source']; fps=int(opts['fps']); width=int(opts['width'])
    height=width*9//16; portal=None
    layout_opts=dict(opts)
    if source=='steamvr':
        source='x11'; layout_opts.update(layout='flat',mask={})
    if source in ('wayland','wayland-window'):
        portal=['/usr/bin/python3',str(Path(__file__).with_name('portal_capture.py')),
                str(fps),str(opts['quality']),'2' if source=='wayland-window' else '1',str(width),'raw']
        inp=['-f','rawvideo','-pixel_format','rgb24','-video_size',f'{width}x{height}',
             '-framerate',str(fps),'-i','pipe:0']
    elif source=='test':
        inp=['-f','lavfi','-i',f'testsrc2=size=960x540:rate={fps}']
    elif source in ('x11','x11-window'):
        display=os.environ.get('DISPLAY','')
        if not display: raise RuntimeError('DISPLAY indisponível')
        inp=['-f','x11grab','-draw_mouse','0','-framerate',str(fps),'-video_size',opts['size']]
        if source=='x11-window':
            window=opts.get('window_id',0)
            if not isinstance(window,int) or not 0<window<=0xffffffff: raise ValueError('Janela X11 inválida')
            inp+=['-window_id',str(window),'-i',display]
        else:
            x,y=opts.get('offset',(0,0))
            inp+=['-i',display+(f'+{x},{y}' if x or y else '')]
    else: raise ValueError('Fonte de captura inválida')
    extra,filt=filter_spec(layout_opts)
    encoder=(['ffmpeg','-nostdin','-hide_banner','-loglevel','error','-filter_complex_threads','1']
             +inp+extra+['-an','-filter_complex',filt,'-map','[out]',
              '-fps_mode','passthrough','-c:v','mjpeg','-threads','1',
              '-q:v',str(opts['quality']),'-flush_packets','1','-f','image2pipe','pipe:1'])
    return portal,encoder
