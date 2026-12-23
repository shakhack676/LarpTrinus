import sys
from pathlib import Path
import unittest
from urllib.parse import urlparse
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'linux'))
from help_guide import CARDBOARD_PAGE, CARDBOARD_APK, STEPS, CHECKS

class HelpGuideTests(unittest.TestCase):
    def test_official_links(self):
        for url in (CARDBOARD_PAGE,CARDBOARD_APK):
            self.assertEqual(urlparse(url).scheme,'https')
            self.assertEqual(urlparse(url).hostname,'trinusvr.com')
        self.assertTrue(CARDBOARD_APK.endswith('.apk'))
    def test_connection_order_and_status(self):
        self.assertEqual(len(STEPS),6)
        self.assertIn('PC Linux',STEPS[0])
        self.assertIn('APK',STEPS[1])
        self.assertIn('mesma rede',STEPS[2])
        self.assertIn('modo Game',STEPS[3])
        self.assertIn('Iniciar servidor',STEPS[4])
        self.assertIn('Trinus Cardboard',STEPS[5])
        self.assertTrue(any('Cardboard conectado' in line for line in CHECKS))
