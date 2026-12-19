"""Fill an empty development database with clearly-labelled sample stories.

    python manage.py seed_demo

Never run this on a live site: the articles are placeholders, not real news.
"""
from datetime import timedelta

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from news.models import Article, Category

CATEGORIES = [
    ("Rwanda", "News from across the country."),
    ("Africa", "Stories from around the continent."),
    ("Business", "Markets, companies and the economy."),
    ("Technology", "Innovation, start-ups and digital life."),
    ("Sport", "Football, cycling, basketball and more."),
]

PARAGRAPH = (
    "This is a sample article created by the seed_demo command so you can see how the "
    "newsroom looks with content. Replace it with real reporting from the editorial "
    "dashboard before you publish the site."
)

STORIES = [
    ("Rwanda", "Sample: Kigali opens a new community library", True),
    ("Business", "Sample: Small businesses share their plans for the year", False),
    ("Technology", "Sample: Students build an app for local farmers", False),
    ("Sport", "Sample: Cycling fans gather for the national race", False),
    ("Africa", "Sample: Regional leaders meet to discuss trade", False),
    ("Rwanda", "Sample: Volunteers plant trees along the river", False),
    ("Technology", "Sample: What a faster internet connection means for schools", False),
    ("Business", "Sample: Coffee growers prepare for the harvest", False),
    ("Sport", "Sample: Young basketball players train for the league", False),
]


class Command(BaseCommand):
    help = "Create sample categories and placeholder articles for local development."

    def add_arguments(self, parser):
        parser.add_argument("--force", action="store_true", help="Run even when DEBUG is off.")

    def handle(self, *args, force=False, **options):
        if not settings.DEBUG and not force:
            raise CommandError("seed_demo is for development. Use --force if you really mean it.")
        if Article.objects.exists():
            self.stdout.write("Articles already exist; nothing was added.")
            return

        author, created = get_user_model().objects.get_or_create(
            username="demo-editor", defaults={"first_name": "Demo", "last_name": "Editor"}
        )
        if created:
            author.set_unusable_password()
            author.save()

        categories = {}
        for order, (name, description) in enumerate(CATEGORIES):
            categories[name], _ = Category.objects.get_or_create(
                name=name, defaults={"description": description, "sort_order": order}
            )

        now = timezone.now()
        for hours, (category, title, featured) in enumerate(STORIES):
            Article.objects.create(
                title=title,
                summary="A placeholder story that shows how articles appear on the site.",
                body="\n\n".join([PARAGRAPH] * 4),
                category=categories[category],
                author=author,
                status=Article.Status.PUBLISHED,
                is_featured=featured,
                published_at=now - timedelta(hours=hours * 5 + 1),
            )
        self.stdout.write(self.style.SUCCESS(f"Added {len(CATEGORIES)} categories and {len(STORIES)} sample articles."))
