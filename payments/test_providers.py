"""Gateway adapters against a fake bank: no network and no database."""
import json
import unittest
from urllib.parse import parse_qs

from .providers import PROVIDERS, GatewayError, PaymentRequest

REQ = PaymentRequest(amount=150000, callback_url="https://shop.example/payments/callback/k/",
                     order_number="BK1-1", numeric_id=777, description="Order", mobile="09120000000")
CREDS = {"merchant_id": "m", "api_key": "k", "terminal_id": "123", "username": "u", "password": "p<&"}


class Bank:
    """Answers the calls in order and remembers them."""

    def __init__(self, *answers):
        self.answers, self.calls = list(answers), []

    def __call__(self, url, body, headers):
        self.calls.append((url, body.decode(), headers))
        status, data = self.answers.pop(0)
        return status, data if isinstance(data, str) else json.dumps(data)

    def sent(self, i=-1):
        body = self.calls[i][1]
        return json.loads(body) if body.startswith("{") else {k: v[0] for k, v in parse_qs(body).items()}


def make(key, *answers, sandbox=False):
    bank = Bank(*answers)
    return PROVIDERS[key](CREDS, sandbox=sandbox, transport=bank), bank


def soap(value):
    return 200, ('<s:Envelope xmlns:s="http://schemas.xmlsoap.org/soap/envelope/"><s:Body><r>'
                 f'<return>{value}</return></r></s:Body></s:Envelope>')


# key -> (start answer, amount field, amount sent, ok callback, verify answers, cancel callback, ref)
CASES = {
    "zarinpal": ((200, {"data": {"code": 100, "authority": "A1"}, "errors": []}), "amount", 1500000,
                 {"Status": "OK"}, [(200, {"data": {"code": 100, "ref_id": 55}})], {"Status": "NOK"}, "55"),
    "zibal": ((200, {"result": 100, "trackId": 991}), "amount", 1500000, {"success": "1"},
              [(200, {"result": 100, "amount": 1500000, "refNumber": 55})], {"success": "0"}, "55"),
    "vandar": ((200, {"status": 1, "token": "T1"}), "amount", 1500000, {"payment_status": "OK"},
               [(200, {"status": 1, "amount": "1500000.00", "transId": 55})], {"payment_status": "FAILED"}, "55"),
    "payping": ((200, {"paymentCode": "C1"}), "amount", 150000,
                {"status": "1", "data": json.dumps({"paymentRefId": 55, "paymentCode": "C1"})},
                [(200, {"amount": 150000})], {"status": "0"}, "55"),
    "nextpay": ((200, {"code": -1, "trans_id": "N1"}), "amount", 150000, {},
                [(200, {"code": 0, "Shaparak_Ref_Id": "55"})], None, "55"),
    "aqayepardakht": ((200, {"status": "success", "transid": "Q1"}), "amount", 150000,
                      {"status": "1", "tracking_number": "55"}, [(200, {"status": "success", "code": "1"})],
                      {"status": "0"}, "55"),
    "sep": ((200, {"status": 1, "token": "S1"}), "Amount", 1500000,
            {"Status": "2", "RefNum": "55", "ResNum": "BK1-1"},
            [(200, {"ResultCode": 0, "TransactionDetail": {"OrginalAmount": 1500000}})], {"Status": "1"}, "55"),
}


