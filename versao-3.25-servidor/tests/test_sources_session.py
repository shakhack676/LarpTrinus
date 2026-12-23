import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'linux'))
import capture_sources as sources
import controllers
import profiles
import video

class SourceTests(unittest.TestCase):
    def test_monitor_geometry_and_session(self):
        text='Monitors: 2\n 0: +*eDP-1 1920/309x1080/174+0+0 eDP-1\n 1: +DP-1 2560/600x1440/340+1920+0 DP-1'
        self.assertEqual(sources.monitors(text)[1],('DP-1',2560,1440,1920,0))
        self.assertEqual(sources.desktop('Screen 0: minimum 8 x 8, current 4480 x 1440, maximum 8192 x 8192'),(4480,1440,0,0))
        self.assertEqual(sources.geometry(2560,1440,1920,0),('2560x1440',(1920,0)))
        with self.assertRaises(ValueError): sources.geometry(1920,1080,-10,0)

    def test_sources_and_real_portal_backend(self):
        self.assertFalse(sources.available('wayland',{}))
        self.assertTrue(sources.available('wayland-window',{'WAYLAND_DISPLAY':'wayland-1'}))
        self.assertEqual(sources.code(sources.LABELS['x11-monitor']),'x11-monitor')
        self.assertEqual(video.command('wayland-window','1280x720',15,7,width=640)[-2:],['2','640'])
        self.assertEqual(video.command('wayland','1280x720',15,7)[-2:],['1','960'])
        self.assertEqual(profiles.validate({'source':'x11-monitor','monitor':'DP-1'})['monitor'],'DP-1')

    def test_joycon_directional_device(self):
        with tempfile.TemporaryDirectory() as d:
            dev=Path(d)/'event2/device'
            (dev/'capabilities').mkdir(parents=True)
            (dev/'name').write_text('Nintendo Switch Left Joy-Con')
            (dev/'capabilities/key').write_text(f'{1<<0x220:x}')
            self.assertEqual(len(controllers.scan(d)),1)
        self.assertEqual(controllers.action((0,0,1,0x220,1),{'recenter':'Direcional cima','toggle':'Desativado'}),'recenter')

class SessionTests(unittest.TestCase):
    def test_joint_start_stop_and_failure(self):
        from session_link import SessionLink
        link=SessionLink();events=[]
        self.assertFalse(link.activate(lambda:False,lambda:False,events.append))
        self.assertFalse(link.linked);self.assertEqual(events,[])
        self.assertTrue(link.activate(lambda:False,lambda:True,events.append))
        self.assertEqual(events,[True])
        link.video_stopped(events.append)
        self.assertEqual(events,[True,False])
        link.video_stopped(events.append)
        self.assertEqual(events,[True,False])
    def test_attach_to_running_video(self):
        from session_link import SessionLink
        link=SessionLink();events=[]
        def unexpected(): self.fail('Vídeo já iniciado')
        self.assertTrue(link.activate(lambda:True,unexpected,events.append))
        self.assertEqual(events,[True])

class StereoLayoutTests(unittest.TestCase):
    def test_desktop_sbs_duplicates_full_frame(self):
        for source in ('x11','x11-window','wayland','wayland-window'):
            self.assertEqual(video.capture_layout(source,'sbs'),'mono')
    def test_packed_stereo_preserved(self):
        self.assertEqual(video.capture_layout('steamvr','sbs'),'sbs')
        self.assertEqual(video.capture_layout('wayland','flat'),'flat')
