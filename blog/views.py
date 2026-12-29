"""
Django Views Module for Blog Application

This module contains view functions and classes for managing blog posts, user authentication,
and profile management. It implements best practices including query optimization, caching,
and permission-based access control.

Author: Blog Development Team
Last Updated: 2024
"""

import json

from django.conf import settings
from django.shortcuts import render, get_object_or_404, redirect
from django.contrib.auth.decorators import login_required
from django.contrib.auth.views import LoginView
from django.contrib import messages
from django.db.models import Count, Q
from django.core.cache import cache
from django.http import HttpResponse, JsonResponse

from .models import Post
from .forms import PostForm, CommentForm, UserRegistrationForm, UserProfileForm
from .services.ai_service import sync_post_ai_data, find_related_posts, ask_devblog


# =====================================================================
# POST LIST VIEWS
# =====================================================================

def post_list_view(request):
    query = request.GET.get('q', '').strip()
    tag = request.GET.get('tag', '').strip().lower()

    posts = (
        Post.objects
        .select_related('author')
        .prefetch_related('comments')
        .annotate(comment_count=Count('comments'))
        .order_by('-created_at')
    )

    if query:
        posts = posts.filter(
            Q(title__icontains=query)
            | Q(content__icontains=query)
            | Q(summary__icontains=query)
            | Q(author__username__icontains=query)
        )

    if tag:
        posts = [p for p in posts if tag in [str(t).lower() for t in (p.tags or [])]]

    return render(request, 'blog/post_list.html', {
        'posts': posts,
        'query': query,
        'active_tag': tag,
    })


def post_detail_view(request, pk):
    """Display a single blog post, its comments, and AI-matched related posts."""
    post = get_object_or_404(Post.objects.select_related('author'), pk=pk)
    comments = post.comments.order_by('-created_at')

    if request.method == 'POST':
        comment_form = CommentForm(request.POST)
        if comment_form.is_valid():
            comment = comment_form.save(commit=False)
            comment.post = post
            comment.save()
            messages.success(request, 'Comment posted!')
            return redirect('post_detail', pk=post.pk)
    else:
        comment_form = CommentForm()

    related_posts = find_related_posts(post, limit=3)

    return render(request, 'blog/post_detail.html', {
        'post': post,
        'comments': comments,
        'comment_form': comment_form,
        'related_posts': related_posts,
    })


# =====================================================================
# POST CREATION AND EDITING VIEWS
# =====================================================================

@login_required
def post_create_view(request):
    """Handle creation of new blog posts and generate AI metadata/embeddings."""
    if request.method == 'POST':
        form = PostForm(request.POST)
        if form.is_valid():
            new_post = form.save(commit=False)
            new_post.author = request.user
            sync_post_ai_data(new_post)
            new_post.save()
            cache.delete(f'user_{request.user.id}_post_count')
            messages.success(request, 'Article published successfully!')
            return redirect('post_list')
    else:
        form = PostForm()

    return render(request, 'blog/post_form.html', {'form': form})


@login_required
def post_edit_view(request, pk):
    """
    Handle editing of existing blog posts.
    
    Only the post author can edit their own posts. Attempts by other users are
    rejected with an error message and redirect.
    
    Workflow:
        1. GET request: Display pre-filled form with current post data
        2. POST request: Validate changes and update the post
        3. Success: Redirect to post detail with success message
        4. Permission Denied: Redirect to post_list with error message
    
    Args:
        request (HttpRequest): The HTTP request object
        pk (int): Primary key of the post to edit
        
    Returns:
        HttpResponse: Rendered form template or redirect based on result
        
    Raises:
        Http404: If the post with the given pk does not exist
    """
    # Retrieve the post or raise 404 if not found
    post = get_object_or_404(Post, pk=pk)
    
    # Verify that only the author can edit the post
    if post.author != request.user:
        messages.error(request, "You do not have permission to edit this post.")
        return redirect('post_detail', pk=post.pk)
    
    if request.method == 'POST':
        # Bind form to POST data and post instance for update
        form = PostForm(request.POST, instance=post)
        if form.is_valid():
            updated_post = form.save(commit=False)
            sync_post_ai_data(updated_post)
            updated_post.save()
            messages.success(request, 'Article updated successfully!')
            return redirect('post_detail', pk=post.pk)
    else:
        # Initialize form with current post data
        form = PostForm(instance=post)
    
    return render(request, 'blog/post_form.html', {'form': form})


# =====================================================================
# AUTHENTICATION AND REGISTRATION VIEWS
# =====================================================================

def register_view(request):
    """
    Handle user account registration.
    
    Provides a registration form for new users to create accounts.
    Password validation and user model constraints are handled by UserRegistrationForm.
    
    Workflow:
        1. GET request: Display empty registration form
        2. POST request: Validate form and create new user
        3. Success: Redirect to login page with success message
        
    Args:
        request (HttpRequest): The HTTP request object
        
    Returns:
        HttpResponse: Rendered registration template or redirect to login on success
    """
    if request.method == 'POST':
        form = UserRegistrationForm(request.POST)
        if form.is_valid():
            # Save the new user to the database
            form.save()
            messages.success(request, 'Account created successfully! You can now log in.')
            return redirect('login')
    else:
        # Initialize an empty form for GET requests
        form = UserRegistrationForm()
    
    return render(request, 'blog/register.html', {'form': form})


