"""
Adapters of the Iranian payment gateways. Plain Python (standard library only, no Django), so every
adapter can be tested on its own.

Every adapter receives the amount in TOMAN and converts it to the unit its gateway expects.
`start()` asks the gateway for a payment session, `verify()` confirms a returned payment with the
gateway's server: the parameters the browser brings back are never trusted on their own.
"""
import json
import socket
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation
from http.client import HTTPException
from urllib import error, request
from urllib.parse import quote, urlencode
from xml.etree import ElementTree
from xml.sax.saxutils import escape

TIMEOUT = 20
TEHRAN = timezone(timedelta(hours=3, minutes=30))   # Iran has no daylight saving time since 2022


class GatewayError(Exception):
    """
    A gateway refused or could not be asked. `retryable` means the outcome is unknown
    (network problem, bank server error): the payment must not be written off as failed.
    """

    def __init__(self, message, retryable=False):
        super().__init__(message)
        self.retryable = retryable


@dataclass
class PaymentRequest:
    amount: int                 # Toman
    callback_url: str
    order_number: str           # unique per attempt
    numeric_id: int             # unique per attempt, for gateways that need a number
    description: str = ""
    mobile: str = ""


@dataclass
class Redirect:
    url: str
    method: str = "GET"
    fields: dict = field(default_factory=dict)


@dataclass
class Started:
    authority: str              # the gateway's id of this payment session
    redirect: Redirect


@dataclass
class Verified:
    ref_id: str                 # bank tracking number
    card_pan: str = ""


def urllib_transport(url, body, headers):
    """POST `body` and return (HTTP status, response text). TLS certificates are always verified."""
    req = request.Request(url, data=body, headers=headers, method="POST")
    try:
        with request.urlopen(req, timeout=TIMEOUT) as response:
            return response.status, response.read().decode("utf-8", "replace")
    except error.HTTPError as exc:
        return exc.code, exc.read().decode("utf-8", "replace")
    except (error.URLError, HTTPException, socket.timeout, OSError) as exc:
        raise GatewayError(f"ارتباط با درگاه برقرار نشد: {exc}", retryable=True) from exc


def _rial(toman):
    return int(toman) * 10


def _same_amount(value, expected):
    try:
        return Decimal(str(value)) == Decimal(expected)
    except (InvalidOperation, ValueError):
        return False


def _cancelled():
    return GatewayError("پرداخت توسط کاربر لغو شد یا ناموفق بود.")


class Provider:
    key = ""
    name = ""                   # Persian
    name_en = ""
    required = ()               # credential fields that must be filled in
    supports_sandbox = False

    def __init__(self, credentials, sandbox=False, transport=None):
        self.credentials = credentials
        self.sandbox = sandbox and self.supports_sandbox
        self.transport = transport or urllib_transport

    def cred(self, name):
        return (self.credentials.get(name) or "").strip()

    # --- HTTP helpers ------------------------------------------------------
    def _send(self, url, body, headers):
        status, text = self.transport(url, body, {"User-Agent": "BabakRaad-Shop/1.0", **headers})
        if status >= 500:
            raise GatewayError(f"خطای سرور درگاه (HTTP {status})", retryable=True)
        return status, text

    def _json(self, status, text):
        try:
            data = json.loads(text)
        except ValueError:
            raise GatewayError(f"پاسخ نامعتبر از درگاه (HTTP {status}): {text[:200]}", retryable=True)
        if not isinstance(data, dict):
            raise GatewayError(f"پاسخ نامعتبر از درگاه (HTTP {status}): {text[:200]}", retryable=True)
        return data

    def post_json(self, url, payload, headers=None):
        status, text = self._send(url, json.dumps(payload).encode(),
                                  {"Content-Type": "application/json", "Accept": "application/json", **(headers or {})})
        return status, self._json(status, text)

    def post_form(self, url, payload):
        status, text = self._send(url, urlencode(payload).encode(),
                                  {"Content-Type": "application/x-www-form-urlencoded", "Accept": "application/json"})
        return status, self._json(status, text)

    @staticmethod
    def need(data, key):
        value = data.get(key)
        if value in (None, ""):
            raise GatewayError(f"درگاه مقدار {key} را برنگرداند: {str(data)[:300]}")
        return str(value)

    # --- Interface ---------------------------------------------------------
    def start(self, req: PaymentRequest) -> Started:
        raise NotImplementedError

    def verify(self, req: PaymentRequest, authority: str, params: dict) -> Verified:
        raise NotImplementedError


