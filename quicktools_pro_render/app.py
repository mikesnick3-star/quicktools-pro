
import os, re, io, datetime, sqlite3, shortuuid, yaml, json, math
from flask import Flask, render_template, request, send_from_directory, redirect, url_for, abort, Response
from apscheduler.schedulers.background import BackgroundScheduler
from PIL import Image, ImageDraw, ImageFont
import qrcode
from PyPDF2 import PdfMerger
from slugify import slugify
import markdown

BASE_DIR = os.path.dirname(__file__)
UPLOAD_DIR = os.path.join(BASE_DIR, "uploads")
CONTENT_DIR = os.path.join(BASE_DIR, "content")
DB_PATH = os.path.join(BASE_DIR, "data.db")

app = Flask(__name__, static_folder="static", template_folder="templates")
app.config['MAX_CONTENT_LENGTH'] = 50 * 1024 * 1024

def load_config():
    with open(os.path.join(BASE_DIR, "config.yaml"), "r", encoding="utf-8") as f:
        return yaml.safe_load(f)

def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    conn = get_db()
    c = conn.cursor()
    c.execute("""CREATE TABLE IF NOT EXISTS links(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        code TEXT UNIQUE,
        target TEXT,
        clicks INTEGER DEFAULT 0,
        created_at TEXT
    )""")
    conn.commit()
    conn.close()

init_db()

SPONSORS = []

def rotate_sponsors():
    cfg = load_config()
    global SPONSORS
    if not SPONSORS:
        SPONSORS = cfg.get("sponsors", [])
    else:
        first = SPONSORS.pop(0)
        SPONSORS.append(first)

scheduler = BackgroundScheduler(daemon=True)
scheduler.add_job(rotate_sponsors, 'interval', minutes=5)
scheduler.start()
rotate_sponsors()

@app.context_processor
def inject_globals():
    return {"config": load_config(), "sponsors": SPONSORS}

# --- Utility functions ---
def render_markdown_with_frontmatter(path):
    text = open(path, "r", encoding="utf-8").read()
    fm = {}
    body = text
    if text.startswith("---"):
        parts = text.split("---", 2)
        if len(parts) >= 3:
            _, yml, body = parts
            fm = yaml.safe_load(yml) or {}
    html = markdown.markdown(body, extensions=["extra"])
    words = len(re.findall(r"\w+", body))
    reading_time = max(1, math.ceil(words / 200))
    excerpt = re.sub(r"<.*?>", "", html)
    excerpt = (excerpt[:140] + "…") if len(excerpt) > 140 else excerpt
    return fm, html, reading_time, excerpt

def list_posts():
    posts = []
    for fname in os.listdir(CONTENT_DIR):
        if fname.endswith(".md"):
            path = os.path.join(CONTENT_DIR, fname)
            fm, html, rt, ex = render_markdown_with_frontmatter(path)
            slug = fm.get("slug") or slugify(fm.get("title","post"))
            posts.append({"slug": slug, "title": fm.get("title","Untitled"), "date": fm.get("date",""), "description": fm.get("description",""), "html": html, "reading_time": rt, "excerpt": ex})
    posts.sort(key=lambda p: p.get("date",""), reverse=True)
    return posts

def abs_url(path):
    base = load_config()['site']['base_url'].rstrip("/")
    return base + path

# --- Routes ---
@app.route("/")
def index():
    return render_template("index.html", title="QuickTools Pro")

@app.route("/qr", methods=["GET","POST"])
def qr():
    qr_filename = None
    if request.method == "POST":
        data = request.form.get("data", "").strip()
        if data:
            code = qrcode.make(data)
            fname = f"qr_{shortuuid.uuid()}.png"
            path = os.path.join(UPLOAD_DIR, fname)
            code.save(path)
            qr_filename = fname
    return render_template("qr.html", qr_filename=qr_filename, title="QR Code Generator", meta_description="Generate QR codes instantly for links or text. Free and fast.")

@app.route("/shorten", methods=["GET","POST"])
def shorten():
    short_url = None
    conn = get_db()
    c = conn.cursor()
    if request.method == "POST":
        url = request.form.get("url","").strip()
        if not re.match(r'^https?://', url):
            url = "http://" + url
        code = shortuuid.uuid()[:6]
        try:
            c.execute("INSERT INTO links(code,target,created_at) VALUES(?,?,?)", (code, url, datetime.datetime.utcnow().isoformat()))
            conn.commit()
            short_url = f"{load_config()['site']['base_url']}/{code}"
        except sqlite3.IntegrityError:
            pass
    c.execute("SELECT code,target,clicks FROM links ORDER BY id DESC LIMIT 50")
    rows = c.fetchall()
    conn.close()
    return render_template("shorten.html", short_url=short_url, links=rows, title="URL Shortener", meta_description="Create branded short links with click tracking.")

