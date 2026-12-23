import json
import shutil
import socket
import struct
import sys
import threading
import time
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'linux'))
import cardboard
import cardboard_config


class CardboardTests(unittest.TestCase):
    def test_negotiation_and_sensor(self):
        settings=json.loads(cardboard.negotiation('test-ref',5555))
        self.assertEqual(settings['videostream'],'mjpeg')
        self.assertEqual(settings['sensorport'],5555)
        self.assertEqual(settings['version'],'std2')
        import base64,hashlib
        expected=base64.b64encode(hashlib.sha1(b'test-ref_defaulttglibva').digest()).decode()+'_defaulttglibva'
        self.assertEqual(settings['code'],expected)
        self.assertEqual(settings['code'],'WTa5kAZIgOLSmON8xMtW5Mxc5Og=_defaulttglibva')
        self.assertNotEqual(settings['code'],json.loads(cardboard.negotiation('other-ref',5555))['code'])
        with self.assertRaises(ValueError): cardboard.negotiation('',5555)
        flags=json.loads(cardboard.negotiation('test-ref',5555,False,True))
        self.assertTrue(flags['nolens']); self.assertTrue(flags['fakeroll'])
        packet=bytearray(53); struct.pack_into('<4f',packet,25,0,0,0,1)
        self.assertEqual(cardboard.sensor_angles(packet),(0.,0.,0.))
        with self.assertRaises(ValueError): cardboard.sensor_angles(bytes(53))

    def test_config(self):
        self.assertEqual(cardboard_config.validate({})['video_port'],7777)
        for value in ({'phone':'8.8.8.8'}, {'sensor_port':7777}, {'video_port':0}):
            with self.assertRaises(ValueError): cardboard_config.validate(value)

    @unittest.skipUnless(shutil.which('ffmpeg'),'FFmpeg ausente')
    def test_simulated_cardboard_session(self):
        video=socket.socket(); video.bind(('127.0.0.1',0)); video.listen(1); video.settimeout(10)
        sensor=socket.socket(); sensor.bind(('127.0.0.1',0)); sensor.listen(1); sensor.settimeout(10)
        done=threading.Event(); result=[]; errors=[]
        def fake_sensor():
            try:
                conn,_=sensor.accept()
                with conn:
                    sample=bytearray(53); struct.pack_into('<4f',sample,25,0,0,0,1)
                    conn.sendall(sample[:11]); conn.sendall(sample[11:])
                    done.wait(12)
            except Exception as e: errors.append(e)
        def fake_video():
            try:
                conn,_=video.accept()
                with conn:
                    conn.settimeout(10)
                    hello=json.dumps({'ref':'simulated','videoSupport':'mjpeg'}).encode()
                    conn.sendall(hello[:5]); conn.sendall(hello[5:])
                    data=bytearray()
                    while True:
                        data.extend(conn.recv(4096))
                        try: reply=json.loads(data); break
                        except json.JSONDecodeError: pass
                    self.assertEqual(reply['sensorport'],sensor.getsockname()[1])
                    self.assertEqual(reply['code'],cardboard.protocol_checksum('simulated'))
                    conn.sendall(b'e')
                    size=struct.unpack('>I',cardboard.exact(conn,4))[0]
                    frame=cardboard.exact(conn,size)
                    self.assertTrue(frame.startswith(b'\xff\xd8') and frame.endswith(b'\xff\xd9'))
                    result.append(size)
                    done.wait(3)
            except Exception as e: errors.append(e)
        threads=[threading.Thread(target=fake_sensor,daemon=True),threading.Thread(target=fake_video,daemon=True)]
        for t in threads:t.start()
        opts=dict(source='test',size='640x360',fps=5,quality=6,width=640,layout='sbs')
        server=cardboard.CardboardServer(opts,discovery_port=0,video_port=video.getsockname()[1],
                                         sensor_port=sensor.getsockname()[1])
        try:
            with socket.socket(socket.AF_INET,socket.SOCK_DGRAM) as udp:
                udp.sendto(b'e',('127.0.0.1',server.sock.getsockname()[1]))
            deadline=time.monotonic()+12
            while not result and not errors and time.monotonic()<deadline: time.sleep(.05)
            self.assertFalse(errors,repr(errors))
            self.assertTrue(result,server.error)
            self.assertGreater(server.sequence,0)
            self.assertEqual(server.state,'Cardboard conectado')
        finally:
            done.set(); server.close(); video.close(); sensor.close()
            for t in threads:t.join(timeout=2)
        self.assertFalse(server.thread.is_alive())

if __name__=='__main__': unittest.main()
