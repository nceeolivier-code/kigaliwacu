"""Figures and to-do items for the editorial dashboard (the admin home page)."""
from datetime import timedelta

from django.db.models import Count, Q, Sum
from django.db.models.functions import TruncDate
from django.utils import timezone

from .models import Article, Category, NewsletterSubscriber

CHART_DAYS = 14
CLOSING_SOON_DAYS = 14


def _with_percent(rows, key):
    """Add each row's share of the largest value, for bar lengths."""
    top = max((row[key] for row in rows), default=0)
    for row in rows:
        row["percent"] = round(row[key] * 100 / top) if top else 0
    return rows


def _articles(now, today):
    live = Article.objects.published()
    totals = live.aggregate(count=Count("pk"), reads=Sum("views"))
    stories, reads = totals["count"], totals["reads"] or 0

    first_day = today - timedelta(days=CHART_DAYS - 1)
    per_day = dict(
        live.annotate(day=TruncDate("published_at"))
        .filter(day__gte=first_day)
        .order_by()
        .values_list("day")
        .annotate(total=Count("pk"))
    )
    days = [first_day + timedelta(days=n) for n in range(CHART_DAYS)]
    daily = _with_percent([{"day": day, "total": per_day.get(day, 0)} for day in days], "total")

    closing, expired = [], []
    for article in live.only("pk", "title", "summary"):
        days_left = article.days_left
        if days_left is None:
            continue
        row = {"article": article, "deadline": article.deadline, "days_left": days_left}
        if days_left < 0:
            expired.append(row)
        elif days_left <= CLOSING_SOON_DAYS:
            closing.append(row)
    closing.sort(key=lambda row: row["deadline"])
    expired.sort(key=lambda row: row["deadline"], reverse=True)

    featured = list(live.filter(is_featured=True).only("pk", "title"))
    return {
        "live": stories,
        "reads": reads,
        "average_reads": round(reads / stories) if stories else 0,
        "published_this_week": live.filter(published_at__gte=now - timedelta(days=7)).count(),
        "drafts": Article.objects.filter(status=Article.Status.DRAFT).count(),
        "scheduled": Article.objects.filter(status=Article.Status.PUBLISHED, published_at__gt=now).count(),
        "daily": daily,
        "daily_total": sum(row["total"] for row in daily),
        "most_read": _with_percent(
            list(live.filter(views__gt=0).order_by("-views", "-published_at").values("pk", "title", "views")[:5]),
            "views",
        ),
        "in_progress": Article.objects.filter(Q(status=Article.Status.DRAFT) | Q(published_at__gt=now))
        .select_related("category")
        .order_by("-updated_at")[:5],
        "closing": closing,
        "expired": expired,
        "no_image": live.filter(Q(image="") | Q(image__isnull=True)).only("pk", "title"),
        # The homepage only has room for one top story: the newest featured one.
        "extra_featured": featured[1:],
    }


def _categories(now):
    is_live = Q(articles__status=Article.Status.PUBLISHED, articles__published_at__lte=now)
    rows = list(
        Category.objects.annotate(
            stories=Count("articles", filter=is_live), reads=Sum("articles__views", filter=is_live, default=0)
        ).values("pk", "name", "stories", "reads")
    )
    used = [row for row in rows if row["stories"]]
    return {
        "used": _with_percent(sorted(used, key=lambda row: -row["reads"]), "reads"),
        "empty": [row for row in rows if not row["stories"]],
    }


def build_dashboard(user):
    """Collect only what this editor has permission to see."""
    now = timezone.now()
    data = {
        "articles": None,
        "categories": None,
        "subscribers": None,
        "can_add": user.has_perm("news.add_article"),
    }
    sees_articles = user.has_perm("news.view_article") or user.has_perm("news.change_article")
    if sees_articles:
        data["articles"] = _articles(now, timezone.localdate(now))
    if sees_articles and (user.has_perm("news.view_category") or user.has_perm("news.change_category")):
        data["categories"] = _categories(now)
    if user.has_perm("news.view_newslettersubscriber") or user.has_perm("news.change_newslettersubscriber"):
        active = NewsletterSubscriber.objects.filter(is_active=True)
        data["subscribers"] = {
            "active": active.count(),
            "new": active.filter(subscribed_at__gte=now - timedelta(days=7)).count(),
        }
    articles, categories = data["articles"], data["categories"]
    data["needs_attention"] = bool(
        articles
        and (
            articles["expired"]
            or articles["no_image"]
            or articles["extra_featured"]
            or (categories and categories["empty"])
        )
    )
    return data
