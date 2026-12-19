import shutil
import tempfile
from datetime import timedelta
from io import BytesIO, StringIO

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from PIL import Image

from news.models import Article, Category, NewsletterSubscriber

User = get_user_model()


def make_article(category, author, **kwargs):
    defaults = {
        "title": "A sample headline",
        "summary": "A useful summary for readers.",
        "body": "This is the full article body.",
        "status": Article.Status.PUBLISHED,
    }
    defaults.update(kwargs)
    return Article.objects.create(category=category, author=author, **defaults)


class NewsTestCase(TestCase):
    def setUp(self):
        cache.clear()
        self.user = User.objects.create_user(username="editor", password="StrongPass123!", first_name="Aline", last_name="Uwase")
        self.category = Category.objects.create(name="Rwanda")
        self.article = make_article(self.category, self.user)


class ModelTests(NewsTestCase):
    def test_slugs_are_unique(self):
        second = make_article(self.category, self.user)
        self.assertEqual(self.article.slug, "a-sample-headline")
        self.assertEqual(second.slug, "a-sample-headline-2")

    def test_publishing_sets_published_at(self):
        draft = make_article(self.category, self.user, title="Draft", status=Article.Status.DRAFT)
        self.assertIsNone(draft.published_at)
        draft.status = Article.Status.PUBLISHED
        draft.save()
        self.assertIsNotNone(draft.published_at)

    def test_published_queryset_hides_drafts_and_scheduled(self):
        make_article(self.category, self.user, title="Draft", status=Article.Status.DRAFT)
        make_article(self.category, self.user, title="Later", published_at=timezone.now() + timedelta(days=1))
        self.assertEqual(list(Article.objects.published()), [self.article])

    def test_reading_time_and_author_name(self):
        self.article.body = "word " * 1000
        self.assertEqual(self.article.reading_minutes, 5)
        self.assertEqual(self.article.author_name, "Aline Uwase")

    def test_subscriber_email_is_normalised_and_gets_token(self):
        sub = NewsletterSubscriber.objects.create(email="  Reader@Example.COM ")
        self.assertEqual(sub.email, "reader@example.com")
        self.assertGreater(len(sub.unsubscribe_token), 20)


class PublicPageTests(NewsTestCase):
    def test_homepage_loads(self):
        response = self.client.get(reverse("home"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "A sample headline")

    def test_homepage_without_articles(self):
        Article.objects.all().delete()
        response = self.client.get(reverse("home"))
        self.assertContains(response, "Your newsroom starts here")

    def test_featured_article_is_top_story(self):
        featured = make_article(self.category, self.user, title="Big story", is_featured=True, published_at=timezone.now() - timedelta(days=2))
        response = self.client.get(reverse("home"))
        self.assertEqual(response.context["featured"], featured)
        self.assertNotIn(featured, list(response.context["latest"]))

    def test_article_detail_loads(self):
        response = self.client.get(self.article.get_absolute_url())
        self.assertContains(response, "A sample headline")
        self.assertContains(response, "Aline Uwase")

    def test_view_counted_once_per_visitor(self):
        url = self.article.get_absolute_url()
        self.client.get(url)
        self.client.get(url)
        self.article.refresh_from_db()
        self.assertEqual(self.article.views, 1)

    def test_draft_is_not_public(self):
        draft = make_article(self.category, self.user, title="Private draft", status=Article.Status.DRAFT)
        self.assertEqual(self.client.get(draft.get_absolute_url()).status_code, 404)

    def test_scheduled_article_is_not_public_yet(self):
        later = make_article(self.category, self.user, title="Embargoed", published_at=timezone.now() + timedelta(hours=3))
        self.assertEqual(self.client.get(later.get_absolute_url()).status_code, 404)
        self.assertNotContains(self.client.get(reverse("home")), "Embargoed")

    def test_unknown_page_uses_custom_404(self):
        response = self.client.get("/news/does-not-exist/")
        self.assertEqual(response.status_code, 404)
        self.assertContains(response, "couldn't find that page", status_code=404)

    def test_category_page_and_pagination(self):
        for i in range(13):
            make_article(self.category, self.user, title=f"Story {i}")
        response = self.client.get(self.category.get_absolute_url())
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.context["page_obj"]), 12)
        page2 = self.client.get(self.category.get_absolute_url(), {"page": 2})
        self.assertEqual(len(page2.context["page_obj"]), 2)
        # A nonsense page number falls back to a valid page instead of crashing.
        self.assertEqual(self.client.get(self.category.get_absolute_url(), {"page": "abc"}).status_code, 200)

    def test_category_only_shows_its_articles(self):
        other = Category.objects.create(name="Sport")
        make_article(other, self.user, title="Football final")
        response = self.client.get(self.category.get_absolute_url())
        self.assertNotContains(response, "Football final")

    def test_post_to_page_is_rejected(self):
        self.assertEqual(self.client.post(reverse("home")).status_code, 405)


