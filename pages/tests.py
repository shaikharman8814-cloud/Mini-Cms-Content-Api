"""Tests for the page API. Run with: python manage.py test"""
import json

from django.test import TestCase, override_settings

from .models import Page


class PageApiTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.about = Page.objects.create(
            title="About Us", body="About body", image_url="https://picsum.photos/seed/a/640/240"
        )
        cls.team = Page.objects.create(title="Our Team", parent=cls.about)
        cls.careers = Page.objects.create(title="Careers", parent=cls.about)
        cls.home = Page.objects.create(title="Home", body="Home body")
        cls.draft = Page.objects.create(
            title="Draft", parent=cls.about, is_published=False
        )

    def test_list_returns_published_roots_with_children(self):
        response = self.client.get("/api/pages/")
        self.assertEqual(response.status_code, 200)
        payload = response.json()
        titles = [page["title"] for page in payload["results"]]
        self.assertEqual(titles, ["About Us", "Home"])  # ordered by id
        about = payload["results"][0]
        self.assertEqual(
            [child["title"] for child in about["children"]],
            ["Our Team", "Careers"],  # the draft child is hidden
        )

    def test_detail_returns_page_and_children(self):
        response = self.client.get("/api/pages/%d/" % self.about.id)
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data["title"], "About Us")
        self.assertEqual(data["parent"], None)
        self.assertEqual(len(data["children"]), 2)

    def test_detail_missing_page_is_404_json(self):
        response = self.client.get("/api/pages/99999/")
        self.assertEqual(response.status_code, 404)
        self.assertEqual(response.json()["error"], "not_found")

    def test_unpublished_detail_is_404(self):
        response = self.client.get("/api/pages/%d/" % self.draft.id)
        self.assertEqual(response.status_code, 404)

    def test_limit_is_applied(self):
        response = self.client.get("/api/pages/", {"limit": "1"})
        self.assertEqual(len(response.json()["results"]), 1)

    def test_ordering_by_title_descending(self):
        response = self.client.get("/api/pages/", {"ordering": "-title"})
        titles = [page["title"] for page in response.json()["results"]]
        self.assertEqual(titles, ["Home", "About Us"])

    def test_fields_selects_returned_keys(self):
        response = self.client.get("/api/pages/", {"fields": "id,title"})
        first = response.json()["results"][0]
        self.assertEqual(set(first), {"id", "title", "children"})

    def test_invalid_limit_returns_400(self):
        for value in ("abc", "0", "500"):
            response = self.client.get("/api/pages/", {"limit": value})
            self.assertEqual(response.status_code, 400, value)
            self.assertEqual(response.json()["error"], "invalid_limit")

    def test_invalid_ordering_returns_400(self):
        response = self.client.get("/api/pages/", {"ordering": "body"})
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()["error"], "invalid_ordering")

    def test_invalid_fields_returns_400(self):
        response = self.client.get("/api/pages/", {"fields": "title,secret"})
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()["error"], "invalid_fields")

    def test_post_without_write_key_is_rejected(self):
        response = self.client.post(
            "/api/pages/", data="{}", content_type="application/json"
        )
        self.assertEqual(response.status_code, 403)
        self.assertEqual(response.json()["error"], "forbidden")

    def test_unsupported_method_is_rejected(self):
        response = self.client.generic("OPTIONS", "/api/pages/")
        self.assertEqual(response.status_code, 405)
        self.assertIn("POST", response["Allow"])

    def test_head_is_allowed(self):
        response = self.client.head("/api/pages/")
        self.assertEqual(response.status_code, 200)
        self.assertIn("ETag", response.headers)

    def test_etag_and_last_modified_headers(self):
        first = self.client.get("/api/pages/")
        self.assertIn("ETag", first.headers)
        self.assertIn("Last-Modified", first.headers)

        again = self.client.get("/api/pages/", HTTP_IF_NONE_MATCH=first["ETag"])
        self.assertEqual(again.status_code, 304)
        self.assertEqual(again.content, b"")

        by_date = self.client.get(
            "/api/pages/", HTTP_IF_MODIFIED_SINCE=first["Last-Modified"]
        )
        self.assertEqual(by_date.status_code, 304)

    def test_etag_changes_when_content_changes(self):
        first = self.client.get("/api/pages/")
        self.about.body = "New body"
        self.about.save()
        second = self.client.get("/api/pages/")
        self.assertNotEqual(first["ETag"], second["ETag"])

    def test_offset_and_next_previous_links(self):
        first = self.client.get("/api/pages/", {"limit": "1"}).json()
        self.assertEqual(first["count"], 2)  # About Us, Home
        self.assertEqual(first["offset"], 0)
        self.assertIsNone(first["previous"])
        self.assertIn("offset=1", first["next"])

        second = self.client.get("/api/pages/", {"limit": "1", "offset": "1"}).json()
        self.assertEqual(len(second["results"]), 1)
        self.assertIsNone(second["next"])
        self.assertIn("offset=0", second["previous"])

    def test_invalid_offset_returns_400(self):
        for value in ("-1", "abc"):
            response = self.client.get("/api/pages/", {"offset": value})
            self.assertEqual(response.status_code, 400, value)
            self.assertEqual(response.json()["error"], "invalid_offset")

    def test_depth_expands_children_into_full_objects(self):
        Page.objects.create(title="Backend Team", parent=self.team)

        short = self.client.get("/api/pages/%d/" % self.about.id).json()
        self.assertEqual(set(short["children"][0]), {"id", "title"})

        deep = self.client.get(
            "/api/pages/%d/" % self.about.id, {"depth": "1"}
        ).json()
        team = [child for child in deep["children"] if child["title"] == "Our Team"][0]
        self.assertIn("body", team)
        self.assertEqual([child["title"] for child in team["children"]], ["Backend Team"])

    def test_invalid_depth_returns_400(self):
        for value in ("-1", "abc", "9"):
            response = self.client.get("/api/pages/", {"depth": value})
            self.assertEqual(response.status_code, 400, value)
            self.assertEqual(response.json()["error"], "invalid_depth")

    def test_image_url_uses_the_uploaded_file_when_there_is_one(self):
        self.about.image = "pages/about.png"
        self.about.save()
        data = self.client.get("/api/pages/%d/" % self.about.id).json()
        self.assertEqual(data["image_url"], "/media/pages/about.png")

    def test_demo_page_is_served(self):
        response = self.client.get("/")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "/api/pages/")

    def test_parent_filter_returns_that_pages_children(self):
        response = self.client.get("/api/pages/", {"parent": str(self.about.id)})
        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertEqual(payload["parent"], self.about.id)
        titles = [page["title"] for page in payload["results"]]
        self.assertEqual(titles, ["Our Team", "Careers"])  # draft child hidden

    def test_parent_null_is_the_same_as_no_option(self):
        response = self.client.get("/api/pages/", {"parent": "null"})
        titles = [page["title"] for page in response.json()["results"]]
        self.assertEqual(titles, ["About Us", "Home"])

    def test_parent_unknown_is_404_json(self):
        response = self.client.get("/api/pages/", {"parent": "99999"})
        self.assertEqual(response.status_code, 404)
        self.assertEqual(response.json()["error"], "not_found")

    def test_invalid_parent_returns_400(self):
        response = self.client.get("/api/pages/", {"parent": "abc"})
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()["error"], "invalid_parent")

    def test_search_matches_title_and_body(self):
        by_title = self.client.get("/api/pages/", {"q": "home"})
        self.assertEqual(
            [page["title"] for page in by_title.json()["results"]], ["Home"]
        )

        by_body = self.client.get("/api/pages/", {"q": "About body"})
        self.assertEqual(
            [page["title"] for page in by_body.json()["results"]], ["About Us"]
        )

        no_match = self.client.get("/api/pages/", {"q": "no-such-word"})
        self.assertEqual(no_match.json()["count"], 0)

    def test_search_combines_with_parent_filter(self):
        response = self.client.get(
            "/api/pages/", {"parent": str(self.about.id), "q": "careers"}
        )
        self.assertEqual(
            [page["title"] for page in response.json()["results"]], ["Careers"]
        )

    def test_admin_requires_login(self):
        response = self.client.get("/admin/")
        self.assertEqual(response.status_code, 302)
        self.assertIn("/admin/login/", response["Location"])

    def test_admin_login_page_is_served(self):
        response = self.client.get("/admin/login/")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "csrfmiddlewaretoken")


