#!/usr/bin/env python3
"""Exercise the OCR schema against a caller-supplied local, disposable Solr core."""

import argparse
import json
from pathlib import Path
import re
import sys
import urllib.parse
import urllib.request
import uuid
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / 'indexer' / 'fixtures' / 'hocr'

SYNTHETIC_TERMS = {
    'demo-a-01.hocr': 'copper',
    'demo-a-02.hocr': 'silver',
    'demo-b-01.hocr': 'midnight',
    'demo-b-02.hocr': 'curious',
}


def validate_solr_url(value):
    parsed = urlsplit(value)
    path_parts = parsed.path.strip('/').split('/')
    port = parsed.port
    if (
        parsed.scheme != 'http'
        or parsed.hostname not in {'127.0.0.1', 'localhost'}
        or not port
        or port in {8983, 18983}
        or len(path_parts) != 2
        or path_parts[0] != 'solr'
        or not re.fullmatch(r'[A-Za-z0-9_-]+', path_parts[1])
        or parsed.username
        or parsed.password
        or parsed.query
        or parsed.fragment
    ):
        raise ValueError('use an explicit local disposable core URL, e.g. http://127.0.0.1:49152/solr/ocr_next')
    return value.rstrip('/')


def request(base_url, path, params=None, payload=None):
    query = '' if not params else '?' + urllib.parse.urlencode(params, doseq=True)
    data = None if payload is None else json.dumps(payload).encode('utf-8')
    request = urllib.request.Request(
        base_url + path + query,
        data=data,
        headers={'Content-Type': 'application/json'},
    )
    with urllib.request.urlopen(request, timeout=20) as response:
        return json.load(response)


def make_page(doc_id, corpus, item_id, page_number, series, year, ocr):
    return {
        'id': doc_id,
        'corpus_id': corpus,
        'access': 'public',
        'item_id': item_id,
        'page_number': page_number,
        'page_label': f'Page {page_number}',
        'canvas_id': f'https://example.test/canvas/{doc_id}',
        'collection_id': '/collection/demo',
        'title': f'Synthetic issue {item_id}',
        'series': series,
        'issue_date': f'{year}-12',
        'year': year,
        'source_manifest_url': f'https://example.test/manifest/{item_id}',
        'source_bucket': 'synthetic-bucket',
        'source_key': f'synthetic/{item_id}/{page_number}.hocr',
        'source_version_id': 'synthetic-version',
        'source_etag': 'synthetic-etag',
        'source_sha256': 'a' * 64,
        'schema_version': 2,
        'ocr': ocr,
    }


def _miniocr_converter():
    indexer_path = str(ROOT / 'indexer')
    if indexer_path not in sys.path:
        sys.path.insert(0, indexer_path)
    from miniocr import hocr_to_miniocr

    return hocr_to_miniocr


def _pilot_documents(token, corpus, comparison_corpus, hocr):
    legacy_id = 'legacy-' + token
    documents = [
        {
            'id': legacy_id,
            'corpus_id': corpus,
            'access': 'public',
            'item_id': 'legacy-item',
            'collection_id': '/collection/demo',
            'page_number': 1,
            'page_label': '1',
            'canvas_id': 'https://example.test/canvas/legacy',
            'source_manifest_url': 'https://example.test/manifest/legacy',
            'source_sha256': 'b' * 64,
            'ocr': hocr,
        }
    ]
    documents.extend(
        [
            make_page('demo-a-1-' + token, corpus, 'demo-a-issue', 1, 'Demo A Publication', 1927, hocr),
            make_page('demo-a-2-' + token, corpus, 'demo-a-issue', 2, 'Demo A Publication', 1927, hocr),
            make_page('demo-b-1-' + token, corpus, 'demo-b-issue', 1, 'Demo B Publication', 1928, hocr),
        ]
    )
    stem_id = 'stem-' + token
    stemmed_hocr = hocr.replace('copper', 'vote', 1)
    documents.append(
        make_page(stem_id, comparison_corpus, 'demo-stem-item', 1, 'Synthetic Stem Publication', 1932, stemmed_hocr)
    )
    return documents, legacy_id, stem_id


def _comparison_metadata(path):
    item_id = 'demo-a-item' if path.name.startswith('demo-a-') else 'demo-b-item'
    page_number = 1 if '-01.' in path.name else 2
    series = 'Synthetic A' if item_id == 'demo-a-item' else 'Synthetic B'
    year = 1927 if item_id == 'demo-a-item' else 1928
    return item_id, page_number, series, year


