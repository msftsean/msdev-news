#!/usr/bin/env python3
"""
Microsoft Dev News Feed - RSS Feed Aggregator
Fetches, deduplicates, and aggregates RSS feeds from across the Microsoft developer ecosystem.
Generates a unified JSON data file and RSS feed for the static frontend.
"""

import feedparser
import json
import os
import re
import time
import html
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from xml.etree.ElementTree import Element, SubElement, ElementTree, tostring
from email.utils import parsedate_to_datetime, format_datetime
from html.parser import HTMLParser
from urllib.parse import urljoin, urlsplit
from urllib.error import HTTPError, URLError
from urllib.request import HTTPRedirectHandler, Request, build_opener


# ─── Feed Configuration ───────────────────────────────────────────────────────

# Microsoft DevBlogs (slug → (display name, feed URL))
DEVBLOGS = {
    "dotnet":           (".NET Blog",               "https://devblogs.microsoft.com/dotnet/feed/"),
    "typescript":       ("TypeScript Blog",          "https://devblogs.microsoft.com/typescript/feed/"),
    "visualstudio":     ("Visual Studio Blog",       "https://devblogs.microsoft.com/visualstudio/feed/"),
    "vscode":           ("VS Code Blog",             "https://code.visualstudio.com/feed.xml"),
    "commandline":      ("Windows Command Line",     "https://devblogs.microsoft.com/commandline/feed/"),
    "devops":           ("Azure DevOps Blog",        "https://devblogs.microsoft.com/devops/feed/"),
    "powershell":       ("PowerShell Blog",          "https://devblogs.microsoft.com/powershell/feed/"),
    "microsoft365dev":  ("Microsoft 365 Dev",        "https://devblogs.microsoft.com/microsoft365dev/feed/"),
    "azuresdk":         ("Azure SDK Blog",           "https://devblogs.microsoft.com/azure-sdk/feed/"),
    "cppblog":          ("C++ Blog",                 "https://devblogs.microsoft.com/cppblog/feed/"),
    "python":           ("Python at Microsoft",      "https://devblogs.microsoft.com/python/feed/"),
    "cosmosdb":         ("Azure Cosmos DB Blog",     "https://devblogs.microsoft.com/cosmosdb/feed/"),
    "azuresql":         ("Azure SQL Blog",           "https://devblogs.microsoft.com/azure-sql/feed/"),
    "aspire":           (".NET Aspire Blog",         "https://devblogs.microsoft.com/aspire/feed/"),
    "foundry":          ("Microsoft Foundry Blog",   "https://devblogs.microsoft.com/foundry/feed/"),
    "allthingsazure":   ("All Things Azure",         "https://devblogs.microsoft.com/all-things-azure/feed/"),
    "agentframework":   ("Agent Framework Blog",     "https://devblogs.microsoft.com/agent-framework/feed/"),
    "identity":         ("Identity Blog",            "https://devblogs.microsoft.com/identity/feed/"),
    "java":             ("Java at Microsoft",        "https://devblogs.microsoft.com/java/feed/"),
    "ise":              ("Microsoft ISE Blog",       "https://devblogs.microsoft.com/ise/feed/"),
    "engineering":      ("Engineering at Microsoft",  "https://devblogs.microsoft.com/engineering-at-microsoft/feed/"),
    "autogen":          ("AutoGen Blog",             "https://devblogs.microsoft.com/autogen/feed/"),
}

# Other Microsoft blog sources (slug → (display name, feed URL))
OTHER_BLOGS = {
    "github":           ("GitHub Blog",              "https://github.blog/feed/"),
    "ghchangelog":      ("GitHub Changelog",         "https://github.blog/changelog/feed/"),
    "azureblog":        ("Microsoft Azure Blog",     "https://azure.microsoft.com/en-us/blog/feed/"),
    "msblog":           ("Microsoft Official Blog",  "https://blogs.microsoft.com/feed/"),
    "windowsblog":      ("Windows Blog",             "https://blogs.windows.com/feed/"),
    "microsoftsecurity": ("Microsoft Security Blog", "https://www.microsoft.com/en-us/security/blog/feed/"),
}

