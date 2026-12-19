"""
Client of the tryonlive.ir API (https://www.tryonlive.ir/api/v1).

The token is a secret of the shop: it is only used here, on the server, and never sent to the browser.
We use the polling flow of the API docs (GET /tryon/<id>) instead of the callback, so there is nothing to store and
no webhook address to protect.
"""
import logging

import requests
from django.conf import settings

log = logging.getLogger(__name__)

CONNECT_TIMEOUT = 5
READ_TIMEOUT = 40          # uploading the photos is the slow part; the result itself comes later (HTTP 202)


class TryOnError(Exception):
    """An error answer of the API (or no usable answer at all)."""

    def __init__(self, code, message="", status=0):
        super().__init__(f"{code}: {message}")
        self.code = code
        self.message = message
        self.status = status

    @property
    def transient(self):
        """Worth retrying later (the service is down / busy); the credit is not charged for these."""
        return self.status in (502, 503) or self.code in ("provider_error", "service_unavailable", "network_error")


def configured():
    return bool(settings.TRYON_API_TOKEN)


def _headers():
    return {"Authorization": f"Bearer {settings.TRYON_API_TOKEN}", "Accept": "application/json"}


def _body(response):
    try:
        data = response.json()
    except ValueError:
        data = None
    if response.status_code >= 400 or not isinstance(data, dict) or data.get("success") is False:
        error = data.get("error") if isinstance(data, dict) and isinstance(data.get("error"), dict) else {}
        raise TryOnError(error.get("code") or "service_unavailable", error.get("message") or "", response.status_code)
    return data


def _payload(data):
    """The request object itself (top level, or wrapped as {"request": {...}} / {"data": {...}})."""
    for key in ("request", "data"):
        if isinstance(data.get(key), dict):
            return data[key]
    return data


def _call(method, path, **kwargs):
    try:
        response = requests.request(method, f"{settings.TRYON_API_BASE}{path}", headers=_headers(),
                                    timeout=(CONNECT_TIMEOUT, READ_TIMEOUT), **kwargs)
    except requests.RequestException as exc:
        raise TryOnError("network_error", str(exc)) from exc
    return _payload(_body(response))


def create_request(person, garments, *, garment_type, description="", product_id="", product_name="", external_id=""):
    """
    person: (filename, bytes, content_type); garments: [(filename, bytes, content_type)] (1 to 4).
    Returns the answer of the API (request_id, status "processing", credit_remaining ...).
    """
    files = [("person_image", person)] + [("garment_images[]", g) for g in garments]
    data = {"garment_type": garment_type, "description": description[:80], "product_id": str(product_id),
            "product_name": product_name[:150], "external_id": external_id}
    return _call("POST", "/tryon", data={k: v for k, v in data.items() if v}, files=files)


def get_request(request_id):
    """status is "processing", "done" (result_url is set) or "error"."""
    return _call("GET", f"/tryon/{int(request_id)}")
