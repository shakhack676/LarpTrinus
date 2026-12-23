from pathlib import Path
import sys
import unittest
from unittest.mock import Mock

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'linux'))
from input_gate import InputGate
from scroll_layout import focus_fraction, nav_columns
from session_link import SessionLink

class TrackingControlsTests(unittest.TestCase):
    def test_virtual_input_requires_explicit_activation(self):
        backend=Mock()
        factory=Mock(return_value=backend)
        gate=InputGate(factory)
        gate.move(5,6)
        factory.assert_not_called()
        gate.enable()
        gate.enable()
        factory.assert_called_once()
        gate.move(1,2)
        backend.move.assert_called_once_with(1,2)
        gate.disable()
        gate.move(3,4)
        gate.close()
        backend.close.assert_called_once()
        backend.move.assert_called_once()
        gate.enable()
        self.assertEqual(factory.call_count,2)

    def test_failed_permission_leaves_gate_disabled(self):
        factory=Mock(side_effect=PermissionError('denied'))
        gate=InputGate(factory)
        with self.assertRaises(PermissionError): gate.enable()
        self.assertIsNone(gate.backend)
        gate.move(1,2)
        gate.close()

    def test_joint_failure_rolls_back_only_new_video(self):
        link=SessionLink()
        stop=Mock()
        self.assertFalse(link.activate(lambda:False,lambda:True,lambda _:False,stop))
        stop.assert_called_once()
        self.assertFalse(link.linked)
        stop.reset_mock()
        self.assertFalse(link.activate(lambda:True,lambda:True,lambda _:False,stop))
        stop.assert_not_called()

    def test_focus_scrolls_into_view_at_small_viewport(self):
        self.assertAlmostEqual(focus_fraction(700,740,300,1000,0),.44)
        self.assertAlmostEqual(focus_fraction(50,90,300,1000,.44),.05)
        self.assertAlmostEqual(focus_fraction(950,990,300,1000,0),.69)
        self.assertEqual(focus_fraction(0,100,300,200,0),0)
        self.assertAlmostEqual(focus_fraction(460,500,300,1000,.3),.3)

    def test_minimum_window_navigation(self):
        self.assertEqual(nav_columns(980,10),5)
        self.assertEqual(nav_columns(1180,10),10)