# AKS Blog
AKS_BLOG_FEED = "https://blog.aks.azure.com/rss.xml"

# Blogs without RSS feeds (scraped from HTML)
HTML_BLOGS = {
    "squadblog": {
        "name": "Squad Blog",
        "index_url": "https://github.github.com/squad/blog/",
    },
}


# ─── Category Mapping ─────────────────────────────────────────────────────────
# Maps blog slugs to categories for frontend filtering

CATEGORIES = {
    "Azure & Cloud": [
        "allthingsazure", "azureblog", "aksblog",
    ],
    "AI & Machine Learning": [
        "foundry", "agentframework", "autogen", "cosmosdb", "azuresql",
    ],
    "Developer Tools": [
        "visualstudio", "vscode", "commandline", "devops", "azuresdk",
        "ise", "engineering",
    ],
    "Languages & Frameworks": [
        "dotnet", "typescript", "cppblog", "python", "java", "powershell",
        "aspire",
    ],
    "GitHub": [
        "github", "ghchangelog",
    ],
    "Security": [
        "microsoftsecurity",
    ],
    "Platform & Identity": [
        "microsoft365dev", "identity",
    ],
    "Community & News": [
        "msblog", "windowsblog",
    ],
    "GitHub Projects": [
        "squadblog",
    ],
}


# ─── User-Agent for requests ──────────────────────────────────────────────────
USER_AGENT = "MSDevNewsFeed/1.0 (+https://github.com/msdev-news-feed)"
RECENCY_DAYS = 60

OFFICIAL_HOSTS = {
    "devblogs.microsoft.com", "www.microsoft.com", "azure.microsoft.com",
    "blogs.microsoft.com", "blogs.windows.com", "code.visualstudio.com",
    "github.blog", "blog.github.com", "blog.aks.azure.com",
}


def is_official_url(url):
    try:
        parts = urlsplit(url)
        if (parts.scheme != "https" or not parts.hostname or parts.username
                or parts.password or parts.port not in (None, 443)):
            return False
        if parts.hostname == "github.github.com":
            return bool(re.fullmatch(r"/squad/blog/(?:[A-Za-z0-9][A-Za-z0-9_-]*/?)?", parts.path))
        return parts.hostname in OFFICIAL_HOSTS
    except ValueError:
        return False