def _comparison_documents(files, token, comparison_corpus, converter):
    documents, pairs = [], []
    hocr_bytes = miniocr_bytes = 0
    for path in files:
        hocr = path.read_text(encoding='utf-8')
        miniocr = converter(hocr)
        hocr_bytes += len(hocr.encode('utf-8'))
        miniocr_bytes += len(miniocr.encode('utf-8'))
        item_id, page_number, series, year = _comparison_metadata(path)
        hocr_id = 'hocr-' + token + '-' + path.stem
        miniocr_id = 'miniocr-' + token + '-' + path.stem
        documents.append(make_page(hocr_id, comparison_corpus, item_id, page_number, series, year, hocr))
        documents.append(make_page(miniocr_id, comparison_corpus, item_id, page_number, series, year, miniocr))
        pairs.append((hocr_id, miniocr_id, SYNTHETIC_TERMS[path.name]))
    return documents, pairs, hocr_bytes, miniocr_bytes


def _verification_fixture():
    converter = _miniocr_converter()
    token = uuid.uuid4().hex[:12]
    corpus = 'schema-check-' + token
    comparison_corpus = 'schema-compare-' + token
    synthetic_files = sorted(FIXTURES.glob('demo-*.hocr'))
    hocr = (FIXTURES / 'demo-a-01.hocr').read_text(encoding='utf-8')
    documents, legacy_id, stem_id = _pilot_documents(token, corpus, comparison_corpus, hocr)
    comparison_docs, comparison_pairs, hocr_bytes, miniocr_bytes = _comparison_documents(
        synthetic_files, token, comparison_corpus, converter
    )
    documents.extend(comparison_docs)
    return {
        'corpus': corpus,
        'comparison_corpus': comparison_corpus,
        'legacy_id': legacy_id,
        'stem_id': stem_id,
        'documents': documents,
        'document_ids': [document['id'] for document in documents],
        'comparison_pairs': comparison_pairs,
        'hocr_bytes': hocr_bytes,
        'miniocr_bytes': miniocr_bytes,
    }


def _highlight_signature(base_url, comparison_corpus, doc_id, word):
    result = request(
        base_url,
        '/select',
        {
            'q': f'ocr:{word}',
            'fq': [f'corpus_id:{comparison_corpus}', f'id:{doc_id}'],
            'fl': 'id',
            'hl': 'true',
            'hl.ocr.fl': 'ocr',
            'hl.ocr.absoluteHighlights': 'true',
            'wt': 'json',
        },
    )
    if result['response']['numFound'] != 1:
        raise AssertionError(f'expected one highlighted document for {doc_id}')
    document = result['response']['docs'][0]
    highlighting = result.get('ocrHighlighting', {}).get(doc_id) or document.get('ocrHighlighting')
    if not highlighting:
        raise AssertionError(f'no OCR highlights returned for {doc_id}')
    ocr_highlighting = highlighting.get('ocr') if isinstance(highlighting, dict) else highlighting
    snippets = ocr_highlighting.get('snippets') if isinstance(ocr_highlighting, dict) else ocr_highlighting
    if not snippets:
        raise AssertionError(f'no OCR snippets returned for {doc_id}')
    keys = ('text', 'pages', 'regions', 'highlights')
    return [{key: snippet.get(key) for key in keys} for snippet in snippets]


def _check_stemming(base_url, comparison_corpus, stem_id):
    result = request(
        base_url,
        '/select',
        {'q': 'ocr:voting', 'fq': [f'corpus_id:{comparison_corpus}', f'id:{stem_id}'], 'rows': '0', 'wt': 'json'},
    )['response']
    if result['numFound'] != 1:
        raise AssertionError('query "voting" did not match the synthetic page containing "vote"')


def _check_grouping(base_url, corpus):
    grouped = request(
        base_url,
        '/select',
        {
            'q': '*:*',
            'fq': f'corpus_id:{corpus}',
            'group': 'true',
            'group.field': 'item_id',
            'group.ngroups': 'true',
            'group.limit': '10',
            'rows': '10',
            'wt': 'json',
        },
    )['grouped']['item_id']
    if grouped['ngroups'] != 3:
        raise AssertionError(f'expected 3 item groups, got {grouped["ngroups"]}')
    page_counts = sorted(group['doclist']['numFound'] for group in grouped['groups'])
    if page_counts != [1, 1, 2]:
        raise AssertionError(f'expected group page counts [1, 1, 2], got {page_counts}')
    return grouped, page_counts


