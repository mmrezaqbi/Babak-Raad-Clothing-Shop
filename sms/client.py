"""
Thin client for the Melipayamak REST web service (the same endpoints as github.com/Melipayamak/melipayamak-python,
`melipayamak.sms.rest.Rest`).

Why not `pip install melipayamak`: the package imports zeep (SOAP) even for REST calls, and its `requests.post` has
no timeout, so one hanging connection could freeze a checkout. This client needs no extra package and always
times out.
"""
import json
import urllib.error
import urllib.parse
import urllib.request

BASE_URL = "https://rest.payamak-panel.com/api/SendSMS/"
DEFAULT_TIMEOUT = 10


class SmsError(Exception):
    """The SMS could not be sent (the message is safe to show to staff; it never contains the credentials)."""


class MelipayamakClient:
    def __init__(self, username, password, sender="", timeout=DEFAULT_TIMEOUT):
        self.username = username
        self.password = password
        self.sender = sender
        self.timeout = timeout

    def _post(self, endpoint, data):
        body = urllib.parse.urlencode({"username": self.username, "password": self.password, **data}).encode()
        request = urllib.request.Request(
            BASE_URL + endpoint, data=body, method="POST",
            headers={"Content-Type": "application/x-www-form-urlencoded", "Accept": "application/json"})
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                raw = response.read()
        except urllib.error.HTTPError as exc:
            raise SmsError(f"خطای سرور ملی‌پیامک (HTTP {exc.code})") from exc
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            raise SmsError("اتصال به سرور ملی‌پیامک برقرار نشد.") from exc
        try:
            result = json.loads(raw.decode("utf-8-sig"))
        except (ValueError, UnicodeDecodeError) as exc:
            raise SmsError("پاسخ ملی‌پیامک قابل خواندن نبود.") from exc
        if not isinstance(result, dict):
            raise SmsError("پاسخ ملی‌پیامک قابل خواندن نبود.")
        return result

    @staticmethod
    def _value(result):
        """RetStatus 1 = accepted; Value is then the tracking id (or the credit). Anything else is an error."""
        if str(result.get("RetStatus")) != "1":
            detail = result.get("StrRetStatus") or result.get("RetStatus") or "?"
            raise SmsError(f"ملی‌پیامک پیامک را نپذیرفت: {detail}")
        return str(result.get("Value", ""))

    def send(self, to, text):
        """Send from the sender line; returns the tracking id (recId)."""
        return self._value(self._post("SendSMS", {"to": to, "from": self.sender, "text": text, "isFlash": "false"}))

    def send_by_base_number(self, variables, to, body_id):
        """Send an approved template of the shared service line; `variables` are separated by ';'."""
        return self._value(self._post("BaseServiceNumber", {"text": variables, "to": to, "bodyId": body_id}))

    def get_credit(self):
        return self._value(self._post("GetCredit", {}))
