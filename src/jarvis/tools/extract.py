"""Fixed, killable main-content extractor; HTML is data, never a browser."""
import json
from datetime import datetime
import logging
import re
import sys


def extract(text):
    from lxml import html
    from readability import Document
    tree = html.fromstring(text, parser=html.HTMLParser(no_network=True, recover=True))
    title = ' '.join(tree.xpath('//title/text()'))[:200]
    date = None
    for meta in tree.xpath('//meta[@content]'):
        name = (meta.get('property') or meta.get('name') or meta.get('itemprop') or '').lower()
        value = meta.get('content', '')[:40]
        if name in ('article:published_time', 'date', 'datepublished', 'dc.date.issued') and re.fullmatch(
                r'\d{4}-\d{2}-\d{2}(?:T[0-9:.+Z-]+)?', value):
            try:
                datetime.fromisoformat(value)
            except ValueError:
                continue
            date = value
            break
    for node in tree.xpath('//script|//style|//iframe|//svg|//nav|//header|//footer|//form|//aside|//noscript'):
        node.drop_tree()
    document = Document(html.tostring(tree, encoding='unicode'))
    main = html.fromstring(document.summary(html_partial=True), parser=html.HTMLParser(no_network=True))
    content = ' '.join(main.text_content().split())
    return {'title': title or document.short_title()[:200], 'text': content[:6000], 'date': date,
            'truncated': len(content) > 6000,
            'method': 'readability-lxml-0.9'}


def main():
    logging.disable(logging.CRITICAL)
    try:
        text = sys.stdin.buffer.read(512 * 1024 + 1)
        if len(text) > 512 * 1024:
            raise ValueError()
        result = extract(text.decode('utf-8'))
        sys.stdout.write(json.dumps(result, ensure_ascii=True))
    except Exception:
        sys.stdout.write('{"error":"extraction_failed"}')


if __name__ == '__main__':
    main()
