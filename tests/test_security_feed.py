import unittest
from unittest.mock import patch

import feedparser

from scripts.fetch_feeds import CATEGORIES, OTHER_BLOGS, fetch_other_blogs


class SecurityFeedTests(unittest.TestCase):
    def test_security_source_populates_security_category(self):
        source = OTHER_BLOGS["microsoftsecurity"]
        feed = feedparser.parse(b"""<rss version="2.0"><channel>
          <title>Security</title><link>https://www.microsoft.com/</link>
          <description>News</description><item><title>Security news</title>
          <link>https://www.microsoft.com/en-us/security/blog/example/</link>
          <pubDate>Sat, 19 Dec 2026 12:00:00 GMT</pubDate></item>
        </channel></rss>""")
        with patch("scripts.fetch_feeds.OTHER_BLOGS", {"microsoftsecurity": source}), \
                patch("scripts.fetch_feeds.parse_official_feed", return_value=feed), \
                patch("scripts.fetch_feeds.time.sleep"):
            articles = fetch_other_blogs()
        self.assertIn("microsoftsecurity", CATEGORIES["Security"])
        self.assertEqual(articles[0]["blogid"], "microsoftsecurity")
        self.assertEqual(articles[0]["link"], "https://www.microsoft.com/en-us/security/blog/example/")
        self.assertEqual(articles[0]["published"], "2026-12-19T12:00:00+00:00")


if __name__ == "__main__":
    unittest.main()
