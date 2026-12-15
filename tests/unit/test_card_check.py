import json
from pathlib import Path

import pytest

from service.card_check import check_card

CREATIVE_DIR = Path(__file__).resolve().parents[2] / "creative"


def _side(width: str = "9.25in", height: str = "6.25in", inner: str = "") -> str:
    return (
        f"<html><body style='margin:0;width:{width};height:{height};"
        f"font-family:Helvetica,Arial,sans-serif;font-size:18pt'>{inner}</body></html>"
    )


def _card(**overrides) -> dict:
    card = {
        "front": _side(inner="<h1 style='font-size:54pt'>A leak will not wait.</h1>"),
        "back": _side(inner="<p>See it work: example.com/?r={{mailer_code}}</p>"),
        "size": "6x9",
        "mail_type": "usps_first_class",
        "qr": {"side": "back", "width_in": 1.2, "x_in": 0.6, "y_in": 4.4},
    }
    card.update(overrides)
    return card


def _names(problems) -> set[str]:
    return {p.name for p in problems}


def _one(problems, name: str):
    matching = [p for p in problems if p.name == name]
    assert len(matching) == 1, problems
    return matching[0]


def test_a_clean_card_has_no_problems():
    assert check_card(_card()) == []


def test_a_clean_4x6_card_has_no_problems():
    card = _card(
        size="4x6",
        front=_side("6.25in", "4.25in", "<h1>A leak will not wait.</h1>"),
        back=_side("6.25in", "4.25in", "<p>example.com/?r={{mailer_code}}</p>"),
    )
    assert check_card(card) == []


def test_unknown_size_refuses():
    problem = _one(check_card(_card(size="5x7")), "unknown_size")
    assert problem.refuses


def test_missing_side_refuses_and_names_the_side():
    problem = _one(check_card(_card(front="  ")), "missing_side")
    assert problem.refuses
    assert problem.side == "front"


def test_wrong_dimensions_refuses_and_names_the_side():
    card = _card(front=_side("6.25in", "4.25in", "<h1>A leak will not wait.</h1>"))
    problem = _one(check_card(card), "wrong_dimensions")
    assert problem.refuses
    assert problem.side == "front"


def test_a_body_with_no_stated_dimensions_is_wrong_dimensions():
    card = _card(front="<html><body><h1>A leak will not wait.</h1></body></html>")
    assert _one(check_card(card), "wrong_dimensions").side == "front"


def test_no_mailer_code_refuses():
    card = _card(back=_side(inner="<p>See it work: example.com</p>"))
    problem = _one(check_card(card), "no_mailer_code")
    assert problem.refuses


def test_the_code_printed_alone_is_not_a_web_address():
    card = _card(back=_side(inner="<p>Code: {{mailer_code}}</p>"))
    assert "no_mailer_code" in _names(check_card(card))


def test_the_code_on_the_front_only_does_not_count():
    card = _card(
        front=_side(inner="<p>example.com/?r={{mailer_code}}</p>"),
        back=_side(inner="<p>Call us.</p>"),
    )
    assert "no_mailer_code" in _names(check_card(card))


def test_unknown_merge_variable_refuses_and_names_it():
    card = _card(
        back=_side(inner="<p>Hi {{first_name}}, example.com/?r={{mailer_code}}</p>")
    )
    problem = _one(check_card(card), "unknown_merge_variable")
    assert problem.refuses
    assert "first_name" in problem.detail


def test_small_type_is_advice_not_a_refusal():
    card = _card(
        back=_side(
            inner="<p>example.com/?r={{mailer_code}}</p>"
            "<p style='font-size:11pt'>Lic. 123456</p>"
        )
    )
    problem = _one(check_card(card), "type_too_small")
    assert not problem.refuses
    assert problem.side == "back"


def test_twelve_point_type_passes():
    card = _card(
        back=_side(
            inner="<p>example.com/?r={{mailer_code}}</p>"
            "<p style='font-size:12pt'>Lic. 123456</p>"
        )
    )
    assert check_card(card) == []


