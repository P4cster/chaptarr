"""Source-delivery contract tests (synthetic bytes, never provenance evidence)."""
import importlib.util
from pathlib import Path
import unittest

HERE = Path(__file__).resolve().parent

class SourceTests(unittest.TestCase):
    def test_manifest_rejects_tampering_and_inventory_drift(self):
        import source_delivery as delivery
        import tempfile
        self.assertTrue(callable(getattr(delivery, 'verify_manifest', None)))
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / 'material').write_bytes(b'preferred source')
            manifest = {'schema': 1, 'inventory': 'pkg\\t1\\tsource\\t1\\n',
                        'files': {'material': delivery.sha256(root / 'material')}}
            delivery.verify_manifest(root, manifest, manifest['inventory'])
            with self.assertRaises(ValueError):
                delivery.verify_manifest(root, manifest, 'different')
            (root / 'material').write_bytes(b'tampered')
            with self.assertRaises(ValueError):
                delivery.verify_manifest(root, manifest, manifest['inventory'])

    def test_manifest_rejects_unlisted_files_and_symlink_parents(self):
        import source_delivery as delivery
        import tempfile
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / 'material').write_bytes(b'source')
            manifest = {'schema': 1, 'inventory': 'inventory',
                        'files': {'material': delivery.sha256(root / 'material')}}
            (root / 'unlisted').write_text('not inventoried')
            with self.assertRaises(ValueError):
                delivery.verify_manifest(root, manifest, 'inventory')
            (root / 'unlisted').unlink()
            (root / 'link').symlink_to(root, target_is_directory=True)
            manifest['files'] = {'link/material': delivery.sha256(root / 'material')}
            with self.assertRaises(ValueError):
                delivery.verify_manifest(root, manifest, 'inventory')

    def test_notice_lock_fails_closed_on_unknown_or_changed_package(self):
        import app_notices
        lock = {'demo/1': {'packageSha256': 'abc', 'supplements': []}}
        self.assertEqual(app_notices.lock_entry(lock, 'demo/1', 'abc'), lock['demo/1'])
        for name, digest in [('demo/2', 'abc'), ('demo/1', 'changed')]:
            with self.assertRaises(ValueError):
                app_notices.lock_entry(lock, name, digest)

    def test_materials_reject_empty_component_indexes(self):
        import source_manifest
        import tempfile
        import json
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for part in ('ubuntu', 'application', 'phar'):
                (root / part).mkdir()
            (root / 'ubuntu/sources.json').write_text(json.dumps({'complete': True, 'sources': []}))
            (root / 'application/managed-sources.json').write_text('[]')
            (root / 'application/nuget.json').write_text('[]')
            (root / 'phar/manifest.json').write_text('{"vendors": []}')
            # Populate old presence-only requirements: this must still fail.
            for name in ('mp4v2/source.tar.gz', 'mp4v2/COPYING', 'mp4v2/build-mp4v2.sh',
                         'runtime-notices.tar.gz', 'dotnet/LICENSE.txt', 'dotnet/ThirdPartyNotices.txt',
                         'application/nuget.json', 'application/npm.json', 'application/npm-inputs.tar.gz',
                         'phar/THIRD_PARTY_NOTICES.txt', 'phar/editable-phar.tar.gz', 'repack-phar.php',
                         'source.tar.gz', 'revision.txt', 'BUNDLED_SOURCE.md'):
                path = root / name
                path.parent.mkdir(parents=True, exist_ok=True)
                if not path.exists():
                    path.write_text('synthetic test placeholder, never release evidence')
            with self.assertRaises(ValueError):
                source_manifest.validate_materials(root, '')

    def test_component_coverage_rejects_missing_and_duplicate_records(self):
        import source_manifest
        source_manifest.exact_names([{'name': 'one'}], {'one'}, 'test')
        for rows in ([], [{'name': 'one'}, {'name': 'one'}], [{'name': 'other'}]):
            with self.assertRaises(ValueError):
                source_manifest.exact_names(rows, {'one'}, 'test')

    def test_publication_requires_boolean_integrity_and_no_blockers(self):
        import source_manifest
        source_manifest.publication_check({'integrityPassed': True, 'publicationBlockers': []})
        for value in ({'integrityPassed': 'true', 'publicationBlockers': []},
                      {'integrityPassed': True, 'publicationBlockers': ['IBM unresolved']},
                      {'integrityPassed': False, 'publicationBlockers': []}):
            with self.assertRaises(ValueError):
                source_manifest.publication_check(value)

    def test_manifest_cli_roundtrip_and_tamper_gate(self):
        import contextlib
        import io
        import json
        import tempfile
        from unittest.mock import patch
        import source_delivery
        import source_manifest
        # Synthetic unit fixture only. Exact component validation is exercised
        # separately against retained source materials and by the image gate.
        with tempfile.TemporaryDirectory() as directory:
            base = Path(directory)
            root = base / 'bundle'
            runtime = base / 'runtime'
            (root / 'application').mkdir(parents=True)
            (root / 'ubuntu').mkdir()
            runtime.mkdir()
            (runtime / 'app').write_bytes(b'synthetic runtime')
            (root / 'application/runtime-files.json').write_text(json.dumps(
                {'app': source_delivery.sha256(runtime / 'app')}))
            (root / 'ubuntu/sources.json').write_text('{"sources": [{"name": "fixture"}]}')
            (root / 'runtime-packages.txt').write_text('fixture inventory')
            (root / 'publication-blockers.json').write_text('["synthetic unresolved condition"]')
            def invoke(mode):
                with patch('sys.argv', ['source_manifest.py', mode, str(root), '--runtime', str(runtime)]), \
                     patch.object(source_manifest, 'validate_materials'), \
                     patch.object(source_manifest, 'validate_runtime'), contextlib.redirect_stdout(io.StringIO()) as out:
                    source_manifest.main()
                    return json.loads(out.getvalue())
            summary = invoke('create')
            self.assertTrue(summary['integrityPassed'])
            self.assertEqual(invoke('verify'), summary)
            with self.assertRaises(ValueError):
                source_manifest.publication_check(summary)
            (runtime / 'app').write_bytes(b'changed')
            with self.assertRaises(ValueError):
                invoke('verify')
            (runtime / 'app').write_bytes(b'synthetic runtime')
            (root / 'publication-blockers.json').write_text('[]')
            with self.assertRaises(ValueError):
                invoke('verify')

    def test_dsc_checksums_and_identity(self):
        import source_delivery as delivery
        self.assertTrue(callable(getattr(delivery, 'parse_dsc', None)))
        text = 'Source: demo\nVersion: 1:2-3\nChecksums-Sha256:\n ' + 'a'*64 + ' 12 demo.orig.tar.gz\n'
        self.assertEqual(delivery.parse_dsc(text, 'demo', '1:2-3'), [('demo.orig.tar.gz', 'a'*64, 12)])
        with self.assertRaises(ValueError):
            delivery.parse_dsc(text, 'demo', '2-3')
        with self.assertRaises(ValueError):
            delivery.parse_dsc(text.replace('demo.orig.tar.gz', '../escape'), 'demo', '1:2-3')

    def test_phar_parser_exists(self):
        self.assertTrue((HERE / 'source_delivery.py').is_file(),
                        'Need data-only PHAR/source integrity implementation')
        spec = importlib.util.spec_from_file_location('source_delivery', HERE / 'source_delivery.py')
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        self.assertTrue(callable(module.phar_files))
        with self.assertRaises(ValueError):
            module.phar_files(b'not a PHAR')

if __name__ == '__main__':
    unittest.main()
