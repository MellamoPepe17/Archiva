import unittest
from unittest.mock import patch
from archiva import gui_arguments
from organizador.native_glass import glass_potential, mac_native_enabled


class LaunchTests(unittest.TestCase):
    @patch("sys.platform", "darwin")
    def test_finder(self):
        for args in ([], ["-psn_0_1234"], ["-NSDocumentRevisionsDebugMode", "YES"]):
            self.assertEqual(gui_arguments(args, True), [])
        self.assertEqual(gui_arguments(["--smoke-test"], True), ["--smoke-test"])
        self.assertIsNone(gui_arguments(["analizar", "p.drp"], True))

    def test_mac_window_keeps_qt_content(self):
        self.assertFalse(glass_potential({"ARCHIVA_GLASS":"0"}, "darwin"))
        self.assertTrue(mac_native_enabled({}))
        self.assertFalse(mac_native_enabled({"ARCHIVA_GLASS": "0"}))

    def test_remove_only_archiva_backdrop(self):
        from types import SimpleNamespace
        from unittest.mock import Mock
        from organizador.native_glass import _remove_macos
        backing = Mock()
        qt_content = Mock()
        window = SimpleNamespace(_archiva_glass_views=(Mock(), backing), contentView=qt_content)
        with patch("organizador.native_glass._log"):
            self.assertTrue(_remove_macos(window))
            self.assertTrue(_remove_macos(window))
        backing.removeFromSuperview.assert_called_once_with()
        self.assertFalse(qt_content.mock_calls)
        self.assertIsNone(window._archiva_glass_views)