class SearchTests(NewsTestCase):
    def test_search_finds_article(self):
        response = self.client.get(reverse("search"), {"q": "sample"})
        self.assertContains(response, "A sample headline")
        self.assertContains(response, "1 story found")

    def test_search_does_not_return_drafts(self):
        make_article(self.category, self.user, title="Secret sample draft", status=Article.Status.DRAFT)
        response = self.client.get(reverse("search"), {"q": "secret"})
        self.assertNotContains(response, "Secret sample draft")

    def test_empty_search(self):
        response = self.client.get(reverse("search"))
        self.assertContains(response, "Enter a keyword")
        self.assertIsNone(response.context["page_obj"])

    def test_search_escapes_html(self):
        response = self.client.get(reverse("search"), {"q": "<script>alert(1)</script>"})
        self.assertNotContains(response, "<script>alert(1)</script>")
        self.assertContains(response, "&lt;script&gt;")

    def test_long_query_is_trimmed(self):
        response = self.client.get(reverse("search"), {"q": "x" * 500})
        self.assertEqual(len(response.context["query"]), 100)


class NewsletterTests(NewsTestCase):
    def test_subscribe(self):
        response = self.client.post(reverse("subscribe"), {"email": "Reader@Example.com", "next": "/"})
        self.assertRedirects(response, "/", fetch_redirect_response=False)
        self.assertTrue(NewsletterSubscriber.objects.filter(email="reader@example.com", is_active=True).exists())

    def test_subscribing_twice_gives_same_message(self):
        self.client.post(reverse("subscribe"), {"email": "reader@example.com"})
        response = self.client.post(reverse("subscribe"), {"email": "reader@example.com"}, follow=True)
        self.assertContains(response, "Thank you for subscribing")
        self.assertEqual(NewsletterSubscriber.objects.count(), 1)

    def test_resubscribe_reactivates(self):
        sub = NewsletterSubscriber.objects.create(email="reader@example.com", is_active=False)
        self.client.post(reverse("subscribe"), {"email": "reader@example.com"})
        sub.refresh_from_db()
        self.assertTrue(sub.is_active)

    def test_invalid_email(self):
        response = self.client.post(reverse("subscribe"), {"email": "not-an-email"}, follow=True)
        self.assertContains(response, "Please enter a valid email address")
        self.assertFalse(NewsletterSubscriber.objects.exists())

    def test_redirect_to_other_site_is_blocked(self):
        response = self.client.post(reverse("subscribe"), {"email": "a@example.com", "next": "https://evil.example/"})
        self.assertRedirects(response, reverse("home"), fetch_redirect_response=False)
        response = self.client.post(reverse("subscribe"), {"email": "b@example.com"}, HTTP_REFERER="https://evil.example/")
        self.assertRedirects(response, reverse("home"), fetch_redirect_response=False)

    def test_subscribe_requires_post(self):
        self.assertEqual(self.client.get(reverse("subscribe")).status_code, 405)

    @override_settings(NEWSLETTER_RATE_LIMIT=2)
    def test_rate_limit(self):
        for email in ["a@example.com", "b@example.com", "c@example.com"]:
            response = self.client.post(reverse("subscribe"), {"email": email}, follow=True)
        self.assertContains(response, "Too many sign-up attempts")
        self.assertEqual(NewsletterSubscriber.objects.count(), 2)

    def test_csrf_is_enforced(self):
        client = self.client_class(enforce_csrf_checks=True)
        self.assertEqual(client.post(reverse("subscribe"), {"email": "a@example.com"}).status_code, 403)

    def test_unsubscribe(self):
        sub = NewsletterSubscriber.objects.create(email="reader@example.com")
        url = sub.get_unsubscribe_url()
        self.assertContains(self.client.get(url), "Unsubscribe?")
        sub.refresh_from_db()
        self.assertTrue(sub.is_active)  # Opening the link alone doesn't unsubscribe.
        self.assertContains(self.client.post(url), "You're unsubscribed")
        sub.refresh_from_db()
        self.assertFalse(sub.is_active)

    def test_unsubscribe_with_wrong_token(self):
        self.assertEqual(self.client.get(reverse("unsubscribe", args=["wrong-token"])).status_code, 404)


