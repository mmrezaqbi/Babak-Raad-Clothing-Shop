import json
import urllib.error
from unittest import mock

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.test import SimpleTestCase, TestCase, override_settings
from django.utils import translation

from orders.models import Order

from .client import MelipayamakClient, SmsError
from .models import SmsMessage, SmsSettings, SmsTemplate
from .phone import normalize_mobile
from .services import deliver, notify_order

Status = SmsMessage.Status
Event = SmsTemplate.Event


class PhoneTests(SimpleTestCase):
    def test_formats(self):
        for raw in ("09123456789", "+98 912 345 6789", "00989123456789", "9123456789", "۰۹۱۲۳۴۵۶۷۸۹", "0912-345-6789"):
            self.assertEqual(normalize_mobile(raw), "09123456789", raw)

    def test_rejects_other_numbers(self):
        for raw in ("", None, "02112345678", "+44 7911 123456", "0912345", "981234567890123"):
            self.assertEqual(normalize_mobile(raw), "", raw)

    def test_mobile_starting_with_98_is_not_mistaken_for_a_country_code(self):
        self.assertEqual(normalize_mobile("9812345678"), "09812345678")


class FakeResponse:
    def __init__(self, payload):
        self.payload = payload

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def read(self):
        return json.dumps(self.payload).encode()


class ClientTests(SimpleTestCase):
    def make(self):
        return MelipayamakClient("user", "pass", "3000x", timeout=3)

    def test_send_posts_credentials_and_returns_tracking_id(self):
        with mock.patch("sms.client.urllib.request.urlopen",
                        return_value=FakeResponse({"Value": "1234567", "RetStatus": 1, "StrRetStatus": "Ok"})) as op:
            self.assertEqual(self.make().send("09123456789", "سلام"), "1234567")
        request = op.call_args.args[0]
        self.assertTrue(request.full_url.endswith("/SendSMS/SendSMS"))
        self.assertEqual(op.call_args.kwargs["timeout"], 3)
        body = request.data.decode()
        self.assertIn("username=user", body)
        self.assertIn("isFlash=false", body)

    def test_refusal_is_an_error_without_credentials(self):
        with mock.patch("sms.client.urllib.request.urlopen",
                        return_value=FakeResponse({"Value": "0", "RetStatus": 2, "StrRetStatus": "InvalidData"})):
            with self.assertRaises(SmsError) as ctx:
                self.make().send("09123456789", "x")
        self.assertIn("InvalidData", str(ctx.exception))
        self.assertNotIn("pass", str(ctx.exception))

    def test_network_and_http_errors(self):
        with mock.patch("sms.client.urllib.request.urlopen", side_effect=urllib.error.URLError("boom")):
            with self.assertRaises(SmsError):
                self.make().get_credit()
        err = urllib.error.HTTPError("u", 503, "x", {}, None)
        with mock.patch("sms.client.urllib.request.urlopen", side_effect=err):
            with self.assertRaisesMessage(SmsError, "503"):
                self.make().get_credit()

    def test_shared_line_template(self):
        with mock.patch("sms.client.urllib.request.urlopen",
                        return_value=FakeResponse({"Value": "9", "RetStatus": 1})) as op:
            self.make().send_by_base_number("Ali;BK1", "09123456789", "777")
        self.assertIn("BaseServiceNumber", op.call_args.args[0].full_url)
        self.assertIn("bodyId=777", op.call_args.args[0].data.decode())


class TemplateTests(TestCase):
    def test_defaults_exist_for_every_event(self):
        self.assertEqual(set(SmsTemplate.objects.values_list("event", flat=True)), {e.value for e in Event})

    def test_unknown_or_broken_placeholders_are_refused(self):
        for text in ("سلام {nope}", "سلام {name", "{name.__class__}", "{name!r}", "{number:>10}"):
            with self.assertRaises(ValidationError, msg=text):
                SmsTemplate(event=Event.ORDER_PAID, text=text).clean()

    def test_render_and_variables(self):
        template = SmsTemplate(event=Event.ORDER_SHIPPED, text="{name} / {number} / {tracking}")
        text, variables = template.render({"name": "علی", "number": "BK1", "tracking": "A;B"})
        self.assertEqual(text, "علی / BK1 / A;B")
        self.assertEqual(variables, "علی;BK1;A B")


def make_order(**kw):
    data = dict(first_name="علی", last_name="رضایی", phone="09123456789", province="تهران", city="تهران",
                address="x", total=150000)
    data.update(kw)
    return Order.objects.create(**data)


