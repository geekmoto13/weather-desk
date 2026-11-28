"""Station data must keep refreshing even when no browser tab is asking for it."""
import contextlib
import io
from pathlib import Path
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import server


class KeepFreshTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.server = server.create_server(port=0, data_dir=self.temp.name)

    def tearDown(self):
        self.server.stop_fresh.set()
        self.server.desk.db.close()
        self.server.server_close()
        self.temp.cleanup()

    def run_loop(self, calls_wanted):
        done = threading.Event()
        calls = []

        def fake_weather():
            calls.append(1)
            if len(calls) >= calls_wanted:
                done.set()
                self.server.stop_fresh.set()
            return {}

        with patch.object(self.server.desk, "weather", fake_weather):
            thread = threading.Thread(target=server.keep_fresh, args=(self.server, 0.01), daemon=True)
            thread.start()
            self.assertTrue(done.wait(5), "background refresh never ran")
            thread.join(5)
        return calls

    def test_refreshes_repeatedly_without_any_request(self):
        self.assertGreaterEqual(len(self.run_loop(3)), 3)

    def test_a_failed_refresh_is_logged_and_does_not_stop_the_loop(self):
        count = {"n": 0}

        def flaky():
            count["n"] += 1
            if count["n"] == 1:
                raise KeyError("https://example.invalid/?apiKey=SECRET")
            if count["n"] >= 3:
                self.server.stop_fresh.set()
            return {}

        out = io.StringIO()
        with patch.object(self.server.desk, "weather", flaky), contextlib.redirect_stdout(out):
            thread = threading.Thread(target=server.keep_fresh, args=(self.server, 0.01), daemon=True)
            thread.start()
            thread.join(5)
        self.assertGreaterEqual(count["n"], 3)
        text = out.getvalue()
        self.assertIn("background refresh", text)
        self.assertIn("KeyError", text)
        self.assertNotIn("SECRET", text)

    def test_stops_when_asked(self):
        self.server.stop_fresh.set()
        thread = threading.Thread(target=server.keep_fresh, args=(self.server, 60), daemon=True)
        thread.start()
        thread.join(5)
        self.assertFalse(thread.is_alive())


if __name__ == "__main__":
    unittest.main()
