from django.contrib.sitemaps.views import sitemap
from django.urls import path

from . import views
from .sitemaps import ArticleSitemap, CategorySitemap

sitemaps = {"articles": ArticleSitemap, "categories": CategorySitemap}

urlpatterns = [
    path("", views.home, name="home"),
    path("news/<slug:slug>/", views.article_detail, name="article_detail"),
    path("category/<slug:slug>/", views.category_detail, name="category_detail"),
    path("search/", views.search, name="search"),
    path("newsletter/subscribe/", views.subscribe, name="subscribe"),
    path("newsletter/unsubscribe/<str:token>/", views.unsubscribe, name="unsubscribe"),
    path("sitemap.xml", sitemap, {"sitemaps": sitemaps}, name="sitemap"),
]