@app.route("/<code>")
def goto(code):
    conn = get_db()
    c = conn.cursor()
    c.execute("SELECT target, clicks FROM links WHERE code=?", (code,))
    row = c.fetchone()
    if row:
        c.execute("UPDATE links SET clicks=? WHERE code=?", (row["clicks"]+1, code))
        conn.commit()
        conn.close()
        return redirect(row["target"])
    conn.close()
    abort(404)

@app.route("/pdf-merge", methods=["GET","POST"])
def pdf_merge():
    output_file = None
    if request.method == "POST":
        files = request.files.getlist("files")
        merger = PdfMerger()
        pdf_paths = []
        for f in files:
            if f and f.filename.lower().endswith(".pdf"):
                fname = f"upload_{shortuuid.uuid()}.pdf"
                path = os.path.join(UPLOAD_DIR, fname)
                f.save(path)
                pdf_paths.append(path)
        for p in pdf_paths:
            merger.append(p)
        outname = f"merged_{shortuuid.uuid()}.pdf"
        outpath = os.path.join(UPLOAD_DIR, outname)
        with open(outpath, "wb") as fout:
            merger.write(fout)
        merger.close()
        output_file = outname
    return render_template("pdf_merge.html", output_file=output_file, title="PDF Merge", meta_description="Combine multiple PDFs into one.")

@app.route("/text-tools", methods=["GET","POST"])
def text_tools():
    text = None
    result = None
    if request.method == "POST":
        text = request.form.get("text","")
        action = request.form.get("action")
        if action == "count":
            words = len(text.split())
            chars = len(text)
            result = f"Words: {words}\\nCharacters: {chars}"
        elif action == "upper":
            result = text.upper()
        elif action == "lower":
            result = text.lower()
        elif action == "title":
            result = text.title()
    return render_template("text_tools.html", text=text, result=result, title="Text Tools", meta_description="Word counter and case converter.")

# --- New growth tools ---
@app.route("/utm", methods=["GET","POST"])
def utm():
    result = None
    if request.method == "POST":
        base = request.form.get("url","").strip()
        params = {k:v for k,v in request.form.items() if k.startswith("utm_") and v}
        if base:
            sep = "&" if "?" in base else "?"
            query = "&".join([f"{k}={v}" for k,v in params.items()])
            result = base + (sep + query if query else "")
    return render_template("utm.html", result=result, title="UTM Builder", meta_description="Build UTM tagged URLs for campaigns.")

@app.route("/slugify", methods=["GET","POST"])
def make_slug():
    slug = None
    if request.method == "POST":
        title = request.form.get("title","")
        slug = slugify(title)
    return render_template("slugify.html", slug=slug, title="Slugify Tool", meta_description="Generate clean SEO-friendly slugs.")

@app.route("/og-image", methods=["GET","POST"])
def og_image():
    image = None
    if request.method == "POST":
        title = request.form.get("title","").strip()[:80]
        if title:
            fname = f"og_{shortuuid.uuid()}.png"
            path = os.path.join(UPLOAD_DIR, fname)
            # Create 1200x630 image
            W,H = 1200,630
            im = Image.new("RGB",(W,H),(14,20,48))
            draw = ImageDraw.Draw(im)
            # Basic text layout (use default font)
            margin = 60
            y = H//3
            # simple wrap
            words = title.split()
            lines = []
            line = ""
            for w in words:
                test = (line+" "+w).strip()
                if len(test) > 18:
                    lines.append(line)
                    line = w
                else:
                    line = test
            if line: lines.append(line)
            for i,l in enumerate(lines[:3]):
                draw.text((margin, y + i*60), l, fill=(238,241,247))
            draw.text((margin, H-90), load_config()['site']['name'], fill=(110,231,183))
            im.save(path, "PNG")
            image = fname
    return render_template("og_image.html", image=image, title="OG Image Generator", meta_description="Create social share images 1200×630.")

