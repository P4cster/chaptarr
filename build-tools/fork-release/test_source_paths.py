"""Synthetic C1 regressions: reject unsafe inputs before source reads."""
import io
import json
from pathlib import Path
import tarfile
import tempfile
import unittest

import phar_sources
import source_manifest


class SourcePathTests(unittest.TestCase):
    def test_index_path_rejected_before_reading_external_dsc(self):
        with tempfile.TemporaryDirectory() as directory:
            base = Path(directory)
            root = base / 'bundle'
            (root / 'ubuntu').mkdir(parents=True)
            (base / 'outside.dsc').write_text('external bytes must not be parsed')
            for name in ('../../outside.dsc', str(base / 'outside.dsc'), 'link/outside.dsc'):
                with self.subTest(name=name):
                    if name.startswith('link/'):
                        (root / 'ubuntu/link').symlink_to(base, target_is_directory=True)
                    index = {'complete': True, 'sources': [{'name': 'demo', 'version': '1',
                             'files': [{'path': name}]}]}
                    (root / 'ubuntu/sources.json').write_text(json.dumps(index))
                    with self.assertRaisesRegex(ValueError, 'Unsafe|symlink'):
                        source_manifest.validate_materials(root, 'binary\t1\tdemo\t1\n')

    def test_index_symlink_rejected_before_json_read(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / 'ubuntu').mkdir()
            (root / 'outside').write_text('not JSON')
            (root / 'ubuntu/sources.json').symlink_to(root / 'outside')
            with self.assertRaisesRegex(ValueError, 'Unsafe|symlink'):
                source_manifest.validate_materials(root, 'binary\t1\tdemo\t1\n')

    def test_archive_rejects_traversal_and_duplicate_stripped_names(self):
        for names in (['one/same', 'two/same'], ['one/same', 'one/./same'],
                      ['one/../outside'], ['/one/outside'], ['../one/outside']):
            with self.subTest(names=names), tempfile.TemporaryDirectory() as directory:
                path = Path(directory) / 'source.tar'
                with tarfile.open(path, 'w') as archive:
                    for name in names:
                        member = tarfile.TarInfo(name)
                        member.size = 4
                        archive.addfile(member, io.BytesIO(b'data'))
                with self.assertRaisesRegex(ValueError, 'Unsafe|Duplicate'):
                    phar_sources.archive_files(path)

    def test_safe_archive_still_returns_original_bytes(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'source.tar'
            with tarfile.open(path, 'w') as archive:
                member = tarfile.TarInfo('prefix/source/file')
                member.size = 4
                archive.addfile(member, io.BytesIO(b'data'))
            self.assertEqual(phar_sources.archive_files(path), {'source/file': b'data'})


if __name__ == '__main__':
    unittest.main()