def _check_facets(base_url, corpus):
    result = request(
        base_url,
        '/select',
        {
            'q': '*:*',
            'fq': f'corpus_id:{corpus}',
            'rows': '0',
            'facet': 'true',
            'facet.mincount': '1',
            'facet.field': ['series', 'collection_id', 'issue_date', 'year'],
            'wt': 'json',
        },
    )['facet_counts']['facet_fields']
    expected = {
        'series': ['Demo A Publication', 2, 'Demo B Publication', 1],
        'year': ['1927', 2, '1928', 1],
        'collection_id': ['/collection/demo', 4],
        'issue_date': ['1927-12', 2, '1928-12', 1],
    }
    for field, values in expected.items():
        if result[field] != values:
            raise AssertionError(f'unexpected {field} facet counts: {result[field]}')
    return result


def _check_stored_fields(base_url, document):
    fields = (
        'title',
        'page_label',
        'source_manifest_url',
        'series',
        'issue_date',
        'year',
        'source_bucket',
        'source_key',
        'source_version_id',
        'source_etag',
        'schema_version',
    )
    stored = request(
        base_url,
        '/select',
        {'q': f'id:{document["id"]}', 'fl': ','.join(fields), 'wt': 'json'},
    )['response']['docs'][0]
    for field in fields:
        if stored.get(field) != document[field]:
            raise AssertionError(f'stored field {field} did not round-trip')


def _check_highlights(base_url, comparison_corpus, pairs):
    for hocr_id, miniocr_id, word in pairs:
        hocr = _highlight_signature(base_url, comparison_corpus, hocr_id, word)
        miniocr = _highlight_signature(base_url, comparison_corpus, miniocr_id, word)
        if hocr != miniocr:
            raise AssertionError(f'hOCR and MiniOCR highlights differ for {word}')
    return len(pairs)


def _check_legacy_document(base_url, legacy_id):
    result = request(
        base_url,
        '/select',
        {
            'q': f'id:{legacy_id}',
            'fl': 'id,title,page_label,source_manifest_url,schema_version,series,year',
            'wt': 'json',
        },
    )['response']
    if result['numFound'] != 1 or 'schema_version' in result['docs'][0]:
        raise AssertionError('legacy pilot document did not remain readable with new fields absent')


def _verification_summary(data, grouped, page_counts, facets, highlight_count):
    reduction = 100.0 * (data['hocr_bytes'] - data['miniocr_bytes']) / data['hocr_bytes']
    return {
        'groups': grouped['ngroups'],
        'group_page_counts': page_counts,
        'legacy_documents': 1,
        'series_facets': facets['series'],
        'year_facets': facets['year'],
        'synthetic_hocr_field_bytes': data['hocr_bytes'],
        'synthetic_miniocr_field_bytes': data['miniocr_bytes'],
        'synthetic_field_size_reduction_percent': round(reduction, 1),
        'highlight_comparisons': highlight_count,
        'stem_check': 'voting matches vote',
    }


def verify(base_url):
    """Exercise grouping, facets, field storage and highlighting with synthetic pages."""
    data = _verification_fixture()

    try:
        request(base_url, '/update', {'commit': 'true'}, data['documents'])
        _check_stemming(base_url, data['comparison_corpus'], data['stem_id'])
        grouped, page_counts = _check_grouping(base_url, data['corpus'])
        facets = _check_facets(base_url, data['corpus'])
        _check_stored_fields(base_url, data['documents'][1])
        highlight_count = _check_highlights(base_url, data['comparison_corpus'], data['comparison_pairs'])
        _check_legacy_document(base_url, data['legacy_id'])
        return _verification_summary(data, grouped, page_counts, facets, highlight_count)
    finally:
        request(
            base_url, '/update', {'commit': 'true'}, {'delete': [{'id': doc_id} for doc_id in data['document_ids']]}
        )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        '--solr-url',
        required=True,
        help='local throwaway core URL, e.g. http://127.0.0.1:49152/solr/ocr',
    )
    args = parser.parse_args()
    base_url = validate_solr_url(args.solr_url)
    print(json.dumps(verify(base_url), sort_keys=True))


if __name__ == '__main__':
    main()