@app.route("/seo", methods=["GET","POST"])
def seo_tools():
    title_len = None
    desc_len = None
    preview = None
    if request.method == "POST":
        action = request.form.get("action")
        if action == "title_len":
            title_len = len(request.form.get("title",""))
        elif action == "desc_len":
            desc_len = len(request.form.get("desc",""))
        elif action == "preview":
            t = request.form.get("p_title","")
            d = request.form.get("p_desc","")
            u = request.form.get("p_url","")
            tags = [
                f'<title>{t}</title>',
                f'<meta name="description" content="{d}">',
                f'<link rel="canonical" href="{u}">',
                f'<meta property="og:title" content="{t}">',
                f'<meta property="og:description" content="{d}">',
                f'<meta property="og:url" content="{u}">',
                f'<meta name="twitter:card" content="summary_large_image">'
            ]
            preview = "\\n".join(tags)
    return render_template("seo_tools.html", title="SEO Tools", title_len=title_len, desc_len=desc_len, preview=preview, meta_description="On-page SEO helpers for titles, descriptions, and tags.")

# --- Blog ---
@app.route("/blog")
def blog():
    posts = list_posts()
    return render_template("blog_list.html", posts=posts, title="Blog", meta_description="Articles that help you grow utility sites.")

@app.route("/blog/<slug>")
def blog_post(slug):
    posts = list_posts()
    for p in posts:
        if p["slug"] == slug:
            # JSON-LD for Article
            json_ld = {
                "@context":"https://schema.org",
                "@type":"Article",
                "headline": p["title"],
                "datePublished": p["date"],
                "author": {"@type":"Person","name": load_config()["site"]["author"]},
                "mainEntityOfPage": {"@type":"WebPage","@id": abs_url(request.path)}
            }
            return render_template("blog_post.html",
                post=p,
                title=p["title"],
                meta_description=p["description"] or p["excerpt"],
                og_type="article",
                og_image=abs_url("/static/og-default.png"),
                canonical=abs_url(request.path),
                json_ld=json.dumps(json_ld))
    abort(404)

# --- Static + SEO endpoints ---
@app.route("/uploads/<path:fname>")
def uploads(fname):
    return send_from_directory(UPLOAD_DIR, fname, as_attachment=False)

@app.route("/robots.txt")
def robots():
    return ("User-agent: *\nAllow: /\nSitemap: {}/sitemap.xml".format(load_config()['site']['base_url']), 200, {"Content-Type":"text/plain"})

@app.route("/ads.txt")
def ads():
    return ("# Add your ads.txt lines here\n", 200, {"Content-Type":"text/plain"})

@app.route("/feed.xml")
def feed():
    posts = list_posts()
    base = load_config()['site']['base_url'].rstrip("/")
    updated = posts[0]["date"] if posts else datetime.date.today().isoformat()
    items = []
    for p in posts:
        items.append(f"<item><title>{p['title']}</title><link>{base}/blog/{p['slug']}</link><description>{p['excerpt']}</description><pubDate>{p['date']}</pubDate></item>")
    rss = f"""<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0">
  <channel>
    <title>{load_config()['site']['name']} Feed</title>
    <link>{base}</link>
    <description>Latest posts</description>
    <lastBuildDate>{updated}</lastBuildDate>
    {''.join(items)}
  </channel>
</rss>"""
    return (rss, 200, {"Content-Type":"application/rss+xml"})

@app.route("/sitemap.xml")
def sitemap():
    base = load_config()['site']['base_url'].rstrip("/")
    urls = ["/","/qr","/shorten","/pdf-merge","/text-tools","/utm","/slugify","/og-image","/seo","/blog"]
    posts = list_posts()
    xml = ["<?xml version='1.0' encoding='UTF-8'?>",
           "<urlset xmlns='http://www.sitemaps.org/schemas/sitemap/0.9'>"]
    for u in urls:
        xml.append(f"<url><loc>{base}{u}</loc><changefreq>weekly</changefreq></url>")
    for p in posts:
        xml.append(f"<url><loc>{base}/blog/{p['slug']}</loc><changefreq>monthly</changefreq><lastmod>{p['date']}</lastmod></url>")
    xml.append("</urlset>")
    return ("\n".join(xml), 200, {"Content-Type":"application/xml"})

# health check
@app.route("/health")
def health():
    return {"status":"ok", "time": datetime.datetime.utcnow().isoformat()}

if __name__ == "__main__":
    os.makedirs(UPLOAD_DIR, exist_ok=True)
    app.run(host="0.0.0.0", port=5000, debug=True)
