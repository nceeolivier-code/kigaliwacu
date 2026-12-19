from django.conf import settings

from .models import Category


def site(request):
    return {
        "nav_categories": Category.objects.all(),
        "SITE_NAME": settings.SITE_NAME,
        "SITE_URL": settings.SITE_URL,
    }
