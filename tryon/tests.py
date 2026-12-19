import shutil
import tempfile
from io import BytesIO
from unittest import mock

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import SimpleTestCase, TestCase, override_settings
from django.urls import reverse
from PIL import Image

from shop.models import Product

from . import client, images, views

MEDIA = tempfile.mkdtemp(prefix="tryon-test-media-")


def picture(fmt="PNG", size=(600, 900), color=(200, 30, 30), mode="RGB", exif=None):
    buffer = BytesIO()
    image = Image.new(mode, size, color if mode == "RGB" else color + (255,))
    kwargs = {"exif": exif} if exif else {}
    image.save(buffer, fmt, **kwargs)
    return buffer.getvalue()


def upload(data=None, name="me.png", content_type="image/png"):
    return SimpleUploadedFile(name, data if data is not None else picture(), content_type=content_type)


class ImageTests(SimpleTestCase):
    def test_person_photo_becomes_a_clean_jpeg(self):
        name, data, content_type = images.person_photo(upload(picture("PNG", mode="RGBA")))
        self.assertEqual((name, content_type), ("person.jpg", "image/jpeg"))
        result = Image.open(BytesIO(data))
        self.assertEqual(result.format, "JPEG")
        self.assertEqual(result.mode, "RGB")

    def test_exif_orientation_is_applied_and_metadata_removed(self):
        exif = Image.Exif()
        exif[0x0112] = 6                                 # rotated 90 degrees
        exif[0x010F] = "SecretPhoneMaker"
        _name, data, _type = images.person_photo(upload(picture("JPEG", size=(600, 400), exif=exif.tobytes()), "me.jpg", "image/jpeg"))
        result = Image.open(BytesIO(data))
        self.assertEqual(result.size, (400, 600))        # turned upright
        self.assertNotIn(b"SecretPhoneMaker", data)
        self.assertFalse(result.getexif())

    def test_big_photo_is_shrunk(self):
        _n, data, _t = images.person_photo(upload(picture("JPEG", size=(4000, 3000)), "me.jpg"))
        self.assertLessEqual(max(Image.open(BytesIO(data)).size), images.PERSON_MAX_SIDE)

    def test_not_an_image(self):
        with self.assertRaises(images.ImageProblem) as ctx:
            images.person_photo(upload(b"<html>not a picture</html>", "me.png"))
        self.assertEqual(ctx.exception.code, "unreadable")

    def test_gif_is_refused(self):
        with self.assertRaises(images.ImageProblem) as ctx:
            images.person_photo(upload(picture("GIF"), "me.gif", "image/gif"))
        self.assertEqual(ctx.exception.code, "format")

    def test_too_small(self):
        with self.assertRaises(images.ImageProblem) as ctx:
            images.person_photo(upload(picture(size=(100, 100))))
        self.assertEqual(ctx.exception.code, "too_small")

    def test_too_many_pixels(self):
        with mock.patch.object(images, "MAX_PIXELS", 1000), self.assertRaises(images.ImageProblem) as ctx:
            images.person_photo(upload())
        self.assertEqual(ctx.exception.code, "too_big")

    def test_too_many_bytes(self):
        file = upload()
        with mock.patch.object(images, "MAX_UPLOAD_BYTES", 10), self.assertRaises(images.ImageProblem) as ctx:
            images.person_photo(file)
        self.assertEqual(ctx.exception.code, "too_big")


def fake_response(status=200, body=None):
    response = mock.Mock(status_code=status)
    if body is None:
        response.json.side_effect = ValueError
    else:
        response.json.return_value = body
    return response


