from django.contrib import admin
from django.utils import timezone
from django.utils.html import format_html

from .models import Article, Category, NewsletterSubscriber


@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    list_display = ("name", "slug", "sort_order", "article_count")
    list_editable = ("sort_order",)
    prepopulated_fields = {"slug": ("name",)}
    search_fields = ("name",)

    @admin.display(description="Articles")
    def article_count(self, obj):
        return obj.articles.count()


@admin.action(description="Publish selected articles")
def make_published(modeladmin, request, queryset):
    count = 0
    for article in queryset.exclude(status=Article.Status.PUBLISHED):
        article.status = Article.Status.PUBLISHED
        article.save()
        count += 1
    modeladmin.message_user(request, f"{count} article(s) published.")


@admin.action(description="Move selected articles back to draft")
def make_draft(modeladmin, request, queryset):
    count = queryset.update(status=Article.Status.DRAFT)
    modeladmin.message_user(request, f"{count} article(s) moved to draft.")


@admin.register(Article)
class ArticleAdmin(admin.ModelAdmin):
    list_display = ("title", "category", "author", "visibility", "is_featured", "published_at", "views")
    list_filter = ("status", "category", "is_featured", "published_at")
    search_fields = ("title", "summary", "body")
    prepopulated_fields = {"slug": ("title",)}
    list_editable = ("is_featured",)
    list_select_related = ("category", "author")
    date_hierarchy = "published_at"
    autocomplete_fields = ("category",)
    readonly_fields = ("views", "created_at", "updated_at", "image_preview", "view_on_site_link")
    actions = (make_published, make_draft)
    fieldsets = (
        ("Story", {"fields": ("title", "slug", "summary", "body", "category", "author")}),
        ("Media", {"fields": ("image", "image_preview", "image_caption")}),
        ("Publishing", {"fields": ("status", "published_at", "is_featured", "view_on_site_link")}),
        ("Search optimisation", {"fields": ("seo_title", "seo_description"), "classes": ("collapse",)}),
        ("Statistics", {"fields": ("views", "created_at", "updated_at"), "classes": ("collapse",)}),
    )

    @admin.display(description="Status", ordering="status")
    def visibility(self, obj):
        if obj.status != Article.Status.PUBLISHED:
            label = "Draft"
        elif obj.published_at and obj.published_at > timezone.now():
            label = "Scheduled"
        else:
            label = "Live"
        return format_html('<span class="kw-status kw-status-{}">{}</span>', label.lower(), label)

    @admin.display(description="Current image")
    def image_preview(self, obj):
        if obj.image:
            return format_html('<img src="{}" style="max-width:320px;border-radius:6px">', obj.image.url)
        return "No image uploaded."

    @admin.display(description="Public page")
    def view_on_site_link(self, obj):
        if obj.pk and obj.is_live:
            return format_html('<a href="{}" target="_blank" rel="noopener">Open article ↗</a>', obj.get_absolute_url())
        return "Not public yet."

    def formfield_for_dbfield(self, db_field, request, **kwargs):
        field = super().formfield_for_dbfield(db_field, request, **kwargs)
        if db_field.name == "body" and field is not None:
            field.help_text = (
                "Separate paragraphs with a blank line. "
                "To add a link, write [link text](https://example.com). "
                "Web addresses typed on their own also become clickable."
            )
        return field

    def get_changeform_initial_data(self, request):
        initial = super().get_changeform_initial_data(request)
        initial.setdefault("author", request.user.pk)
        return initial


@admin.register(NewsletterSubscriber)
class NewsletterSubscriberAdmin(admin.ModelAdmin):
    list_display = ("email", "subscribed_at", "is_active")
    list_filter = ("is_active",)
    search_fields = ("email",)
    readonly_fields = ("subscribed_at",)
    actions = ("export_active_emails",)

    @admin.action(description="Show active email addresses (for copying into a mailing tool)")
    def export_active_emails(self, request, queryset):
        emails = ", ".join(queryset.filter(is_active=True).values_list("email", flat=True))
        self.message_user(request, emails or "No active subscribers in the selection.")
