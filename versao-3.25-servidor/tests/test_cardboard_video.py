import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'linux'))
import cardboard_video as video


class ConversionTests(unittest.TestCase):
    def test_mask_validation(self):
        self.assertEqual(video.validate_mask({}),{'enabled':False})
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'mask.png'; p.touch()
            good=dict(enabled=True,path=str(p),rect=[0,10,20,30],dest=[40,50])
            self.assertTrue(video.validate_mask(good)['enabled'])
            with self.assertRaises(ValueError): video.validate_mask(dict(good,dest=[90,50]))
            with self.assertRaises(ValueError): video.validate_mask(dict(good,path='/missing.png'))

    @unittest.skipUnless(shutil.which('ffmpeg') and shutil.which('ffprobe'),'FFmpeg ausente')
    def test_real_conversions(self):
        src=subprocess.run(['ffmpeg','-hide_banner','-loglevel','error','-f','lavfi','-i',
            'testsrc2=size=640x360:rate=5','-frames:v','1','-c:v','mjpeg','-threads','1',
            '-f','image2pipe','pipe:1'],capture_output=True,check=True).stdout
        for layout in ('mono','sbs','fake'):
            args=video.conversion_command(dict(layout=layout,width=640,fps=5,quality=6))
            out=subprocess.run(args,input=src,capture_output=True,timeout=10)
            self.assertEqual(out.returncode,0,out.stderr.decode())
            self.assertTrue(out.stdout.startswith(b'\xff\xd8'))
            info=subprocess.run(['ffprobe','-v','error','-show_entries','stream=width,height',
                '-of','csv=p=0','-i','pipe:0'],input=out.stdout,capture_output=True,check=True)
            self.assertEqual(info.stdout.strip(),b'640,360')
        self.assertIsNone(video.conversion_command(dict(layout='flat')))

    @unittest.skipUnless(shutil.which('ffmpeg'),'FFmpeg ausente')
    def test_mask_pipeline(self):
        with tempfile.TemporaryDirectory() as d:
            path=str(Path(d)/'mask.png')
            subprocess.run(['ffmpeg','-loglevel','error','-f','lavfi','-i','color=white:size=64x64',
                '-frames:v','1','-threads','1',path],check=True)
            src=subprocess.run(['ffmpeg','-loglevel','error','-f','lavfi','-i','testsrc2=size=640x360',
                '-frames:v','1','-c:v','mjpeg','-threads','1','-f','image2pipe','pipe:1'],
                capture_output=True,check=True).stdout
            args=video.conversion_command(dict(layout='sbs',width=640,fps=5,quality=6,
                mask=dict(enabled=True,path=path,rect=[0,0,20,20],dest=[40,40])))
            out=subprocess.run(args,input=src,capture_output=True,timeout=10)
            self.assertEqual(out.returncode,0,out.stderr.decode())
            self.assertTrue(out.stdout.startswith(b'\xff\xd8'))

class PresetTests(unittest.TestCase):
    def test_presets_and_filter(self):
        import conversion_profiles as profiles
        from cardboard import SensorFilter
        from math import pi
        with tempfile.TemporaryDirectory() as d:
            from unittest.mock import patch
            with patch.dict(os.environ,{'XDG_CONFIG_HOME':d}):
                profiles.save({'Jogo':'fake'})
                self.assertEqual(profiles.load(),{'Jogo':'fake'})
                with self.assertRaises(ValueError): profiles.save({'Jogo':'unknown'})
        f=SensorFilter()
        f.update((pi-.01,0,0),.5)
        yaw,_,_=f.update((-pi+.01,0,0),.5)
        self.assertLess(abs(abs(yaw)-pi),.02)
        f.reset()
        self.assertEqual(f.update((1,2,3),.9),(1,2,3))
