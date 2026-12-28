import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock
import urllib.error

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import daily_publish


class DailyPublishTest(unittest.TestCase):
    def test_refuses_to_reset_a_working_checkout(self):
        """The run hard-resets its tree, so it must stop outside the dedicated clone."""
        source = Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "scripts").mkdir()
            (root / "bin").mkdir()
            shutil.copy(source / "scripts/daily_publish.sh", root / "scripts")
            for name in ("git", "osascript"):
                stub = root / "bin" / name
                stub.write_text(f'#!/bin/bash\n[ {name} = git ] && touch "{root}/git-was-called"\nexit 0\n')
                stub.chmod(0o755)
            result = subprocess.run(["bash", str(root / "scripts/daily_publish.sh")], env=dict(os.environ, PATH=f'{root / "bin"}:/usr/bin:/bin'), capture_output=True, text=True, timeout=10)
            self.assertEqual(result.returncode, 1)
            self.assertIn("not the dedicated publisher clone", result.stdout)
            self.assertFalse((root / "git-was-called").exists())

    def test_blocked_network_uses_vercels_build_result(self):
        """A firewall hiding the site must not stop the day; a missing page still must."""
        blocked = urllib.error.URLError("certificate verify failed")
        missing = urllib.error.HTTPError("u", 404, "Not Found", None, None)
        for error, built, expected in ((blocked, True, True), (blocked, False, False), (missing, True, False)):
            with self.subTest(error=error, built=built), \
                    mock.patch.object(daily_publish.growth, "modified_dates", return_value={"a": "2026-12-28"}), \
                    mock.patch.object(daily_publish.urllib.request, "urlopen", side_effect=error), \
                    mock.patch.object(daily_publish, "vercel_built", return_value=built), \
                    mock.patch.object(daily_publish, "log"), \
                    mock.patch.object(daily_publish.time, "sleep"):
                self.assertEqual(daily_publish.wait_live("a", minutes=1), expected)

    def test_failed_fetch_is_noninteractive_and_bounded(self):
        """A scheduled network failure must fail promptly without generating a post."""
        source = Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "scripts").mkdir()
            (root / "bin").mkdir()
            (root / ".git").mkdir()
            (root / ".git/publisher-clone").touch()
            shutil.copy(source / "scripts/daily_publish.sh", root / "scripts")
            git = root / "bin/git"
            git.write_text(
                '#!/bin/bash\n'
                'printf "%s\\n" "$GIT_TERMINAL_PROMPT" "$GIT_HTTP_LOW_SPEED_LIMIT" '
                '"$GIT_HTTP_LOW_SPEED_TIME" "$GIT_SSH_COMMAND" > "$PROBE"\n'
                'exit 128\n'
            )
            git.chmod(0o755)
            notify = root / "bin/osascript"
            notify.write_text('#!/bin/bash\nexit 0\n')
            notify.chmod(0o755)
            env = dict(os.environ, PATH=f'{root / "bin"}:/usr/bin:/bin', PROBE=str(root / "probe"), FETCH_RETRY_WAIT="0")
            result = subprocess.run(["bash", str(root / "scripts/daily_publish.sh")], env=env, capture_output=True, text=True, timeout=10)
            self.assertEqual(result.returncode, 1)
            self.assertIn("FAILED: git fetch failed", result.stdout)
            prompt, limit, seconds, ssh = (root / "probe").read_text().splitlines()
            self.assertEqual(prompt, "0", "scheduled Git must never wait for an interactive login")
            self.assertGreater(int(limit), 0)
            self.assertLessEqual(int(seconds), 60)
            self.assertIn("ConnectTimeout=15", ssh)
            self.assertIn("BatchMode=yes", ssh)


if __name__ == "__main__":
    unittest.main()

class QueueReadinessTest(unittest.TestCase):
    def test_empty_queue_and_unready_topic_select_drafting_without_publishing(self):
        import json, sys
        sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
        from publish_blog import load_queue
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory); (root/'scripts').mkdir()
            queue=root/'scripts/blog-topics.json'
            queue.write_text('[]')
            self.assertIsNone(load_queue(queue))
            queue.write_text(json.dumps([{'slug':'first','status':'pending'},{'slug':'later','status':'pending'}]))
            self.assertEqual(load_queue(queue)['action'],'draft')
            self.assertEqual(load_queue(queue)['slug'],'first')
            drafts = root/'internal/blog-drafts'; drafts.mkdir(parents=True)
            (drafts/'first.html').write_text('draft')
            (drafts/'first.evidence.json').write_text('{"state":"draft"}')
            self.assertEqual(load_queue(queue)['slug'], 'first')
            (drafts/'later.html').write_text('draft')
            self.assertEqual(load_queue(queue)['action'], 'review')
            self.assertEqual(json.loads(queue.read_text())[0]['status'], 'pending')
            self.assertFalse((root/'scripts/content-records.json').exists(), 'draft selection must not edit tracked evidence')


    def test_unknown_slug_cannot_publish_an_existing_file(self):
        source=Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory); (root/'scripts').mkdir(); (root/'docs/blog').mkdir(parents=True)
            for name in ('publish_blog.py','content_gate.py'):
                shutil.copy(source/'scripts'/name,root/'scripts'/name)
            (root/'scripts/blog-topics.json').write_text('[]')
            (root/'docs/blog/unknown.html').write_text('<h1>Unknown</h1>')
            result=subprocess.run(['python3',str(root/'scripts/publish_blog.py'),'unknown'],capture_output=True,text=True)
            self.assertNotEqual(result.returncode,0)
            self.assertIn('known pending',result.stdout)
