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
