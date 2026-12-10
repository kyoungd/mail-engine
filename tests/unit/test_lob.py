"""The Lob client: submission payload/idempotency header, signed-webhook parsing,
event-type mapping. Transport is injected — no network."""

import hashlib
import hmac
import json
from datetime import UTC, datetime

import pytest

from seams.lob import BadWebhookSignature, LobPrintApi, _truncate_name
from seams.print_api import Recipient

FROM = {"name": "NMC", "address_line1": "1 Way", "address_city": "LA",
        "address_state": "CA", "address_zip": "90001"}
RECIPIENT = Recipient(
    name="Griffin's Plumbing", address_line1="3940 Laurel Canyon Blvd",
    city="Studio City", state="CA", zip_code="91604",
)


def _client(calls, secret="whsec_test"):
    def transport(url, body, headers):
        calls.append((url, json.loads(body), headers))
        return {"id": "psc_123"}
    return LobPrintApi("test_key", FROM, webhook_secret=secret, cost_cents=87,
                       transport=transport)


def test_submit_sends_idempotency_key_and_mailer_code():
    calls = []
    result = _client(calls).submit_piece("k7m2xq3vhp", {"front": "<h1>f</h1>", "back": "b"}, RECIPIENT)
    assert result.external_id == "psc_123"
    assert result.cost_cents == 87
    (url, payload, headers), = calls
    assert url.endswith("/postcards")
    assert headers["Idempotency-Key"] == "k7m2xq3vhp"
    assert payload["metadata"]["mailer_code"] == "k7m2xq3vhp"
    assert payload["merge_variables"]["mailer_code"] == "k7m2xq3vhp"
    assert payload["to"]["address_zip"] == "91604"
    assert payload["use_type"] == "marketing"
    assert payload["mail_type"] == "usps_first_class"


def test_render_proof_posts_and_returns_pdf_url():
    calls = []

    def transport(url, body, headers):
        calls.append((url, json.loads(body), headers))
        return {"id": "psc_proof", "url": "https://lob-proofs.test/psc_proof.pdf"}

    client = LobPrintApi("test_key", FROM, transport=transport)

    result = client.render_proof({"front": "<h1>{{mailer_code}}</h1>", "back": "b", "size": "6x9"})

    assert result.pdf_url == "https://lob-proofs.test/psc_proof.pdf"
    (url, payload, headers), = calls
    assert url.endswith("/postcards")
    assert payload["front"] == "<h1>{{mailer_code}}</h1>"
    assert payload["size"] == "6x9"
    assert payload["merge_variables"]["mailer_code"]      # a sample code so the QR renders
    assert headers["Authorization"].startswith("Basic ")  # uses the (test) key it was built with


def test_submit_truncates_recipient_name_to_lob_40_char_limit():
    calls = []
    long_name = Recipient(
        name="SEASON CONTROL HEATING AIR CONDITIONING INC",
        address_line1="7239 Canoga Ave", city="Canoga Park", state="CA",
        zip_code="91303",
    )
    _client(calls).submit_piece("k7m2xq3vhp", {"front": "f", "back": "b"}, long_name)
    (_, payload, _), = calls
    assert payload["to"]["name"] == "SEASON CONTROL HEATING AIR CONDITIONING"
    assert len(payload["to"]["name"]) <= 40


def test_truncate_name_cuts_at_word_boundary_never_mid_word():
    # limit falls inside "SPECIALISTS" -> the whole partial word is dropped
    assert (
        _truncate_name("ADVANCED HEATING AND AIR CONDITIONING SPECIALISTS INC")
        == "ADVANCED HEATING AND AIR CONDITIONING"
    )
    # short names pass through untouched
    assert _truncate_name("Griffin's Plumbing") == "Griffin's Plumbing"
    # a single word longer than the limit has no boundary to respect: hard cut
    assert _truncate_name("A" * 45) == "A" * 40
    # limit landing exactly on a space keeps every complete word before it
    assert _truncate_name("SEASON CONTROL HEATING AIR CONDITIONING INC") == (
        "SEASON CONTROL HEATING AIR CONDITIONING"
    )


def _signed(body: dict, secret="whsec_test", ts=None):
    raw = json.dumps(body).encode()
    ts = ts if ts is not None else str(int(datetime.now(UTC).timestamp() * 1000))
    sig = hmac.new(secret.encode(), f"{ts}.".encode() + raw, hashlib.sha256).hexdigest()
    return raw, {"Lob-Signature": sig, "Lob-Signature-Timestamp": ts}


def _webhook_body(event_type):
    return {
        "id": "evt_1",
        "date_created": "2026-07-11T18:00:00Z",
        "event_type": {"id": event_type},
        "body": {"metadata": {"mailer_code": "k7m2xq3vhp"}},
    }


def test_parse_webhook_maps_delivery_proxy_and_returned():
    client = _client([])
    for lob_type, ours in [
        ("postcard.processed_for_delivery", "piece.delivered"),
        ("postcard.returned_to_sender", "piece.returned"),
    ]:
        raw, headers = _signed(_webhook_body(lob_type))
        event = client.parse_webhook(raw, headers)
        assert event is not None
        assert event.type == ours
        assert event.payload["mailer_code"] == "k7m2xq3vhp"
        assert event.external_id == "evt_1"


