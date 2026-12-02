"""The addresses the user writes, in one normal form for both sides (ADR-080, review of PR2)."""

from __future__ import annotations

from urllib.parse import urlsplit

import httpx
import pytest
from hypothesis import given
from hypothesis import strategies as st

from core.verification.links import (
    MAX_LINK_CHARS,
    MAX_LINKS,
    NOT_GIVEN_REFUSAL,
    exact_link,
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
        (f"{OFFER}.,", None),  # nothing trimmed: a tail stays part of the address (review 2)
        ("https://emplois.fictive.example/Offres/42?Ref=A#Haut", None),  # kept as written: below
        ("https://xn--strae-oqa.example/x", None),  # the fetcher's own ASCII form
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
        "https://emplois..fictive.example/1",  # an empty label
        "https://emplois.fictive.example./1",  # a final dot
        "https://café.fictive.example/1",  # a non-ASCII host (IDNA 2003 ≠ httpx's IDNA 2008)
        "https://straße.example/x",
        f"{OFFER} ",  # a white space, inside or at the end
        f" {OFFER}",
        "https://emplois.fictive.example/a b",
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


def test_a_link_is_given_only_exactly_in_its_normal_form() -> None:
    """Second review of PR2 (tightening): a check accepts only the exact normal form, which the
    plugin then fetches; another writing of the same address is refused, not rewritten."""
    given = frozenset(message_links(f"Voici l'offre : {OFFER}."))
    assert given == {OFFER} and link_given(OFFER, given) and exact_link(OFFER) == OFFER
    assert not link_given("https://EMPLOIS.fictive.example:443/offres/42", given)
    assert exact_link("https://EMPLOIS.fictive.example:443/offres/42") is None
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


@given(st.text(alphabet=".,;:!?)]}'\"»›… \t", min_size=1, max_size=40))
def test_a_tail_is_stripped_when_recording_and_refused_when_checking(tail: str) -> None:
    """Second review of PR2 (HIGH): the fetcher would send a tail the model adds to the server,
    hundreds of bytes per call. Recording reads the address out of a sentence; a check refuses
    any tail, white space included."""
    assert message_links(f"voir {OFFER}{tail.strip()} merci") == [OFFER]
    given = frozenset({OFFER})
    assert exact_link(OFFER + tail) != OFFER  # another address, or none
    assert not link_given(OFFER + tail, given)


def test_the_host_of_the_normal_form_is_the_one_the_fetcher_contacts() -> None:
    """Second review of PR2 (MEDIUM): « straße » is « strasse » in IDNA 2003 (Python's codec)
    but « xn--strae-oqa » in IDNA 2008 (httpx). A non-ASCII host has no normal form, and the
    ASCII one is read as httpx reads it."""
    assert normalise_link("https://straße.example/x") is None
    given = frozenset(message_links("Lis https://strasse.example/x et https://straße.example/y"))
    assert given == {"https://strasse.example/x"}
    assert not link_given("https://straße.example/x", given)
    for link in (OFFER, "https://xn--strae-oqa.example/x", "https://[2001:db8::1]:8080/a"):
        parts = urlsplit(link)
        assert exact_link(link) == link
        assert httpx.URL(link).raw_host.decode("ascii") == parts.hostname