class SeoTests(NewsTestCase):
    def test_sitemap_lists_only_public_articles(self):
        make_article(self.category, self.user, title="Hidden draft", status=Article.Status.DRAFT)
        response = self.client.get(reverse("sitemap"))
        self.assertContains(response, self.article.get_absolute_url())
        self.assertNotContains(response, "hidden-draft")

    def test_robots_txt(self):
        response = self.client.get("/robots.txt")
        self.assertEqual(response["Content-Type"], "text/plain")
        self.assertContains(response, "Sitemap: http://testserver/sitemap.xml")
        self.assertContains(response, "Disallow: /admin/")

    def test_article_meta_tags(self):
        self.article.seo_title = "Custom SEO title"
        self.article.save()
        response = self.client.get(self.article.get_absolute_url())
        self.assertContains(response, "<title>Custom SEO title | KigaliWacu</title>", html=False)
        self.assertContains(response, 'property="og:type" content="article"')


class ImageUploadTests(NewsTestCase):
    def setUp(self):
        super().setUp()
        self.media = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.media, ignore_errors=True)

    def png(self, name="photo.png"):
        buffer = BytesIO()
        Image.new("RGB", (40, 30), "red").save(buffer, "PNG")
        return SimpleUploadedFile(name, buffer.getvalue(), content_type="image/png")

    def test_valid_image_passes(self):
        with self.settings(MEDIA_ROOT=self.media):
            self.article.image = self.png()
            self.article.full_clean()

    def test_wrong_file_type_rejected(self):
        self.article.image = SimpleUploadedFile("script.svg", b"<svg></svg>", content_type="image/svg+xml")
        with self.assertRaises(ValidationError):
            self.article.full_clean()

    @override_settings(MAX_IMAGE_UPLOAD_MB=0)
    def test_oversized_image_rejected(self):
        self.article.image = self.png()
        with self.assertRaises(ValidationError) as ctx:
            self.article.full_clean()
        self.assertIn("image", ctx.exception.message_dict)


class AdminTests(NewsTestCase):
    def setUp(self):
        super().setUp()
        self.admin = User.objects.create_superuser("chief", "chief@example.com", "StrongPass123!")

    def test_admin_requires_login(self):
        response = self.client.get(reverse("admin:news_article_changelist"))
        self.assertEqual(response.status_code, 302)
        self.assertIn(reverse("admin:login"), response["Location"])

    def test_non_staff_cannot_use_admin(self):
        self.client.force_login(self.user)
        response = self.client.get(reverse("admin:news_article_changelist"))
        self.assertEqual(response.status_code, 302)

    def test_admin_pages_load(self):
        self.client.force_login(self.admin)
        for name in ["admin:news_article_changelist", "admin:news_article_add", "admin:news_category_changelist", "admin:news_newslettersubscriber_changelist"]:
            self.assertEqual(self.client.get(reverse(name)).status_code, 200, name)
        self.assertEqual(self.client.get(reverse("admin:news_article_change", args=[self.article.pk])).status_code, 200)

    def test_publish_action(self):
        draft = make_article(self.category, self.user, title="Draft", status=Article.Status.DRAFT)
        self.client.force_login(self.admin)
        self.client.post(reverse("admin:news_article_changelist"), {"action": "make_published", "_selected_action": [draft.pk]})
        draft.refresh_from_db()
        self.assertEqual(draft.status, Article.Status.PUBLISHED)
        self.assertIsNotNone(draft.published_at)

    def test_editor_link_only_for_staff(self):
        self.assertNotContains(self.client.get(reverse("home")), "Editorial dashboard")
        self.client.force_login(self.admin)
        self.assertContains(self.client.get(reverse("home")), "Editorial dashboard")


class SeedDemoTests(TestCase):
    @override_settings(DEBUG=True)
    def test_seed_demo_runs_once(self):
        call_command("seed_demo", stdout=StringIO())
        self.assertEqual(Article.objects.count(), 9)
        call_command("seed_demo", stdout=StringIO())
        self.assertEqual(Article.objects.count(), 9)