class Zarinpal(Provider):
    key, name, name_en = "zarinpal", "زرین‌پال", "ZarinPal"
    required = ("merchant_id",)
    supports_sandbox = True

    @property
    def base(self):
        return "https://sandbox.zarinpal.com/pg" if self.sandbox else "https://payment.zarinpal.com/pg"

    @staticmethod
    def _parts(body):
        data = body.get("data") if isinstance(body.get("data"), dict) else {}
        return data, body.get("errors") or data

    def start(self, req):
        payload = {"merchant_id": self.cred("merchant_id"), "amount": _rial(req.amount), "currency": "IRR",
                   "callback_url": req.callback_url, "description": req.description or req.order_number}
        if req.mobile:
            payload["metadata"] = {"mobile": req.mobile}
        _, body = self.post_json(f"{self.base}/v4/payment/request.json", payload)
        data, problem = self._parts(body)
        if data.get("code") != 100:
            raise GatewayError(f"زرین‌پال درخواست را نپذیرفت: {problem}")
        authority = self.need(data, "authority")
        return Started(authority, Redirect(f"{self.base}/StartPay/{quote(authority, safe='')}"))

    def verify(self, req, authority, params):
        if params.get("Status") == "NOK":
            raise _cancelled()
        _, body = self.post_json(f"{self.base}/v4/payment/verify.json", {
            "merchant_id": self.cred("merchant_id"), "amount": _rial(req.amount), "authority": authority})
        data, problem = self._parts(body)
        if data.get("code") not in (100, 101):          # 101 = verified before
            raise GatewayError(f"زرین‌پال پرداخت را تایید نکرد: {problem}")
        return Verified(self.need(data, "ref_id"), str(data.get("card_pan") or ""))


class Zibal(Provider):
    key, name, name_en = "zibal", "زیبال", "Zibal"
    required = ("merchant_id",)
    supports_sandbox = True
    base = "https://gateway.zibal.ir"

    @property
    def merchant(self):
        return "zibal" if self.sandbox else self.cred("merchant_id")

    def start(self, req):
        _, data = self.post_json(f"{self.base}/v1/request", {
            "merchant": self.merchant, "amount": _rial(req.amount), "callbackUrl": req.callback_url,
            "orderId": req.order_number, "description": req.description, "mobile": req.mobile})
        if data.get("result") != 100:
            raise GatewayError(f"زیبال درخواست را نپذیرفت: {data}")
        track = self.need(data, "trackId")
        return Started(track, Redirect(f"{self.base}/start/{quote(track, safe='')}"))

    def verify(self, req, authority, params):
        if params.get("success") == "0":
            raise _cancelled()
        _, data = self.post_json(f"{self.base}/v1/verify", {"merchant": self.merchant, "trackId": int(authority)})
        result = data.get("result")
        if result not in (100, 201):                    # 201 = verified before
            raise GatewayError(f"زیبال پرداخت را تایید نکرد: {data}")
        if (result == 100 or "amount" in data) and not _same_amount(data.get("amount"), _rial(req.amount)):
            raise GatewayError(f"مبلغ تایید شده با مبلغ سفارش یکی نیست: {data.get('amount')}")
        return Verified(str(data.get("refNumber") or authority), str(data.get("cardNumber") or ""))


