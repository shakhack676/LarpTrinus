import ctypes
import os
from pathlib import Path
import socket
import struct
import sys
import tempfile
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'linux'))
import gpu
import hmd_feed
import openvr_setup
import video

class RuntimeTests(unittest.TestCase):
    def test_orientation_and_feed(self):
        with tempfile.TemporaryDirectory() as d:
            feed=hmd_feed.HmdFeed(d); feed.enabled=True
            feed.sensor(0,0,0)
            fields=(Path(d)/'hmd.txt').read_text().split()
            self.assertEqual(fields[1],'1')
            self.assertAlmostEqual(float(fields[5]),1)
            feed.reset()
            self.assertEqual((Path(d)/'hmd.txt').read_text().split()[1],'0')
            feed.ar((1,2,3),(0,0,0,1),True)
            self.assertEqual((Path(d)/'hmd.txt').read_text().split()[2:5],['1','2','3'])

    def test_bounds(self):
        self.assertEqual(openvr_setup.validate_bounds((0,0,1920,1080,.064))[2],1920)
        with self.assertRaises(ValueError): openvr_setup.validate_bounds((0,0,1919,1080,.064))

    def test_adaptive(self):
        c=gpu.Adaptive(960,30,6)
        for _ in range(30): c.observe(.1,.1)
        self.assertLess(c.values()[0],960)
        old=c.level
        for _ in range(500): c.observe(.001,1/c.values()[1])
        self.assertLess(c.level,old)

    def test_driver_factory_export(self):
        lib=Path(__file__).resolve().parents[1]/'linux/openvr-driver/bin/linux64/driver_larptrinus.so'
        if not lib.exists(): self.skipTest('driver não compilado')
        driver=ctypes.CDLL(str(lib))
        factory=driver.HmdDriverFactory
        factory.argtypes=[ctypes.c_char_p,ctypes.POINTER(ctypes.c_int)]
        factory.restype=ctypes.c_void_p
        error=ctypes.c_int()
        self.assertTrue(factory(b'IServerTrackedDeviceProvider_004',ctypes.byref(error)))
        self.assertFalse(factory(b'invalid',ctypes.byref(error)))

    def test_h264_transport(self):
        import shutil
        if not shutil.which('ffmpeg'): self.skipTest('ffmpeg indisponível')
        key=bytes(range(32))
        server=video.StreamServer(key,port=0,source='test',codec='libx264',width=640,
                                 fps=10,mbps=2,layout='fake')
        try:
            with socket.create_connection(server.server.server_address,timeout=15) as s:
                nonce=video.read_exact(s,32)
                s.sendall(video.digest(key,b'client'+nonce))
                session=video.digest(key,b'video'+nonce)
                meta=video.read_exact(s,8)
                self.assertEqual(meta[:4],b'LRH3')
                self.assertEqual(struct.unpack('!HH',meta[4:]),(640,360))
                self.assertEqual(video.read_exact(s,32),video.digest(session,meta))
                size=video.read_exact(s,4)
                unit=video.read_exact(s,struct.unpack('!I',size)[0])
                self.assertGreater(len(unit),10)
                self.assertEqual(video.read_exact(s,32),video.digest(session,size+unit))
        finally: server.close()
