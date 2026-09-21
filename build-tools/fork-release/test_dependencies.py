"""Bounded packaging contract, independent of metadata/routing behavior."""
import json
from pathlib import Path
import unittest
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[2]

class DependencyTests(unittest.TestCase):
    def test_only_supported_migration_provider_references(self):
        project = ET.parse(ROOT / 'src/NzbDrone.Core/Chaptarr.Core.csproj')
        names = {n.attrib['Include'] for n in project.iter('PackageReference')}
        self.assertNotIn('FluentMigrator.Runner', names)
        self.assertIn('FluentMigrator.Runner.SQLite', names)
        self.assertIn('FluentMigrator.Runner.Postgres', names)
        versions = {n.attrib['Include']: n.attrib['Version'] for n in
                    ET.parse(ROOT / 'src/Directory.Packages.props').iter('PackageVersion')}
        for name in ('FluentMigrator.Runner.SQLite', 'FluentMigrator.Runner.Postgres'):
            self.assertEqual(versions[name], '7.2.0')

    def test_source_notice_selection_retains_copyright_headers(self):
        import managed_sources
        files = {'LICENSE': b'original license',
                 'support/one.c': b'/* Copyright original author; permission text */\nint f();',
                 'support/two.c': b'int g();', 'unrelated/three.c': b'Copyright other'}
        notices = managed_sources.original_notices(files, ['support/'])
        # Preserve the whole scoped subtree, not just files a header regex finds.
        self.assertEqual(set(notices), {'LICENSE', 'support/one.c', 'support/two.c'})
        self.assertEqual(notices['support/one.c'], files['support/one.c'])

    def test_runtime_rejects_umbrella_and_untracked_ibm_files(self):
        import app_notices
        import tempfile
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            libraries = {n + '/7.2.0': {'type': 'package'} for n in (
                'FluentMigrator.Runner.Core', 'FluentMigrator.Runner.SQLite',
                'FluentMigrator.Runner.Postgres')}
            (root / 'Chaptarr.deps.json').write_text(json.dumps({'libraries': libraries}))
            app_notices.validate_runtime(root)
            for name in ('FluentMigrator.Runner.dll', 'IBM.Data.Db2.dll', 'clidriver/bin/tool'):
                path = root / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(b'synthetic unwanted runtime')
                with self.assertRaises(ValueError):
                    app_notices.validate_runtime(root)
                path.unlink()
            libraries['FluentMigrator.Runner/7.2.0'] = {'type': 'package'}
            (root / 'Chaptarr.deps.json').write_text(json.dumps({'libraries': libraries}))
            with self.assertRaises(ValueError):
                app_notices.validate_runtime(root)

if __name__ == '__main__':
    unittest.main()