def test_small_type_in_pixels_is_caught():
    card = _card(
        back=_side(
            inner="<p>example.com/?r={{mailer_code}}</p>"
            "<p style='font-size:12px'>Lic. 123456</p>"
        )
    )
    assert "type_too_small" in _names(check_card(card))


@pytest.mark.parametrize(
    "inner",
    [
        "<script src='https://cdn.example.com/a.js'></script>",
        "<link rel='stylesheet' href='https://fonts.example.com/css'>",
        "<img src='https://img.example.com/logo.png'>",
        "<div style='background:url(https://img.example.com/bg.png)'></div>",
    ],
)
def test_a_resource_from_another_site_is_advice(inner):
    card = _card(front=_side(inner=inner))
    problem = _one(check_card(card), "external_resource")
    assert not problem.refuses
    assert problem.side == "front"


def test_an_inline_image_is_not_an_external_resource():
    card = _card(front=_side(inner="<img src='data:image/png;base64,AAAA'>"))
    assert check_card(card) == []


def _existing_cards() -> list[Path]:
    return sorted(p.parent for p in CREATIVE_DIR.glob("*/variant.json"))


@pytest.mark.parametrize("folder", _existing_cards(), ids=lambda p: p.name)
def test_no_existing_card_is_refused(folder: Path):
    meta = json.loads((folder / "variant.json").read_text())
    card = {
        "front": (folder / "front.html").read_text(),
        "back": (folder / "back.html").read_text(),
        "size": meta.get("size", "4x6"),
        "mail_type": meta.get("mail_type", "usps_first_class"),
    }
    assert [p for p in check_card(card) if p.refuses] == []


# --- 2.1 the starting layouts ---------------------------------------------------


def _starting_layouts() -> list[Path]:
    return sorted(p.parent for p in (CREATIVE_DIR / "starting").glob("*/variant.json"))


def _from_folder(folder: Path) -> dict:
    meta = json.loads((folder / "variant.json").read_text())
    return {
        "front": (folder / "front.html").read_text(),
        "back": (folder / "back.html").read_text(),
        **{k: meta[k] for k in ("size", "mail_type", "qr", "offer_code") if k in meta},
    }


def test_there_are_two_starting_layouts():
    assert [p.name for p in _starting_layouts()] == ["headline-led", "offer-led"]


@pytest.mark.parametrize("mode", ["page", "call", "both"])
@pytest.mark.parametrize("folder", _starting_layouts(), ids=lambda p: p.name)
def test_a_starting_layout_has_no_problems_at_all(folder: Path, mode: str):
    assert check_card(_from_folder(folder), mode) == []


# --- 2.2 how the reader responds ------------------------------------------------


def _call_card(**overrides) -> dict:
    card = _card(
        back=_side(inner="<p>Call (555) 555-0100 and mention code ESTIMATE.</p>"),
        offer_code="ESTIMATE",
    )
    del card["qr"]
    card.update(overrides)
    return card


def test_the_default_mode_is_page():
    card = _card(back=_side(inner="<p>Call us.</p>"))
    assert _names(check_card(card)) == _names(check_card(card, "page"))
    assert "no_mailer_code" in _names(check_card(card))


def test_a_page_card_with_no_qr_block_is_advised():
    card = _card()
    del card["qr"]
    problem = _one(check_card(card, "page"), "no_qr")
    assert not problem.refuses


def test_a_call_card_with_its_code_passes():
    assert check_card(_call_card(), "call") == []


def test_a_call_card_with_no_web_address_is_not_refused_for_that():
    assert "no_mailer_code" not in _names(check_card(_call_card(), "call"))


def test_a_call_card_is_not_advised_to_carry_a_qr_code():
    assert "no_qr" not in _names(check_card(_call_card(), "call"))


def test_a_call_card_with_no_offer_code_is_advised_not_refused():
    card = _call_card()
    del card["offer_code"]
    problem = _one(check_card(card, "call"), "no_offer_code")
    assert not problem.refuses
    assert problem.side == "back"


