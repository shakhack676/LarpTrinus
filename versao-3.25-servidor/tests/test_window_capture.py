import os
from pathlib import Path
import shutil
import subprocess
import sys
import unittest
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'linux'))
import capture_sources as sources
import profiles
import video

class WindowCaptureTests(unittest.TestCase):
    def test_window_command_excludes_cursor_and_requires_id(self):
        with patch.dict(os.environ,{'DISPLAY':':0'},clear=True):
            args=video.input_args('x11-window','800x600',15,window_id=0x123)
            self.assertEqual(args[args.index('-window_id')+1],'291')
            self.assertEqual(args[args.index('-draw_mouse')+1],'0')
            with self.assertRaises(ValueError): video.input_args('x11-window','800x600',15)
        self.assertEqual(profiles.validate({'source':'x11-window'})['source'],'x11-window')

    def test_query_window_list_and_geometry(self):
        def run(args,**kwargs):
            if args[0]=='xwininfo': out='  Width: 800\n  Height: 600\n'
            elif '-root' in args: out='_NET_CLIENT_LIST: window id # 0x123, 0x456'
            elif '0x123' in args: out='_NET_WM_NAME = "Jogo"'
            else: out='WM_NAME = "Outro"'
            return subprocess.CompletedProcess(args,0,stdout=out)
        with patch.object(sources.subprocess,'run',side_effect=run):
            self.assertEqual(sources.query_windows()['Jogo · 0x123'],0x123)
            self.assertEqual(sources.window_size(0x123),'800x600')
        with self.assertRaises(ValueError): sources.window_size(0)

    @unittest.skipUnless(shutil.which('ffmpeg'),'FFmpeg indisponível')
    def test_synthetic_mjpeg_encodes(self):
        args=video.command('test','1280x720',10,7,width=640,layout='mono')
        # Limit the synthetic source without starting a desktop or a network listener.
        args[-1:-1]=['-frames:v','2']
        run=subprocess.run(args,stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=15)
        self.assertEqual(run.returncode,0,run.stderr.decode(errors='replace'))
        self.assertTrue(run.stdout.startswith(b'\xff\xd8'))
