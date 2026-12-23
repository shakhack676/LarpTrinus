import importlib.util
import math
from pathlib import Path
import socket
import unittest

spec = importlib.util.spec_from_file_location('bridge', Path(__file__).resolve().parents[1] / 'linux/bridge.py')
bridge = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bridge)


class ProtocolTests(unittest.TestCase):
    key = bytes(range(32))
    session = bytes(range(16))

    def test_wire_format_and_authentication(self):
        raw = bridge.encode(self.key, self.session, 42, 1, .5, -.25)
        self.assertEqual(len(raw), 73)
        self.assertEqual(bridge.decode(self.key, raw), (self.session, 42, 1, .5, -.25, 0.))
        self.assertIsNone(bridge.decode(bytes(32), raw))
        self.assertIsNone(bridge.decode(self.key, raw[:-1]))
        self.assertIsNone(bridge.decode(self.key, raw[:8] + bytes([raw[8] ^ 1]) + raw[9:]))

    def test_invalid_values(self):
        for yaw, pitch, kind in [(float('nan'), 0, 1), (4, 0, 1), (0, 2, 1), (0, 0, 9), (0, 0, 2)]:
            self.assertIsNone(bridge.decode(self.key, bridge.encode(self.key, self.session, 0, kind, yaw, pitch)))
        self.assertIsNotNone(bridge.decode(self.key, bridge.encode(self.key, self.session, 0, 2, 3, 0)))

    def test_motion_wrap_fraction_reset(self):
        m = bridge.Motion(100)
        self.assertEqual(m.update(math.pi - .01, 0), (0, 0))
        x, y = m.update(-math.pi + .01, .02)
        self.assertIn(x, (1, 2))
        self.assertEqual(y, 2)
        self.assertAlmostEqual(x + m.rx, 2)
        m.reset()
        self.assertEqual(m.update(0, 0), (0, 0))
        self.assertEqual(m.update(.1, 0, 2), (20, 0))
        self.assertEqual(m.update(2, 0), (0, 0))

    def test_auto_motion_neutral_and_gain(self):
        now = [0.]
        m = bridge.Motion(100, auto_adjust=True, clock=lambda: now[0])
        self.assertEqual(m.update(.2, .1), (0, 0))
        self.assertEqual(m.neutral, (.2, .1))
        now[0] = .02
        self.assertEqual(m.update(.2005, .1), (0, 0))
        now[0] = .04
        self.assertNotEqual(m.update(.25, .1), (0, 0))
        self.assertTrue(.7 <= m.gain <= 1.25)
        now[0] = .7
        self.assertEqual(m.update(.4, .2), (0, 0))
        self.assertEqual(m.neutral, (.4, .2))
        m.reset()
        self.assertEqual(m.update(0, 0), (0, 0))

    def test_udp_handshake_replay_and_reset(self):
        receiver = bridge.Receiver(self.key, 0)
        client = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        client.settimeout(1)
        moves = []
        class Device:
            def move(self, x, y):
                moves.append((x, y))
        device = Device()
        try:
            target = ('127.0.0.1', receiver.sock.getsockname()[1])
            def send(seq, kind, yaw=0, pitch=0):
                raw = bridge.encode(self.key, self.session, seq, kind, yaw, pitch)
                client.sendto(raw, target)
                receiver.poll(device)
                return raw
            probe = send(0, 3)
            self.assertEqual(client.recv(128), probe)
            send(1, 0)
            send(2, 1)
            send(3, 1, .1)
            send(3, 1, .2)  # duplicate ignored
            self.assertEqual(len(moves), 2)
            self.assertEqual(moves[-1], (80, 0))
            send(4, 0)
            send(5, 1, .5)
            self.assertEqual(moves[-1], (0, 0))
            receiver.enabled = False
            send(6, 1, .6)
            self.assertEqual(len(moves), 3)
        finally:
            client.close()
            receiver.close()


if __name__ == '__main__':
    unittest.main()
