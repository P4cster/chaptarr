"""Exact retained GNU texts are static build inputs, never network fallbacks."""
import hashlib
import json
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch

import phar_sources

TOOLS = Path(__file__).resolve().parent
LICENSES = [('GPL-3.0.txt', 'https://www.gnu.org/licenses/gpl-3.0.txt'),
            ('LGPL-3.0.txt', 'https://www.gnu.org/licenses/lgpl-3.0.txt')]


class StaticLicenseTests(unittest.TestCase):
    def test_exact_bytes_and_provenance_without_fetch_or_urlopen(self):
        lock = json.loads((TOOLS / 'source-lock.json').read_text())
        with tempfile.TemporaryDirectory() as directory, \
                patch.object(phar_sources, 'fetch', side_effect=AssertionError('network fetch requested')) as fetch, \
                patch('urllib.request.urlopen', side_effect=AssertionError('urlopen requested')) as urlopen:
            for name, url in LICENSES:
                with self.subTest(name=name):
                    data = (TOOLS / 'licenses' / name).read_bytes()
                    self.assertEqual(hashlib.sha256(data).hexdigest(), lock[url])
                    target = Path(directory) / name
                    result = phar_sources.download(url, target)
                    self.assertEqual(target.read_bytes(), data)
                    self.assertEqual(result, {'url': url, 'sha256': lock[url], 'size': len(data)})
                    self.assertEqual(phar_sources.download(url, target), result)
            fetch.assert_not_called()
            urlopen.assert_not_called()

    def test_missing_and_tampered_inputs_rejected_even_with_valid_cached_output(self):
        for name, url in LICENSES:
            for missing in (True, False):
                with self.subTest(name=name, missing=missing), tempfile.TemporaryDirectory() as directory:
                    root = Path(directory)
                    shutil.copyfile(TOOLS / 'source-lock.json', root / 'source-lock.json')
                    (root / 'licenses').mkdir()
                    if not missing:
                        (root / 'licenses' / name).write_bytes(b'tampered')
                    target = root / name
                    original = (TOOLS / 'licenses' / name).read_bytes()
                    target.write_bytes(original)
                    with patch.object(phar_sources, '__file__', str(root / 'phar_sources.py')), \
                            patch.object(phar_sources, 'fetch') as fetch, \
                            patch('urllib.request.urlopen') as urlopen:
                        with self.assertRaises(FileNotFoundError if missing else ValueError):
                            phar_sources.download(url, target)
                        fetch.assert_not_called()
                        urlopen.assert_not_called()
                    self.assertEqual(target.read_bytes(), original)

    def test_bad_existing_output_is_not_overwritten(self):
        for name, url in LICENSES:
            with self.subTest(name=name), tempfile.TemporaryDirectory() as directory:
                target = Path(directory) / name
                target.write_bytes(b'changed output')
                with patch.object(phar_sources, 'fetch') as fetch, self.assertRaises(ValueError):
                    phar_sources.download(url, target)
                fetch.assert_not_called()
                self.assertEqual(target.read_bytes(), b'changed output')

    def test_wrong_expected_hash_and_unknown_url_rejected(self):
        with tempfile.TemporaryDirectory() as directory, patch.object(phar_sources, 'fetch') as fetch:
            target = Path(directory) / 'output'
            for _, url in LICENSES:
                with self.assertRaisesRegex(ValueError, 'Unreviewed'):
                    phar_sources.download(url, target, '0' * 64)
            with self.assertRaisesRegex(ValueError, 'Unreviewed'):
                phar_sources.download('https://www.gnu.org/licenses/unknown.txt', target)
            fetch.assert_not_called()
            self.assertFalse(target.exists())

    def test_other_locked_sources_still_use_original_fetch(self):
        url = 'https://codeload.github.com/sandreas/m4b-tool/tar.gz/' + phar_sources.APP_REF
        lock = json.loads((TOOLS / 'source-lock.json').read_text())
        with patch.object(phar_sources, 'fetch', return_value={'unchanged': True}) as fetch:
            target = Path('unused-test-target')
            self.assertEqual(phar_sources.download(url, target), {'unchanged': True})
            fetch.assert_called_once_with(url, target, lock[url])

    def test_supplementary_notice_sections_identical(self):
        with tempfile.TemporaryDirectory() as directory, \
                patch.object(phar_sources, 'fetch', side_effect=AssertionError('fetch requested')):
            before, after = [], []
            for name, url in LICENSES:
                target = Path(directory) / name
                phar_sources.download(url, target)
                before.append('\n--- ' + name + ' ---\n' + (TOOLS / 'licenses' / name).read_text())
                after.append('\n--- ' + name + ' ---\n' + target.read_text())
            self.assertEqual('\n'.join(before).encode(), '\n'.join(after).encode())


if __name__ == '__main__':
    unittest.main()
