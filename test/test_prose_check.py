import sys
from pathlib import Path
import unittest
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import prose_check


class ProseCheck(unittest.TestCase):
    def test_plain_writing_passes(self):
        page = "<h2>Will it fit?</h2><p>Short answer: pick the 5L. It is 6.1 in high, so a 7 in gap is enough.</p><p>Type an underscore.</p>"
        self.assertEqual(prose_check.problems(page), [])

    def test_stock_phrases_are_caught(self):
        for bad in ("Let's delve into it.", "This is not just a bug, it's a flaw.", "In conclusion, it works.", "Storage is crucial.",
                    "Experts agree it works.", "One — two — three.", "He leads by 44 (computed: 76 − 32).",
                    "The gap is 44 {calc: 76 − 32}."):
            self.assertTrue(prose_check.problems(f"<p>Fine.</p><p>{bad}</p>"), bad)

    def test_talk_about_the_dataset_is_only_a_problem_where_asked(self):
        page = "<p>Our data does not show a lap length.</p>"
        self.assertEqual(prose_check.problems(page), [])
        self.assertTrue(prose_check.problems(page, "Dataset"))

    def test_title_and_description_are_read_but_code_and_scripts_are_not(self):
        self.assertTrue(prose_check.problems('<head><meta name="description" content="A seamless fix."></head>'))
        self.assertTrue(prose_check.problems("<head><title>A seamless fix</title></head>"))
        self.assertEqual(prose_check.problems("<script>seamless</script><p>Search <code>seamless</code> or `seamless`.</p>"), [])

    def test_problem_quotes_the_sentence(self):
        self.assertIn("Storage is crucial here.", prose_check.problems("<p>Fine.</p><p>Storage is <b>crucial</b> here.</p>")[0])

    def test_missing_vale_is_an_error_and_never_a_pass(self):
        with mock.patch.object(prose_check.subprocess, "run", side_effect=FileNotFoundError("vale")):
            self.assertRaises(RuntimeError, prose_check.problems, "<p>Fine.</p>")
        with mock.patch.object(prose_check, "RULES", prose_check.Path("/nonexistent")):
            self.assertRaises(RuntimeError, prose_check.problems, "<p>Fine.</p>")


if __name__ == "__main__":
    unittest.main()
