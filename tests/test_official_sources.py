import unittest
from unittest.mock import MagicMock, patch
from urllib.error import URLError
from urllib.request import Request

from scripts.fetch_feeds import (
    AKS_BLOG_FEED, DEVBLOGS, HTML_BLOGS, OTHER_BLOGS,
    OfficialRedirects, is_official_url, open_official_url, verify_article,
)


class OfficialSourcesTests(unittest.TestCase):
    def test_all_configured_sources_are_approved(self):
        urls = [url for _, url in DEVBLOGS.values()]
        urls += [url for _, url in OTHER_BLOGS.values()]
        urls += [AKS_BLOG_FEED]
        urls += [config["index_url"] for config in HTML_BLOGS.values()]
        for url in urls:
            with self.subTest(url=url):
                self.assertTrue(is_official_url(url))

    def test_exact_hosts_and_squad_path(self):
        accepted = [
            "https://devblogs.microsoft.com/dotnet/post/",
            "https://blog.github.com/changelog/post/",
            "https://github.github.com/squad/blog/watch-monitor/",
        ]
        rejected = [
            "http://devblogs.microsoft.com/post/",
            "https://devblogs.microsoft.com.example.org/post/",
            "https://devblogs.microsoft.com@evil.example/post/",
            "https://techcommunity.microsoft.com/blog/example",
            "https://github.github.com/another-project/blog/",
            "https://github.github.com/squad/blog/../other/",
            "https://github.github.com/squad/blog/%2e%2e/other/",
            "https://devblogs.microsoft.com:444/post/",
        ]
        for url in accepted:
            with self.subTest(url=url):
                self.assertTrue(is_official_url(url))
        for url in rejected:
            with self.subTest(url=url):
                self.assertFalse(is_official_url(url))

    def test_rejects_unverified_initial_url_and_redirect(self):
        with self.assertRaises(ValueError):
            open_official_url("https://example.com/feed")
        handler = OfficialRedirects()
        request = Request("https://devblogs.microsoft.com/post/")
        with self.assertRaises(URLError):
            handler.redirect_request(request, None, 302, "Found", {}, "https://example.com/post")
        result = handler.redirect_request(request, None, 302, "Found", {}, "https://www.microsoft.com/post")
        self.assertEqual(result.full_url, "https://www.microsoft.com/post")

    def test_article_uses_verified_resolved_url_and_rejects_errors(self):
        response = MagicMock()
        response.geturl.return_value = "https://blog.github.com/post/"
        with patch("scripts.fetch_feeds.open_official_url", return_value=response):
            self.assertEqual(verify_article({"link": "https://github.blog/post/"})["link"],
                             "https://blog.github.com/post/")
            response.geturl.return_value = "https://example.com/post/"
            self.assertIsNone(verify_article({"link": "https://github.blog/post/"}))
        with patch("scripts.fetch_feeds.open_official_url", side_effect=URLError("unreachable")):
            self.assertIsNone(verify_article({"link": "https://github.blog/post/"}))


if __name__ == "__main__":
    unittest.main()
