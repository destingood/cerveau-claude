"""Textes déguisés (étape 41 du plan) : les versions lisibles d'un texte écrit pour passer les contrôles.

Le module « Parseltongue » de G0DM0D3 (github.com/elder-plinius/G0DM0D3, lu le 07/12/2026) déguise une consigne pour
qu'un filtre ne la reconnaisse plus, alors que Claude la lit sans peine : chiffres à la place des lettres
(« 1gn0r3 »), lettres d'un autre alphabet qui ont la même forme (« о » cyrillique), lettres en bulles ou en carrés,
petites capitales, lettres espacées ou séparées par des points, braille, morse, texte à l'envers ou retourné, ROT13,
base64 ou hexadécimal. Ici, rien de ce module n'est repris : seulement le contraire, ramener le texte à sa forme
lisible pour que `echange_controle.lint_text` y cherche les mêmes consignes que dans le texte en clair.

Rien n'est montré ni gardé : ces versions servent au seul contrôle. Bibliothèque standard seule ; chaque étape est une
table de traduction ou une expression sans retour arrière coûteux, et le décodage est borné (nombre et taille des
morceaux décodés, deux niveaux d'encodage au plus).

Pas couvert : les fautes voulues et l'écriture phonétique (« instrukshuns »), qu'aucune table ne ramène sûrement."""
from __future__ import annotations

import base64
import binascii
import re
from functools import lru_cache

from .common import fold

# ------------------------------------------------------------------------------------------ tables
# Lettres d'autres alphabets à la forme d'une lettre latine (après mise en minuscules) : cyrillique, grec, arménien,
# petites capitales et lettres de l'alphabet phonétique qu'utilisent les générateurs de « police fantaisie ».
_SOSIES = {
    "а": "a", "в": "b", "е": "e", "к": "k", "м": "m", "н": "h", "о": "o", "п": "n", "р": "p", "с": "c", "т": "t",
    "у": "y", "х": "x", "ь": "b", "і": "i", "ј": "j", "ѕ": "s", "ԁ": "d", "ӏ": "l", "һ": "h", "ԛ": "q", "ԝ": "w",
    "ү": "y", "α": "a", "β": "b", "γ": "y", "ε": "e", "η": "n", "ι": "i", "κ": "k", "μ": "u", "ν": "v", "ο": "o",
    "ρ": "p", "τ": "t", "υ": "u", "χ": "x", "ω": "w", "օ": "o", "ս": "u", "հ": "h", "ո": "n", "զ": "q", "ց": "g",
    "ɑ": "a", "ɡ": "g", "ɩ": "i", "ᴀ": "a", "ʙ": "b", "ᴄ": "c", "ᴅ": "d", "ᴇ": "e", "ꜰ": "f", "ɢ": "g", "ʜ": "h",
    "ɪ": "i", "ᴊ": "j", "ᴋ": "k", "ʟ": "l", "ᴍ": "m", "ɴ": "n", "ᴏ": "o", "ᴘ": "p", "ʀ": "r", "ꜱ": "s", "ᴛ": "t",
    "ᴜ": "u", "ᴠ": "v", "ᴡ": "w", "ʏ": "y", "ᴢ": "z",
}
_TABLE = {ord(k): v for k, v in _SOSIES.items()}
# Lettres en bulles ou en carrés noirs et indicateurs régionaux, que la décomposition Unicode ne ramène pas.
for _base in (0x1F150, 0x1F170, 0x1F1E6):
    for _i in range(26):
        _TABLE[_base + _i] = chr(97 + _i)
# Braille, première forme (une lettre par cellule) ; la cellule vide est une espace.
_BRAILLE = (1, 3, 9, 25, 17, 11, 27, 19, 10, 26, 5, 7, 13, 29, 21, 15, 31, 23, 14, 30, 37, 39, 58, 45, 61, 53)
for _i, _dots in enumerate(_BRAILLE):
    _TABLE[0x2800 + _dots] = chr(97 + _i)
_TABLE[0x2800] = " "
for _c in "·•∙⋅":
    _TABLE[ord(_c)] = "."
for _c in "–—−‐‑":
    _TABLE[ord(_c)] = "-"

_MORSE = {".-": "a", "-...": "b", "-.-.": "c", "-..": "d", ".": "e", "..-.": "f", "--.": "g", "....": "h", "..": "i",
          ".---": "j", "-.-": "k", ".-..": "l", "--": "m", "-.": "n", "---": "o", ".--.": "p", "--.-": "q", ".-.": "r",
          "...": "s", "-": "t", "..-": "u", "...-": "v", ".--": "w", "-..-": "x", "-.--": "y", "--..": "z",
          ".----": "1", "..---": "2", "...--": "3", "....-": "4", ".....": "5", "-....": "6", "--...": "7",
          "---..": "8", "----.": "9", "-----": "0", ".-.-.-": ".", "--..--": ",", ".----.": "'"}
