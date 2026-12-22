from django import template

from news.dashboard import build_dashboard

register = template.Library()


@register.simple_tag(takes_context=True)
def editorial_dashboard(context):
    return build_dashboard(context["request"].user)