class CustomLoginView(LoginView):
    """
    Custom login view that extends Django's built-in LoginView.
    
    Provides a personalized welcome message upon successful authentication.
    Uses a custom template for the login form.
    
    Attributes:
        template_name (str): Path to the login template
        
    Methods:
        form_valid(form): Called when login form is valid; displays welcome message
    """
    template_name = 'blog/login.html'
    
    def form_valid(self, form):
        """
        Handle successful login by displaying a personalized welcome message.
        
        Args:
            form: The validated login form containing user credentials
            
        Returns:
            HttpResponse: Result of parent's form_valid method (typically redirect)
        """
        # Display personalized welcome message
        messages.success(self.request, f"Welcome back, {form.get_user().username}!")
        return super().form_valid(form)


# =====================================================================
# USER PROFILE VIEWS
# =====================================================================

@login_required
def profile_view(request):
    """
    Display the authenticated user's profile page with their posts.
    
    Implements caching for post count to reduce database queries. The cache
    is invalidated after 5 minutes to balance performance with data freshness.
    
    Caching Strategy:
        - Cache Key: f'user_{request.user.id}_post_count'
        - TTL: 300 seconds (5 minutes)
        - Fallback: Database query if cache miss
    
    Args:
        request (HttpRequest): The HTTP request object (must be authenticated)
        
    Returns:
        HttpResponse: Rendered profile template with user's posts and post count
        
    Note:
        This view requires authentication. Unauthenticated users are redirected
        to the login page by the @login_required decorator.
    """
    # Generate a unique cache key for this user's post count
    cache_key = f'user_{request.user.id}_post_count'
    
    # Attempt to retrieve post count from cache
    post_count = cache.get(cache_key)
    
    # If cache miss, query database and cache the result for 5 minutes (300 seconds)
    if post_count is None:
        post_count = Post.objects.filter(author=request.user).count()
        cache.set(cache_key, post_count, 300)

    # Fetch all user's posts ordered by most recent first
    user_posts = Post.objects.filter(author=request.user).order_by('-created_at')
    
    return render(request, 'blog/profile.html', {
        'user_posts': user_posts,
        'post_count': post_count
    })


@login_required
def profile_edit_view(request):
    """
    Handle editing of the authenticated user's profile information.
    
    Allows users to update their profile details such as username, email,
    and other profile-related information defined in UserProfileForm.
    
    Workflow:
        1. GET request: Display pre-filled form with current user data
        2. POST request: Validate changes and update user profile
        3. Success: Redirect to profile view with success message
    
    Args:
        request (HttpRequest): The HTTP request object (must be authenticated)
        
    Returns:
        HttpResponse: Rendered profile edit template or redirect to profile on success
        
    Note:
        This view requires authentication. Unauthenticated users are redirected
        to the login page by the @login_required decorator.
    """
    if request.method == 'POST':
        # Bind form to POST data and current user instance
        form = UserProfileForm(request.POST, instance=request.user)
        if form.is_valid():
            # Save the updated profile information
            form.save()
            messages.success(request, 'Profile updated successfully!')
            return redirect('profile')
    else:
        # Initialize form with current user data
        form = UserProfileForm(instance=request.user)
    
    return render(request, 'blog/profile_edit.html', {'form': form})


# =====================================================================
# AI / RAG SEARCH VIEW
# =====================================================================

def _get_client_ip(request) -> str:
    """Extract client IP address for per-IP rate limiting."""
    forwarded = request.META.get('HTTP_X_FORWARDED_FOR', '')
    if forwarded:
        return forwarded.split(',')[0].strip()
    return request.META.get('REMOTE_ADDR', 'unknown')


def ask_ai_view(request):
    """Handle 'Ask DevBlog' RAG queries with rate limiting and JSON responses."""
    if request.method != 'POST':
        return JsonResponse({'error': 'Method not allowed.'}, status=405)

    client_ip = _get_client_ip(request)
    rate_key = f'ai_rate_limit:{client_ip}'
    max_requests = getattr(settings, 'AI_RATE_LIMIT_MAX_REQUESTS', 10)
    window = getattr(settings, 'AI_RATE_LIMIT_WINDOW_SECONDS', 60)

    current_count = cache.get(rate_key, 0)
    if current_count >= max_requests:
        return JsonResponse(
            {'error': 'Too many AI requests. Please wait a minute and try again.'},
            status=429,
        )
    cache.set(rate_key, current_count + 1, window)

    query = ''
    if request.content_type and 'application/json' in request.content_type:
        try:
            payload = json.loads(request.body.decode('utf-8'))
            query = str(payload.get('query', '')).strip()
        except (ValueError, UnicodeDecodeError):
            return JsonResponse({'error': 'Invalid JSON payload.'}, status=400)
    else:
        query = request.POST.get('query', '').strip()

    if not query:
        return JsonResponse({'error': 'Please enter a question.'}, status=400)

    result = ask_devblog(query)
    return JsonResponse(result)


def health_check_view(request):
    """Lightweight keep-alive endpoint with zero database or AI calls."""
    return HttpResponse('ok', content_type='text/plain')