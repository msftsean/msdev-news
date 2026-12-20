import unittest

from scripts.fetch_feeds import HTML_BLOGS, parse_squad_posts


class SquadBlogTests(unittest.TestCase):
    def test_extracts_card_metadata_and_non_numbered_paths(self):
        page = """
        <a href="/squad/blog/">Blog</a>
        <li class="post-card" data-author="Test &amp; Author" data-date="2026-12-19T13:45:00.000Z">
          <h3 class="card-title"><a href="/squad/blog/watch-monitor/"><span>A &amp; B</span></a></h3>
          <p class="clamp-3">A <em>real</em> summary.</p>
          <time datetime="2026-12-19T13:45:00.000Z">Dec 19</time>
        </li>
        """
        articles = parse_squad_posts(page, "squadblog", HTML_BLOGS["squadblog"])
        self.assertEqual(articles, [{
            "title": "A & B",
            "link": "https://github.github.com/squad/blog/watch-monitor/",
            "published": "2026-12-19T13:45:00+00:00",
            "summary": "A real summary.",
            "blog": "Squad Blog",
            "blogid": "squadblog",
            "author": "Test & Author",
        }])

    def test_rejects_bad_dates_and_non_blog_urls(self):
        page = """
        <li class="post-card" data-date="bad"><h3><a href="/squad/blog/post/">Bad date</a></h3></li>
        <li class="post-card" data-date="2026-12-19T00:00:00Z"><h3><a href="https://example.com/squad/blog/post/">External</a></h3></li>
        """
        with self.assertRaisesRegex(ValueError, "No valid Squad posts"):
            parse_squad_posts(page, "squadblog", HTML_BLOGS["squadblog"])

    def test_rejects_page_without_cards(self):
        with self.assertRaisesRegex(ValueError, "No Squad post cards"):
            parse_squad_posts("<a href='/squad/blog/post/'>Post</a>", "squadblog", HTML_BLOGS["squadblog"])


if __name__ == "__main__":
    unittest.main()
