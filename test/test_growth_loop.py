import sys
import unittest
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import growth_loop as g

TODAY = date(2026, 12, 26)


def page(impressions, clicks=0, position=8.0):
    return dict(impressions=impressions, clicks=clicks, position=position)


class GrowthLoopTest(unittest.TestCase):
    def test_topics_follow_search_demand_and_winning_clusters(self):
        def topic(slug, status, cluster, query):
            return dict(slug=slug, status=status, cluster=cluster, target_query=query, priority=2)
        topics = [topic("won", "published", "selection", "x"), topic("lost", "published", "seasonal", "y"),
                  topic("a", "pending", "seasonal", "spring cleaning"), topic("b", "pending", "selection", "tidy folders"),
                  topic("c", "pending", "selection", "select conversations greyed out"),
                  topic("d", "deferred", "selection", "select conversations greyed out")]
        gsc = dict(pages={"won": page(900), "lost": page(1)},
                   queries=[dict(query="select conversations greyed", slug="won", impressions=80, clicks=0, position=8)])
        self.assertEqual([s for _, s in g.rank_topics(topics, gsc)], ["c", "b", "a"])

    def test_ranking_works_without_search_data(self):
        topics = [dict(slug="a", status="pending", target_query="q")]
        self.assertEqual(len(g.rank_topics(topics, dict(pages={}, queries=[]))), 1)

    def test_refresh_needs_exposure_and_a_full_window_since_last_change(self):
        gsc = dict(pages={"big": page(1000), "mid": page(300), "tiny": page(50), "recent": page(5000),
                          "ledgered": page(5000), "far": page(900, position=60), "home": page(900)})
        modified = dict.fromkeys(["big", "mid", "tiny", "ledgered", "far"], "2026-10-01") | {"recent": "2026-12-07"}
        ledger = [dict(slug="ledgered", date="2026-12-20")]
        self.assertEqual([s for _, s in g.rank_refreshes(gsc, modified, ledger, TODAY)], ["big", "mid"])

    def test_results_wait_for_a_full_window(self):
        ledger = [dict(slug="a", date="2026-11-01"), dict(slug="b", date="2026-12-20")]
        self.assertEqual([r["slug"] for r in g.results(ledger, dict(pages={"a": page(9)}), TODAY)], ["a"])

    def test_urls_and_fragments_map_to_one_slug(self):
        self.assertEqual(g.slug_of(g.SITE + "blog/x.html#part"), "x")
        self.assertEqual(g.slug_of(g.SITE), "home")

    def test_pages_are_dated_in_utc(self):
        """Vercel builds in UTC; an Indian date after midnight fails its future-date check."""
        import tempfile
        from datetime import datetime, timezone
        import daily_publish
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "x.html"
            path.write_text('"datePublished": "2020-01-01", "dateModified": "2020-01-01"')
            daily_publish.stamp(path, new=True)
            self.assertEqual(path.read_text().count(str(datetime.now(timezone.utc).date())), 2)


if __name__ == "__main__":
    unittest.main()
