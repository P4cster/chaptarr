"""Create/verify the image-carried source tree; gate conveyance separately."""
import argparse
import json
from pathlib import Path
from source_delivery import contained_path, parse_dsc, sha256, verify_manifest, phar_files
from app_notices import lock_entry, validate_runtime
from managed_sources import original_notices
from phar_sources import archive_files

HERE = Path(__file__).resolve().parent


def exact_names(rows, expected, component):
    names = [row['name'] for row in rows]
    if not names or len(names) != len(set(names)) or set(names) != set(expected):
        raise ValueError('Incomplete/duplicate component coverage: ' + component)


def validate_materials(root, inventory):
    if root.is_symlink() or any(p.is_symlink() for p in root.rglob('*')):
        raise ValueError('Unsafe source symlink')
    ubuntu = json.loads((root / 'ubuntu/sources.json').read_text())
    rows = [line.split('\t') for line in inventory.splitlines()]
    if not rows or any(len(row) != 4 or not all(row) for row in rows):
        raise ValueError('Empty/malformed runtime inventory')
    expected = {tuple(row[2:4]) for row in rows}
    actual = {(p['name'], p['version']) for p in ubuntu['sources']}
    if not ubuntu['complete'] or actual != expected:
        raise ValueError('Incomplete exact Ubuntu source coverage')
    for package in ubuntu['sources']:
        by_name = {Path(item['path']).name: item for item in package['files']}
        dsc = next(item for name, item in by_name.items() if name.endswith('.dsc'))
        for name, checksum, size in parse_dsc(contained_path(root / 'ubuntu', dsc['path']).read_text(), package['name'], package['version']):
            item = by_name[name]
            path = contained_path(root / 'ubuntu', item['path'])
            if sha256(path) != checksum or path.stat().st_size != size or not item['url'].startswith('https://'):
                raise ValueError('Ubuntu source member mismatch')
    managed = json.loads((root / 'application/managed-sources.json').read_text())
    managed_lock = json.loads((HERE / 'managed-source-lock.json').read_text())
    exact_names(managed, {row['name'] for row in managed_lock}, 'managed source')
    notice_lock = json.loads((HERE / 'notice-lock.json').read_text())
    nuget_rows = json.loads((root / 'application/nuget.json').read_text())
    deps = json.loads((root / 'application/Chaptarr.deps.json').read_text())
    packages = {name for name, row in deps['libraries'].items() if row['type'] == 'package'}
    exact_names(nuget_rows, packages, 'NuGet')
    if packages != set(notice_lock):
        raise ValueError('Image package set differs from reviewed notice lock')
    nuget = {r['name']: r for r in nuget_rows}
    for row in nuget_rows:
        reviewed = lock_entry(notice_lock, row['name'], row['packageSha256'])
        if len(row['supplements']) != len(reviewed['supplements']):
            raise ValueError('Missing original notice supplements')
        for actual, expected in zip(row['supplements'], reviewed['supplements']):
            if actual['sha256'] != expected['sha256'] or sha256(contained_path(root / 'application', actual['path'])) != expected['sha256']:
                raise ValueError('Altered original notice supplement')
    for row in managed:
        expected = next(r for r in managed_lock if r['name'] == row['name'])
        if any(row.get(key) != value for key, value in expected.items()):
            raise ValueError('Managed source lock mismatch')
        if row['packageSha256'] != nuget[row['name']]['packageSha256'] or sha256(root / 'application' / (row['name'].split('/')[0] + '.tar.gz')) != row['sha256']:
            raise ValueError('Managed source/package identity changed')
        prefix = row['name'].split('/')[0]
        source_files = archive_files(root / 'application' / (prefix + '.tar.gz'))
        originals = original_notices(source_files, expected.get('noticeScopes', []))
        recorded = row.get('originalNoticeFiles', {})
        expected_paths = {prefix + '-original-notices/' + n for n in originals}
        if not originals or set(recorded) != expected_paths:
            raise ValueError('Original source notice coverage mismatch')
        for name, data in originals.items():
            relative = prefix + '-original-notices/' + name
            path = contained_path(root / 'application', relative)
            if path.read_bytes() != data or sha256(path) != recorded[relative]:
                raise ValueError('Original source notice altered')
        for item in expected.get('additionalSources', []):
            if sha256(root / 'application' / item['file']) != item['sha256']:
                raise ValueError('Additional source identity changed')
        if 'provenanceFile' in expected:
            if sha256(root / 'application' / expected['provenanceFile']) != expected['provenanceSha256']:
                raise ValueError('Package provenance record altered')
    phar = json.loads((root / 'phar/manifest.json').read_text())
    source_lock = json.loads((HERE / 'source-lock.json').read_text())
    if sha256(root / 'phar/m4b-tool.phar') != source_lock[phar['binary']['url']]:
        raise ValueError('PHAR binary identity mismatch')
    entries = phar_files((root / 'phar/m4b-tool.phar').read_bytes())
    vendors = {'/'.join(n.split('/')[1:3]) for n in entries if n.startswith('vendor/') and len(n.split('/')) > 3}
    vendors.discard('composer/semver')
    exact_names(phar['vendors'], vendors, 'PHAR vendors')
    if phar['entryCount'] != len(entries):
        raise ValueError('PHAR entry count mismatch')
    for vendor in phar['vendors']:
        if vendor['sha256'] != source_lock[vendor['url']]:
            raise ValueError('PHAR source lock mismatch')
        if not vendor['notices'] or sha256(contained_path(root / 'phar', vendor['archive'])) != vendor['sha256']:
            raise ValueError('PHAR source/notices missing')
    if sha256(root / 'mp4v2/source.tar.gz') != '7a67993a82fbb9b472012f5df2309c7816e7d5ad62a636adcaa83a94317f83a8':
        raise ValueError('mp4v2 source identity mismatch')
    for name in ('mp4v2/source.tar.gz', 'mp4v2/COPYING', 'mp4v2/build-mp4v2.sh',
                 'runtime-notices.tar.gz', 'dotnet/LICENSE.txt', 'dotnet/ThirdPartyNotices.txt',
                 'application/nuget.json', 'application/npm.json', 'application/npm-inputs.tar.gz',
                 'phar/THIRD_PARTY_NOTICES.txt', 'phar/editable-phar.tar.gz', 'repack-phar.php',
                 'source.tar.gz', 'revision.txt', 'BUNDLED_SOURCE.md'):
        if not (root / name).is_file() or (root / name).stat().st_size == 0:
            raise ValueError('Required source material missing: ' + name)


