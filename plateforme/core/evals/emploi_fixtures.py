"""Fixtures of the emploi pack's evals for offers (ADR-080): the offers a case pasted before the
run, and the fake web a link reads.

The fake web serves the case's pages and redirections through ``httpx.MockTransport`` after a
fake DNS that names a public address for the hosts the case lists only; ``robots.txt`` answers
404 (everything allowed). The real reader (``WebReader``) runs on it, with the domain's denylist,
so a redirection to a denied site is refused at the hop. No request leaves the machine.
"""

from __future__ import annotations

from collections.abc import AsyncIterator, Sequence
from datetime import date
from pathlib import Path

import httpx

from core.emploi.applications import application_id
from core.emploi.offer import offer_id
from core.evals.cases import EmploiFixture
from plugins.emploi.applications import ApplicationStore
from plugins.emploi.offer_tools import Fetcher
from plugins.emploi.offers import OfferStore
from plugins.web_research.fetcher import WebReader

PUBLIC_V4 = "93.184.215.14"


async def _streamed(body: bytes) -> AsyncIterator[bytes]:
    yield body  # read as a stream, as the reader reads a real page


def place_offers(fixture: EmploiFixture, home: Path, read_on: date) -> None:
    """The case's offers in the store of ``home``, as if the user had pasted them (on the case's
    ``lu_le`` when it gives one), then its applications (ADR-081)."""
    store = OfferStore(home)
    for text in fixture.offres:
        store.add(text, "coller", None, (fixture.lu_le or read_on).isoformat())
    place_applications(fixture, home, read_on)


def place_applications(fixture: EmploiFixture, home: Path, today: date) -> None:
    """The case's applications, as the user recorded them; one already there is left as the run
    made it (the toolbox opens once per request)."""
    store = ApplicationStore(home)
    for found in fixture.candidatures:
        offre_id = offer_id(fixture.offres[found.offre])
        if store.get(application_id(offre_id)) is not None:
            continue
        last = (found.le or today).isoformat()
        key = store.create(offre_id, last).id
        if found.envoyee_le is not None:
            store.change(key, "envoyee", found.envoyee_le.isoformat(), last, sent=True)
        if found.statut_le is not None:  # a status after the sending (the fixture checks it)
            store.change(key, found.statut, found.statut_le.isoformat(), last)


def offer_web(fixture: EmploiFixture) -> Fetcher:
    """A reader on the case's fake web, with the denylist the plugin gives it."""
    pages = {httpx.URL(url): text for url, text in fixture.liens.items()}
    moves = {httpx.URL(url): target for url, target in fixture.redirections.items()}
    hosts = {url.host for url in (*pages, *moves)}

    def respond(request: httpx.Request) -> httpx.Response:
        url = request.url.copy_with(host=request.headers["host"])
        if url in moves:
            return httpx.Response(302, headers={"location": moves[url]})
        if url in pages:
            body = pages[url].encode("utf-8")
            kind = {"content-type": "text/plain; charset=utf-8"}
            return httpx.Response(200, headers=kind, content=_streamed(body))
        return httpx.Response(404)

    async def resolve(host: str, port: int) -> Sequence[str]:
        if host not in hosts:
            raise OSError("name not found")
        return [PUBLIC_V4]

    def fetcher(denylist: frozenset[str]) -> WebReader:
        return WebReader(
            resolver=resolve, transport=httpx.MockTransport(respond), denylist=denylist
        )

    return fetcher


__all__ = ["offer_web", "place_applications", "place_offers"]