class Vandar(Provider):
    key, name, name_en = "vandar", "وندار", "Vandar"
    required = ("api_key",)
    base = "https://ipg.vandar.io"

    def start(self, req):
        _, data = self.post_json(f"{self.base}/api/v3/send", {
            "api_key": self.cred("api_key"), "amount": _rial(req.amount), "callback_url": req.callback_url,
            "factorNumber": req.order_number, "description": req.description, "mobile_number": req.mobile})
        if str(data.get("status")) != "1":
            raise GatewayError(f"وندار درخواست را نپذیرفت: {data.get('errors') or data}")
        token = self.need(data, "token")
        return Started(token, Redirect(f"{self.base}/v3/{quote(token, safe='')}"))

    def verify(self, req, authority, params):
        if params.get("payment_status") == "FAILED":
            raise _cancelled()
        _, data = self.post_json(f"{self.base}/api/v3/verify", {"api_key": self.cred("api_key"), "token": authority})
        if str(data.get("status")) != "1":
            raise GatewayError(f"وندار پرداخت را تایید نکرد: {data.get('errors') or data}")
        if not _same_amount(data.get("amount"), _rial(req.amount)):
            raise GatewayError(f"مبلغ تایید شده با مبلغ سفارش یکی نیست: {data.get('amount')}")
        return Verified(str(data.get("transId") or authority), str(data.get("cardNumber") or ""))


class PayPing(Provider):
    key, name, name_en = "payping", "پی‌پینگ", "PayPing"
    required = ("api_key",)
    base = "https://api.payping.ir/v3/pay"

    def _auth(self):
        return {"Authorization": f"Bearer {self.cred('api_key')}"}

    @staticmethod
    def _lower(data):
        return {str(k).lower(): v for k, v in data.items()}

    def start(self, req):
        status, body = self.post_json(self.base, {          # amount is in Toman
            "amount": int(req.amount), "returnUrl": req.callback_url, "clientRefId": req.order_number,
            "description": req.description, "payerIdentity": req.mobile}, self._auth())
        code = self._lower(body).get("paymentcode")
        if status != 200 or not code:
            raise GatewayError(f"پی‌پینگ درخواست را نپذیرفت (HTTP {status}): {body}")
        return Started(str(code), Redirect(f"{self.base}/start/{quote(str(code), safe='')}"))

    def verify(self, req, authority, params):
        if params.get("status") not in (None, "", "1"):
            raise _cancelled()
        try:
            info = self._lower(json.loads(params.get("data") or "{}"))
        except (ValueError, AttributeError):
            info = {}
        ref = str(info.get("paymentrefid") or params.get("refid") or "")
        if not ref.isdigit():
            raise GatewayError("شمارهٔ پیگیری از پی‌پینگ دریافت نشد.")
        if info.get("paymentcode") and str(info["paymentcode"]) != authority:
            raise GatewayError("کد پرداخت برگشتی با این سفارش یکی نیست.")
        status, body = self.post_json(f"{self.base}/verify", {
            "paymentRefId": int(ref), "paymentCode": authority, "amount": int(req.amount)}, self._auth())
        if status == 202:
            raise GatewayError("پی‌پینگ هنوز نتیجه را مشخص نکرده است.", retryable=True)
        already = status == 409 and "110" in json.dumps(body)
        if status != 200 and not already:
            raise GatewayError(f"پی‌پینگ پرداخت را تایید نکرد (HTTP {status}): {body}")
        low = self._lower(body)
        if status == 200 and low.get("amount") is not None and not _same_amount(low["amount"], int(req.amount)):
            raise GatewayError(f"مبلغ تایید شده با مبلغ سفارش یکی نیست: {low['amount']}")
        return Verified(ref, str(low.get("cardnumber") or ""))


class NextPay(Provider):
    key, name, name_en = "nextpay", "نکست‌پی", "NextPay"
    required = ("api_key",)
    base = "https://nextpay.org/nx/gateway"

    def start(self, req):
        _, data = self.post_form(f"{self.base}/token", {
            "api_key": self.cred("api_key"), "amount": int(req.amount), "currency": "IRT",
            "order_id": req.order_number, "callback_uri": req.callback_url, "customer_phone": req.mobile})
        if str(data.get("code")) != "-1":               # -1 = token created
            raise GatewayError(f"نکست‌پی درخواست را نپذیرفت: {data}")
        trans = self.need(data, "trans_id")
        return Started(trans, Redirect(f"{self.base}/payment/{quote(trans, safe='')}"))

    def verify(self, req, authority, params):
        _, data = self.post_form(f"{self.base}/verify", {
            "api_key": self.cred("api_key"), "trans_id": authority, "amount": int(req.amount), "currency": "IRT"})
        if str(data.get("code")) != "0":
            raise GatewayError(f"نکست‌پی پرداخت را تایید نکرد: {data}")
        ref = data.get("Shaparak_Ref_Id") or data.get("shaparak_ref_id") or authority
        return Verified(str(ref), str(data.get("card_holder") or ""))