def test_a_call_card_whose_code_is_not_printed_on_the_back_is_refused():
    card = _call_card(back=_side(inner="<p>Call (555) 555-0100.</p>"))
    assert _one(check_card(card, "call"), "no_offer_code").refuses


def test_an_offer_code_on_the_front_only_does_not_count():
    card = _call_card(
        front=_side(inner="<h1>Mention code ESTIMATE.</h1>"),
        back=_side(inner="<p>Call (555) 555-0100.</p>"),
    )
    assert "no_offer_code" in _names(check_card(card, "call"))


def test_an_offer_code_inside_a_tag_is_not_printed_text():
    card = _call_card(back=_side(inner="<p class='ESTIMATE'>Call (555) 555-0100.</p>"))
    assert "no_offer_code" in _names(check_card(card, "call"))


def test_a_page_card_needs_no_offer_code():
    assert "no_offer_code" not in _names(check_card(_card(), "page"))


def test_a_both_card_needs_the_web_address_and_the_offer_code():
    neither = _card(back=_side(inner="<p>Call (555) 555-0100.</p>"))
    assert {"no_mailer_code", "no_offer_code"} <= _names(check_card(neither, "both"))

    both = _card(
        back=_side(
            inner="<p>example.com/?r={{mailer_code}}</p><p>Mention code ESTIMATE.</p>"
        ),
        offer_code="ESTIMATE",
    )
    assert check_card(both, "both") == []


def test_an_unknown_response_mode_is_an_error():
    with pytest.raises(ValueError):
        check_card(_card(), "email")


# --- 2.2 what may not be on a card ----------------------------------------------


@pytest.mark.parametrize(
    "inner",
    [
        "<script>alert(1)</script>",
        "<script src='https://cdn.example.com/a.js'></script>",
        "<iframe src='https://example.com'></iframe>",
        "<object data='https://example.com/a.swf'></object>",
        "<embed src='https://example.com/a.swf'>",
        "<form action='https://example.com/post'><input name='q'></form>",
        "<base href='https://example.com/'>",
        "<meta http-equiv='refresh' content='0;url=https://example.com'>",
        "<img src='data:image/png;base64,AAAA' onerror='alert(1)'>",
        "<p onclick='alert(1)'>Call us.</p>",
        "<a href='javascript:alert(1)'>Call us.</a>",
        "<a href=' JavaScript:alert(1)'>Call us.</a>",
        "<img src='http://img.example.com/logo.png'>",
        "<img src='//img.example.com/logo.png'>",
        "<img src='file:///etc/passwd'>",
        "<img src='logo.png'>",
        "<div style='background:url(http://img.example.com/bg.png)'></div>",
        "<div style='background:url(javascript:alert(1))'></div>",
    ],
)
@pytest.mark.parametrize("mode", ["page", "call", "both"])
def test_active_content_is_refused_in_every_mode(inner: str, mode: str):
    card = _card(front=_side(inner=inner))
    problem = _one(check_card(card, mode), "active_content")
    assert problem.refuses
    assert problem.side == "front"


@pytest.mark.parametrize(
    "inner",
    [
        "<img src='https://img.example.com/logo.png'>",
        "<img src='data:image/png;base64,AAAA'>",
        "<link rel='stylesheet' href='https://fonts.example.com/css'>",
        "<div style='background:url(https://img.example.com/bg.png)'></div>",
        "<meta charset='utf-8'>",
        "<p>Online at example.com, on-call day and night.</p>",
    ],
)
def test_inert_content_is_not_active_content(inner: str):
    card = _card(front=_side(inner=inner))
    assert "active_content" not in _names(check_card(card))


def test_one_side_names_every_kind_of_active_content_once():
    card = _card(
        front=_side(inner="<script>a()</script><p onclick='b()'>x</p><img src='c.png'>")
    )
    problem = _one(check_card(card), "active_content")
    for expected in ("<script>", "onclick", "c.png"):
        assert expected in problem.detail
