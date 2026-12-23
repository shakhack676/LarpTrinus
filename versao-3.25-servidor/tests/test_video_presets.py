import sys
from pathlib import Path
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'linux'))
from video_presets import get_preset

class VideoPresetTests(unittest.TestCase):
    def test_game_balances_quality_and_fps(self):
        game=get_preset('Game')
        self.assertEqual((game.width,game.fps,game.quality),(960,60,7))
        self.assertLess(game.quality,get_preset('Baixa latência').quality)
    def test_existing_presets_unchanged(self):
        lite=get_preset('Lite')
        low=get_preset('Baixa latência')
        self.assertEqual((lite.width,lite.fps,lite.quality),(640,10,12))
        self.assertEqual((low.width,low.fps,low.quality),(960,60,8))
