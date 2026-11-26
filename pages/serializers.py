"""Turn Page objects (Python) into dictionaries that become JSON.

We write this by hand instead of using a library so a first-year student can
read every line. Data flow:

    SQLite row -> Page instance -> dict (this file) -> JsonResponse -> JSON
"""

# Every field a page can expose. Used to validate ?fields=...
PAGE_FIELDS = (
    "id",
    "title",
    "body",
    "parent",
    "image_url",
    "is_published",
    "created_at",
    "updated_at",
)

# How many levels of `children` we are allowed to expand with ?depth=.
MAX_DEPTH = 3


def page_image_url(page):
    """The uploaded file's URL if there is one, otherwise the external link."""
    if page.image:
        try:
            return page.image.url
        except ValueError:  # a file was named but does not exist
            pass
    return page.image_url


def serialize_page(page, fields=PAGE_FIELDS, depth=0):
    """Return one page as a dict, plus a list of its child pages.

    depth=0 (the default) lists children as {id, title} only.
    depth=1 gives each child the full page dict, and so on up to MAX_DEPTH.
    Recursion stops at depth 0, so a page tree can never loop forever.
    """
    data = {
        "id": page.id,
        "title": page.title,
        "body": page.body,
        "parent": page.parent_id,  # plain id, not a nested object (keeps it small)
        "image_url": page_image_url(page),
        "is_published": page.is_published,
        "created_at": page.created_at.isoformat(),
        "updated_at": page.updated_at.isoformat(),
    }

    # Keep only the fields the caller asked for, in the order defined above.
    result = {name: data[name] for name in PAGE_FIELDS if name in fields}

    # Children are always attached. With depth=0 they stay short (id + title)
    # so a deep page tree cannot produce an enormous response.
    children = [child for child in page.children.all() if child.is_published]
    if depth > 0:
        result["children"] = [
            serialize_page(child, fields, depth - 1) for child in children
        ]
    else:
        result["children"] = [
            {"id": child.id, "title": child.title} for child in children
        ]
    return result