def publication_check(summary):
    if summary.get('integrityPassed') is not True or summary.get('publicationBlockers') != []:
        raise ValueError('Binary conveyance blocked: ' + '; '.join(summary.get('publicationBlockers', ['Missing evidence'])))


def main():
    p = argparse.ArgumentParser()
    p.add_argument('mode', choices=['create', 'verify', 'publication'])
    p.add_argument('root', type=Path)
    p.add_argument('--inventory', type=Path)
    p.add_argument('--runtime', type=Path, help='Actual copied /app from the tested image')
    args = p.parse_args()
    if args.mode == 'publication':
        summary = json.loads(args.root.read_text())
        publication_check(summary)
        return
    inventory = args.inventory.read_text() if args.inventory else (args.root / 'runtime-packages.txt').read_text()
    validate_materials(args.root, inventory)
    if args.mode == 'verify' and args.runtime is None:
        raise ValueError('Verification requires actual image runtime bytes')
    if args.runtime is not None:
        validate_runtime(args.runtime)
        runtime_files = json.loads((args.root / 'application/runtime-files.json').read_text())
        verify_manifest(args.runtime, {'schema': 1, 'inventory': 'runtime', 'files': runtime_files}, 'runtime')
    if args.mode == 'create':
        blockers = json.loads((args.root / 'publication-blockers.json').read_text())
        manifest = {'schema': 1, 'inventory': inventory, 'publicationBlockers': blockers,
                    'files': {str(f.relative_to(args.root)): sha256(f) for f in sorted(args.root.rglob('*'))
                              if f.is_file() and f != args.root / 'source-manifest.json'}}
        (args.root / 'source-manifest.json').write_text(json.dumps(manifest, indent=2) + '\n')
    manifest = json.loads((args.root / 'source-manifest.json').read_text())
    verify_manifest(args.root, manifest, inventory)
    if manifest['publicationBlockers'] != json.loads((args.root / 'publication-blockers.json').read_text()):
        raise ValueError('Publication blocker record mismatch')
    print(json.dumps({'integrityPassed': True, 'manifestSha256': sha256(args.root / 'source-manifest.json'),
                      'files': len(manifest['files']), 'sourcePackages': len(json.loads((args.root / 'ubuntu/sources.json').read_text())['sources']),
                      'bytes': sum((args.root / n).stat().st_size for n in manifest['files']),
                      'publicationBlockers': manifest['publicationBlockers']}, indent=2))

if __name__ == '__main__':
    main()
