from datetime import date, timedelta

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.test import SimpleTestCase, TestCase
from django.urls import reverse
from django.utils import timezone

from news.dashboard import build_dashboard
from news.deadlines import find_deadline
from news.models import Article, Category, NewsletterSubscriber


class FindDeadlineTests(SimpleTestCase):
    def test_formats_used_in_titles(self):
        self.assertEqual(find_deadline("Interns (Deadline: 31 December 2026)"), date(2026, 12, 31))
        self.assertEqual(find_deadline("Officer: (Deadline Dec 24, 2026)"), date(2026, 12, 24))
        self.assertEqual(find_deadline("Grant | DEADLINE: 1st Sept. 2027"), date(2027, 9, 1))

    def test_falls_back_to_summary(self):
        self.assertEqual(find_deadline("Storekeeper", "Deadline: 5 January 2027"), date(2027, 1, 5))

    def test_no_or_impossible_date(self):
        self.assertIsNone(find_deadline("Scholarship 2027", None))
        self.assertIsNone(find_deadline("Deadline: 31 February 2027"))


class ArticleFactoryMixin:
    @classmethod
    def setUpTestData(cls):
        User = get_user_model()
        cls.admin = User.objects.create_superuser("boss", password="x")
        cls.jobs = Category.objects.create(name="Jobs")
        cls.empty = Category.objects.create(name="Tenders")
        cls.today = timezone.localdate()

    def article(self, title, **kwargs):
        defaults = {
            "summary": "s", "body": "b", "category": self.jobs, "author": self.admin,
            "status": Article.Status.PUBLISHED, "published_at": timezone.now() - timedelta(minutes=1),
        }
        return Article.objects.create(title=title, **{**defaults, **kwargs})

    def titled(self, days):
        return f"Job (Deadline: {self.today + timedelta(days=days):%d %B %Y})"


class DashboardTests(ArticleFactoryMixin, TestCase):
    def test_counts_and_chart(self):
        self.article("One", views=10)
        self.article("Two", views=20)
        self.article("Draft", status=Article.Status.DRAFT, published_at=None, views=99)
        self.article("Later", published_at=timezone.now() + timedelta(days=2))
        data = build_dashboard(self.admin)["articles"]
        self.assertEqual((data["live"], data["reads"], data["average_reads"]), (2, 30, 15))
        self.assertEqual((data["drafts"], data["scheduled"]), (1, 1))
        self.assertEqual(data["daily_total"], 2)
        self.assertEqual([row["title"] for row in data["most_read"]], ["Two", "One"])
        self.assertEqual({a.title for a in data["in_progress"]}, {"Draft", "Later"})

    def test_deadlines_are_sorted_into_passed_and_closing(self):
        passed = self.article(self.titled(-1))
        due_today = self.article(self.titled(0))
        self.article(self.titled(60))
        data = build_dashboard(self.admin)["articles"]
        self.assertEqual([row["article"].pk for row in data["expired"]], [passed.pk])
        self.assertEqual([row["article"].pk for row in data["closing"]], [due_today.pk])

    def test_attention_items(self):
        older = self.article("Older", is_featured=True, published_at=timezone.now() - timedelta(days=1))
        self.article("Newer", is_featured=True)
        data = build_dashboard(self.admin)
        self.assertEqual([a.pk for a in data["articles"]["extra_featured"]], [older.pk])
        self.assertEqual([row["name"] for row in data["categories"]["empty"]], ["Tenders"])
        self.assertTrue(data["needs_attention"])

    def test_page_renders_empty_and_with_content(self):
        self.client.force_login(self.admin)
        self.assertContains(self.client.get(reverse("admin:index")), "Nothing waiting")
        self.article("<b>Bold</b>", views=3)
        NewsletterSubscriber.objects.create(email="a@example.com")
        response = self.client.get(reverse("admin:index"))
        self.assertContains(response, "&lt;b&gt;Bold&lt;/b&gt;")
        self.assertContains(response, "Newsletter subscribers")
        self.assertContains(self.client.get(reverse("admin:news_article_changelist")), "kw-status-live")

    def test_staff_see_only_what_they_are_allowed_to(self):
        self.article("Private figures")
        staff = get_user_model().objects.create_user("staff", password="x", is_staff=True)
        self.client.force_login(staff)
        response = self.client.get(reverse("admin:index"))
        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, "Private figures")
        self.assertNotContains(response, "Live stories")
        staff.user_permissions.add(Permission.objects.get(codename="view_article"))
        response = self.client.get(reverse("admin:index"))
        self.assertContains(response, "Live stories")
        self.assertNotContains(response, "Newsletter subscribers")
        self.assertNotContains(response, "Write a story")


class PublicDeadlineTests(ArticleFactoryMixin, TestCase):
    def test_days_left_label(self):
        for days, label in ((-1, "Deadline passed"), (0, "Last day today"), (1, "1 day left"), (9, "9 days left")):
            with self.subTest(days=days):
                article = self.article(self.titled(days))
                self.assertContains(self.client.get(article.get_absolute_url()), label)
                self.assertContains(self.client.get(reverse("home")), label)

    def test_no_label_without_a_deadline(self):
        article = self.article("Storekeeper")
        self.assertNotContains(self.client.get(article.get_absolute_url()), 'class="deadline')

    def test_whatsapp_link(self):
        with self.settings(WHATSAPP_GROUP_URL="https://chat.whatsapp.com/test"):
            self.assertContains(self.client.get(reverse("home")), "https://chat.whatsapp.com/test", count=2)
        with self.settings(WHATSAPP_GROUP_URL=""):
            self.assertNotContains(self.client.get(reverse("home")), "whatsapp-bar\"")