@override_settings(SMS_SEND_IN_BACKGROUND=False)
class OrderEventTests(TestCase):
    def setUp(self):
        cfg = SmsSettings.load()
        cfg.enabled, cfg.username, cfg.password, cfg.sender = True, "u", "p", "3000x"
        cfg.admin_phone = "09350000000"
        cfg.save()
        patcher = mock.patch("sms.client.MelipayamakClient.send", return_value="555")
        self.send = patcher.start()
        self.addCleanup(patcher.stop)

    def create(self, **kw):
        with self.captureOnCommitCallbacks(execute=True):
            return make_order(**kw)

    def change(self, order, **fields):
        with self.captureOnCommitCallbacks(execute=True):
            for k, v in fields.items():
                setattr(order, k, v)
            order.save()

    def test_new_website_order_messages_customer_and_manager(self):
        order = self.create()
        sent = {m.to: m for m in SmsMessage.objects.all()}
        self.assertEqual(set(sent), {"09123456789", "09350000000"})
        self.assertEqual(sent["09123456789"].status, Status.SENT)
        self.assertEqual(sent["09123456789"].provider_id, "555")
        self.assertIn(order.number, sent["09123456789"].text)
        self.assertIn("150,000", sent["09123456789"].text)

    def test_manual_admin_order_sends_nothing(self):
        self.create(created_via=Order.CreatedVia.ADMIN)
        self.assertFalse(SmsMessage.objects.exists())

    def test_shipping_message_carries_tracking_code(self):
        order = self.create()
        self.change(order, status=Order.Status.SHIPPED, tracking_number="TRK123")
        shipped = SmsMessage.objects.get(event=Event.ORDER_SHIPPED)
        self.assertIn("TRK123", shipped.text)

    def test_payment_makes_one_message_not_two(self):
        order = self.create()
        self.change(order, payment_status=Order.PaymentStatus.PAID, status=Order.Status.PROCESSING)
        self.assertTrue(SmsMessage.objects.filter(event=Event.ORDER_PAID).exists())
        self.assertFalse(SmsMessage.objects.filter(event=Event.ORDER_PROCESSING).exists())

    def test_same_event_is_not_sent_twice(self):
        order = self.create()
        self.change(order, status=Order.Status.SHIPPED)
        self.change(order, status=Order.Status.PROCESSING)
        self.change(order, status=Order.Status.SHIPPED)
        self.assertEqual(SmsMessage.objects.filter(event=Event.ORDER_SHIPPED).count(), 1)

    def test_inactive_template_and_switched_off_panel(self):
        SmsTemplate.objects.filter(event=Event.ORDER_PLACED).update(is_active=False)
        self.create()
        self.assertFalse(SmsMessage.objects.filter(event=Event.ORDER_PLACED).exists())
        SmsSettings.objects.update(enabled=False)
        self.create()
        self.assertFalse(SmsMessage.objects.filter(event=Event.ADMIN_NEW_ORDER, order__isnull=False,
                                                   order__number__isnull=False).exclude(
            event=Event.ADMIN_NEW_ORDER).exists())
        self.assertEqual(SmsMessage.objects.filter(event=Event.ADMIN_NEW_ORDER).count(), 1)

    def test_foreign_number_is_skipped_and_recorded(self):
        self.create(phone="+44 7911 123456")
        skipped = SmsMessage.objects.get(event=Event.ORDER_PLACED)
        self.assertEqual(skipped.status, Status.SKIPPED)
        self.send.assert_called_once()           # only the manager's message

    def test_gateway_failure_is_recorded_and_never_breaks_the_order(self):
        self.send.side_effect = SmsError("down")
        order = self.create()
        self.assertTrue(Order.objects.filter(pk=order.pk).exists())
        failed = SmsMessage.objects.get(event=Event.ORDER_PLACED)
        self.assertEqual((failed.status, failed.error), (Status.FAILED, "down"))

    def test_a_message_is_sent_only_once(self):
        order = self.create()
        message = SmsMessage.objects.get(event=Event.ORDER_PLACED)
        calls = self.send.call_count
        self.assertIsNone(deliver(message.pk))
        self.assertEqual(self.send.call_count, calls)
        self.assertIsNone(notify_order(order.pk, Event.ORDER_PLACED))

    def test_shared_line_template_is_used_when_body_id_is_set(self):
        SmsTemplate.objects.filter(event=Event.ORDER_PLACED).update(text="{name};{number}", body_id="42")
        with mock.patch("sms.client.MelipayamakClient.send_by_base_number", return_value="9") as base:
            order = self.create()
        base.assert_called_once_with("علی;" + order.number, "09123456789", "42")