@override_settings(TRYON_API_TOKEN="tol_secret", TRYON_API_BASE="https://api.example.test/v1")
class ClientTests(SimpleTestCase):
    def test_create_request_sends_token_files_and_fields(self):
        answer = {"success": True, "request_id": 128, "status": "processing", "credit_remaining": 249}
        with mock.patch("tryon.client.requests.request", return_value=fake_response(202, answer)) as call:
            result = client.create_request(("p.jpg", b"1", "image/jpeg"), [("g1.jpg", b"2", "image/jpeg"), ("g2.jpg", b"3", "image/jpeg")],
                                           garment_type="upper", description="cotton", product_id=7, product_name="Shirt", external_id="7-abc")
        self.assertEqual(result["request_id"], 128)
        args, kwargs = call.call_args
        self.assertEqual(args, ("POST", "https://api.example.test/v1/tryon"))
        self.assertEqual(kwargs["headers"]["Authorization"], "Bearer tol_secret")
        self.assertEqual([name for name, _ in kwargs["files"]], ["person_image", "garment_images[]", "garment_images[]"])
        self.assertEqual(kwargs["data"], {"garment_type": "upper", "description": "cotton", "product_id": "7",
                                          "product_name": "Shirt", "external_id": "7-abc"})

    def test_description_is_cut_to_80_characters(self):
        with mock.patch("tryon.client.requests.request", return_value=fake_response(202, {"request_id": 1})) as call:
            client.create_request(("p.jpg", b"1", "image/jpeg"), [], garment_type="full", description="x" * 200)
        self.assertEqual(len(call.call_args.kwargs["data"]["description"]), 80)

    def test_error_answer(self):
        body = {"success": False, "error": {"code": "insufficient_credit", "message": "no credit"}}
        with mock.patch("tryon.client.requests.request", return_value=fake_response(402, body)):
            with self.assertRaises(client.TryOnError) as ctx:
                client.get_request(5)
        self.assertEqual((ctx.exception.code, ctx.exception.status, ctx.exception.transient), ("insufficient_credit", 402, False))

    def test_service_down_is_transient(self):
        with mock.patch("tryon.client.requests.request", return_value=fake_response(503)):
            with self.assertRaises(client.TryOnError) as ctx:
                client.get_request(5)
        self.assertTrue(ctx.exception.transient)

    def test_network_error(self):
        with mock.patch("tryon.client.requests.request", side_effect=client.requests.ConnectionError("down")):
            with self.assertRaises(client.TryOnError) as ctx:
                client.get_request(5)
        self.assertEqual(ctx.exception.code, "network_error")
        self.assertTrue(ctx.exception.transient)

    def test_wrapped_answer_is_unwrapped(self):
        with mock.patch("tryon.client.requests.request", return_value=fake_response(200, {"success": True, "data": {"status": "done"}})):
            self.assertEqual(client.get_request(5), {"status": "done"})


@override_settings(MEDIA_ROOT=MEDIA, TRYON_API_TOKEN="tol_secret", TRYON_LOGIN_REQUIRED=False,
                   TRYON_LIMIT_PER_HOUR=5, TRYON_DAILY_CAP=100, SHOP_CACHE_SECONDS=0, SECURE_SSL_REDIRECT=False,
                   ALLOWED_HOSTS=["testserver"])