class AqayePardakht(Provider):
    key, name, name_en = "aqayepardakht", "آقای پرداخت", "Aqaye Pardakht"
    required = ("merchant_id",)         # the gateway PIN
    supports_sandbox = True
    base = "https://panel.aqayepardakht.ir"

    @property
    def pin(self):
        return "sandbox" if self.sandbox else self.cred("merchant_id")

    def start(self, req):
        _, data = self.post_json(f"{self.base}/api/v2/create", {      # amount is in Toman
            "pin": self.pin, "amount": int(req.amount), "callback": req.callback_url,
            "invoice_id": req.order_number, "mobile": req.mobile, "description": req.description})
        if data.get("status") != "success":
            raise GatewayError(f"آقای پرداخت درخواست را نپذیرفت: {data}")
        trans = self.need(data, "transid")
        path = "startpay/sandbox" if self.sandbox else "startpay"
        return Started(trans, Redirect(f"{self.base}/{path}/{quote(trans, safe='')}"))

    def verify(self, req, authority, params):
        if params.get("status") == "0":
            raise _cancelled()
        _, data = self.post_json(f"{self.base}/api/v2/verify", {
            "pin": self.pin, "amount": int(req.amount), "transid": authority})
        already = str(data.get("code")) == "2"
        if not already and not (data.get("status") == "success" and str(data.get("code")) == "1"):
            raise GatewayError(f"آقای پرداخت پرداخت را تایید نکرد: {data}")
        return Verified(str(params.get("tracking_number") or authority), str(params.get("cardnumber") or ""))


class Saman(Provider):
    key, name, name_en = "sep", "سامان کیش (SEP)", "Saman (SEP)"
    required = ("terminal_id",)
    token_url = "https://sep.shaparak.ir/onlinepg/onlinepg"
    pay_url = "https://sep.shaparak.ir/OnlinePG/OnlinePG"
    ipg = "https://sep.shaparak.ir/verifyTxnRandomSessionkey/ipg"

    def start(self, req):
        _, data = self.post_json(self.token_url, {
            "action": "token", "TerminalId": self.cred("terminal_id"), "Amount": _rial(req.amount),
            "ResNum": req.order_number, "RedirectUrl": req.callback_url, "CellNumber": req.mobile})
        if str(data.get("status")) != "1":
            raise GatewayError(f"سامان درخواست را نپذیرفت: {data.get('errorCode')} {data.get('errorDesc') or ''}")
        token = self.need(data, "token")
        return Started(token, Redirect(self.pay_url, "POST", {"Token": token, "GetMethod": "false"}))

    def verify(self, req, authority, params):
        if str(params.get("Status")) != "2":
            raise _cancelled()
        ref_num = params.get("RefNum") or ""
        if not ref_num or params.get("ResNum") != req.order_number:
            raise GatewayError("اطلاعات بازگشتی بانک با این سفارش یکی نیست.")
        body = {"RefNum": ref_num, "TerminalNumber": int(self.cred("terminal_id"))}
        _, data = self.post_json(f"{self.ipg}/VerifyTransaction", body)
        if str(data.get("ResultCode")) not in ("0", "2"):       # 2 = verified before
            raise GatewayError(f"سامان پرداخت را تایید نکرد: {data.get('ResultCode')} "
                               f"{data.get('ResultDescription') or ''}")
        detail = data.get("TransactionDetail") or {}
        if not _same_amount(detail.get("OrginalAmount"), _rial(req.amount)):
            try:
                self.post_json(f"{self.ipg}/ReverseTransaction", body)
                note = "درخواست برگشت وجه ارسال شد."
            except GatewayError as exc:
                note = f"برگشت وجه ناموفق بود: {exc}"
            raise GatewayError(f"مبلغ پرداخت‌شده با مبلغ سفارش یکی نیست. {note}")
        return Verified(ref_num, str(detail.get("MaskedPan") or ""))


