import hmac
import importlib.util
import math
from pathlib import Path
import shutil
import socket
import struct
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'linux'))
import video
import pose


class PoseTests(unittest.TestCase):
    key = bytes(range(32))
    def test_pose_validation(self):
        data = pose.POSE.pack(b'LRP1', bytes(16), 1, 123, 1, 2, 3, 0, 0, 0, 1, 1)
        packet = data + hmac.digest(self.key, data, 'sha256')
        decoded = pose.decode(self.key, packet)
        self.assertEqual(decoded[3], [1, 2, 3])
        self.assertEqual(pose.angles(decoded[4]), (0, 0))
        self.assertIsNone(pose.decode(bytes(32), packet))
        bad = pose.POSE.pack(b'LRP1', bytes(16), 1, 123, 1, 2, 3, 0, 0, 0, 0, 1)
        self.assertIsNone(pose.decode(self.key, bad + hmac.digest(self.key, bad, 'sha256')))

    def test_yaw(self):
        q = (0, math.sin(math.pi / 4), 0, math.cos(math.pi / 4))
        yaw, pitch = pose.angles(q)
        self.assertAlmostEqual(yaw, -math.pi / 2)
        self.assertAlmostEqual(pitch, 0)


class VideoTests(unittest.TestCase):
    def test_frame_authentication(self):
        key = bytes(32)
        packet = video.frame_packet(key, b'abc')
        self.assertEqual(struct.unpack('!I', packet[:4])[0], 3)
        self.assertEqual(packet[-32:], hmac.digest(key, packet[:-32], 'sha256'))

    @unittest.skipUnless(shutil.which('ffmpeg'), 'ffmpeg unavailable')
    def test_local_stream(self):
        key = bytes(range(32))
        server = video.StreamServer(key, port=0, source='test', fps=5)
        port = server.server.server_address[1]
        try:
            with socket.create_connection(('127.0.0.1', port), timeout=15) as client:
                nonce = video.read_exact(client, 32)
                client.sendall(video.digest(key, b'client' + nonce))
                meta = video.read_exact(client, 5)
                self.assertEqual(meta, b'LRM3\x00')
                self.assertEqual(video.read_exact(client, 32), video.digest(video.digest(key, b'video' + nonce), meta))
                size = video.read_exact(client, 4)
                jpeg = video.read_exact(client, struct.unpack('!I', size)[0])
                tag = video.read_exact(client, 32)
                self.assertTrue(jpeg.startswith(b'\xff\xd8') and jpeg.endswith(b'\xff\xd9'))
                self.assertEqual(tag, video.digest(video.digest(key, b'video' + nonce), size + jpeg))
        finally:
            server.close()


if __name__ == '__main__': unittest.main()

class PoseReceiverTests(unittest.TestCase):
    def test_projection_and_replay(self):
        import bridge
        key = bytes(range(32))
        receiver = pose.PoseReceiver(key, port=0)
        motion = bridge.Motion(100)
        moves = []
        class Device:
            def move(self, x, y): moves.append((x, y))
        try:
            receiver.path = None
            receiver.project_mouse = True
            target = receiver.sock.getsockname()
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as client:
                def send(seq, q, tracking=1):
                    data = pose.POSE.pack(b'LRP1', bytes(16), seq, 100, 0, 0, 0, *q, tracking)
                    client.sendto(data + hmac.digest(key, data, 'sha256'), target)
                    receiver.poll(motion, Device(), True)
                send(0, (0, 0, 0, 1), 2)
                send(1, (0, math.sin(.05), 0, math.cos(.05)))
                send(1, (0, math.sin(.1), 0, math.cos(.1)))
                self.assertEqual(len(moves), 2)
                self.assertLess(moves[-1][0], 0)
        finally: receiver.close()


class ProfileTests(unittest.TestCase):
    def test_validation(self):
        import profiles
        self.assertEqual(profiles.validate({'source': 'wayland'})['source'], 'wayland')
        with self.assertRaises(ValueError): profiles.validate({'fps': 1000})
        with self.assertRaises(ValueError): profiles.validate({'size': '; rm'})
