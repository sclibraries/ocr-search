import contextlib
import io
import unittest
from unittest.mock import patch

from discovery.__main__ import main
from discovery.export import sample_sql


class DiscoveryCliTests(unittest.TestCase):
    def test_export_sql_prints_the_bounded_query(self):
        output = io.StringIO()
        args = [
            'discovery',
            'export-sql',
            '--collection-id',
            '7',
            '--hocr-media-use-id',
            '42',
            '--after-file-id',
            '3',
            '--limit',
            '2',
        ]

        with patch('sys.argv', args), contextlib.redirect_stdout(output):
            main()

        self.assertEqual(output.getvalue(), sample_sql(7, 42, 3, limit=2) + '\n')

    def test_export_sql_invalid_bounds_remain_parser_errors(self):
        errors = io.StringIO()
        args = ['discovery', 'export-sql', '--collection-id', '0', '--hocr-media-use-id', '42']

        with patch('sys.argv', args):
            with contextlib.redirect_stderr(errors):
                with self.assertRaises(SystemExit) as exit_info:
                    main()

        self.assertEqual(exit_info.exception.code, 2)
        self.assertIn('collection ID must be a positive integer', errors.getvalue())


if __name__ == '__main__':
    unittest.main()