class Mellat(Provider):
    key, name, name_en = "mellat", "به‌پرداخت ملت", "Behpardakht Mellat"
    required = ("terminal_id", "username", "password")
    service = "https://bpm.shaparak.ir/pgwchannel/services/pgw"
    pay_url = "https://bpm.shaparak.ir/pgwchannel/startpay.mellat"
    namespace = "http://interfaces.core.sw.bps.com/"

    def _auth(self):
        return [("terminalId", self.cred("terminal_id")), ("userName", self.cred("username")),
                ("userPassword", self.cred("password"))]

    def call(self, method, values):
        """One SOAP call; returns the text of <return>."""
        args = "".join(f"<{k}>{escape(str(v))}</{k}>" for k, v in [*self._auth(), *values])
        envelope = ('<?xml version="1.0" encoding="utf-8"?>'
                    '<soapenv:Envelope xmlns:soapenv="http://schemas.xmlsoap.org/soap/envelope/" '
                    f'xmlns:int="{self.namespace}"><soapenv:Body><int:{method}>{args}</int:{method}>'
                    '</soapenv:Body></soapenv:Envelope>')
        status, text = self._send(self.service, envelope.encode(),
                                  {"Content-Type": "text/xml; charset=utf-8", "SOAPAction": '""'})
        try:
            root = ElementTree.fromstring(text)
        except ElementTree.ParseError:
            raise GatewayError(f"پاسخ نامعتبر از بانک ملت (HTTP {status})", retryable=True)
        for node in root.iter():
            if node.tag.rsplit("}", 1)[-1] == "return":
                return (node.text or "").strip()
        raise GatewayError(f"پاسخ نامعتبر از بانک ملت (HTTP {status})", retryable=True)

    def start(self, req):
        now = datetime.now(TEHRAN)
        answer = self.call("bpPayRequest", [
            ("orderId", req.numeric_id), ("amount", _rial(req.amount)), ("localDate", f"{now:%Y%m%d}"),
            ("localTime", f"{now:%H%M%S}"), ("additionalData", req.order_number),
            ("callBackUrl", req.callback_url), ("payerId", 0)])
        code, _, ref_id = answer.partition(",")
        if code != "0" or not ref_id:
            raise GatewayError(f"بانک ملت درخواست را نپذیرفت (کد {code})")
        return Started(ref_id, Redirect(self.pay_url, "POST", {"RefId": ref_id}))

    def verify(self, req, authority, params):
        if params.get("ResCode") != "0":
            raise _cancelled()
        sale_ref = params.get("SaleReferenceId") or ""
        if (params.get("RefId") != authority or params.get("SaleOrderId") != str(req.numeric_id)
                or not sale_ref.isdigit()):
            raise GatewayError("اطلاعات بازگشتی بانک با این سفارش یکی نیست.")
        ids = [("orderId", req.numeric_id), ("saleOrderId", req.numeric_id), ("saleReferenceId", sale_ref)]
        code = self.call("bpVerifyRequest", ids)
        if code not in ("0", "43"):                     # 43 = verified before
            raise GatewayError(f"بانک ملت پرداخت را تایید نکرد (کد {code})")
        code = self.call("bpSettleRequest", ids)
        if code not in ("0", "45"):                     # 45 = settled before
            # 48 = already reversed (final). Anything else: the money is verified but not settled yet.
            raise GatewayError(f"تسویهٔ تراکنش ملت انجام نشد (کد {code})", retryable=code != "48")
        return Verified(sale_ref, params.get("CardHolderPan") or "")


PROVIDERS = {p.key: p for p in (Zarinpal, Zibal, Saman, Mellat, Vandar, PayPing, NextPay, AqayePardakht)}
PROVIDER_CHOICES = [(key, cls.name) for key, cls in PROVIDERS.items()]

CREDENTIAL_FIELDS = ("merchant_id", "api_key", "terminal_id", "username", "password")
SECRET_FIELDS = ("merchant_id", "api_key", "password")
