import os
from pathlib import Path
import struct
import sys
import tempfile
import unittest
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'linux'))
import controllers
import capture_cursor
import focus_profiles
import video

class ControllerTests(unittest.TestCase):
    def test_scan_hotplug_without_opening_device(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d); dev=root/'event7/device'
            (dev/'capabilities').mkdir(parents=True)
            (dev/'capabilities/key').write_text(f'{1<<0x130:x}')
            (dev/'name').write_text('Controle USB')
            found=controllers.scan(root,root/'dev')
            self.assertEqual(len(found),1)
            self.assertEqual(found[0]['name'],'Controle USB')
            (dev/'capabilities/key').write_text('1')
            self.assertEqual(controllers.scan(root,root/'dev'),[])

    def test_mapping_and_focus(self):
        event=(0,0,1,controllers.BUTTONS['L1'],1)
        self.assertEqual(controllers.action(event,controllers.DEFAULT),'recenter')
        self.assertIsNone(controllers.action((*event[:-1],2),controllers.DEFAULT))
        with self.assertRaises(ValueError):
            controllers.validate({'recenter':'L1','toggle':'L1'})
        reader=controllers.FocusReader()
        with patch('controllers.os.open',side_effect=AssertionError('opened without focus')):
            self.assertEqual(reader.poll('/dev/input/event0',False,controllers.DEFAULT),[])
        with tempfile.NamedTemporaryFile() as f:
            f.write(controllers.EVENT.pack(*event));f.flush()
            self.assertEqual(reader.poll(f.name,True,controllers.DEFAULT),['recenter'])
        reader.close()

    def test_mapping_persistence(self):
        with tempfile.TemporaryDirectory() as d, patch.dict(os.environ,{'XDG_CONFIG_HOME':d}):
            controllers.save('device',{'recenter':'Sul','toggle':'Desativado'})
            self.assertEqual(controllers.load()['device']['recenter'],'Sul')

class CursorTests(unittest.TestCase):
    def test_capture_options(self):
        with patch.dict(os.environ,{'DISPLAY':':99'}):
            args=video.input_args('x11','1280x720',15)
        self.assertEqual(args[args.index('-draw_mouse')+1],'0')
        self.assertEqual(capture_cursor.portal_cursor_options(3),{'cursor_mode':('u',1)})
        self.assertEqual(capture_cursor.portal_cursor_options(None),{})
        with self.assertRaises(RuntimeError): capture_cursor.portal_cursor_options(2)

    @unittest.skipUnless(__import__('shutil').which('ffmpeg'),'ffmpeg unavailable')
    def test_synthetic_frame_has_no_added_pointer(self):
        import subprocess
        # Uniform synthetic pixels exercise the encoder path without a display.
        with patch('video.input_args',return_value=['-f','lavfi','-i','color=c=black:s=64x64:r=5']):
            cmd=video.command('test','64x64',5,7,width=640,layout='mono')
        cmd[-1:-1]=['-frames:v','1']
        jpeg=subprocess.check_output(cmd)
        raw=subprocess.check_output(['ffmpeg','-nostdin','-v','error','-f','image2pipe',
            '-i','pipe:0','-frames:v','1','-f','rawvideo','-pix_fmt','rgb24','-threads','1','pipe:1'],input=jpeg)
        self.assertTrue(raw)
        self.assertLessEqual(max(raw),3)

class FocusTests(unittest.TestCase):
    def test_exact_focus_transition(self):
        p=focus_profiles.validate('game','Game','/usr/bin/true',True)
        gate=focus_profiles.FocusGate()
        self.assertIsNone(gate.update(('0x10','game','Other'),[p]))
        self.assertEqual(gate.update(('0x11','game','Game'),[p]),p)
        self.assertIsNone(gate.update(('0x11','game','Game'),[p]))
        self.assertIsNone(gate.update(None,[p]))
        self.assertEqual(gate.update(('0x11','game','Game'),[p]),p)
        self.assertEqual(focus_profiles.parse_window('_NET_ACTIVE_WINDOW = 0x11',
            'WM_CLASS = "game", "Game"'),('0x11','game','Game'))

    def test_profiles_and_wayland(self):
        with self.assertRaises(ValueError): focus_profiles.validate('a','b','echo hello',True)
        with tempfile.TemporaryDirectory() as d, patch.dict(os.environ,{'XDG_CONFIG_HOME':d}):
            p=focus_profiles.validate('a','b','/usr/bin/true',False)
            focus_profiles.save([p]);self.assertEqual(focus_profiles.load(),[p])
        with patch.dict(os.environ,{'DISPLAY':':0','WAYLAND_DISPLAY':'wayland-0'}):
            self.assertFalse(focus_profiles.supported())

    def test_monitor_rechecks_focus_before_command(self):
        profile=focus_profiles.validate('game','Game','/usr/bin/true',True)
        class Once:
            stopped=False
            def is_set(self): return self.stopped
            def wait(self,_): self.stopped=True
        monitor=focus_profiles.Monitor();monitor.stop=Once()
        with patch('focus_profiles.load',return_value=[profile]), \
             patch('focus_profiles.supported',return_value=True), \
             patch('focus_profiles.active_window',side_effect=[('0x1','game','Game'),('0x2','other','Other')]), \
             patch('focus_profiles.subprocess.run') as command:
            monitor.run()
            command.assert_not_called()
        monitor=focus_profiles.Monitor();monitor.stop=Once()
        with patch('focus_profiles.load',return_value=[profile]), \
             patch('focus_profiles.supported',return_value=True), \
             patch('focus_profiles.active_window',return_value=('0x1','game','Game')), \
             patch('focus_profiles.subprocess.run') as command:
            monitor.run()
            self.assertFalse(command.call_args.kwargs['shell'])
            self.assertEqual(command.call_args.kwargs['env']['LARP_X11_WINDOW_ID'],'0x1')

    def test_roblox_template_is_manual_by_default(self):
        template=focus_profiles.template('Roblox')
        self.assertFalse(template['enabled'])
        self.assertEqual(template['command'],'')
        self.assertIn('LockFirstPerson',template['help'])
        self.assertIn('terceiros',template['help'])
