"""The single database table of the Mini CMS.

Django turns this class into SQL: one table `pages_page` with columns
id, title, body, parent_id, image_url, image, is_published, created_at, updated_at.
"""
from django.db import models


class Page(models.Model):
    title = models.CharField(max_length=200)
    body = models.TextField(blank=True)
    # A page can point at another page as its parent ("Our Team" -> "About Us").
    # null=True means "this is a top-level page".
    parent = models.ForeignKey(
        "self",
        null=True,
        blank=True,
        on_delete=models.CASCADE,  # deleting a parent deletes its children
        related_name="children",  # page.children.all() gives the child pages
    )
    # Two ways to give a page a picture:
    #   image_url -> a link to a picture hosted somewhere else (simple)
    #   image     -> a real file uploaded from the admin, saved in media/pages/
    image_url = models.URLField(blank=True)
    image = models.FileField(upload_to="pages/", blank=True)
    is_published = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["id"]

    def __str__(self):
        return self.title
