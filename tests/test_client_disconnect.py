"""A browser that disconnects mid-response must not spam the log or hold a thread."""
import contextlib
import io
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import server


class ClientDisconnectTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.server = server.create_server(port=0, data_dir=self.temp.name)

    def tearDown(self):
        self.server.desk.db.close()
        self.server.server_close()
        self.temp.cleanup()

    def handle(self, exc):
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            try:
                raise exc
            except Exception:
                self.server.handle_error(None, ("192.168.0.2", 1234))
        return err.getvalue()

    def test_client_disconnects_are_silent(self):
        for exc in (BrokenPipeError(32, "Broken pipe"), ConnectionResetError(),
                    ConnectionAbortedError(), TimeoutError()):
            self.assertEqual(self.handle(exc), "", type(exc).__name__)

    def test_real_errors_are_still_reported(self):
        self.assertIn("RuntimeError", self.handle(RuntimeError("real bug")))

    def test_stalled_clients_time_out(self):
        self.assertEqual(server.Handler.timeout, 60)

    def test_failure_log_names_location_not_message(self):
        out = io.StringIO()
        try:
            raise KeyError("https://example.invalid/?apiKey=SECRET")
        except KeyError as exc:
            with contextlib.redirect_stdout(out):
                server.log_failure("GET /api/weather", exc)
        text = out.getvalue()
        self.assertIn("/api/weather", text)
        self.assertIn("KeyError", text)
        self.assertNotIn("SECRET", text)


if __name__ == "__main__":
    unittest.main()
