"""JSON API for pages, plus the demo HTML page.

Reading (GET/HEAD) is open to everyone and cached with ETag/Last-Modified.
Writing (POST/PUT/PATCH/DELETE) needs the X-API-Key header, because this is a
small practice API and a shared key is the easiest kind of lock to understand.
Editing also still works in the Django admin (/admin/).
"""
import hashlib
import json
from datetime import timezone as dt_timezone
from email.utils import format_datetime, parsedate_to_datetime

from django.conf import settings
from django.db.models import Q
from django.http import (
    HttpResponse,
    HttpResponseNotAllowed,
    HttpResponseNotModified,
    JsonResponse,
)
from django.shortcuts import render
from django.views.decorators.csrf import csrf_exempt

from .models import Page
from .serializers import MAX_DEPTH, PAGE_FIELDS, serialize_page

MAX_LIMIT = 100
DEFAULT_LIMIT = 20
ALLOWED_ORDERING = {"id", "title", "created_at", "updated_at"}


class InvalidOption(Exception):
    """Raised when a query parameter is not acceptable. Becomes HTTP 400."""

    def __init__(self, code, detail):
        super().__init__(detail)
        self.code = code
        self.detail = detail


class InvalidPage(Exception):
    """Raised when the JSON body of a write request is not acceptable."""

    def __init__(self, code, detail):
        super().__init__(detail)
        self.code = code
        self.detail = detail


def error_response(code, detail, status):
    return JsonResponse({"error": code, "detail": detail}, status=status)


def parse_positive_int(name, raw, default):
    if raw is None or raw == "":
        return default
    try:
        value = int(raw)
    except ValueError:
        raise InvalidOption(
            "invalid_" + name, "%s must be a whole number, got %r." % (name, raw)
        )
    if value < 1:
        raise InvalidOption("invalid_" + name, "%s must be 1 or greater." % name)
    return value


def parse_offset(request):
    """?offset= skips that many pages. 0 is allowed, negative is not."""
    raw = request.GET.get("offset")
    if raw is None or raw == "":
        return 0
    try:
        value = int(raw)
    except ValueError:
        raise InvalidOption(
            "invalid_offset", "offset must be a whole number, got %r." % raw
        )
    if value < 0:
        raise InvalidOption("invalid_offset", "offset cannot be negative.")
    return value


def parse_depth(request):
    """?depth=0 keeps children short; 1-3 nests their full objects."""
    raw = request.GET.get("depth")
    if raw is None or raw == "":
        return 0
    try:
        value = int(raw)
    except ValueError:
        raise InvalidOption(
            "invalid_depth", "depth must be a whole number, got %r." % raw
        )
    if value < 0 or value > MAX_DEPTH:
        raise InvalidOption(
            "invalid_depth",
            "depth must be between 0 and %d, got %d." % (MAX_DEPTH, value),
        )
    return value


def parse_options(request):
    """Validate ?limit=, ?ordering= and ?fields= once, for every endpoint."""
    limit = parse_positive_int("limit", request.GET.get("limit"), DEFAULT_LIMIT)
    if limit > MAX_LIMIT:
        raise InvalidOption(
            "invalid_limit",
            "limit must be %d or less, got %d." % (MAX_LIMIT, limit),
        )

    raw_ordering = (request.GET.get("ordering") or "id").strip()
    field = raw_ordering.lstrip("-")
    if field not in ALLOWED_ORDERING:
        raise InvalidOption(
            "invalid_ordering",
            "ordering must be one of %s (optionally prefixed with '-'), got %r."
            % (", ".join(sorted(ALLOWED_ORDERING)), raw_ordering),
        )
    ordering = ("-" if raw_ordering.startswith("-") else "") + field

    raw_fields = (request.GET.get("fields") or "").strip()
    if raw_fields:
        requested = [part.strip() for part in raw_fields.split(",") if part.strip()]
        unknown = [name for name in requested if name not in PAGE_FIELDS]
        if unknown:
            raise InvalidOption(
                "invalid_fields",
                "unknown field(s): %s. Allowed: %s."
                % (", ".join(unknown), ", ".join(PAGE_FIELDS)),
            )
        fields = tuple(requested)
    else:
        fields = PAGE_FIELDS

    return limit, ordering, fields


