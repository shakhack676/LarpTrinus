import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'linux'))
import appearance

class AppearanceTests(unittest.TestCase):
    def test_preferences(self):
        with tempfile.TemporaryDirectory() as folder, patch.dict(os.environ,{'XDG_CONFIG_HOME':folder}):
            self.assertEqual(appearance.load(),.96)
            appearance.save(.5)
            self.assertEqual(appearance.load(),.9)
            appearance.save(.97)
            self.assertEqual(appearance.load(),.97)

    def test_no_display_is_opaque(self):
        with patch.dict(os.environ,{'DISPLAY':''}):
            self.assertFalse(appearance.compositing_available())
