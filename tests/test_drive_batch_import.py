import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from tools import drive_batch_import as importer


class Request:
    def __init__(self, response):
        self.response = response

    def execute(self, num_retries=0):
        return self.response


class FakeFiles:
    def __init__(self, pages):
        self.pages = pages

    def list(self, **kwargs):
        parent = kwargs['q'].split("'")[1]
        return Request(self.pages[(parent, kwargs.get('pageToken'))])


class FakeDrive:
    def __init__(self, pages):
        self.resource = FakeFiles(pages)

    def files(self):
        return self.resource


class DriveBatchTests(unittest.TestCase):
    def test_pagination_and_nested_paths(self):
        pages = {
            ('root', None): {'files': [{'id': 'sub', 'name': 'folder', 'mimeType': importer.FOLDER}], 'nextPageToken': 'next'},
            ('root', 'next'): {'files': [{'id': 'a', 'name': 'a.json', 'mimeType': 'application/json'}]},
            ('sub', None): {'files': [{'id': 'b', 'name': 'b.png', 'mimeType': 'image/png'}]},
        }
        with patch.object(importer, 'service', return_value=FakeDrive(pages)):
            result = importer.listing('root')
        self.assertEqual([str(x['path']) for x in result], ['a.json', 'folder/b.png'])

    def test_duplicate_and_unsafe_names_abort_before_import(self):
        for files in ([{'id': 'a', 'name': 'x', 'mimeType': 'text/plain'},
                       {'id': 'b', 'name': 'X', 'mimeType': 'text/plain'}],
                      [{'id': 'a', 'name': '../escape', 'mimeType': 'text/plain'}]):
            with self.subTest(files=files), patch.object(importer, 'service', return_value=FakeDrive({('root', None): {'files': files}})):
                with self.assertRaises(ValueError):
                    importer.listing('root')

    def test_refuses_symlink_and_hashes_file(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / 'file').write_bytes(b'hello')
            self.assertEqual(importer.digest(root / 'file'), '5d41402abc4b2a76b9719d911017c592')
            (root / 'link').symlink_to(root / 'file')
            with self.assertRaises(ValueError):
                importer.safe_destination(root, Path('link'))


if __name__ == '__main__':
    unittest.main()