def parse_parent(request):
    """?parent=<id> lists one page's children; ?parent=null lists top-level pages.

    Returns None when the option is absent (the default: top-level pages).
    """
    raw = (request.GET.get("parent") or "").strip()
    if not raw:
        return None
    if raw.lower() in ("null", "none", "root"):
        return "root"
    try:
        value = int(raw)
    except ValueError:
        raise InvalidOption(
            "invalid_parent",
            "parent must be a page id or 'null', got %r." % raw,
        )
    if value < 1:
        raise InvalidOption(
            "invalid_parent", "parent must be 1 or greater, got %d." % value
        )
    return value


def json_with_cache_headers(request, payload, last_modified):
    """Return JSON with ETag + Last-Modified, or 304 if the client is up to date."""
    body = json.dumps(payload, sort_keys=True).encode("utf-8")
    etag = '"%s"' % hashlib.md5(body).hexdigest()

    if_none_match = request.headers.get("If-None-Match", "")
    etags_sent = [value.strip() for value in if_none_match.split(",")]
    if etag in etags_sent or "*" in etags_sent:
        response = HttpResponseNotModified()
        _add_cache_headers(response, etag, last_modified)
        return response

    if last_modified is not None:
        raw_since = request.headers.get("If-Modified-Since")
        if raw_since:
            try:
                since = parsedate_to_datetime(raw_since)
                if since.tzinfo is None:
                    since = since.replace(tzinfo=dt_timezone.utc)
                # HTTP dates only have seconds, so drop microseconds.
                if last_modified.replace(microsecond=0) <= since:
                    response = HttpResponseNotModified()
                    _add_cache_headers(response, etag, last_modified)
                    return response
            except (TypeError, ValueError):
                pass  # a broken date header just means "send the body"

    response = HttpResponse(body, content_type="application/json")
    _add_cache_headers(response, etag, last_modified)
    response["Cache-Control"] = "public, max-age=60"
    return response


def _add_cache_headers(response, etag, last_modified):
    response["ETag"] = etag
    if last_modified is not None:
        response["Last-Modified"] = format_datetime(
            last_modified.astimezone(dt_timezone.utc), usegmt=True
        )


def _nested_prefetch(queryset, depth):
    """Ask the database for children, grandchildren, ... in one round trip."""
    lookups = ["children"]
    path = "children"
    for _ in range(depth):
        path += "__children"
        lookups.append(path)
    return queryset.prefetch_related(*lookups)


def _page_url(request, offset, limit):
    """Build an absolute URL for ?limit/&offset, keeping the other options."""
    params = request.GET.copy()
    params["limit"] = str(limit)
    params["offset"] = str(offset)
    return request.build_absolute_uri(
        request.path + "?" + params.urlencode()
    )


def demo_page(request):
    """Serve templates/demo.html so fetch() calls are same-origin (no CORS)."""
    if request.method not in ("GET", "HEAD"):
        return HttpResponseNotAllowed(["GET", "HEAD"])
    return render(request, "demo.html")


# --------------------------------------------------------------------------
# Reading
# --------------------------------------------------------------------------


