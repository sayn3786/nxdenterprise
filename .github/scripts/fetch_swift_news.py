#!/usr/bin/env python3
"""
Fetches latest SWIFT Standards Releases + SWIFT news + payments industry RSS.
Includes Swift and industry RSS feeds; favours Swift on equal timestamps.
Writes swift-news.json — committed daily by GitHub Actions.
"""
import datetime
import html
import json
import re
import sys
from pathlib import Path

from dateutil import parser as dateparser

UTC = datetime.timezone.utc
MAX_ARTICLE_AGE = datetime.timedelta(days=30)
PAYMENTS_TOPIC = re.compile(
    r'\b(?:iso[ -]20022|mx migration|pacs\.\d+|camt\.\d+|rtgs|'
    r'correspondent bank(?:s|ing)?|(?:cross[- ]border|instant|faster|real[- ]time|'
    r'retail|wholesale|digital) payments?|payments? (?:systems?|rails?|'
    r'infrastructure|settlement|moderni[sz]\w*)|fednow|swift gpi|'
    r'swift csp|swift standards|swift network)\b',
    re.IGNORECASE,
)
# The lookahead lets standards ending with "+" match before punctuation.
PLUS_TOPIC = re.compile(r'\b(?:cbpr|meps)\+(?!\w)', re.IGNORECASE)
RELATED_TOPIC = re.compile(
    r'\b(?:sanctions?|aml|anti[- ]money laundering|financial crime|kyc|cbdc|digital currenc(?:y|ies)|'
    r'blockchain|dlt|tokeni[sz]\w*|post[- ]quantum|structured addresses?|'
    r'standards releases?|swift)\b',
    re.IGNORECASE,
)
FINANCIAL_CONTEXT = re.compile(
    r'\b(?:payments?|central banks?|lenders?|financial institutions?|'
    r'banking networks?|payment providers?|banking regulators?)\b',
    re.IGNORECASE,
)

TAG_MAP = [
    (['iso 20022','pacs','camt','mx','mt migration','structured address',
      'standards release','coexistence'],                        'ISO 20022'),
    (['sanction','ofac','watchlist','pep'],                      'Sanctions'),
    (['aml','financial crime','money laundering','fatf'],        'AML'),
    (['cbdc','digital currency','blockchain','dlt','tokenised',
      'hyperledger','ethereum','evm'],                           'CBDC / DLT'),
    (['gpi','uetr','tracking'],                                  'SWIFT gpi'),
    (['instant','faster payment','real-time payment','retail payment',
      'consumer payment'],                                       'Instant Payments'),
    (['csp','customer security','cyber','post-quantum','cscf'],  'SWIFT CSP'),
    (['dora','mifid','basel','regulation','compliance mandate'],  'Regulation'),
]

SOURCES = [
    # SWIFT own RSS / news feeds (highest priority)
    {'url':'https://www.swift.com/rss.xml',                         'name':'SWIFT','pri':1},
    {'url':'https://www.swift.com/news-events/news.rss',            'name':'SWIFT','pri':1},
    # Industry
    {'url':'https://www.finextra.com/rss/finextra-news.xml',        'name':'Finextra','pri':2},
    {'url':'https://www.pymnts.com/feed/',                          'name':'PYMNTS','pri':3},
    {'url':'https://www.bis.org/rss/home.rss',                      'name':'BIS','pri':2},
    {'url':'https://www.centralbanking.com/rss',                    'name':'Central Banking','pri':3},
    {'url':'https://feeds.a.dj.com/rss/RSSMarketsMain.xml',        'name':'WSJ Markets','pri':4},
]

HDRS = {'User-Agent':'Mozilla/5.0 (compatible; NXD-NewsFetcher/1.0)'}

def is_relevant(title, summary=''):
    text = f'{title} {summary}'
    return bool(
        PAYMENTS_TOPIC.search(text)
        or PLUS_TOPIC.search(text)
        or (RELATED_TOPIC.search(text) and FINANCIAL_CONTEXT.search(text))
    )


def get_tag(title):
    t = title.lower()
    for kws, tag in TAG_MAP:
        if any(k in t for k in kws):
            return tag
    return 'Payments'

def clean(text, maxlen=200):
    text = html.unescape(text or '')
    text = re.sub(r'<[^>]+>', '', text)
    text = re.sub(r'\s+', ' ', text).strip()
    return text[:maxlen] + ('...' if len(text) > maxlen else '')

def parse_date(raw):
    if not raw:
        return None
    try:
        # An incomplete date must not silently inherit today's year or day.
        dt = dateparser.parse(raw, default=datetime.datetime(1900, 1, 1))
        return (dt.replace(tzinfo=UTC) if dt.tzinfo is None else dt.astimezone(UTC))
    except (TypeError, ValueError, OverflowError):
        return None


def build_feed(now, fetch_entries):
    articles = []
    for src in SOURCES:
        try:
            for entry in fetch_entries(src['url'])[:25]:
                title = clean(entry.get('title', ''))
                description = entry.get('summary', entry.get('description', ''))
                link = entry.get('link', '')
                published = parse_date(entry.get('published') or entry.get('updated'))
                if published is None or not now - MAX_ARTICLE_AGE <= published <= now:
                    continue
                if not title or not is_relevant(title, clean(description, 1000)):
                    continue
                articles.append({
                    'title':        title,
                    'summary':      clean(description),
                    'link':         link,
                    'source':       src['name'],
                    'color':        '#07111f' if src['name'] == 'SWIFT' else '#0d2145',
                    'tag':          get_tag(title),
                    'published':    published.strftime('%Y-%m-%dT%H:%M:%SZ'),
                    'display_date': published.strftime('%d %b %Y'),
                    '_pri':         src['pri'],
                })
        except Exception as e:
            print(f'  skip {src["name"]}: {e}', file=sys.stderr)

    # Newest first; use source priority to break ties.
    articles.sort(key=lambda article: article['_pri'])
    articles.sort(key=lambda article: article['published'], reverse=True)

    seen, unique = set(), []
    for article in articles:
        key = article['title'][:55].lower()
        if key not in seen:
            seen.add(key)
            article.pop('_pri')
            unique.append(article)
        if len(unique) >= 9:
            break
    return {
        'updated': now.strftime('%d %b %Y, %H:%M UTC'),
        'count': len(unique),
        'source_credit': 'swift.com + industry feeds',
        'articles': unique,
    }


def main():
    import feedparser
    import requests

    def fetch_entries(url):
        response = requests.get(url, headers=HDRS, timeout=12)
        response.raise_for_status()
        return feedparser.parse(response.content).entries

    output = build_feed(datetime.datetime.now(UTC), fetch_entries)
    Path('swift-news.json').write_text(
        json.dumps(output, indent=2, ensure_ascii=False), encoding='utf-8'
    )
    print(f'Wrote {output["count"]} articles.')


if __name__ == '__main__':
    main()
