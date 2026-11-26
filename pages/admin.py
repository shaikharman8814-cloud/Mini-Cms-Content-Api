"""Admin screens: log in at /admin/ to add, edit and publish pages.

This is the \"CMS\" part of the Mini CMS. The JSON API stays read-only.
"""
from django.contrib import admin

from .models import Page


@admin.register(Page)
class PageAdmin(admin.ModelAdmin):
    list_display = ("title", "parent", "is_published", "updated_at")
    list_filter = ("is_published",)
    search_fields = ("title", "body")
    list_select_related = ("parent",)
    # Uploading a file here fills Page.image; image_url stays for external links.
    fields = ("title", "body", "parent", "image", "image_url", "is_published")