@csrf_exempt
def page_list(request):
    """GET /api/pages/ -> published top-level pages, each with its children.

    POST /api/pages/ -> create a page (needs the X-API-Key header).
    """
    if request.method == "POST":
        return _create_page(request)
    if request.method not in ("GET", "HEAD"):
        return HttpResponseNotAllowed(["GET", "HEAD", "POST"])

    try:
        limit, ordering, fields = parse_options(request)
        offset = parse_offset(request)
        depth = parse_depth(request)
        parent = parse_parent(request)
    except InvalidOption as exc:
        return error_response(exc.code, exc.detail, 400)

    pages = Page.objects.filter(is_published=True)
    if parent is None or parent == "root":
        pages = pages.filter(parent__isnull=True)
    else:
        if not Page.objects.filter(pk=parent).exists():
            return error_response("not_found", "No page with id %s." % parent, 404)
        pages = pages.filter(parent_id=parent)

    # ?q= is a simple case-insensitive search over the title and the body.
    query = (request.GET.get("q") or "").strip()
    if query:
        pages = pages.filter(Q(title__icontains=query) | Q(body__icontains=query))

    pages = _nested_prefetch(pages.order_by(ordering), depth)
    total = pages.count()
    page_of_pages = list(pages[offset : offset + limit])
    results = [serialize_page(page, fields, depth) for page in page_of_pages]

    payload = {
        "count": total,
        "limit": limit,
        "offset": offset,
        "next": (
            _page_url(request, offset + limit, limit)
            if offset + limit < total
            else None
        ),
        "previous": (
            _page_url(request, max(offset - limit, 0), limit)
            if offset > 0
            else None
        ),
        "ordering": ordering,
        "depth": depth,
        "fields": list(fields),
        "parent": None if parent in (None, "root") else parent,
        "q": query or None,
        "results": results,
    }
    last_modified = _newest([page for page in page_of_pages] + _descendants(page_of_pages, depth))
    return json_with_cache_headers(request, payload, last_modified)


@csrf_exempt
def page_detail(request, page_id):
    """GET /api/pages/<id>/ -> one page and its children.

    PUT/PATCH edit it, DELETE removes it (both need the X-API-Key header).
    """
    if request.method in ("PUT", "PATCH"):
        return _update_page(request, page_id)
    if request.method == "DELETE":
        return _delete_page(request, page_id)
    if request.method not in ("GET", "HEAD"):
        return HttpResponseNotAllowed(["GET", "HEAD", "PUT", "PATCH", "DELETE"])

    try:
        _, _, fields = parse_options(request)
        depth = parse_depth(request)
    except InvalidOption as exc:
        return error_response(exc.code, exc.detail, 400)

    page = (
        _nested_prefetch(Page.objects.filter(pk=page_id), depth)
        .filter(is_published=True)
        .first()
    )
    if page is None:
        return error_response(
            "not_found",
            "No published page with id %s." % page_id,
            404,
        )

    payload = serialize_page(page, fields, depth)
    last_modified = _newest([page] + _descendants([page], depth))
    return json_with_cache_headers(request, payload, last_modified)


def _descendants(pages, depth):
    """Every child page we serialized, so Last-Modified covers them too."""
    found = []
    if depth <= 0:
        return found
    for page in pages:
        children = [child for child in page.children.all() if child.is_published]
        found.extend(children)
        found.extend(_descendants(children, depth - 1))
    return found


def _newest(pages):
    """Newest updated_at in the result set, or None when there are no pages."""
    return max((page.updated_at for page in pages), default=None)


# --------------------------------------------------------------------------
# Writing
# --------------------------------------------------------------------------


def _write_allowed(request):
    key = request.headers.get("X-API-Key", "")
    return bool(settings.API_WRITE_KEY) and key == settings.API_WRITE_KEY


def _forbidden():
    return error_response(
        "forbidden",
        "Writing needs the X-API-Key header with the write key.",
        403,
    )


def _read_json_body(request):
    try:
        raw = request.body.decode("utf-8")
    except UnicodeDecodeError:
        raise InvalidPage("invalid_json", "Request body must be UTF-8 JSON.")
    if not raw.strip():
        raise InvalidPage("invalid_json", "Request body is empty.")
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise InvalidPage("invalid_json", "Request body is not valid JSON: %s" % exc)
    if not isinstance(data, dict):
        raise InvalidPage("invalid_json", "Request body must be a JSON object.")
    return data


