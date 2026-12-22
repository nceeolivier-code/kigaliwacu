import secrets

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import FileExtensionValidator
from django.db import models
from django.urls import reverse
from django.utils import timezone
from django.utils.text import slugify

from .deadlines import find_deadline


def unique_slug(model, value, instance_pk=None, max_length=200, fallback="item"):
    """Slugify ``value`` and add -2, -3... until no other row uses it."""
    base = slugify(value)[:max_length].strip("-") or fallback
    candidate, n = base, 2
    while model.objects.filter(slug=candidate).exclude(pk=instance_pk).exists():
        suffix = f"-{n}"
        candidate = f"{base[: max_length - len(suffix)]}{suffix}"
        n += 1
    return candidate


def validate_image_size(image):
    limit = settings.MAX_IMAGE_UPLOAD_MB * 1024 * 1024
    if image.size > limit:
        raise ValidationError(f"Images must be {settings.MAX_IMAGE_UPLOAD_MB} MB or smaller.")


class Category(models.Model):
    name = models.CharField(max_length=80, unique=True)
    slug = models.SlugField(max_length=90, unique=True, blank=True)
    description = models.CharField(max_length=240, blank=True)
    sort_order = models.PositiveSmallIntegerField(default=0, help_text="Lower numbers appear first in the menu")

    class Meta:
        ordering = ["sort_order", "name"]
        verbose_name_plural = "categories"

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = unique_slug(Category, self.name, self.pk, max_length=90, fallback="category")
        super().save(*args, **kwargs)

    def get_absolute_url(self):
        return reverse("category_detail", args=[self.slug])

    def __str__(self):
        return self.name


class ArticleQuerySet(models.QuerySet):
    def published(self):
        """Articles readers may see: published, and not scheduled for later."""
        return self.filter(status=Article.Status.PUBLISHED, published_at__lte=timezone.now())


class Article(models.Model):
    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        PUBLISHED = "published", "Published"

    title = models.CharField(max_length=220)
    slug = models.SlugField(max_length=240, unique=True, blank=True)
    summary = models.CharField(max_length=320)
    body = models.TextField(help_text="Article text. Separate paragraphs with a blank line.")
    image = models.ImageField(
        upload_to="articles/%Y/%m/",
        blank=True,
        null=True,
        validators=[FileExtensionValidator(["jpg", "jpeg", "png", "webp"]), validate_image_size],
        help_text="JPG, PNG or WebP, up to 5 MB.",
    )
    image_caption = models.CharField(max_length=180, blank=True)
    category = models.ForeignKey(Category, on_delete=models.PROTECT, related_name="articles")
    author = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="news_articles")
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.DRAFT, db_index=True)
    is_featured = models.BooleanField(default=False, help_text="Show as the top story on the homepage")
    views = models.PositiveIntegerField(default=0, editable=False)
    seo_title = models.CharField(max_length=65, blank=True)
    seo_description = models.CharField(max_length=160, blank=True)
    created_at = models.DateTimeField(default=timezone.now, editable=False)
    updated_at = models.DateTimeField(auto_now=True)
    published_at = models.DateTimeField(
        blank=True,
        null=True,
        help_text="Leave empty to publish now. Set a future date and time to schedule the story.",
    )

    objects = ArticleQuerySet.as_manager()

    class Meta:
        ordering = ["-published_at", "-created_at"]
        indexes = [
            models.Index(fields=["status", "-published_at"]),
            models.Index(fields=["category", "-published_at"]),
        ]

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = unique_slug(Article, self.title, self.pk, max_length=240, fallback="article")
        if self.status == self.Status.PUBLISHED and not self.published_at:
            self.published_at = timezone.now()
        super().save(*args, **kwargs)

    def get_absolute_url(self):
        return reverse("article_detail", args=[self.slug])

    @property
    def is_live(self):
        return self.status == self.Status.PUBLISHED and self.published_at is not None and self.published_at <= timezone.now()

    @property
    def deadline(self):
        """The date in "Deadline: 31 December 2026" in the title or summary, or None."""
        return find_deadline(self.title, self.summary)

    @property
    def days_left(self):
        """Days until the deadline: 0 on the last day, negative once it has passed."""
        deadline = self.deadline
        return None if deadline is None else (deadline - timezone.localdate()).days

    @property
    def reading_minutes(self):
        return max(1, round(len(self.body.split()) / 200))

    @property
    def author_name(self):
        return self.author.get_full_name() or self.author.get_username()

    def __str__(self):
        return self.title


def new_unsubscribe_token():
    return secrets.token_urlsafe(24)


class NewsletterSubscriber(models.Model):
    email = models.EmailField(unique=True)
    subscribed_at = models.DateTimeField(auto_now_add=True)
    is_active = models.BooleanField(default=True)
    # Secret part of the unsubscribe link sent in every newsletter.
    unsubscribe_token = models.CharField(max_length=64, unique=True, default=new_unsubscribe_token, editable=False)

    class Meta:
        ordering = ["-subscribed_at"]

    def save(self, *args, **kwargs):
        self.email = self.email.strip().lower()
        super().save(*args, **kwargs)

    def get_unsubscribe_url(self):
        return reverse("unsubscribe", args=[self.unsubscribe_token])

    def __str__(self):
        return self.email
