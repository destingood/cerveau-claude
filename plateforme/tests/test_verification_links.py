"""The addresses the user writes, in one normal form for both sides (ADR-080, review of PR2)."""

from __future__ import annotations

import pytest
from hypothesis import given
from hypothesis import strategies as st

from core.verification.links import (
    MAX_LINK_CHARS,
    MAX_LINKS,
    NOT_GIVEN_REFUSAL,
    link_call,
    link_given,
    message_links,
    normalise_link,
)

OFFER = "https://emplois.fictive.example/offres/42"


@pytest.mark.parametrize(
    ("raw", "link"),
    [
        (OFFER, OFFER),
        ("HTTPS://Emplois.FICTIVE.example/offres/42", OFFER),  # scheme and host in lower case
        ("https://emplois.fictive.example:443/offres/42", OFFER),  # the default port dropped
        ("http://emplois.fictive.example:80/a", "http://emplois.fictive.example/a"),
        ("https://emplois.fictive.example:8443/a", "https://emplois.fictive.example:8443/a"),
        (f"{OFFER}.", OFFER),  # the punctuation that closes a sentence
        (f"{OFFER}),", OFFER),
        (f"{OFFER}…»", OFFER),
        ("https://emplois.fictive.example/Offres/42?Ref=A#Haut", None),  # kept as written: below
        ("https://café.fictive.example/1", "https://xn--caf-dma.fictive.example/1"),  # IDNA
        ("https://[2001:db8::1]/offre", "https://[2001:db8::1]/offre"),
        ("https://[2001:db8::1]:8080/offre", "https://[2001:db8::1]:8080/offre"),
    ],
)
def test_an_address_has_one_normal_form(raw: str, link: str | None) -> None:
    assert normalise_link(raw) == (raw if link is None else link)


@pytest.mark.parametrize(
    "raw",
    [
        "ftp://emplois.fictive.example/1",  # another scheme
        "https://jeanne@emplois.fictive.example/1",  # credentials in the address
        "https://emplois.fictive.example\\@autre.example/1",  # a backslash, read apart by parsers
        "https://emplois.fictive.example:99999/1",  # a port out of range
        "https://emplois..fictive.example/1",  # an empty label IDNA refuses
        "https:///offres/1",  # no host
        "https://" + "a" * MAX_LINK_CHARS,  # longer than the url argument allows
        "",
        "...",
    ],
)
def test_an_address_without_normal_form_is_never_read(raw: str) -> None:
    assert normalise_link(raw) is None
    assert not link_given(raw, frozenset({raw}))


def test_the_links_of_a_message_are_found_once_and_in_order() -> None:
    message = (
        f"Lis cette offre : {OFFER}. Et celle-ci (https://autre.fictive.example/7), "
        f"puis encore HTTPS://EMPLOIS.fictive.example/offres/42 ; pas ftp://x.example/ ni "
        "https://jeanne@emplois.fictive.example/1"
    )
    assert message_links(message) == [OFFER, "https://autre.fictive.example/7"]
    assert message_links("Aucun lien ici, 25 000 €.") == []
    many = " ".join(f"https://fictive.example/{n}" for n in range(MAX_LINKS + 5))
    assert len(message_links(many)) == MAX_LINKS


def test_a_link_is_given_only_by_its_normal_form() -> None:
    given = frozenset(message_links(f"Voici l'offre : {OFFER}."))
    assert link_given("https://EMPLOIS.fictive.example:443/offres/42", given)
    assert not link_given(f"{OFFER}?nom=Camille", given)  # a profile fact in the query
    assert not link_given("https://emplois.fictive.example/offres/43", given)
    assert not link_given(OFFER, None)  # no proof at all: refused
    assert not link_given(OFFER, frozenset())
    assert not link_given(42, given)


def test_only_a_link_call_of_offres_is_a_link_call() -> None:
    assert link_call("offres", {"mode": "lien", "url": OFFER}) == OFFER
    assert link_call("offres", {"mode": "lien"}) == ""  # no address: refused downstream
    assert link_call("offres", {"mode": "lien", "url": 3}) == ""
    assert link_call("offres", {"mode": "coller", "texte": "Vendeur"}) is None  # unaffected
    assert link_call("offres", None) is None
    assert link_call("web_read", {"mode": "lien", "url": OFFER}) is None
    assert "coller le texte" in NOT_GIVEN_REFUSAL


@given(st.sampled_from(["", ".", ")", "»", "…", ".)"]), st.booleans())
def test_both_sides_agree_whatever_the_closing_punctuation(tail: str, upper: bool) -> None:
    written = (OFFER.upper().replace("/OFFRES/", "/offres/") if upper else OFFER) + tail
    assert normalise_link(written) == normalise_link(OFFER) == OFFER
