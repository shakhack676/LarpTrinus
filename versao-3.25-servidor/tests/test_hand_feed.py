import math
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'linux'))
from bridge import encode, decode
from hand_feed import HandFeed

class HandTests(unittest.TestCase):
    def test_auth_and_bounds(self):
        key=b'k'*32; session=b's'*16
        raw=encode(key,session,1,17,.5,-.5,1.)
        self.assertEqual(decode(key,raw)[2],17)
        self.assertIsNone(decode(b'x'*32,raw))
        for kind,x,y,z in [(10,2,0,1),(11,0,0,0),(15,0,0,math.nan),(18,1,0,0)]:
            self.assertIsNone(decode(key,encode(key,session,2,kind,x,y,z)))

    def test_independent_hands_and_release(self):
        with tempfile.TemporaryDirectory() as folder:
            feed=HandFeed(folder)
            feed.packet(16,.5,.1,1.) # left, trigger and grip
            feed.packet(11,-.2,.2,.7)
            left=Path(folder,'hand-left.txt').read_text().split()
            right=Path(folder,'hand-right.txt').read_text().split()
            self.assertEqual(left[1],'1')
            self.assertEqual(left[-2:],['1','1'])
            self.assertEqual(right[-2:],['0','0'])
            feed.packet(18,0,0,0)
            self.assertEqual(Path(folder,'hand-left.txt').read_text().split()[1],'0')
            self.assertEqual(Path(folder,'hand-right.txt').read_text().split()[1],'1')

if __name__=='__main__': unittest.main()