@override_settings(API_WRITE_KEY="test-key")
class PageWriteApiTests(TestCase):
    """POST / PUT / PATCH / DELETE, all behind the X-API-Key header."""

    @classmethod
    def setUpTestData(cls):
        cls.about = Page.objects.create(title="About Us", body="About body")
        cls.team = Page.objects.create(title="Our Team", parent=cls.about)

    def send(self, method, url, payload=None, with_key=True):
        headers = {"HTTP_X_API_KEY": "test-key"} if with_key else {}
        return getattr(self.client, method)(
            url,
            data=json.dumps(payload or {}),
            content_type="application/json",
            **headers,
        )

    def test_create_returns_201_and_saves_the_page(self):
        response = self.send(
            "post", "/api/pages/", {"title": "Press", "body": "News", "parent": self.about.id}
        )
        self.assertEqual(response.status_code, 201)
        self.assertIn("/api/pages/", response["Location"])
        self.assertEqual(response.json()["parent"], self.about.id)
        self.assertTrue(Page.objects.filter(title="Press").exists())
        self.assertEqual(response["Cache-Control"], "no-store")

    def test_create_without_title_is_400(self):
        response = self.send("post", "/api/pages/", {"body": "no title"})
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()["error"], "invalid_title")

    def test_create_with_broken_json_is_400(self):
        response = self.client.post(
            "/api/pages/",
            data="{not json",
            content_type="application/json",
            HTTP_X_API_KEY="test-key",
        )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()["error"], "invalid_json")

    def test_unknown_field_is_400(self):
        response = self.send("post", "/api/pages/", {"title": "X", "titel": "typo"})
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()["error"], "invalid_field")

    def test_unknown_parent_is_400(self):
        response = self.send("post", "/api/pages/", {"title": "X", "parent": 99999})
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()["error"], "invalid_parent")

    def test_patch_changes_only_the_given_field(self):
        response = self.send(
            "patch", "/api/pages/%d/" % self.about.id, {"body": "New body"}
        )
        self.assertEqual(response.status_code, 200)
        self.about.refresh_from_db()
        self.assertEqual(self.about.body, "New body")
        self.assertEqual(self.about.title, "About Us")

    def test_put_needs_a_title(self):
        url = "/api/pages/%d/" % self.about.id
        self.assertEqual(self.send("put", url, {"body": "only body"}).status_code, 400)
        self.assertEqual(
            self.send("put", url, {"title": "Renamed"}).status_code, 200
        )
        self.about.refresh_from_db()
        self.assertEqual(self.about.title, "Renamed")

    def test_page_cannot_be_its_own_parent(self):
        response = self.send(
            "patch", "/api/pages/%d/" % self.about.id, {"parent": self.about.id}
        )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()["error"], "invalid_parent")

    def test_delete_removes_the_page_and_its_children(self):
        response = self.send("delete", "/api/pages/%d/" % self.about.id)
        self.assertEqual(response.status_code, 204)
        self.assertFalse(Page.objects.filter(pk=self.about.id).exists())
        self.assertFalse(Page.objects.filter(pk=self.team.id).exists())

    def test_delete_missing_page_is_404(self):
        response = self.send("delete", "/api/pages/99999/")
        self.assertEqual(response.status_code, 404)

    def test_editing_a_draft_is_allowed(self):
        draft = Page.objects.create(title="Draft", is_published=False)
        response = self.send(
            "patch", "/api/pages/%d/" % draft.id, {"is_published": True}
        )
        self.assertEqual(response.status_code, 200)
        draft.refresh_from_db()
        self.assertTrue(draft.is_published)
