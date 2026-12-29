"""
Management command to seed DevBlog with realistic developer accounts,
blog posts, comments, and (optionally) Gemini AI summaries/embeddings.

Usage:
    python manage.py seed_blog
    python manage.py seed_blog --skip-ai
"""

import random

from django.contrib.auth.models import User
from django.core.management.base import BaseCommand

from blog.models import Comment, Post
from blog.services.ai_service import sync_post_ai_data

SEED_USERS = [
    ('alex_dev', 'Alex', 'Rivera', 'alex@devblog.local'),
    ('priya_py', 'Priya', 'Nair', 'priya@devblog.local'),
    ('marcus_ops', 'Marcus', 'Chen', 'marcus@devblog.local'),
    ('elena_db', 'Elena', 'Kowalski', 'elena@devblog.local'),
    ('sam_backend', 'Sam', 'Patel', 'sam@devblog.local'),
    ('nina_ui', 'Nina', 'Alvarez', 'nina@devblog.local'),
    ('liam_sec', 'Liam', 'OConnor', 'liam@devblog.local'),
    ('zara_ml', 'Zara', 'Hassan', 'zara@devblog.local'),
    ('devon_js', 'Devon', 'Brooks', 'devon@devblog.local'),
    ('hana_cloud', 'Hana', 'Tanaka', 'hana@devblog.local'),
    ('omar_api', 'Omar', 'Farooq', 'omar@devblog.local'),
    ('chloe_qa', 'Chloe', 'Martin', 'chloe@devblog.local'),
    ('ryan_linux', 'Ryan', 'Murphy', 'ryan@devblog.local'),
    ('maya_data', 'Maya', 'Sharma', 'maya@devblog.local'),
    ('lucas_git', 'Lucas', 'Silva', 'lucas@devblog.local'),
]

SEED_POSTS = [
    (
        'Avoiding N+1 Queries in Django with select_related and prefetch_related',
        'One of the fastest ways to speed up a slow Django view is eliminating N+1 database queries. '
        'When iterating over posts and accessing post.author, Django executes a separate SQL query per row '
        'unless you use select_related("author") for ForeignKey relationships. For reverse relations or '
        'many-to-many fields like post.comments, use prefetch_related("comments") so Django fetches all '
        'related rows in a single extra query instead of dozens.',
    ),
    (
        'Practical Caching Patterns in Django Using LocMemCache and Redis',
        'Caching computed counts and expensive queries can dramatically reduce database load. '
        'For single-process local development, LocMemCache gives zero-setup in-memory caching. '
        'When scaling to multiple Gunicorn workers in production, switch to Redis so every worker '
        'shares the same cache state and remember to invalidate keys whenever models are created or deleted.',
    ),
    (
        'Why Content-Hash Deduplication Saves AI API Costs',
        'Calling an LLM every time a user clicks Save on an edit form wastes tokens and adds latency. '
        'By computing a SHA-256 hash of the normalized title and body, your backend can compare the new '
        'hash against the stored content_hash and skip regenerating summaries or embeddings whenever '
        'nothing meaningful changed.',
    ),
    (
        'Designing Grounded RAG Search Without Hallucinations',
        'Retrieval-Augmented Generation works best when you enforce a similarity threshold before '
        'calling the chat model. If no stored document embedding meets your cosine similarity cutoff, '
        'return a clear fallback message rather than letting the model guess. Always include clickable '
        'source citations so readers can verify the original article.',
    ),
    (
        'PostgreSQL Indexing Basics Every Backend Intern Should Know',
        'Adding an index to frequently filtered columns like created_at or foreign keys turns full '
        'table scans into fast B-tree lookups. However, every extra index slows down INSERT and UPDATE '
        'operations slightly, so inspect query plans with EXPLAIN ANALYZE before adding indexes blindly.',
    ),
    (
        'Securing Django Forms Against Common Mistakes',
        'Always protect state-changing views with @login_required and verify object ownership before '
        'allowing edits or deletes. Never fall back to User.objects.first() for anonymous requests, '
        'and keep SECRET_KEY and third-party API keys in environment variables rather than settings.py.',
    ),
    (
        'Structuring Clean Service Layers in Django Projects',
        'As Django apps grow, fat views become hard to test and reuse. Moving external API calls, '
        'business logic, and data transformations into a dedicated services/ module keeps views focused '
        'on HTTP request/response handling and makes unit testing with mocks straightforward.',
    ),
    (
        'Rate Limiting Public Endpoints with Django Cache',
        'Any endpoint that triggers expensive work or third-party AI calls should be rate-limited. '
        'Using Django cache with a per-IP key and a short TTL window lets you cap requests per minute '
        'and return HTTP 429 Too Many Requests without needing external gateway infrastructure.',
    ),
    (
        'Deploying Django Apps on Render Free Tier Smoothly',
        'To deploy Django on Render, configure dj-database-url for PostgreSQL, collect static files '
        'with STATIC_ROOT, and run Gunicorn as your WSGI server. Keep dependencies lean so builds '
        'finish quickly and cold starts stay under a few seconds.',
    ),
    (
        'Writing Fast Unit Tests with unittest.mock in Django',
        'Tests should never depend on live external APIs or burn real API quota. By injecting a mock '
        'client or patching service functions with unittest.mock, you can verify edge cases like API '
        'timeouts, malformed JSON, and rate limits deterministically in milliseconds.',
    ),
    (
        'Understanding Cosine Similarity for Text Embeddings',
        'Cosine similarity measures the angle between two embedding vectors rather than their raw '
        'magnitude. A score near 1.0 means two texts share strong semantic meaning, while a score near '
        '0.0 indicates unrelated topics. Even in pure Python, scoring hundreds of posts takes only a '
        'few milliseconds.',
    ),
    (
        'Using JSONField in Django for Flexible Metadata',
        'Modern Django supports JSONField across both SQLite and PostgreSQL. Storing lightweight lists '
        'like AI-generated topic tags or float embedding arrays directly on a model avoids extra join '
        'tables during early prototyping while remaining easy to migrate to pgvector later.',
    ),
    (
        'Dark Mode Done Right with Bootstrap 5 data-bs-theme',
        'Bootstrap 5.3 introduced native data-bs-theme="dark" support. Pairing it with localStorage '
        'persistence and subtle CSS custom properties prevents jarring flashes and keeps form inputs '
        'readable in both light and dark modes.',
    ),
    (
        'Git Workflow Tips for Internship Teams',
        'Keep pull requests small, write descriptive commit messages, and never commit .env files or '
        'local SQLite databases with sensitive data. Use .gitignore early and run migrations and tests '
        'before pushing changes to main.',
    ),
    (
        'Handling Timeouts and Graceful Fallbacks for External APIs',
        'External APIs will eventually fail or rate-limit you. Wrap third-party calls in try/except '
        'blocks, log warnings cleanly, and design your UI so core workflows like publishing a blog '
        'post still succeed even if optional AI enrichment is temporarily unavailable.',
    ),
    (
        'Prompt Injection Basics for Web Developers',
        'When feeding user-submitted blog content into an LLM for summarization or Q&A, treat that '
        'text strictly as untrusted data wrapped in clear delimiters. Never let user content override '
        'system instructions, and always escape model output before rendering it in HTML.',
    ),
    (
        'How Django Migrations Keep Schema Changes Safe',
        'Every time you add or modify fields on a Django model, makemigrations generates a versioned '
        'migration file. Running migrate applies those changes consistently across local SQLite and '
        'production PostgreSQL databases.',
    ),
    (
        'Building Responsive Card Layouts Without Heavy JS Frameworks',
        'Server-rendered Django templates paired with Bootstrap grid utilities and minimal vanilla '
        'JavaScript fetch() calls deliver fast page loads, great SEO, and interactive features like '
        'live AI search without a complex frontend build pipeline.',
    ),
]