class OfficialRedirects(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not is_official_url(newurl):
            raise URLError(f"Unverified redirect: {newurl}")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def open_official_url(url, method="GET"):
    if not is_official_url(url):
        raise ValueError(f"Unverified URL: {url}")
    request = Request(url, headers={"User-Agent": USER_AGENT}, method=method)
    return build_opener(OfficialRedirects()).open(request, timeout=15)


def parse_official_feed(url):
    with open_official_url(url) as response:
        return feedparser.parse(response.read())


def verify_article(article):
    url = article["link"]
    try:
        try:
            response = open_official_url(url, method="HEAD")
        except HTTPError as exc:
            if exc.code not in (403, 405):
                raise
            response = open_official_url(url)
        with response:
            resolved = response.geturl()
        if not is_official_url(resolved):
            raise ValueError(f"Unverified destination: {resolved}")
        return {**article, "link": resolved}
    except (ValueError, URLError, TimeoutError, OSError) as exc:
        print(f"  Excluded article {url}: {exc}")
        return None


# ─── Helper Functions ─────────────────────────────────────────────────────────

def clean_html(raw_html):
    """Remove HTML tags and clean up text."""
    if not raw_html:
        return ""
    text = re.sub(r"<[^>]+>", "", raw_html)
    text = html.unescape(text)
    text = re.sub(r"\s+", " ", text).strip()
    return text[:300] if len(text) > 300 else text


def parse_date(date_str):
    """Parse date string to ISO format, handling multiple formats."""
    if not date_str:
        return ""
    try:
        dt = parsedate_to_datetime(date_str)
        return dt.astimezone(timezone.utc).isoformat()
    except Exception:
        pass
    # Try ISO format
    for fmt in [
        "%Y-%m-%dT%H:%M:%S.%f%z",
        "%Y-%m-%dT%H:%M:%S%z",
        "%Y-%m-%dT%H:%M:%S",
        "%a, %d %b %Y %H:%M:%S %Z",
        "%a, %d %b %Y %H:%M:%S %z",
    ]:
        try:
            dt = datetime.strptime(date_str, fmt)
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            return dt.astimezone(timezone.utc).isoformat()
        except ValueError:
            continue
    return date_str


def get_entry_date(entry):
    """Extract and parse date from a feed entry."""
    for field in ["published", "updated", "created"]:
        val = entry.get(field, "")
        if val:
            return parse_date(val)
    return ""


def get_entry_author(entry):
    """Extract author from a feed entry."""
    if "author_detail" in entry and entry.author_detail.get("name"):
        return entry.author_detail["name"]
    if "author" in entry and entry.author:
        return entry.author
    if "authors" in entry and entry.authors:
        names = [a.get("name", "") for a in entry.authors if a.get("name")]
        if names:
            return ", ".join(names)
    return "Microsoft"


def select_recent_articles(articles, now):
    cutoff = now - timedelta(days=RECENCY_DAYS)
    seen_links = set()
    selected = []
    for article in articles:
        link = article.get("link", "")
        if not link or link in seen_links:
            continue
        try:
            published = datetime.fromisoformat(article.get("published", ""))
            if published.tzinfo is None:
                published = published.replace(tzinfo=timezone.utc)
        except (TypeError, ValueError):
            print(f"  Excluded article {link}: invalid publication date")
            continue
        if published >= cutoff:
            seen_links.add(link)
            selected.append(article)
    return selected


# ─── Feed Fetchers ────────────────────────────────────────────────────────────

def fetch_devblogs_feeds():
    """Fetch articles from Microsoft DevBlogs."""
    articles = []
    for slug, (display_name, feed_url) in DEVBLOGS.items():
        try:
            feed = parse_official_feed(feed_url)
            for entry in feed.entries:
                summary = clean_html(
                    entry.get("summary", "") or entry.get("description", "")
                )
                articles.append({
                    "title": entry.get("title", "Untitled"),
                    "link": entry.get("link", ""),
                    "published": get_entry_date(entry),
                    "summary": summary,
                    "blog": display_name,
                    "blogid": slug,
                    "author": get_entry_author(entry),
                })
            print(f"  ✓ DevBlogs: {display_name} ({len(feed.entries)} articles)")
        except Exception as e:
            print(f"  ✗ DevBlogs: {display_name} - Error: {e}")
        time.sleep(0.5)
    return articles


def fetch_other_blogs():
    """Fetch articles from other Microsoft blog sources."""
    articles = []
    for slug, (display_name, feed_url) in OTHER_BLOGS.items():
        try:
            feed = parse_official_feed(feed_url)
            for entry in feed.entries:
                summary = clean_html(
                    entry.get("summary", "") or entry.get("description", "")
                )
                articles.append({
                    "title": entry.get("title", "Untitled"),
                    "link": entry.get("link", ""),
                    "published": get_entry_date(entry),
                    "summary": summary,
                    "blog": display_name,
                    "blogid": slug,
                    "author": get_entry_author(entry),
                })
            print(f"  ✓ Other: {display_name} ({len(feed.entries)} articles)")
        except Exception as e:
            print(f"  ✗ Other: {display_name} - Error: {e}")
        time.sleep(0.5)
    return articles


def fetch_aks_blog():
    """Fetch articles from the AKS blog."""
    articles = []
    try:
        feed = parse_official_feed(AKS_BLOG_FEED)
        for entry in feed.entries:
            summary = clean_html(
                entry.get("summary", "") or entry.get("description", "")
            )
            articles.append({
                "title": entry.get("title", "Untitled"),
                "link": entry.get("link", ""),
                "published": get_entry_date(entry),
                "summary": summary,
                "blog": "AKS Blog",
                "blogid": "aksblog",
                "author": get_entry_author(entry),
            })
        print(f"  ✓ AKS Blog ({len(feed.entries)} articles)")
    except Exception as e:
        print(f"  ✗ AKS Blog - Error: {e}")
    return articles


class SquadPostParser(HTMLParser):
    """Read published metadata from the Squad blog's post cards."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.posts = []
        self.card = None
        self.heading = False
        self.title = False
        self.summary = False
        self.li_depth = 0

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "li":
            if self.card is not None:
                self.li_depth += 1
            elif "post-card" in attrs.get("class", "").split():
                self.card = {"author": attrs.get("data-author", ""), "date": attrs.get("data-date", ""), "title": "", "summary": "", "href": ""}
                self.li_depth = 1
        elif self.card is not None:
            if tag == "h3":
                self.heading = True
            elif tag == "a" and self.heading:
                self.card["href"] = attrs.get("href", "")
                self.title = True
            elif tag == "p" and "clamp-3" in attrs.get("class", "").split():
                self.summary = True
            elif tag == "time":
                self.card["date"] = attrs.get("datetime", self.card["date"])

    def handle_data(self, data):
        if self.card is not None:
            if self.title:
                self.card["title"] += data
            if self.summary:
                self.card["summary"] += data

    def handle_endtag(self, tag):
        if self.card is None:
            return
        if tag == "a":
            self.title = False
        elif tag == "h3":
            self.heading = False
        elif tag == "p":
            self.summary = False
        elif tag == "li":
            self.li_depth -= 1
            if self.li_depth == 0:
                self.posts.append(self.card)
                self.card = None


def parse_squad_posts(page_html, slug, config):
    parser = SquadPostParser()
    parser.feed(page_html)
    if not parser.posts:
        raise ValueError("No Squad post cards found")

    articles = []
    seen = set()
    base = urlsplit(config["index_url"])
    for post in parser.posts:
        url = urljoin(config["index_url"], post["href"])
        parts = urlsplit(url)
        title = " ".join(post["title"].split())
        try:
            published = datetime.fromisoformat(post["date"].replace("Z", "+00:00"))
            if published.tzinfo is None:
                raise ValueError("missing timezone")
        except ValueError:
            print(f"  HTML Blog: {config['name']} - Invalid date for {url}")
            continue
        if (parts.scheme != base.scheme or parts.netloc != base.netloc
                or not re.fullmatch(r"/squad/blog/[^/]+/?", parts.path)
                or parts.query or parts.fragment or not title):
            print(f"  HTML Blog: {config['name']} - Invalid post card: {url}")
            continue
        if url in seen:
            continue
        seen.add(url)
        articles.append({
            "title": title,
            "link": url,
            "published": published.astimezone(timezone.utc).isoformat(),
            "summary": " ".join(post["summary"].split())[:300],
            "blog": config["name"],
            "blogid": slug,
            "author": post["author"] or "Microsoft",
        })
    if not articles:
        raise ValueError("No valid Squad posts found")
    return articles


def fetch_html_blogs():
    """Fetch articles from blogs that don't have RSS feeds (HTML scraping)."""
    articles = []
    for slug, config in HTML_BLOGS.items():
        try:
            with open_official_url(config["index_url"]) as resp:
                page_html = resp.read().decode("utf-8", errors="replace")
            posts = parse_squad_posts(page_html, slug, config)
            articles.extend(posts)
            print(f"  ✓ HTML Blog: {config['name']} ({len(posts)} articles)")
        except Exception as e:
            print(f"  ✗ HTML Blog: {config['name']} - Error: {e}")
    return articles


# ─── AI Client Setup ──────────────────────────────────────────────────────────

def get_ai_client():
    """
    Create an OpenAI-compatible client.
    Supports both OpenAI directly and Azure AI Foundry.

    For OpenAI:       set OPENAI_API_KEY
    For AI Foundry:   set AZURE_AI_ENDPOINT and AZURE_AI_KEY
                      (endpoint looks like: https://<name>.services.ai.azure.com)
    """
    try:
        from openai import OpenAI
    except ImportError:
        print("\n⚠ OpenAI package not installed, skipping AI features")
        return None, None

    # Option 1: Azure AI Foundry
    azure_endpoint = os.environ.get("AZURE_AI_ENDPOINT", "")
    azure_key = os.environ.get("AZURE_AI_KEY", "")
    if azure_endpoint and azure_key:
        base_url = azure_endpoint.rstrip("/") + "/openai"
        client = OpenAI(base_url=base_url, api_key=azure_key)
        model = os.environ.get("AZURE_AI_MODEL", "gpt-4o-mini")
        print(f"\n✓ Using Azure AI Foundry ({azure_endpoint})")
        return client, model

    # Option 2: OpenAI directly
    api_key = os.environ.get("OPENAI_API_KEY", "")
    if api_key:
        client = OpenAI(api_key=api_key)
        model = os.environ.get("OPENAI_MODEL", "gpt-4o-mini")
        print(f"\n✓ Using OpenAI API")
        return client, model

    print("\n⚠ No AI credentials set (AZURE_AI_ENDPOINT+AZURE_AI_KEY or OPENAI_API_KEY), skipping AI features")
    return None, None


# ─── AI Summary Generation ────────────────────────────────────────────────────

def generate_ai_summaries(articles):
    """Generate AI summaries for articles that lack good descriptions."""
    client, model = get_ai_client()
    if not client:
        return articles

    count = 0
    for article in articles:
        if len(article.get("summary", "")) < 50:
            try:
                response = client.chat.completions.create(
                    model=model,
                    messages=[
                        {
                            "role": "system",
                            "content": "You are a concise tech news summarizer. Generate a 1-2 sentence summary of the article based on its title. Keep it factual and informative. Maximum 200 characters.",
                        },
                        {
                            "role": "user",
                            "content": f"Summarize this article: \"{article['title']}\" from {article['blog']}",
                        },
                    ],
                    max_tokens=100,
                    temperature=0.3,
                )
                article["summary"] = response.choices[0].message.content.strip()
                article["ai_summary"] = True
                count += 1
                time.sleep(0.2)
            except Exception as e:
                print(f"  ⚠ AI summary failed for: {article['title'][:50]}... - {e}")

    if count:
        print(f"\n✓ Generated {count} AI summaries")
    return articles


# ─── Daily Digest Summary ─────────────────────────────────────────────────────

def generate_daily_digest(articles):
    """Generate a brief AI-powered daily digest of the top stories."""
    client, model = get_ai_client()
    if not client:
        return None

    # Get today's articles
    today = datetime.now(timezone.utc).date()
    today_articles = []
    for a in articles[:30]:
        try:
            pub_date = datetime.fromisoformat(a["published"]).date()
            if pub_date == today:
                today_articles.append(a)
        except (ValueError, KeyError):
            continue

    if not today_articles:
        today_articles = articles[:15]

    titles = "\n".join(
        f"- {a['title']} ({a['blog']})" for a in today_articles[:20]
    )

    try:
        response = client.chat.completions.create(
            model=model,
            messages=[
                {
                    "role": "system",
                    "content": "You are a Microsoft developer news editor. Write a brief 2-3 sentence daily digest summarizing the key themes and most noteworthy updates. Be specific about technologies mentioned. No hype, just facts.",
                },
                {
                    "role": "user",
                    "content": f"Today's Microsoft dev articles:\n{titles}",
                },
            ],
            max_tokens=200,
            temperature=0.4,
        )
        digest = response.choices[0].message.content.strip()
        print(f"\n✓ Generated daily digest")
        return digest
    except Exception as e:
        print(f"\n⚠ Daily digest failed: {e}")
        return None


# ─── RSS Feed Generator ───────────────────────────────────────────────────────

def generate_rss_feed(articles, output_path="data/feed.xml"):
    """Generate an RSS 2.0 feed from articles."""
    rss = Element("rss", version="2.0")
    rss.set("xmlns:atom", "http://www.w3.org/2005/Atom")

    channel = SubElement(rss, "channel")
    SubElement(channel, "title").text = "Microsoft Dev News Feed"
    SubElement(channel, "link").text = "https://msdevfeed.news"
    SubElement(channel, "description").text = (
        "Aggregated daily news from across the Microsoft developer ecosystem"
    )
    SubElement(channel, "language").text = "en-us"
    SubElement(channel, "lastBuildDate").text = format_datetime(
        datetime.now(timezone.utc)
    )

    atom_link = SubElement(channel, "atom:link")
    atom_link.set("href", "https://msdevfeed.news/data/feed.xml")
    atom_link.set("rel", "self")
    atom_link.set("type", "application/rss+xml")

    for article in articles[:100]:
        item = SubElement(channel, "item")
        SubElement(item, "title").text = article.get("title", "")
        SubElement(item, "link").text = article.get("link", "")
        SubElement(item, "description").text = article.get("summary", "")
        if article.get("published"):
            try:
                dt = datetime.fromisoformat(article["published"])
                SubElement(item, "pubDate").text = format_datetime(dt)
            except (ValueError, TypeError):
                pass
        SubElement(item, "author").text = article.get("author", "Microsoft")
        SubElement(item, "category").text = article.get("blog", "")

    tree = ElementTree(rss)
    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    tree.write(output_path, encoding="unicode", xml_declaration=True)
    print(f"\n✓ Generated RSS feed: {output_path}")


# ─── Main ─────────────────────────────────────────────────────────────────────

def main():
    print("=" * 60)
    print("Microsoft Dev News Feed - Aggregator")
    print("=" * 60)
    print(f"\nStarted: {datetime.now(timezone.utc).isoformat()}")

    # Fetch from all sources
    print("\n── Fetching DevBlogs feeds ──")
    db_articles = fetch_devblogs_feeds()

    print("\n── Fetching other blog feeds ──")
    other_articles = fetch_other_blogs()

    print("\n── Fetching AKS Blog ──")
    aks_articles = fetch_aks_blog()

    print("\n── Fetching HTML blogs (no RSS) ──")
    html_articles = fetch_html_blogs()

    # Combine all articles
    all_articles = db_articles + other_articles + aks_articles + html_articles
    print(f"\n── Processing ──")
    print(f"Total raw articles: {len(all_articles)}")

    # Sort by date (newest first)
    all_articles.sort(key=lambda x: x.get("published", ""), reverse=True)

    # Deduplicate by link and filter by publication date
    unique_articles = select_recent_articles(all_articles, datetime.now(timezone.utc))

    filtered = len(all_articles) - len(unique_articles)
    if filtered:
        print(f"Filtered out {filtered} duplicate, undated or older-than-{RECENCY_DAYS}-days articles")
    print(f"Unique articles (last {RECENCY_DAYS} days): {len(unique_articles)}")

    with ThreadPoolExecutor(max_workers=12) as executor:
        verified = executor.map(verify_article, unique_articles)
        unique_articles = [article for article in verified if article is not None]
    unique_articles = list({article["link"]: article for article in reversed(unique_articles)}.values())[::-1]
    print(f"Verified official articles: {len(unique_articles)}")

    # Generate AI summaries for articles missing descriptions
    unique_articles = generate_ai_summaries(unique_articles)

    # Generate daily digest
    digest = generate_daily_digest(unique_articles)

    # Build output data
    data = {
        "lastupdated": datetime.now(timezone.utc).isoformat(),
        "totalarticles": len(unique_articles),
        "articles": unique_articles,
        "categories": CATEGORIES,
    }
    if digest:
        data["digest"] = digest

    # Write JSON
    os.makedirs("data", exist_ok=True)
    with open("data/feeds.json", "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
    print(f"\n✓ Saved {len(unique_articles)} articles to data/feeds.json")

    # Generate RSS feed
    generate_rss_feed(unique_articles)

    # Stats
    print(f"\n── Statistics ──")
    print(f"DevBlogs:       {len(db_articles)} articles from {len(DEVBLOGS)} blogs")
    print(f"Other Blogs:    {len(other_articles)} articles from {len(OTHER_BLOGS)} blogs")
    print(f"AKS Blog:       {len(aks_articles)} articles")
    print(f"HTML Blogs:     {len(html_articles)} articles from {len(HTML_BLOGS)} blogs")
    print(f"Total unique:   {len(unique_articles)} articles")
    print(f"\nCompleted: {datetime.now(timezone.utc).isoformat()}")


if __name__ == "__main__":
    main()
