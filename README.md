# DevBlog — AI-Enhanced Django Blog Platform

![Python](https://img.shields.io/badge/Python-3.x-blue)
![Django](https://img.shields.io/badge/Django-6.1-092E20)
![Gemini](https://img.shields.io/badge/AI-Google%20Gemini-4285F4)
![Status](https://img.shields.io/badge/status-live-brightgreen)

A full-stack blog platform built with **Django** and **Google Gemini**, featuring user authentication, article publishing, comments, instant keyword/tag filtering, and a **Retrieval-Augmented Generation (RAG)** semantic search engine.

**🚀 [Live Demo](https://devblog-app-vhtq.onrender.com)** — try it out, no setup required

---

## Features

### Core Blog Platform
- 📝 **Create, Edit & Publish Posts** — authenticated post creation and author-only editing
- 💬 **Article Details & Comments** — full post view with comment threads
- 🔐 **Authentication & Profiles** — registration, login/logout, and cached user post counts
- 🔎 **Instant Keyword & Tag Filtering** — filter articles by title, content, summary, author, or clickable `#tag` badges
- 🎨 **Modern Responsive UI** — Bootstrap 5 glassmorphism cards with light/dark mode toggle

### AI & RAG Features (Google Gemini)
- 🤖 **Ask DevBlog AI (RAG Search)** — natural-language Q&A grounded strictly in published blog articles with clickable source citations and `% match` scores
- ✨ **Auto TL;DR & Topic Tags** — structured JSON summaries and up to 5 topic tags generated automatically when a post is published or edited
- 🔗 **Semantic Related Articles** — recommends up to 3 related posts on each article page using stored vector embeddings
- 🛡️ **Cost & Reliability Guardrails** — SHA-256 content-hash deduplication, query result caching, `max_output_tokens` caps, per-IP rate limiting, a daily global cap, and graceful fallbacks when `GEMINI_API_KEY` is absent

---

## How It Works

1. **Publishing & Indexing (`blog/services/ai_service.py`):**
   - When a post is created or edited, `compute_content_hash()` computes a SHA-256 digest of `title + content`.
   - If the content changed, `sync_post_ai_data()` calls Gemini for structured JSON (`summary` + `tags`) and generates a vector embedding (`gemini-embedding-001`), storing all fields directly on the `Post` model. Unchanged edits skip AI calls completely.
2. **Semantic Search & RAG (`POST /ask/`):**
   - User questions are embedded and compared against stored post embeddings using pure-Python cosine similarity.
   - Only posts meeting `AI_SIMILARITY_THRESHOLD` (default `0.35`) are passed as untrusted `<article>` context to `gemini-3.5-flash-lite` to synthesize a concise, cited answer. If no post meets the threshold, it returns a safe fallback instead of hallucinating.
   - Identical queries are served from cache (`AI_QUERY_CACHE_SECONDS = 600`) at zero token cost.
3. **Related Articles:**
   - `find_related_posts()` ranks other posts by cosine similarity against the current article's saved embedding (zero API calls on page load).

---

## Tech Stack

- **Backend:** Python 3, Django 6.1, Gunicorn
- **AI SDK:** `google-genai` (Gemini chat + embeddings)
- **Database:** SQLite (local default) / PostgreSQL via `dj-database-url` (production)
- **Frontend:** Django Templates, Bootstrap 5.3, vanilla JavaScript (`fetch`)
- **Deployment:** Render

---

## Getting Started

### Prerequisites
- Python 3.10+
- `pip`

### Installation

1. **Clone the repository**
   ```bash
   git clone https://github.com/sahil016/django-internship-blog.git
   cd django-internship-blog
   ```

2. **Create and activate a virtual environment**
   ```bash
   python -m venv venv
   # Windows PowerShell:
   .\venv\Scripts\Activate.ps1
   # macOS / Linux:
   source venv/bin/activate
   ```

3. **Install dependencies**
   ```bash
   pip install -r requirements.txt
   ```

4. **Configure environment variables**
   Create a `.env` file in the project root (already listed in `.gitignore`):
   ```env
   GEMINI_API_KEY=your-gemini-api-key
   SECRET_KEY=your-django-secret-key
   DEBUG=True
   ```
   *(Without `GEMINI_API_KEY`, the blog still runs normally and AI endpoints fall back gracefully.)*

5. **Run database migrations**
   ```bash
   python manage.py migrate
   ```

6. **(Optional) Seed sample accounts & articles**
   ```bash
   python manage.py seed_blog
   # Or without calling Gemini API:
   python manage.py seed_blog --skip-ai
   ```
   Creates 15 developer accounts (password: `devblog1234`), 18 technical posts, and sample comments.

7. **Start the development server**
   ```bash
   python manage.py runserver
   ```
   Open `http://127.0.0.1:8000/` in your browser.

### Running Tests
```bash
python manage.py test blog -v 2
```
*(AI tests mock the Gemini client so the test suite runs offline without using API quota.)*

---

## Project Structure

```text
django_blog_project/
├── blog/
│   ├── management/commands/
│   │   └── seed_blog.py        # Seeds 15 users, 18 posts, comments & AI metadata
│   ├── migrations/             # Django schema migrations (including AI fields)
│   ├── services/
│   │   └── ai_service.py       # Gemini metadata, embeddings, cosine similarity & RAG
│   ├── templates/blog/         # Feed (Ask AI + Filter), detail (TL;DR + Related), forms
│   ├── admin.py                # Admin config with read-only AI fields
│   ├── forms.py                # Post, Comment, Registration & Profile forms
│   ├── models.py               # Post (with summary, tags, embedding, content_hash) & Comment
│   ├── tests.py                # Unit tests for views, auth, RAG, caching & rate limiting
│   ├── urls.py                 # App routes including /ask/
│   └── views.py                # Views + rate-limited ask_ai_view
├── core/
│   ├── settings.py             # Env-based config, cache & Gemini AI settings
│   └── urls.py                 # Root URL routing
├── .env                        # Local secrets (gitignored)
├── .gitignore
├── manage.py
├── README.md
└── requirements.txt
```

---

## Notes

- Uses SQLite by default — no separate database setup needed for local development.
- The [live demo](https://devblog-app-vhtq.onrender.com) is deployed on Render (free-tier cold starts may take a few seconds on first load).
- Remember to set `GEMINI_API_KEY` and `SECRET_KEY` in Render's **Environment** settings for production.

---

⭐ If you found this project useful, consider giving it a star!