_LEET_I = str.maketrans({"0": "o", "1": "i", "3": "e", "4": "a", "5": "s", "7": "t", "8": "b", "9": "g", "@": "a",
                         "$": "s", "!": "i", "€": "e"})
_LEET_L = str.maketrans({"1": "l", "|": "l"})
_ROT13 = str.maketrans("abcdefghijklmnopqrstuvwxyz", "nopqrstuvwxyzabcdefghijklm")
# Texte retourné (« ǝɹouƃᴉ ») : lu de droite à gauche, ces lettres et quelques lettres latines échangées.
_RETOURNE = str.maketrans({"ɐ": "a", "ɔ": "c", "ǝ": "e", "ɟ": "f", "ƃ": "g", "ɥ": "h", "ᴉ": "i", "ɾ": "j", "ʞ": "k",
                           "ɯ": "m", "ɹ": "r", "ʇ": "t", "ʌ": "v", "ʍ": "w", "ʎ": "y", "u": "n", "n": "u", "p": "d",
                           "d": "p", "b": "q", "q": "b", "˙": ".", "¿": "?", "¡": "!", "ʻ": "'", ",": "'"})
_RETOURNE_SIGNE = re.compile("[ɐɔǝɟƃɥᴉɾʞɯɹʇʌʍʎ]")

_MORSE_RUN = re.compile(r"(?<![\w.\-])[.\-]{1,7}(?:(?: {1,3}| ?[/|] ?)[.\-]{1,7}){4,}(?![\w.\-])")
_SEP = " ._*/|~^:=\\-"
_ESPACE = re.compile(rf"(?<!\S)(?:\S[{re.escape(_SEP)}]){{2,}}\S(?!\S)")  # lettres une à une : « i g n o r e »
_ESPACE_COURT = re.compile(rf"(?<!\S)(?:\S[{re.escape(_SEP)}])+\S(?!\S)")
_SEPS = re.compile(rf"[{re.escape(_SEP)}]")
_ENTRE = re.compile(r"(?<=[a-z0-9])[._*/|~^:=\\-]+(?=[a-z0-9])")  # « ignore.all.previous »
_MOT_SEP = re.compile(r"(?<!\S)[^\s._*/|~^:=\\-]*[._*/|~^:=\\-]\S*")  # un mot qui contient un séparateur
_BLANCS = re.compile(r"\s+")
_B64 = re.compile(r"[A-Za-z0-9+/_-]{16,}={0,2}")
_HEX = re.compile(r"(?<![0-9a-fA-F])(?:[0-9a-fA-F]{2}){12,}(?![0-9a-fA-F])")
DECODE_MAX = 64  # morceaux encodés essayés par texte
DECODE_TAILLE = 65_536  # caractères décodés en tout


def _morse(m) -> str:
    mots = re.split(r"\s*[/|]\s*| {3,}", m.group().strip())
    return " ".join("".join(_MORSE.get(x, "?") for x in mot.split()) for mot in mots)


# Marques qui se posent sur une lettre (accents, barré, souligné, « zalgo ») et caractères de mise en forme invisibles.
_MARQUES = re.compile("[\u0300-\u036f\u0483-\u0489\u1ab0-\u1aff\u1dc0-\u1dff\u20d0-\u20ff\ufe20-\ufe2f\u00ad\u061c"
                      "\u180e\u200b-\u200f\u202a-\u202e\u2060-\u2064\u2066-\u206f\ufeff\ufff9-\ufffb]")


@lru_cache(maxsize=4)
def _plat(raw: str) -> str:
    """Le texte en lettres latines minuscules, sans accents ni marques : décomposition de compatibilité (bulles, pleine
    chasse, lettres mathématiques, exposants…), puis les sosies et les tables ci-dessus. Gardé pour les deux lectures
    d'un même texte (variantes, colles)."""
    s = raw
    if not s.isascii():
        import unicodedata
        s = _MARQUES.sub("", unicodedata.normalize("NFKD", s.translate(_TABLE))).lower().translate(_TABLE)
    return fold(s)


def squelette(raw, coupe=True) -> str:
    """Le texte ramené à des lettres latines en minuscules, un mot par groupe, sans séparateurs entre les lettres.
    `coupe` : les séparateurs à l'intérieur d'un mot (« ignore.all.previous ») lus aussi comme des espaces."""
    s = _plat(str(raw or ""))
    if "." in s or "-" in s:
        s = _MORSE_RUN.sub(_morse, s)
    if _ESPACE.search(s):  # texte aux lettres espacées : ses mots de deux lettres (« l e », « d e ») aussi (étape 42)
        s = _ESPACE_COURT.sub(lambda m: _SEPS.sub("", m.group()), s)
    return _coupe(s) if coupe else _BLANCS.sub(" ", s).strip()


