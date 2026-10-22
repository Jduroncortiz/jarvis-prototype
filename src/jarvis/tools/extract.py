"""Fixed, killable main-content extractor; HTML is data, never a browser."""
import json
from datetime import datetime
import logging
import re
import sys


def extract(text, query=''):
    from lxml import html
    from readability import Document
    tree = html.fromstring(text, parser=html.HTMLParser(no_network=True, recover=True))
    title = ' '.join(tree.xpath('//title/text()'))[:200]
    date, updated = None, None
    for meta in tree.xpath('//meta[@content]'):
        name = (meta.get('property') or meta.get('name') or meta.get('itemprop') or '').lower()
        value = meta.get('content', '')[:40]
        if name in ('article:published_time', 'date', 'datepublished', 'dc.date.issued', 'article:modified_time', 'datemodified') and re.fullmatch(
                r'\d{4}-\d{2}-\d{2}(?:T[0-9:.+Z-]+)?', value):
            try:
                datetime.fromisoformat(value)
            except ValueError:
                continue
            if name in ('article:modified_time', 'datemodified'):
                updated = value
            elif date is None:
                date = value
    for node in tree.xpath('//script|//style|//iframe|//svg|//nav|//header|//footer|//form|//aside|//noscript'):
        node.drop_tree()
    document = Document(html.tostring(tree, encoding='unicode'))
    main = html.fromstring(document.summary(html_partial=True), parser=html.HTMLParser(no_network=True))
    content = ' '.join(main.text_content().split())
    from jarvis.tools.passages import select_passages
    return {'title': title or document.short_title()[:200], **select_passages(content, query), 'date': date,
            'published_at':date, 'updated_at':updated,
            'method': 'readability-lxml-0.9'}


def main():
    logging.disable(logging.CRITICAL)
    try:
        raw = sys.stdin.buffer.read(4 * 1024 * 1024 + 1)
        if len(raw) > 4 * 1024 * 1024:
            raise ValueError()
        document = json.loads(raw)
        if (set(document) != {'text','query'} or not isinstance(document['text'], str)
                or len(document['text'].encode('utf-8')) > 512*1024 or not isinstance(document['query'], str)
                or len(document['query']) > 240):
            raise ValueError()
        result = extract(document['text'], document['query'])
        sys.stdout.write(json.dumps(result, ensure_ascii=True))
    except Exception:
        sys.stdout.write('{"error":"extraction_failed"}')


if __name__ == '__main__':
    main()