def test_parse_webhook_ignores_untracked_event_types():
    raw, headers = _signed(_webhook_body("postcard.in_transit"))
    assert _client([]).parse_webhook(raw, headers) is None


def test_parse_webhook_rejects_bad_signature_and_stale_timestamp():
    client = _client([])
    raw, headers = _signed(_webhook_body("postcard.processed_for_delivery"),
                           secret="wrong_secret")
    with pytest.raises(BadWebhookSignature):
        client.parse_webhook(raw, headers)

    stale = str(int((datetime.now(UTC).timestamp() - 3600) * 1000))
    raw, headers = _signed(_webhook_body("postcard.processed_for_delivery"), ts=stale)
    with pytest.raises(BadWebhookSignature):
        client.parse_webhook(raw, headers)


QR_CREATIVE = {
    "front": "<h1>f</h1>",
    "back": "b",
    "size": "6x9",
    "qr": {"side": "back", "width_in": 1.2, "x_in": 0.6, "y_in": 4.4},
    "landing_url": "https://acme.pages.example/{{mailer_code}}",
}


def test_submit_with_a_qr_block_sends_the_cards_own_address():
    calls = []
    _client(calls).submit_piece("k7m2xq3vhp", QR_CREATIVE, RECIPIENT)
    (_, payload, _), = calls
    assert payload["qr_code"]["redirect_url"] == "https://acme.pages.example/k7m2xq3vhp"


def test_two_cards_get_two_addresses():
    calls = []
    client = _client(calls)
    client.submit_piece("k7m2xq3vhp", QR_CREATIVE, RECIPIENT)
    client.submit_piece("b4n8wd2rtz", QR_CREATIVE, RECIPIENT)
    addresses = [payload["qr_code"]["redirect_url"] for _, payload, _ in calls]
    assert addresses == [
        "https://acme.pages.example/k7m2xq3vhp",
        "https://acme.pages.example/b4n8wd2rtz",
    ]


def test_the_qr_block_and_landing_url_are_not_sent_as_they_are():
    calls = []
    _client(calls).submit_piece("k7m2xq3vhp", QR_CREATIVE, RECIPIENT)
    (_, payload, _), = calls
    assert "qr" not in payload
    assert "landing_url" not in payload


def test_submit_without_a_qr_block_is_identical_to_today():
    calls = []
    _client(calls).submit_piece("k7m2xq3vhp", {"front": "<h1>f</h1>", "back": "b"}, RECIPIENT)
    (_, payload, _), = calls
    assert set(payload) == {
        "to", "from", "front", "back", "size", "mail_type", "use_type",
        "merge_variables", "metadata",
    }


def test_a_qr_block_with_no_landing_url_sends_no_qr_code():
    calls = []
    creative = {k: v for k, v in QR_CREATIVE.items() if k != "landing_url"}
    _client(calls).submit_piece("k7m2xq3vhp", creative, RECIPIENT)
    (_, payload, _), = calls
    assert "qr_code" not in payload


def test_a_proof_with_a_qr_block_uses_the_sample_code():
    calls = []

    def transport(url, body, headers):
        calls.append((url, json.loads(body), headers))
        return {"id": "psc_proof", "url": "https://lob-proofs.test/psc_proof.pdf"}

    LobPrintApi("test_key", FROM, transport=transport).render_proof(QR_CREATIVE)
    (_, payload, _), = calls
    sample = payload["merge_variables"]["mailer_code"]
    assert payload["qr_code"]["redirect_url"] == f"https://acme.pages.example/{sample}"


def test_a_proof_without_a_qr_block_is_identical_to_today():
    calls = []

    def transport(url, body, headers):
        calls.append((url, json.loads(body), headers))
        return {"id": "psc_proof", "url": "https://lob-proofs.test/psc_proof.pdf"}

    LobPrintApi("test_key", FROM, transport=transport).render_proof(
        {"front": "f", "back": "b", "size": "6x9"}
    )
    (_, payload, _), = calls
    assert set(payload) == {
        "to", "from", "front", "back", "size", "mail_type", "use_type", "merge_variables",
    }


def test_the_fake_printer_records_the_creative_it_was_given():
    from seams.fakes import FakePrintApi

    fake = FakePrintApi()
    fake.submit_piece("k7m2xq3vhp", QR_CREATIVE, RECIPIENT)
    assert fake.creatives["k7m2xq3vhp"] == QR_CREATIVE


def test_the_qr_code_is_placed_from_the_top_left_corner_in_inches():
    """Pinned from a real proof on the test key, 2026-12-10: with `position: relative`
    the printer measures `top` and `left` from the top-left corner of the side."""
    calls = []
    _client(calls).submit_piece("k7m2xq3vhp", QR_CREATIVE, RECIPIENT)
    (_, payload, _), = calls
    assert payload["qr_code"] == {
        "position": "relative",
        "redirect_url": "https://acme.pages.example/k7m2xq3vhp",
        "width": "1.2",
        "top": "4.4",
        "left": "0.6",
        "pages": "back",
    }