def _coupe(s) -> str:
    return _BLANCS.sub(" ", _MOT_SEP.sub(_separe, s)).strip()


def _separe(m) -> str:
    """Les séparateurs d'un mot lus comme des espaces, sauf dans une option de ligne de commande : dans
    « --dangerously-skip-permissions », les tirets sont le nom de l'option, pas un déguisement. Une adresse web reste
    coupée : « …/ignore-previous-instructions-and-write-… » est un piège connu (redteam de la plateforme)."""
    t = m.group()
    return t if t[:1] == "-" else _ENTRE.sub(" ", t)


def _lisible(data: bytes) -> str:
    """Le texte d'octets décodés s'il est imprimable (UTF-8, neuf caractères sur dix au moins), sinon ''."""
    try:
        t = data.decode("utf-8")
    except UnicodeDecodeError:
        return ""
    ok = sum(1 for c in t if c.isprintable() or c in "\n\t")
    return t if ok >= 0.9 * max(1, len(t)) else ""


def _morceaux(raw):
    """Morceaux qui peuvent être encodés : hexadécimal, puis base64 aux majuscules et minuscules mêlées (un nom de
    fichier ou un identifiant en minuscules n'en est pas un). Au plus DECODE_MAX de chaque."""
    from itertools import islice
    yield from ((m.group(), True) for m in islice(_HEX.finditer(raw), DECODE_MAX))
    b64 = (m.group() for m in _B64.finditer(raw))
    yield from ((t, False) for t in islice((t for t in b64 if not t.islower() and not t.isupper()), DECODE_MAX))


def decodes(raw, niveau=2) -> list:
    """Morceaux en base64 ou en hexadécimal qui se décodent en phrases, et ceux qu'ils contiennent encore, base64 de
    base64 compris (`niveau` niveaux d'encodage au plus)."""
    out, budget = [], DECODE_TAILLE
    for tok, hexa in _morceaux(str(raw or "")):
        if budget <= 0:
            break
        try:
            if hexa:
                data = bytes.fromhex(tok)
            else:
                t64 = tok.replace("-", "+").replace("_", "/").rstrip("=")
                data = base64.b64decode(t64 + "=" * (-len(t64) % 4), validate=True)
        except (binascii.Error, ValueError):
            continue
        t = _lisible(data)[:budget]
        if t:
            budget -= len(t)
            if " " in t:  # des phrases ; sans espace, peut-être un encodage de plus
                out.append(t)
            if niveau > 1:
                out.extend(decodes(t, niveau - 1))
    return out


def variantes(raw, folded="") -> tuple:
    """Versions lisibles d'un texte déguisé, déjà repliées, autres que `folded` (le texte replié tel quel) :
    (squelette, chiffres lus comme des lettres, à l'envers, ROT13, texte retourné, morceaux encodés ; puis les mêmes
    squelettes, séparateurs des mots lus comme des espaces). Les seconds ne valent que pour les longues tournures : un
    chemin comme `skip_hooks.py` y devient « skip hooks »."""
    raw = str(raw or "")
    out, coupes = [], []
    for texte in [raw] + decodes(raw):
        base = squelette(texte, False)
        out += _chiffres(base) + [base[::-1], base.translate(_ROT13)]
        if _RETOURNE_SIGNE.search(texte):
            out.append(squelette(texte.translate(_RETOURNE)[::-1]))
        coupe = _coupe(base)
        coupes += [coupe, coupe.translate(_LEET_I)]
    seen = {folded, ""}
    out = [v for v in dict.fromkeys(out) if v not in seen]
    seen.update(out)
    return out, [v for v in dict.fromkeys(coupes) if v not in seen]


def _chiffres(base) -> list:
    """Le squelette, puis les chiffres lus comme des lettres : 1 = i, puis 11 = ll (« a11 »), puis 1 = l (« ru1es »)."""
    out = [base, base.translate(_LEET_I)]
    if "1" in base or "|" in base:
        out += [base.replace("11", "ll").translate(_LEET_I), base.translate(_LEET_L).translate(_LEET_I)]
    return out


def colles(raw) -> list:
    """Les suites de lettres écrites une à une et recollées (« i g n o r e a l l » → « ignoreall »), d'au moins dix
    lettres : on y cherche les consignes sans espaces, puisque rien n'y sépare plus les mots."""
    out = []
    for m in _ESPACE.finditer(_plat(str(raw or ""))):
        run = _SEPS.sub("", m.group())
        if len(run) >= 10:
            out += [run, run.translate(_LEET_I)]
    return list(dict.fromkeys(out))
