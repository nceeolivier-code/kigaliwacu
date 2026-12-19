from django.conf import settings
from django.contrib import messages
from django.core.cache import cache
from django.core.paginator import Paginator
from django.db.models import F, Q
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_GET, require_POST

from .forms import NewsletterForm
from .models import Article, Category, NewsletterSubscriber

MAX_QUERY_LENGTH = 100
VIEWED_SESSION_KEY = "viewed_articles"


def published():
    return Article.objects.published().select_related("category", "author")


def paginate(request, queryset):
    return Paginator(queryset, settings.ARTICLES_PER_PAGE).get_page(request.GET.get("page"))


@require_GET
def home(request):
    articles = published()
    featured = articles.filter(is_featured=True).first() or articles.first()
    latest = articles.exclude(pk=featured.pk)[:8] if featured else articles.none()
    popular = articles.order_by("-views", "-published_at")[:5]
    return render(request, "news/home.html", {"featured": featured, "latest": latest, "popular": popular})


@require_GET
def article_detail(request, slug):
    article = get_object_or_404(published(), slug=slug)
    # Count one read per visitor session, so refreshing doesn't inflate "Most read".
    viewed = request.session.get(VIEWED_SESSION_KEY, [])
    if article.pk not in viewed:
        Article.objects.filter(pk=article.pk).update(views=F("views") + 1)
        article.views += 1
        request.session[VIEWED_SESSION_KEY] = (viewed + [article.pk])[-200:]
    related = published().filter(category=article.category).exclude(pk=article.pk)[:4]
    return render(request, "news/article_detail.html", {"article": article, "related": related})


@require_GET
def category_detail(request, slug):
    category = get_object_or_404(Category, slug=slug)
    page_obj = paginate(request, published().filter(category=category))
    return render(request, "news/category.html", {"category": category, "page_obj": page_obj})


@require_GET
def search(request):
    query = request.GET.get("q", "").strip()[:MAX_QUERY_LENGTH]
    page_obj = None
    if query:
        results = published().filter(
            Q(title__icontains=query)
            | Q(summary__icontains=query)
            | Q(body__icontains=query)
            | Q(category__name__icontains=query)
        )
        page_obj = paginate(request, results)
    return render(request, "news/search.html", {"query": query, "page_obj": page_obj})


def _client_ip(request):
    return request.META.get("REMOTE_ADDR", "unknown")


def _safe_next(request):
    """Return to the page the visitor came from, but only if it is on this site."""
    target = request.POST.get("next") or request.META.get("HTTP_REFERER", "")
    if url_has_allowed_host_and_scheme(target, allowed_hosts={request.get_host()}, require_https=request.is_secure()):
        return target
    return reverse("home")


@require_POST
def subscribe(request):
    key = f"newsletter-rate:{_client_ip(request)}"
    attempts = cache.get(key, 0)
    if attempts >= settings.NEWSLETTER_RATE_LIMIT:
        messages.error(request, "Too many sign-up attempts. Please try again later.")
        return redirect(_safe_next(request))
    cache.set(key, attempts + 1, 60 * 60)

    form = NewsletterForm(request.POST)
    if form.is_valid():
        email = form.cleaned_data["email"]
        subscriber, created = NewsletterSubscriber.objects.get_or_create(email=email)
        if not created and not subscriber.is_active:
            subscriber.is_active = True
            subscriber.save(update_fields=["is_active"])
        # Same message whether or not the address was already subscribed, so the
        # form can't be used to find out who subscribes.
        messages.success(request, "Thank you for subscribing to our newsletter.")
    else:
        messages.error(request, "Please enter a valid email address.")
    return redirect(_safe_next(request))


def unsubscribe(request, token):
    subscriber = get_object_or_404(NewsletterSubscriber, unsubscribe_token=token)
    if request.method == "POST":
        subscriber.is_active = False
        subscriber.save(update_fields=["is_active"])
        return render(request, "news/unsubscribe.html", {"subscriber": subscriber, "done": True})
    return render(request, "news/unsubscribe.html", {"subscriber": subscriber, "done": False})


@require_GET
def robots_txt(request):
    lines = [
        "User-agent: *",
        "Disallow: /admin/",
        "Allow: /",
        f"Sitemap: {request.build_absolute_uri(reverse('sitemap'))}",
    ]
    return HttpResponse("\n".join(lines) + "\n", content_type="text/plain")

