"""The application e-mail as a ``.eml`` file, built in memory and never sent (ADR-081).

The standard library's ``email`` package builds it (``EmailMessage``, policy ``SMTP``, RFC 5322
and MIME): the user opens the file in his mail client, reads it and sends it himself. CERVEAU has
no tool that sends (ADR-036 D5, ADR-078).

- **Headers**: ``From`` (the identity, filled in by the plugin on the user's machine, never seen
  by a model), ``To`` (the offer's application address, or empty), ``Subject``
  (« Candidature — <poste> »), ``Date`` (the injected clock) and ``X-Unsent: 1``, which asks a
  client that knows it to open the message as a draft to send. A header value holding a line
  break (CR, LF, or any other line, control or format character, bidi controls included) is
  refused before anything is built: no value can add a header (« \\r\\nBcc: »). Nor may a value
  hold an RFC 2047 encoded word (« =? »): the ``email`` package decodes one when the header is
  set, so « =?utf-8?q?=0D=0ABcc=3A...?= » would carry the line break past the first check (review
  of PR3). Once built, the message is read back and its decoded ``From``, ``To`` and ``Subject``
  checked again. Non-ASCII text is encoded as RFC 2047 words.
- **Body**: plain text, UTF-8, quoted-printable; attachments in base64 (``application/pdf``).
- **Deterministic**: the same content gives the same bytes. The MIME boundary is a keyed digest
  of the content (the local key, as every digest of the plugin: a plain digest of
  identity-bearing bytes would confirm a guess), prefixed by ``=_``, which quoted-printable and
  base64 never write.

Errors name the header, never its value (the MCP adapter journals error texts).
"""

from __future__ import annotations

import hashlib
import hmac
import re
import unicodedata
from dataclasses import dataclass
from datetime import datetime
from email import message_from_bytes
from email.headerregistry import Address
from email.message import EmailMessage
from email.policy import SMTP, default
from email.utils import format_datetime

# CR, LF and every other control character (Cc: U+0000-U+001F, U+007F-U+009F), the line and
# paragraph separators (U+2028, U+2029) and the format characters (Cf: bidi controls, zero-width
# characters): none may reach a header.
_HIDDEN = frozenset({"Cc", "Cf", "Zl", "Zp"})
ENCODED_WORD = "=?"  # the start of an RFC 2047 encoded word, decoded when a header is set
CHECKED = ("From", "To", "Subject")  # the headers a value of the offer or the profile reaches
_ADDRESS = re.compile(r"^[A-Za-z0-9._%+-]{1,64}@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,24}$")
MAX_SUBJECT_CHARS = 200
APPLICATION = "Candidature — "
REMINDER = "Relance : candidature — "


class EmlError(Exception):
    """The e-mail cannot be built as asked; the message names a header, never a value."""


@dataclass(frozen=True)
class Attachment:
    filename: str  # ASCII, without a path
    data: bytes


@dataclass(frozen=True)
class Draft:
    """What the e-mail holds, the identity already filled in by the plugin."""

    sender_name: str
    sender_address: str
    to: str | None
    subject: str
    body: str
    attachments: tuple[Attachment, ...]
    written_at: datetime  # aware: the ``Date`` header


def header_value(name: str, value: str) -> str:
    """``value`` as a header may carry it: no line break, no control or format character, no
    encoded word."""
    if ENCODED_WORD in value or any(unicodedata.category(ch) in _HIDDEN for ch in value):
        raise EmlError(
            f"en-tête {name} refusé : retour à la ligne, caractère de contrôle ou mot encodé"
        )
    return value


def address(name: str, value: str) -> str:
    """An e-mail address, plain and bounded (``local@domain.tld``)."""
    if not _ADDRESS.match(header_value(name, value)):
        raise EmlError(f"en-tête {name} refusé : adresse e-mail invalide")
    return value


def subject(position: str, reminder: bool = False) -> str:
    """« Candidature — <poste> », or the reminder's subject; the position on one line."""
    title = " ".join(header_value("Subject", position).split())
    if not title:
        raise EmlError("en-tête Subject refusé : poste vide")
    text = (REMINDER if reminder else APPLICATION) + title
    return text[:MAX_SUBJECT_CHARS]


def _boundary(key: bytes, draft: Draft) -> str:
    digest = hmac.new(key, digestmod=hashlib.sha256)
    for part in (
        draft.sender_name,
        draft.sender_address,
        draft.to or "",
        draft.subject,
        draft.body,
        draft.written_at.isoformat(),
    ):
        digest.update(part.encode("utf-8") + b"\x00")
    for attachment in draft.attachments:
        digest.update(attachment.filename.encode("ascii") + b"\x00" + attachment.data + b"\x00")
    return "=_cerveau_" + digest.hexdigest()[:40]


def build_eml(draft: Draft, key: bytes) -> bytes:
    """The ``.eml`` bytes of ``draft`` (CRLF line ends, RFC 5322); an ``EmlError`` when a header
    would carry a line break or an address is not one."""
    name = header_value("From", draft.sender_name)
    sender = address("From", draft.sender_address)
    to = None if draft.to is None else address("To", draft.to)
    title = header_value("Subject", draft.subject)
    if draft.written_at.tzinfo is None:
        raise EmlError("en-tête Date refusé : heure sans fuseau")
    message = EmailMessage(policy=SMTP)
    message["From"] = Address(display_name=name, addr_spec=sender)
    message["To"] = "" if to is None else str(Address(addr_spec=to))
    message["Subject"] = title
    message["Date"] = format_datetime(draft.written_at)
    message["X-Unsent"] = "1"
    message.set_content(draft.body, charset="utf-8", cte="quoted-printable")
    for attachment in draft.attachments:
        message.add_attachment(
            attachment.data,
            maintype="application",
            subtype="pdf",
            filename=header_value("Content-Disposition", attachment.filename),
        )
    if draft.attachments:
        message.set_boundary(_boundary(key, draft))
    data = message.as_bytes(policy=SMTP)
    _read_back(data)
    return data


def _read_back(data: bytes) -> None:
    """The headers as a mail client decodes them: still one line each, no control character
    (the check of the values, again, after RFC 2047 decoding)."""
    parsed = message_from_bytes(data, policy=default)
    for name in CHECKED:
        try:
            decoded = str(parsed[name])
        except ValueError:  # the parser refuses an address holding CR or LF
            raise EmlError(f"en-tête {name} refusé : retour à la ligne après décodage") from None
        header_value(name, decoded)


__all__ = [
    "APPLICATION",
    "ENCODED_WORD",
    "REMINDER",
    "Attachment",
    "Draft",
    "EmlError",
    "address",
    "build_eml",
    "header_value",
    "subject",
]
