import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import telegram_day as tg

DAY = "2026-12-27"
URLS = [f"https://example.com/blog/post-{n}.html" for n in range(5)]


class Report(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.state, self.logs = Path(folder.name), []
        for name, value in (("WAITS", (0,)), ("is_live", mock.Mock(return_value=True)), ("send", mock.Mock())):
            patch = mock.patch.object(tg, name, value)
            patch.start()
            self.addCleanup(patch.stop)

    def report(self, urls=URLS, day=DAY):
        return tg.report(self.state, self.logs.append, "Blog <A>", day, urls, queued=7)

    def test_sends_once_a_day(self):
        self.assertTrue(self.report())
        self.assertFalse(self.report())
        self.assertTrue(self.report(day="2026-12-28"))
        self.assertEqual(tg.send.call_count, 2)

    def test_silent_below_target(self):
        self.assertFalse(self.report(URLS[:4]))
        tg.send.assert_not_called()

    def test_page_not_live_is_not_reported_as_success(self):
        tg.is_live.side_effect = OSError("404")
        self.assertFalse(self.report())
        tg.send.assert_not_called()

    def test_failure_is_retried_later_and_never_logs_the_token(self):
        tg.send.side_effect = ValueError("https://api.telegram.org/botSECRET/sendMessage")
        self.assertFalse(self.report())
        self.assertNotIn("SECRET", " ".join(self.logs))
        tg.send.side_effect = None
        self.assertTrue(self.report())

    def test_message(self):
        text = tg.message("Blog <A>", DAY, URLS[:1], 5, ["https://example.com/old-page/"], 7)
        self.assertEqual(text, '✅ <b>Blog &lt;A&gt;</b>: 1/5 published, 27 Dec\n'
                               '• <a href="https://example.com/blog/post-0.html">post-0</a>\n'
                               '♻️ Refreshed: <a href="https://example.com/old-page/">old-page</a>\n7 topics queued')

    def test_reads_shell_style_credentials(self):
        env = self.state / "env"
        env.write_text("# private\nexport TG_TOKEN='1:a'\nTG_CHAT=42\n")
        with mock.patch.object(tg, "ENV", env):
            self.assertEqual(tg.credentials(), ("1:a", "42"))


if __name__ == "__main__":
    unittest.main()
