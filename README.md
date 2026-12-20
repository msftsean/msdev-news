# Microsoft Dev News Feed

A daily-updated aggregator that pulls from **30+ official Microsoft and GitHub sources** across Azure, .NET, GitHub, VS Code, and the broader Microsoft dev ecosystem. One clean, searchable interface. No accounts, no tracking.

## What it does

- Aggregates official Microsoft and GitHub feeds daily
- Deduplicates content and filters to the last 30 days
- Presents articles in a polished, searchable interface
- Generates its own RSS feed so you can subscribe
- Optional AI-generated summaries via OpenAI

## Sources

| Category | Blogs |
|----------|-------|
| Azure & Cloud | Microsoft Azure Blog, All Things Azure, AKS |
| AI & Machine Learning | Cosmos DB, Microsoft Foundry, Agent Framework, AutoGen |
| Developer Tools | Visual Studio, VS Code, Azure DevOps, Azure SDK, Command Line, ISE |
| Languages & Frameworks | .NET, TypeScript, C++, Python, Java, PowerShell, .NET Aspire |
| GitHub | GitHub Blog, GitHub Changelog |
| Security | Microsoft Security Blog |
| Platform & Identity | Microsoft 365 Dev, Identity Blog |
| GitHub Projects | Squad Blog |
| News | Official Microsoft Blog, Windows Blog |

Only explicitly approved Microsoft and GitHub publishing hosts are accepted.
HTTP redirects for feeds and article links must stay on an approved host;
unreachable articles are excluded. Microsoft Tech Community and personal blogs
are excluded because hosting or individual affiliation alone does not verify
official editorial origin. This checks provenance, not factual accuracy; it
cannot detect later destination changes or client-side redirects.

## Tech Stack

- **Backend**: Python script fetching and cleaning RSS feeds
- **Frontend**: Vanilla JS (no frameworks), responsive design, dark/light mode
- **Hosting**: GitHub Pages (free)
- **Automation**: GitHub Actions (daily cron)
- **PWA**: Install on phone, works offline
- **AI Summaries**: Optional OpenAI integration for article descriptions

## Setup

### 1. Fork this repo

### 2. Enable GitHub Pages
Go to Settings → Pages → Source: **GitHub Actions**. The workflow publishes the site from `main`.

### 3. (Optional) Add AI Summaries
Go to Settings → Secrets → Actions → New secret:
- Name: `OPENAI_API_KEY`
- Value: Your OpenAI API key

### 4. Run the first fetch
Go to Actions → "Fetch Microsoft Dev Blog Feeds" → Run workflow

📅 The workflow is scheduled daily at 12:00 UTC: 7:00 AM Eastern Standard Time or
8:00 AM Eastern Daylight Time. GitHub Actions may delay scheduled runs. Pushes
to `main` also publish the site, without fetching feeds.

## Run Locally

```bash
# Install dependencies
pip install -r scripts/requirements.txt

# Fetch feeds
python scripts/fetch_feeds.py

# Serve the site
python -m http.server 8000
# Open http://localhost:8000
```

## Project Structure

```
msdev-news-feed/
├── index.html              # Main page
├── manifest.json           # PWA manifest
├── sw.js                   # Service worker for offline support
├── css/
│   └── styles.css          # All styles (dark/light themes)
├── js/
│   └── app.js              # Frontend logic (filtering, search, bookmarks)
├── data/
│   ├── feeds.json          # Article data (auto-generated)
│   └── feed.xml            # RSS output feed (auto-generated)
├── icons/
│   ├── icon-192.png        # PWA icon
│   └── icon-512.png        # PWA icon
├── scripts/
│   ├── fetch_feeds.py      # RSS aggregator script
│   └── requirements.txt    # Python dependencies
└── .github/
    └── workflows/
        └── fetch-feeds.yml # GitHub Actions daily workflow
```

## License

MIT - Built for the community. Fork it, improve it, or just use it.
