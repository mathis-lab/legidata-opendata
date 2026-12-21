"""HTML des sources (dispositif, exposé des motifs) → texte lisible par un modèle."""

import re
from html.parser import HTMLParser

# Balises qui coupent une ligne : un paragraphe du dispositif = un alinéa.
BLOCS = {"p", "div", "br", "li", "tr", "h1", "h2", "h3", "h4", "h5", "h6", "blockquote"}


class _Texte(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.morceaux: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in BLOCS:
            self.morceaux.append("\n")

    def handle_endtag(self, tag: str) -> None:
        if tag in BLOCS:
            self.morceaux.append("\n")

    def handle_data(self, data: str) -> None:
        self.morceaux.append(data)


def texte(html: str | None) -> str | None:
    """Texte brut, un alinéa par ligne, espaces et lignes vides resserrés."""
    if html is None:
        return None
    parser = _Texte()
    parser.feed(html)
    parser.close()
    lignes = (
        re.sub(r"[ \t\r\f\v ]+", " ", ligne).strip()
        for ligne in "".join(parser.morceaux).split("\n")
    )
    return "\n".join(ligne for ligne in lignes if ligne)
