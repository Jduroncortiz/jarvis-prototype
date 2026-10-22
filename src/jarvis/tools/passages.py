"""Query-ranked excerpts, not verification; offsets in NFC main text."""
import unicodedata
from jarvis.tools.relevance import terms


def select_passages(text, query, limit=4800):
    text = unicodedata.normalize('NFC', text)
    if len(text) <= limit:
        return {'text':text, 'passage_offsets':[[0,len(text)]], 'truncated':False, 'main_chars':len(text)}
    wanted = terms(query) - {'read','documentation','the','with','and','for','please'}
    windows = []
    for start in range(0, len(text), 700):
        end = min(len(text), start+900)
        windows.append((len(wanted & terms(text[start:end])), start, end))
    intervals = []
    for score, start, end in sorted(windows, key=lambda x:(-x[0], x[1])):
        if any(start < b and end > a for a,b in intervals):
            continue
        if sum(b-a for a,b in intervals)+(end-start)+len(intervals)*5 > limit:
            continue
        intervals.append((start,end))
        if len(intervals) == 4:
            break
    intervals.sort()
    return {'text':'\n[…]\n'.join(text[a:b] for a,b in intervals),
            'passage_offsets':intervals, 'truncated':True, 'main_chars':len(text)}


def rank_candidates(found, query):
    from urllib.parse import urlsplit
    wanted, domains, ranked, remaining = terms(query), set(), [], list(enumerate(found))
    while remaining:
        index, entry = max(remaining, key=lambda pair:(len(wanted & terms(pair[1].get('title','')+' '+pair[1].get('snippet',''))),
                            urlsplit(pair[1]['url']).hostname not in domains, -pair[0]))
        remaining.remove((index,entry))
        domains.add(urlsplit(entry['url']).hostname)
        ranked.append(entry)
    return ranked