@override_settings(SMS_SEND_IN_BACKGROUND=False)
class PanelTests(TestCase):
    def setUp(self):
        self.addCleanup(translation.deactivate)
        User = get_user_model()
        self.boss = User.objects.create_superuser("boss", "b@example.com", "x-12345-x")
        self.client.force_login(self.boss)

    def ready(self):
        cfg = SmsSettings.load()
        cfg.enabled, cfg.username, cfg.password, cfg.sender = True, "u", "secret-pass", "3000x"
        cfg.save()

    def test_every_screen_renders(self):
        for url in ("/panel/sms/", "/panel/r/sms-log/", "/panel/r/sms-templates/", "/panel/r/sms-settings/"):
            self.assertIn(self.client.get(url, follow=True).status_code, (200,), url)
        self.assertContains(self.client.get("/panel/"), 'href="/panel/sms/"')

    def test_settings_never_echo_the_password_and_empty_keeps_it(self):
        self.ready()
        edit = self.client.get("/panel/r/sms-settings/", follow=True)
        self.assertNotContains(edit, "secret-pass")
        data = {"enabled": "on", "username": "u2", "password": "", "sender": "3000x", "admin_phone": ""}
        self.client.post(f"/panel/r/sms-settings/{SmsSettings.load().pk}/", data)
        cfg = SmsSettings.load()
        self.assertEqual((cfg.username, cfg.password), ("u2", "secret-pass"))

    def test_enabling_requires_credentials(self):
        pk = SmsSettings.load().pk
        response = self.client.post(f"/panel/r/sms-settings/{pk}/", {"enabled": "on"})
        self.assertEqual(response.status_code, 200)
        self.assertFalse(SmsSettings.load().enabled)

    def test_password_is_encrypted_in_the_database(self):
        self.ready()
        from django.db import connection
        with connection.cursor() as cur:
            cur.execute("select password from sms_smssettings")
            self.assertTrue(cur.fetchone()[0].startswith("enc:v1:"))

    def test_settings_are_superuser_only(self):
        staff = get_user_model().objects.create_user("st", "s@example.com", "x-12345-x", is_staff=True)
        from django.contrib.auth.models import Permission
        staff.user_permissions.set(Permission.objects.filter(content_type__app_label="sms"))
        self.client.force_login(staff)
        self.assertEqual(self.client.get("/panel/r/sms-settings/").status_code, 403)
        self.assertEqual(self.client.get("/panel/sms/").status_code, 200)

    def test_staff_without_permission_cannot_open_the_screen(self):
        staff = get_user_model().objects.create_user("st2", "s2@example.com", "x-12345-x", is_staff=True)
        self.client.force_login(staff)
        self.assertEqual(self.client.get("/panel/sms/").status_code, 403)

    def test_manual_send(self):
        self.ready()
        with mock.patch("sms.client.MelipayamakClient.send", return_value="1") as send, \
                self.captureOnCommitCallbacks(execute=True):
            response = self.client.post("/panel/sms/", {
                "action": "send", "recipients": "09123456789\n+98 912 345 6789, 09350000000", "text": "تست"})
        self.assertRedirects(response, "/panel/sms/")
        self.assertEqual(send.call_count, 2)            # the duplicate number is sent once
        self.assertEqual(SmsMessage.objects.filter(kind="manual", status=Status.SENT, sent_by=self.boss).count(), 2)

    def test_manual_send_validates_and_needs_a_ready_connection(self):
        response = self.client.post("/panel/sms/", {"action": "send", "recipients": "09123456789", "text": "x"})
        self.assertFalse(SmsMessage.objects.exists())
        self.ready()
        bad = self.client.post("/panel/sms/", {"action": "send", "recipients": "0912, 123", "text": "x"})
        self.assertContains(bad, "شمارهٔ نامعتبر")
        self.assertFalse(SmsMessage.objects.exists())
        many = "\n".join(f"0912000{n:04d}" for n in range(60))
        self.assertContains(self.client.post("/panel/sms/", {"action": "send", "recipients": many, "text": "x"}),
                            "حداکثر 50")

    def test_retry_failed(self):
        self.ready()
        message = SmsMessage.objects.create(to="09123456789", text="x", status=Status.FAILED, error="down")
        with mock.patch("sms.client.MelipayamakClient.send", return_value="7"), \
                self.captureOnCommitCallbacks(execute=True):
            self.client.post("/panel/sms/", {"action": "retry", "id": str(message.pk)})
        message.refresh_from_db()
        self.assertEqual((message.status, message.provider_id), (Status.SENT, "7"))

    def test_credit_button(self):
        self.ready()
        with mock.patch("sms.client.MelipayamakClient.get_credit", return_value="1500"):
            response = self.client.post("/panel/sms/", {"action": "credit"}, follow=True)
        self.assertContains(response, "1500")

    def test_all_three_panel_languages(self):
        from dashboard.panel_i18n import LANGUAGE_COOKIE
        for lang in ("fa", "en", "ar"):
            self.client.cookies[LANGUAGE_COOKIE] = lang
            self.assertEqual(self.client.get("/panel/sms/").status_code, 200)