class ViewTests(TestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.addClassCleanup(shutil.rmtree, MEDIA, True)

    def setUp(self):
        cache.clear()
        self.product = Product(name="Test Shirt", price=100, fabric="Cotton")
        self.product.featured_image.save("shirt.png", SimpleUploadedFile("shirt.png", picture(size=(800, 1000)), "image/png"), save=False)
        self.product.save()
        self.start_url = reverse("tryon:start", args=[self.product.slug])

    def post(self, **extra):
        data = {"photo": upload(), "garment_type": "upper", "consent": "1"}
        data.update(extra)
        data = {k: v for k, v in data.items() if v is not None}
        return self.client.post(self.start_url, data)

    ok_answer = {"request_id": 128, "status": "processing", "credit_remaining": 249}

    def test_start_success_sends_photos_and_remembers_the_request(self):
        with mock.patch("tryon.views.client.create_request", return_value=self.ok_answer) as create:
            response = self.post()
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(response.json(), {"ok": True, "request_id": 128})
        self.assertEqual(self.client.session[views.SESSION_KEY], [128])
        person, garments = create.call_args.args
        self.assertEqual(person[0], "person.jpg")
        self.assertEqual(len(garments), 1)
        self.assertEqual(create.call_args.kwargs["garment_type"], "upper")
        self.assertEqual(create.call_args.kwargs["description"], "Cotton")
        self.assertEqual(create.call_args.kwargs["product_id"], self.product.pk)
        self.assertEqual(response["Cache-Control"], "no-store")

    def test_get_is_not_allowed(self):
        self.assertEqual(self.client.get(self.start_url).status_code, 405)

    def test_not_configured(self):
        with override_settings(TRYON_API_TOKEN=""):
            self.assertEqual(self.post().status_code, 503)

    def test_login_required(self):
        with override_settings(TRYON_LOGIN_REQUIRED=True):
            self.assertEqual(self.post().status_code, 401)
            get_user_model().objects.create_user("u", "u@example.com", "pw12345678")
            self.client.login(username="u", password="pw12345678")
            with mock.patch("tryon.views.client.create_request", return_value=self.ok_answer):
                self.assertEqual(self.post().status_code, 200)

    def test_missing_photo_consent_or_type(self):
        for extra in ({"photo": None}, {"consent": None}, {"garment_type": "hat"}):
            with mock.patch("tryon.views.client.create_request") as create:
                self.assertEqual(self.post(**extra).status_code, 400, extra)
            create.assert_not_called()

    def test_bad_photo(self):
        with mock.patch("tryon.views.client.create_request") as create:
            response = self.post(photo=upload(b"nope", "me.png"))
        self.assertEqual(response.status_code, 400)
        create.assert_not_called()

    def test_inactive_or_unknown_product(self):
        Product.objects.filter(pk=self.product.pk).update(is_active=False)
        self.assertEqual(self.post().status_code, 404)

    def test_product_without_pictures(self):
        bare = Product.objects.create(name="Bare", price=1)
        response = self.client.post(reverse("tryon:start", args=[bare.slug]), {"photo": upload(), "garment_type": "upper", "consent": "1"})
        self.assertEqual(response.status_code, 400)

    def test_api_errors_are_not_shown_to_the_customer(self):
        error = client.TryOnError("insufficient_credit", "no credit left", 402)
        with mock.patch("tryon.views.client.create_request", side_effect=error), self.assertLogs("tryon.views", "ERROR"):
            response = self.post()
        self.assertEqual(response.status_code, 503)
        self.assertNotIn("credit", response.json()["error"].lower())

    def test_validation_error_asks_for_another_photo(self):
        with mock.patch("tryon.views.client.create_request", side_effect=client.TryOnError("validation_error", "bad", 422)), \
                self.assertLogs("tryon.views", "WARNING"):
            self.assertEqual(self.post().status_code, 422)

    def test_hourly_limit(self):
        with override_settings(TRYON_LIMIT_PER_HOUR=2), mock.patch("tryon.views.client.create_request", return_value=self.ok_answer):
            self.assertEqual([self.post().status_code for _ in range(3)], [200, 200, 429])

    def test_daily_cap(self):
        with override_settings(TRYON_DAILY_CAP=1), mock.patch("tryon.views.client.create_request", return_value=self.ok_answer):
            self.assertEqual([self.post().status_code for _ in range(2)], [200, 429])

    def test_low_credit_is_logged(self):
        with mock.patch("tryon.views.client.create_request", return_value={**self.ok_answer, "credit_remaining": 3}), \
                self.assertLogs("tryon.views", "WARNING") as logs:
            self.post()
        self.assertIn("3 credits", logs.output[0])

    # --- status ---------------------------------------------------------------------------------------------
    def start_request(self, request_id=128):
        with mock.patch("tryon.views.client.create_request", return_value={**self.ok_answer, "request_id": request_id}):
            self.post()

    def status(self, request_id, answer=None, error=None):
        url = reverse("tryon:status", args=[request_id])
        with mock.patch("tryon.views.client.get_request", return_value=answer, side_effect=error):
            return self.client.get(url)

    def test_status_of_a_foreign_request_is_refused(self):
        with mock.patch("tryon.views.client.get_request") as get:
            response = self.client.get(reverse("tryon:status", args=[999]))
        self.assertEqual(response.status_code, 404)
        get.assert_not_called()

    def test_status_processing_done_and_error(self):
        self.start_request()
        self.assertEqual(self.status(128, {"status": "processing"}).json(), {"ok": True, "state": "processing"})
        cache.clear()
        done = self.status(128, {"status": "done", "result_url": "https://www.tryonlive.ir/r/1.png"}).json()
        self.assertEqual(done, {"ok": True, "state": "done", "result_url": "https://www.tryonlive.ir/r/1.png"})
        cache.clear()
        with self.assertLogs("tryon.views", "WARNING"):
            failed = self.status(128, {"status": "error", "error": "no person found"}).json()
        self.assertEqual(failed["state"], "error")
        self.assertNotIn("no person found", failed["error"])

    def test_result_url_must_be_http(self):
        self.start_request()
        answer = self.status(128, {"status": "done", "result_url": "javascript:alert(1)"}).json()
        self.assertEqual(answer["state"], "error")
        self.assertNotIn("result_url", answer)

    def test_status_keeps_asking_when_the_service_is_down(self):
        self.start_request()
        with self.assertLogs("tryon.views", "WARNING"):
            response = self.status(128, error=client.TryOnError("service_unavailable", "", 503))
        self.assertEqual(response.json(), {"ok": True, "state": "processing"})

    # --- product page ---------------------------------------------------------------------------------------
    def page(self):
        return self.client.get(self.product.get_absolute_url())

    def test_product_page_shows_the_button_and_window(self):
        html = self.page().content.decode()
        self.assertIn('data-tryon-open', html)
        self.assertIn('id="tryon-modal"', html)
        self.assertIn(self.start_url, html)
        self.assertIn('js/tryon.js', html)
        self.assertNotIn("tol_secret", html)             # the token never reaches the browser

    def test_product_page_without_token_has_no_button(self):
        with override_settings(TRYON_API_TOKEN=""):
            html = self.page().content.decode()
        for marker in ("data-tryon-open", 'id="tryon-modal"', "js/tryon.js", "css/tryon.css"):
            self.assertNotIn(marker, html)

    def test_persian_page_is_translated(self):
        # needs compiled catalogs (python manage.py compilemessages); skipped where they are not built yet
        from django.utils import translation
        with translation.override("fa"):
            if translation.gettext("Virtual Try-On") == "Virtual Try-On":
                self.skipTest("run compilemessages first")
        html = self.page().content.decode()
        self.assertIn("پرو مجازی", html)

    def test_guest_sees_a_login_link_when_login_is_required(self):
        with override_settings(TRYON_LOGIN_REQUIRED=True):
            html = self.page().content.decode()
        self.assertIn("tryon-open", html)
        self.assertNotIn('id="tryon-modal"', html)
        self.assertIn(reverse("accounts:login"), html)
