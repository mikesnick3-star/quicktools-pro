# QuickTools Pro — SEO Edition

Upgrades for growth:
- JSON-LD structured data, canonical URLs, Twitter/OG tags
- RSS feed + richer sitemap (includes blog posts)
- Blog engine (Markdown files in `/content`) for keyword targeting
- New features: UTM Builder, Slugify, OG Image Generator (1200×630)
- SEO helper page: title/description length counters, tag preview
- Google Analytics gtag support via `config.yaml`

## Run (Windows)
```
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python app.py
```
Open http://localhost:5000

## Customize
- Edit `config.yaml` for site name, base_url, gtag, ad client/slots, and sponsors.
- Add blog posts as Markdown in `/content`. Front matter: `title`, `date`, `description`, `slug`.
- Submit `/sitemap.xml` and `/feed.xml` to Google/Bing.

## Deploy
Use Render/Railway/VPS. Serve behind a reverse proxy (Caddy/NGINX) and enable compression.