def _validate_page_fields(data):
    """Check each field that was sent and return only those values.

    Unknown keys are refused instead of ignored, so a typo like "titel"
    does not silently save nothing.
    """
    allowed = {"title", "body", "parent", "image_url", "is_published"}
    unknown = sorted(set(data) - allowed)
    if unknown:
        raise InvalidPage(
            "invalid_field",
            "unknown field(s): %s. Allowed: %s."
            % (", ".join(unknown), ", ".join(sorted(allowed))),
        )

    values = {}
    if "title" in data:
        title = data["title"]
        if not isinstance(title, str) or not title.strip():
            raise InvalidPage("invalid_title", "title must be a non-empty string.")
        title = title.strip()
        if len(title) > 200:
            raise InvalidPage("invalid_title", "title must be 200 characters or less.")
        values["title"] = title

    if "body" in data:
        if not isinstance(data["body"], str):
            raise InvalidPage("invalid_body", "body must be a string.")
        values["body"] = data["body"]

    if "image_url" in data:
        image_url = data["image_url"]
        if image_url is None:
            image_url = ""
        if not isinstance(image_url, str):
            raise InvalidPage("invalid_image_url", "image_url must be a string.")
        image_url = image_url.strip()
        if image_url and not image_url.startswith(("http://", "https://", "/")):
            raise InvalidPage(
                "invalid_image_url",
                "image_url must start with http://, https:// or /.",
            )
        values["image_url"] = image_url

    if "is_published" in data:
        if not isinstance(data["is_published"], bool):
            raise InvalidPage("invalid_is_published", "is_published must be true or false.")
        values["is_published"] = data["is_published"]

    if "parent" in data:
        parent = data["parent"]
        if parent is None:
            values["parent"] = None
        else:
            if isinstance(parent, bool) or not isinstance(parent, int) or parent < 1:
                raise InvalidPage(
                    "invalid_parent", "parent must be a page id or null."
                )
            parent_page = Page.objects.filter(pk=parent).first()
            if parent_page is None:
                raise InvalidPage(
                    "invalid_parent", "No page with id %s." % parent
                )
            values["parent"] = parent_page

    return values


def _write_response(page, status, request, fields=PAGE_FIELDS, depth=0):
    payload = serialize_page(page, fields, depth)
    response = JsonResponse(payload, status=status)
    response["Cache-Control"] = "no-store"  # writes are never cached
    if status == 201:
        response["Location"] = request.build_absolute_uri(
            "/api/pages/%d/" % page.id
        )
    return response


def _create_page(request):
    if not _write_allowed(request):
        return _forbidden()
    try:
        data = _read_json_body(request)
        values = _validate_page_fields(data)
        if "title" not in values:
            raise InvalidPage("invalid_title", "title is required to create a page.")
        page = Page.objects.create(**values)
    except InvalidPage as exc:
        return error_response(exc.code, exc.detail, 400)
    return _write_response(page, 201, request)


def _update_page(request, page_id):
    if not _write_allowed(request):
        return _forbidden()
    page = Page.objects.filter(pk=page_id).first()
    if page is None:
        return error_response("not_found", "No page with id %s." % page_id, 404)
    try:
        data = _read_json_body(request)
        values = _validate_page_fields(data)
        if request.method == "PUT" and "title" not in values:
            raise InvalidPage("invalid_title", "PUT needs the whole page, so title is required.")
        if values.get("parent") is not None and values["parent"].pk == page.pk:
            raise InvalidPage("invalid_parent", "A page cannot be its own parent.")
        for name, value in values.items():
            setattr(page, name, value)
        page.save()
    except InvalidPage as exc:
        return error_response(exc.code, exc.detail, 400)
    return _write_response(page, 200, request)


def _delete_page(request, page_id):
    if not _write_allowed(request):
        return _forbidden()
    page = Page.objects.filter(pk=page_id).first()
    if page is None:
        return error_response("not_found", "No page with id %s." % page_id, 404)
    page.delete()  # children go with it (on_delete=CASCADE)
    response = HttpResponse(status=204)
    response["Cache-Control"] = "no-store"
    return response