SEED_COMMENTS = [
    'Super clear explanation, thanks for sharing!',
    'Tried this on my local project and it worked right away.',
    'Great tip — especially the part about handling fallbacks.',
    'Bookmarking this for my upcoming backend interview.',
    'Short, practical, and easy to follow.',
]


class Command(BaseCommand):
    help = 'Seed DevBlog with 15 developer accounts, 18 tech posts, and sample comments.'

    def add_arguments(self, parser):
        parser.add_argument(
            '--skip-ai',
            action='store_true',
            help='Skip calling Gemini API to generate summaries/tags/embeddings.',
        )

    def handle(self, *args, **options):
        skip_ai = options['skip_ai']
        created_users = []

        for username, first_name, last_name, email in SEED_USERS:
            user, created = User.objects.get_or_create(
                username=username,
                defaults={
                    'first_name': first_name,
                    'last_name': last_name,
                    'email': email,
                },
            )
            if created:
                user.set_password('devblog1234')
                user.save()
            created_users.append(user)

        self.stdout.write(self.style.SUCCESS(f'Ensured {len(created_users)} seed user accounts exist.'))

        posts_created = 0
        ai_synced = 0

        for idx, (title, content) in enumerate(SEED_POSTS):
            author = created_users[idx % len(created_users)]
            post, created = Post.objects.get_or_create(
                title=title,
                defaults={'content': content, 'author': author},
            )
            if created:
                posts_created += 1
                for _ in range(random.randint(1, 3)):
                    commenter = random.choice(created_users)
                    Comment.objects.create(
                        post=post,
                        author_name=commenter.username,
                        content=random.choice(SEED_COMMENTS),
                    )

            if not skip_ai and sync_post_ai_data(post):
                post.save()
                ai_synced += 1

        self.stdout.write(
            self.style.SUCCESS(
                f'Created {posts_created} new posts (AI synced: {ai_synced}).'
            )
        )
