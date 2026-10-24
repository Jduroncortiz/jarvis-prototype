"""Link observations are not permissions or proof of relevance."""
import re
from urllib.parse import urlsplit


def links(text, evidence):
    groups = [('found_url', evidence.get('found', [])), ('read_url', evidence.get('read', [])),
              ('assessed_source', evidence.get('relevant', []))]
    known = {}
    for level, entries in groups:
        for entry in entries:
            if isinstance(entry,dict) and isinstance(entry.get('url'),str):
                if level!='found_url' and (entry.get('status')!='read' or not entry.get('text')):
                    continue
                known[entry['url']] = level
    result, seen = [], set()
    for match in re.finditer(r'https?://[^\s<>"`]+', text):
        url=match.group(0).rstrip('.,;!?)')
        if url in seen or len(url)>2048:continue
        seen.add(url)
        try:parts=urlsplit(url)
        except ValueError:continue
        if not parts.hostname or parts.username or parts.password:continue
        level=known.get(url,'model_url')
        if level=='model_url' and ((parts.hostname=='www.youtube.com' and parts.path=='/results') or
                (parts.hostname in ('duckduckgo.com','www.google.com','www.bing.com') and parts.path in ('/','/search'))):
            level='generated_search'
        result.append({'url':url,'level':level,'located':level in ('found_url','read_url','assessed_source'),
                       'read':level in ('read_url','assessed_source'),'independently_verified':False})
        if len(result)>=16:break
    return result
