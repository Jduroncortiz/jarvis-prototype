"""Conservative stable sentence prefixes; never a token/character truncation."""
import re

ABBREVIATIONS = frozenset(('sr.', 'sra.', 'srta.', 'dr.', 'dra.', 'mr.', 'mrs.', 'ms.',
                           'prof.', 'etc.', 'p.ej.', 'e.g.', 'i.e.', 'aprox.', 'vs.'))


def complete_segments(text, final=False):
    pieces, start = [], 0
    for match in re.finditer(r'[.!?…]+["\u201d\u2019\)\]]*(?=\s|$)', text):
        end = match.end()
        if not final and not text[end:].strip():
            break  # Keep the uncertain trailing sentence until another token or stop.
        prefix = text[start:end].strip()
        word = prefix.rsplit(' ', 1)[-1].casefold() if prefix else ''
        if word in ABBREVIATIONS:
            continue
        if not any(c.isalnum() for c in prefix):
            start = end
            continue
        if prefix:
            pieces.append(prefix)
        start = end
    if final and text[start:].strip():
        pieces.append(text[start:].strip())
    return pieces
