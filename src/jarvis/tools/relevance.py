"""Bounded lexical gate, not a claim verifier. Only current question is used."""
import re
from jarvis.tools.clock import normalize

STOP = set("hola busca buscar consulta consultar internet informacion sobre dime explica que cual cuales quien como cuando donde por para del las los una unos unas con sin esta este son fue hay actualidad actual fuentes favor necesito quiero saber".split())


def terms(text):
    return {word for word in re.findall(r"[a-z0-9]+", normalize(text[:16000])) if len(word) > 2 and word not in STOP}


def assess(question, evidence, direct_url=None):
    wanted = terms(question)
    read = [s for s in evidence.get("read", []) if isinstance(s, dict) and s.get("status") == "read"
            and isinstance(s.get("text"), str) and s["text"].strip()]
    relevant, discarded = [], []
    for source in read:
        title = terms(str(source.get("title", "")))
        body = terms(source["text"])
        overlap = wanted & (title | body)
        # Two-term coverage for multi-term questions; exact requested URL is
        # permission to read, never evidence of semantic relevance by itself.
        threshold = min(2, len(wanted))
        matches = bool(wanted) and len(overlap) >= threshold and len(overlap) / len(wanted) >= .5
        if direct_url and direct_url in (source.get('url'), source.get('requested_url')):
            semantic = terms(re.sub(r"https?://\S+", "", question)) - {"lee", "leer", "pagina", "resume", "resumir"}
            matches = not semantic or len(semantic & (title | body)) / len(semantic) >= .5
        if matches:
            relevant.append(source)
        else:
            discarded.append({**source, "discard_reason": "lexical_mismatch" if wanted else "question_too_vague"})
    # Relevance enables a qualified summary, NEVER automatically certifies a
    # conclusion. Sufficient evidence requires a future claim-specific check.
    return {**evidence, "read": read, "relevant": relevant, "discarded": discarded,
            "sufficient": False, "assessment": "lexical-v1"}


def public_evidence(evidence):
    return {**evidence, **{key: [{k: v for k, v in source.items() if k != "text"} for source in evidence.get(key, [])]
                         for key in ("read", "relevant", "discarded")}}
