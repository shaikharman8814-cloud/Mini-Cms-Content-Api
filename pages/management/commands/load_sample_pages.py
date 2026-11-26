"""Sample content: run `python manage.py load_sample_pages`.

Safe to run twice: pages are matched by title and updated instead of duplicated.
"""
from django.core.management.base import BaseCommand

from pages.models import Page

SAMPLE_PAGES = [
    {
        "title": "Home",
        "body": "Welcome to the Mini CMS demo site.",
        "image_url": "https://picsum.photos/seed/home/640/240",
        "children": [],
    },
    {
        "title": "About Us",
        "body": "We are a small team that builds simple websites.",
        "image_url": "https://picsum.photos/seed/about/640/240",
        "children": [
            {
                "title": "Our Team",
                "body": "Meet Ana (design), Ben (backend) and Cara (content).",
                "image_url": "https://picsum.photos/seed/team/640/240",
            },
            {
                "title": "Careers",
                "body": "We are hiring a junior developer. Send us a message!",
                "image_url": "",
            },
        ],
    },
    {
        "title": "Contact",
        "body": "Email hello@example.com or call +1 555 0100.",
        "image_url": "",
        "children": [],
    },
    {
        "title": "Draft: New Project",
        "body": "This page is unpublished, so the API hides it.",
        "image_url": "",
        "is_published": False,
        "children": [],
    },
]


class Command(BaseCommand):
    help = "Load sample pages (About Us, Our Team, Careers, ...) into SQLite."

    def handle(self, *args, **options):
        for entry in SAMPLE_PAGES:
            parent = Page.objects.update_or_create(
                title=entry["title"],
                defaults={
                    "body": entry["body"],
                    "image_url": entry["image_url"],
                    "is_published": entry.get("is_published", True),
                    "parent": None,
                },
            )[0]
            for child in entry["children"]:
                Page.objects.update_or_create(
                    title=child["title"],
                    defaults={
                        "body": child["body"],
                        "image_url": child["image_url"],
                        "is_published": child.get("is_published", True),
                        "parent": parent,
                    },
                )
            self.stdout.write("loaded: %s" % entry["title"])

        self.stdout.write(self.style.SUCCESS("Sample pages are ready."))
