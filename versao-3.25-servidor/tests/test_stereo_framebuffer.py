"""Regression: real MJPEG encode/decode plus a two-viewport reference renderer.

This is a synthetic renderer, not the proprietary Trinus Android framebuffer.
"""
import shutil
import subprocess
import sys
from pathlib import Path
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'linux'))
from cardboard_pipeline import cardboard_layout,filter_spec

W,H=320,180

def fixture():
    # One red landmark on a dark full desktop, away from the center.
    return bytes(c for y in range(H) for x in range(W)
                 for c in ((245,20,20) if 65<=x<105 and 65<=y<110 else (25,40,55)))

def run(args,data):
    return subprocess.run(['ffmpeg','-nostdin','-hide_banner','-loglevel','error']+args,
                          input=data,capture_output=True,check=True,timeout=15).stdout

def encode_decode(filt):
    jpeg=run(['-f','rawvideo','-pixel_format','rgb24','-video_size',f'{W}x{H}',
              '-i','pipe:0','-filter_complex_threads','1','-filter_complex',filt,'-map','[out]',
              '-frames:v','1','-c:v','mjpeg','-threads','1','-q:v','3','-f','image2pipe','pipe:1'],fixture())
    rgb=run(['-f','image2pipe','-c:v','mjpeg','-i','pipe:0','-frames:v','1',
             '-pix_fmt','rgb24','-f','rawvideo','pipe:1'],jpeg)
    return rgb

def reference_framebuffer(texture,tw,th):
    # Two independent eye viewports, each sampling the full texture in UV space.
    # Mild radial warp models lens correction without changing the eye count.
    out=bytearray(2*W*H*3)
    for eye in range(2):
        for y in range(H):
            for x in range(W):
                u=(x+.5)/W*2-1; v=(y+.5)/H*2-1
                r=1+.035*(u*u+v*v)
                tx=int((u*r+1)*.5*tw); ty=int((v*r+1)*.5*th)
                if 0<=tx<tw and 0<=ty<th:
                    a=(ty*tw+tx)*3; b=(y*W*2+eye*W+x)*3
                    out[b:b+3]=texture[a:a+3]
    return out

def red_components(rgb,width,height):
    marked=set()
    for i in range(width*height):
        r,g,b=rgb[i*3:i*3+3]
        if r>150 and r>g*1.8 and r>b*1.8: marked.add(i)
    sizes=[]
    while marked:
        todo=[marked.pop()]; n=0
        while todo:
            i=todo.pop();n+=1;x=i%width
            for j in (i-width,i+width,i-1 if x else -1,i+1 if x+1<width else -1):
                if j in marked: marked.remove(j);todo.append(j)
        if n>20: sizes.append(n)
    return sizes

class StereoRegressionTests(unittest.TestCase):
    def test_legacy_desktop_settings_do_not_pack(self):
        for name in ('flat','mono','sbs'):
            self.assertEqual(cardboard_layout(name),'flat')
            _,f=filter_spec(dict(width=640,fps=30,layout=name))
            self.assertNotIn('hstack',f)
            self.assertNotIn('split',f)
        with self.assertRaises(ValueError): cardboard_layout('unknown')
    @unittest.skipUnless(shutil.which('ffmpeg'),'FFmpeg ausente')
    def test_two_eyes_after_real_mjpeg(self):
        _,f=filter_spec(dict(width=640,fps=30,layout='sbs'))
        decoded=encode_decode(f)
        self.assertEqual(len(decoded),640*360*3)
        fb=reference_framebuffer(decoded,640,360)
        self.assertEqual(len(red_components(fb,2*W,H)),2)
    @unittest.skipUnless(shutil.which('ffmpeg'),'FFmpeg ausente')
    def test_old_packed_control_has_four_landmarks(self):
        old=('[0:v]scale=320:180,split=2[l][r];[l][r]hstack[out]')
        decoded=encode_decode(old)
        fb=reference_framebuffer(decoded,640,180)
        self.assertEqual(len(red_components(fb,2*W,H)),4)
    @unittest.skipUnless(shutil.which('ffmpeg'),'FFmpeg ausente')
    def test_original_aspect_ratio_is_preserved(self):
        _,f=filter_spec(dict(width=640,fps=30,layout='sbs'))
        jpeg=run(['-f','lavfi','-i','color=blue:size=320x240:rate=1',
                  '-filter_complex_threads','1','-filter_complex',f,'-map','[out]',
                  '-frames:v','1','-c:v','mjpeg','-threads','1','-f','image2pipe','pipe:1'],b'')
        decoded=run(['-f','image2pipe','-c:v','mjpeg','-i','pipe:0','-frames:v','1',
                     '-pix_fmt','rgb24','-f','rawvideo','pipe:1'],jpeg)
        self.assertEqual(len(decoded),640*480*3)
