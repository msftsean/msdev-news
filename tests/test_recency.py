import unittest
from datetime import datetime, timedelta, timezone

from scripts.fetch_feeds import select_recent_articles


class RecencyTests(unittest.TestCase):
    def test_inclusive_60_day_cutoff_and_deduplication(self):
        now = datetime(2026, 12, 20, 12, tzinfo=timezone.utc)
        cutoff = now - timedelta(days=60)
        articles = [
            {"link": "inside", "published": (cutoff + timedelta(microseconds=1)).isoformat()},
            {"link": "boundary", "published": cutoff.isoformat()},
            {"link": "boundary", "published": cutoff.isoformat()},
            {"link": "outside", "published": (cutoff - timedelta(microseconds=1)).isoformat()},
            {"link": "offset", "published": cutoff.astimezone(timezone(timedelta(hours=-5))).isoformat()},
            {"link": "invalid", "published": "not-a-date"},
        ]
        self.assertEqual(
            [article["link"] for article in select_recent_articles(articles, now)],
            ["inside", "boundary", "offset"],
        )


if __name__ == "__main__":
    unittest.main()
