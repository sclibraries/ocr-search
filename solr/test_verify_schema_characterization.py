import unittest
from unittest.mock import patch

from verify_schema import verify


class FakeSolr:
    def __init__(self):
        self.documents = []
        self.calls = []

    def __call__(self, base_url, path, params=None, payload=None):
        self.calls.append((path, params, payload))
        if path == '/update':
            if isinstance(payload, list):
                self.documents.extend(payload)
            return {}
        return self._select(params)

    def _select(self, params):
        query = params['q']
        if query == 'ocr:voting':
            return {'response': {'numFound': 1}}
        if params.get('group') == 'true':
            return {
                'grouped': {
                    'item_id': {
                        'ngroups': 3,
                        'groups': [
                            {'doclist': {'numFound': 1}},
                            {'doclist': {'numFound': 1}},
                            {'doclist': {'numFound': 2}},
                        ],
                    }
                }
            }
        if params.get('facet') == 'true':
            return {
                'facet_counts': {
                    'facet_fields': {
                        'series': ['Demo A Publication', 2, 'Demo B Publication', 1],
                        'year': ['1927', 2, '1928', 1],
                        'collection_id': ['/collection/demo', 4],
                        'issue_date': ['1927-12', 2, '1928-12', 1],
                    }
                }
            }
        if params.get('hl') == 'true':
            return self._highlight(params)
        if query.startswith('id:'):
            doc_id = query[3:]
            document = next(doc for doc in self.documents if doc['id'] == doc_id)
            return {'response': {'numFound': 1, 'docs': [document]}}
        raise AssertionError(f'unexpected select query: {query}')

    def _highlight(self, params):
        doc_id = next(value[3:] for value in params['fq'] if value.startswith('id:'))
        word = params['q'].split(':', 1)[1]
        snippet = {'text': word, 'pages': [], 'regions': [], 'highlights': []}
        return {
            'response': {'numFound': 1, 'docs': [{}]},
            'ocrHighlighting': {doc_id: {'ocr': {'snippets': [snippet]}}},
        }


class SchemaVerifyTests(unittest.TestCase):
    def test_verify_checks_schema_contract_and_removes_its_documents(self):
        solr = FakeSolr()

        with patch('verify_schema.request', side_effect=solr):
            result = verify('http://127.0.0.1:49152/solr/ocr_next')

        self.assertEqual(result['groups'], 3)
        self.assertEqual(result['group_page_counts'], [1, 1, 2])
        self.assertEqual(result['highlight_comparisons'], 4)
        self.assertEqual(result['stem_check'], 'voting matches vote')
        self.assertTrue(any(isinstance(payload, dict) and 'delete' in payload for _, _, payload in solr.calls))


if __name__ == '__main__':
    unittest.main()