class RestGatewayTests(unittest.TestCase):
    def test_start_sends_the_amount_in_the_unit_of_the_gateway(self):
        for key, (answer, field, amount, *_) in CASES.items():
            with self.subTest(key):
                gateway, bank = make(key, answer)
                started = gateway.start(REQ)
                self.assertTrue(started.authority)
                self.assertTrue(started.redirect.url.startswith("https://"))
                self.assertEqual(int(bank.sent()[field]), amount)

    def test_successful_payment_is_verified_with_the_bank(self):
        for key, (answer, _f, _a, ok, answers, _c, ref) in CASES.items():
            with self.subTest(key):
                gateway, bank = make(key, answer, *answers)
                authority = gateway.start(REQ).authority
                self.assertEqual(gateway.verify(REQ, authority, ok).ref_id, ref)
                self.assertEqual(len(bank.calls), 2)

    def test_cancelled_payment_is_final_and_asks_nobody(self):
        for key, (*_, cancel, _ref) in CASES.items():
            if cancel is None:
                continue
            with self.subTest(key):
                gateway, bank = make(key)
                with self.assertRaises(GatewayError) as caught:
                    gateway.verify(REQ, "1", cancel)
                self.assertFalse(caught.exception.retryable)
                self.assertEqual(bank.calls, [])

    def test_server_errors_and_garbage_leave_the_outcome_open(self):
        for key, (_s, _f, _a, ok, *_) in CASES.items():
            for answer in ((502, "bad gateway"), (200, "<html>")):
                with self.subTest(key, answer=answer):
                    gateway, _bank = make(key, answer)
                    with self.assertRaises(GatewayError) as caught:
                        gateway.verify(REQ, "1" if key != "payping" else "C1", ok)
                    self.assertTrue(caught.exception.retryable)

    def test_a_different_amount_is_rejected(self):
        for key, wrong in (("zibal", {"result": 100, "amount": 10}), ("vandar", {"status": 1, "amount": 10}),
                           ("payping", {"amount": 10})):
            with self.subTest(key):
                gateway, _bank = make(key, (200, wrong))
                with self.assertRaises(GatewayError):
                    gateway.verify(REQ, "1" if key != "payping" else "C1", CASES[key][3])

    def test_sep_reverses_a_wrong_amount(self):
        gateway, bank = make("sep", (200, {"ResultCode": 0, "TransactionDetail": {"OrginalAmount": 10}}),
                             (200, {"ResultCode": 0}))
        with self.assertRaises(GatewayError):
            gateway.verify(REQ, "S1", CASES["sep"][3])
        self.assertTrue(bank.calls[-1][0].endswith("/ReverseTransaction"))

    def test_callback_of_another_order_is_rejected(self):
        for key, params in (("sep", {"Status": "2", "RefNum": "9", "ResNum": "OTHER"}),
                            ("payping", {"status": "1", "data": '{"paymentRefId": 5, "paymentCode": "OTHER"}'}),
                            ("mellat", {"ResCode": "0", "RefId": "X", "SaleOrderId": "1", "SaleReferenceId": "2"})):
            with self.subTest(key):
                gateway, bank = make(key)
                with self.assertRaises(GatewayError):
                    gateway.verify(REQ, "AUTH", params)
                self.assertEqual(bank.calls, [])

    def test_sandbox(self):
        gateway, bank = make("zibal", (200, {"result": 100, "trackId": 1}), sandbox=True)
        gateway.start(REQ)
        self.assertEqual(bank.sent()["merchant"], "zibal")
        gateway, bank = make("zarinpal", CASES["zarinpal"][0], sandbox=True)
        self.assertIn("sandbox.zarinpal.com", gateway.start(REQ).redirect.url)


class MellatTests(unittest.TestCase):
    OK = {"ResCode": "0", "RefId": "REF", "SaleOrderId": "777", "SaleReferenceId": "12345"}

    def test_start_posts_the_ref_id(self):
        gateway, bank = make("mellat", soap("0,REF"))
        started = gateway.start(REQ)
        self.assertEqual((started.redirect.method, started.redirect.fields), ("POST", {"RefId": "REF"}))
        self.assertIn("<amount>1500000</amount>", bank.calls[0][1])
        self.assertIn("<userPassword>p&lt;&amp;</userPassword>", bank.calls[0][1])

    def test_verify_then_settle(self):
        gateway, bank = make("mellat", soap("0"), soap("0"))
        self.assertEqual(gateway.verify(REQ, "REF", self.OK).ref_id, "12345")
        self.assertIn("bpVerifyRequest", bank.calls[0][1])
        self.assertIn("bpSettleRequest", bank.calls[1][1])

    def test_unsettled_payment_can_be_retried(self):
        gateway, _bank = make("mellat", soap("0"), soap("34"))
        with self.assertRaises(GatewayError) as caught:
            gateway.verify(REQ, "REF", self.OK)
        self.assertTrue(caught.exception.retryable)


if __name__ == "__main__":
    unittest.main()
