import json
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from django.core.cache import cache
from django.test import TestCase, override_settings
from django.urls import reverse
from django.contrib.auth.models import User

from .models import Post, Comment
from .services.ai_service import (
    ask_devblog,
    compute_content_hash,
    find_related_posts,
    sync_post_ai_data,
)


class BlogTests(TestCase):

    def setUp(self):
        cache.clear()
        self.user = User.objects.create_user(username='testuser', password='password123')
        self.post = Post.objects.create(
            title='Test Post Title',
            content='This is a test content for the blog post.',
            author=self.user,
        )

    def test_post_list_view(self):
        """Test that the home feed loads successfully and displays posts"""
        response = self.client.get(reverse('post_list'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Test Post Title')
        self.assertTemplateUsed(response, 'blog/post_list.html')

    def test_health_check_endpoint(self):
        """Test that /health/ returns 200 ok with zero database queries"""
        with self.assertNumQueries(0):
            response = self.client.get(reverse('health_check'))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.content, b'ok')

    def test_post_list_keyword_and_tag_filter(self):
        """Test that post_list filters by ?q= keyword and ?tag= tag"""
        Post.objects.create(
            title='Redis Guide',
            content='Caching guide content.',
            author=self.user,
            tags=['redis', 'caching'],
        )
        resp_q = self.client.get(reverse('post_list'), {'q': 'Redis'})
        self.assertContains(resp_q, 'Redis Guide')
        self.assertNotContains(resp_q, 'Test Post Title')

        resp_tag = self.client.get(reverse('post_list'), {'tag': 'caching'})
        self.assertContains(resp_tag, 'Redis Guide')
        self.assertNotContains(resp_tag, 'Test Post Title')

    def test_post_detail_view(self):
        """Test that individual post detail pages render correctly with post_detail.html"""
        response = self.client.get(reverse('post_detail', args=[self.post.pk]))
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, 'blog/post_detail.html')
        self.assertContains(response, 'This is a test content')

    def test_post_detail_comment_submission(self):
        """Test that submitting a comment on post_detail saves the comment"""
        response = self.client.post(
            reverse('post_detail', args=[self.post.pk]),
            {'author_name': 'Alice', 'content': 'Great post!'},
        )
        self.assertRedirects(response, reverse('post_detail', args=[self.post.pk]))
        self.assertEqual(Comment.objects.filter(post=self.post, author_name='Alice').count(), 1)

    def test_post_create_requires_login(self):
        """Test that creating a post requires authentication"""
        response = self.client.get(reverse('post_create'))
        self.assertRedirects(response, '/login/?next=/post/new/')

    def test_profile_access_unauthorized(self):
        """Test that unauthenticated users are redirected away from the profile page"""
        response = self.client.get(reverse('profile'))
        self.assertNotEqual(response.status_code, 200)
        self.assertRedirects(response, '/login/?next=/profile/')

    def test_profile_access_authorized(self):
        """Test that authenticated users can access their profile page"""
        self.client.login(username='testuser', password='password123')
        response = self.client.get(reverse('profile'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'testuser')


class GeminiAIServiceTests(TestCase):

    def setUp(self):
        cache.clear()
        self.user = User.objects.create_user(username='aiuser', password='password123')

    def _make_mock_client(self, metadata_json, embedding_values, answer_text='Grounded answer.'):
        client = MagicMock()
        client.models.generate_content.side_effect = [
            SimpleNamespace(text=json.dumps(metadata_json)),
            SimpleNamespace(text=answer_text),
        ]
        client.models.embed_content.return_value = SimpleNamespace(
            embeddings=[SimpleNamespace(values=embedding_values)]
        )
        return client

    @override_settings(GEMINI_API_KEY='fake-key')
    def test_sync_post_ai_data_and_deduplication(self):
        """AI metadata/embedding are generated once and skipped if content hash is unchanged"""
        post = Post.objects.create(
            title='Django Caching',
            content='Use LocMemCache or Redis to speed up views.',
            author=self.user,
        )
        mock_client = self._make_mock_client(
            metadata_json={'summary': 'Speed up Django with caching.', 'tags': ['django', 'caching']},
            embedding_values=[0.8, 0.2, 0.1],
        )

        changed = sync_post_ai_data(post, client=mock_client)
        self.assertTrue(changed)
        self.assertEqual(post.summary, 'Speed up Django with caching.')
        self.assertEqual(post.tags, ['django', 'caching'])
        self.assertEqual(post.embedding, [0.8, 0.2, 0.1])
        self.assertEqual(post.content_hash, compute_content_hash(post.title, post.content))

        # Second call with unchanged content should skip calling Gemini
        changed_again = sync_post_ai_data(post, client=mock_client)
        self.assertFalse(changed_again)
        self.assertEqual(mock_client.models.generate_content.call_count, 1)

    def test_find_related_posts_ranking(self):
        """Related posts are ranked by cosine similarity"""
        p1 = Post.objects.create(title='Base', content='...', author=self.user, embedding=[1.0, 0.0, 0.0])
        p2 = Post.objects.create(title='Close', content='...', author=self.user, embedding=[0.9, 0.1, 0.0])
        p3 = Post.objects.create(title='Far', content='...', author=self.user, embedding=[0.0, 1.0, 0.0])

        related = find_related_posts(p1, limit=2, min_similarity=0.3)
        self.assertEqual(related, [p2])
        self.assertNotIn(p3, related)

    @override_settings(GEMINI_API_KEY='fake-key', AI_SIMILARITY_THRESHOLD=0.5)
    def test_ask_devblog_grounded_and_threshold_fallback(self):
        """ask_devblog returns grounded sources on match and safe fallback below threshold"""
        Post.objects.create(
            title='ORM Optimization',
            content='Use select_related and prefetch_related to avoid N+1 queries.',
            author=self.user,
            embedding=[1.0, 0.0, 0.0],
        )

        # Matching query
        mock_client = MagicMock()
        mock_client.models.embed_content.return_value = SimpleNamespace(
            embeddings=[SimpleNamespace(values=[0.95, 0.05, 0.0])]
        )
        mock_client.models.generate_content.return_value = SimpleNamespace(
            text='Use select_related and prefetch_related (ORM Optimization).'
        )
        result = ask_devblog('How do I avoid N+1 queries?', client=mock_client)
        self.assertFalse(result['fallback'])
        self.assertEqual(len(result['sources']), 1)
        self.assertEqual(result['sources'][0]['title'], 'ORM Optimization')

        # Unrelated query below similarity threshold
        mock_client.models.embed_content.return_value = SimpleNamespace(
            embeddings=[SimpleNamespace(values=[0.0, 1.0, 0.0])]
        )
        no_match = ask_devblog('What is the weather on Mars?', client=mock_client)
        self.assertEqual(no_match['sources'], [])
        self.assertIn("couldn't find", no_match['answer'])

    @override_settings(AI_RATE_LIMIT_MAX_REQUESTS=2, AI_RATE_LIMIT_WINDOW_SECONDS=60)
    @patch('blog.views.ask_devblog', return_value={'answer': 'ok', 'sources': [], 'fallback': False})
    def test_ask_ai_view_rate_limit(self, _mock_ask):
        """ask_ai_view enforces per-IP rate limiting"""
        url = reverse('ask_ai')
        for _ in range(2):
            resp = self.client.post(url, data=json.dumps({'query': 'hello'}), content_type='application/json')
            self.assertEqual(resp.status_code, 200)

        blocked = self.client.post(url, data=json.dumps({'query': 'hello'}), content_type='application/json')
        self.assertEqual(blocked.status_code, 429)