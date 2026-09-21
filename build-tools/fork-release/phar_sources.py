"""Capture PHAR preferred source, complete vendor archives and original notices."""
import argparse
import hashlib
import io
import json
from pathlib import Path, PurePosixPath
import re
import tarfile
from source_delivery import download as fetch, phar_files, safe_name


def download(url, path, expected=None):
    lock = json.loads(Path(__file__).with_name('source-lock.json').read_text())
    if url not in lock or (expected and expected != lock[url]):
        raise ValueError('Unreviewed source URL/checksum: ' + url)
    static = {'https://www.gnu.org/licenses/gpl-3.0.txt': 'GPL-3.0.txt',
              'https://www.gnu.org/licenses/lgpl-3.0.txt': 'LGPL-3.0.txt'}
    if url in static:
        # The URL remains provenance; these exact locked texts require no network.
        source = Path(__file__).with_name('licenses') / static[url]
        data = source.read_bytes()
        if hashlib.sha256(data).hexdigest() != lock[url]:
            raise ValueError('Static license checksum mismatch: ' + static[url])
        path = Path(path)
        if path.is_symlink():
            raise ValueError('Invalid existing static license file')
        if path.exists():
            if path.read_bytes() != data:
                raise ValueError('Existing static license checksum mismatch')
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open('xb') as stream:
                stream.write(data)
        return {'url': url, 'sha256': lock[url], 'size': len(data)}
    return fetch(url, path, lock[url])

PHAR_SHA = 'a3ea9b81a4e8ce10ecc85c1fc712c982ba2622f2ed0318fb558dadfad4a590fa'
APP_REF = 'd0baca0b2e4f902920c07f380f0865acd8837fd5'


def archive_files(path):
    files = {}
    with tarfile.open(path) as archive:
        for member in archive:
            if member.isfile():
                safe_name(member.name)
                if '/' not in member.name:
                    continue
                name = str(PurePosixPath(safe_name(member.name.split('/', 1)[1])))
                if name == '.':
                    raise ValueError('Unsafe archive path')
                if name in files:
                    raise ValueError('Duplicate stripped archive path')
                files[name] = archive.extractfile(member).read()
    return files


def capture(output):
    output.mkdir(parents=True, exist_ok=True)
    phar = output / 'm4b-tool.phar'
    binary = download('https://github.com/sandreas/m4b-tool/releases/download/v0.5.2/m4b-tool.phar', phar, PHAR_SHA)
    files = phar_files(phar.read_bytes())
    app = output / 'm4b-tool-source.tar.gz'
    source = download('https://codeload.github.com/sandreas/m4b-tool/tar.gz/' + APP_REF, app)
    appfiles = archive_files(app)
    lock = json.loads(appfiles['composer.lock'])
    installed = files['vendor/composer/installed.php'].decode()
    vendors = sorted({'/'.join(n.split('/')[1:3]) for n in files if n.startswith('vendor/') and len(n.split('/')) > 3})
    vendors.remove('composer/semver') if 'composer/semver' in vendors else None
    packages = {p['name']: p for p in lock['packages'] + lock['packages-dev']}
    records = []
    notices = ['m4b-tool v0.5.2: MIT applies to the application, NOT every vendor.\n', files['LICENSE'].decode()]
    for name in vendors:
        package = packages[name]
        reference = package['source']['reference']
        block = re.search(r"        '" + re.escape(name) + r"' => array\((.*?)\n        \),", installed, re.S)
        if not block or "'reference' => '" + reference + "'" not in block[1]:
            raise ValueError('PHAR/lock revision mismatch: ' + name)
        repository = package['source']['url'].removesuffix('.git').removeprefix('https://github.com/')
        if repository.startswith('http') or not re.fullmatch(r'[\w.-]+/[\w.-]+', repository):
            raise ValueError('Unsupported source origin')
        path = output / 'vendors' / (name.replace('/', '--') + '.tar.gz')
        item = download('https://codeload.github.com/' + repository + '/tar.gz/' + reference, path)
        preferred = archive_files(path)
        license_files = {n: b for n, b in preferred.items() if re.search(r'(license|licence|copying|notice)', n, re.I)}
        if name == 'bluemoehre/flac-php':
            # Explicit source grant is unversioned GPL, not missing/MIT.
            license_files['flac.class.php (complete original header and source)'] = preferred['flac.class.php']
            license_id = 'GPL (no version specified in original header); distributed under GPL-3.0 pursuant to version-selection clause'
        else:
            license_id = package.get('license')
        if not license_files:
            raise ValueError('Missing original notice: ' + name)
        notices.append('\n\n=== ' + name + ' @ ' + reference + ' ===\n' + str(license_id) + '\n')
        for n, data in sorted(license_files.items()):
            notices.append('\n--- ' + n + ' ---\n' + data.decode('utf-8', errors='replace'))
        # Record actual packed bytes independently: Box may compact source.
        shipped = {n: hashlib.sha256(b).hexdigest() for n, b in files.items() if n.startswith('vendor/' + name + '/')}
        records.append({'name': name, 'version': package['version'], 'reference': reference,
                        'license': license_id, 'archive': str(path.relative_to(output)), **item,
                        'notices': sorted(license_files), 'shipped': shipped})
    # Composer autoloaders and scoped Box runtime are already editable PHP, not
    # opaque binaries. Preserve their exact source and all embedded notices.
    for n, b in files.items():
        if 'LICENSE' in n:
            notices.append('\n--- PHAR ' + n + ' ---\n' + b.decode())
    with tarfile.open(output / 'editable-phar.tar.gz', 'w:gz') as archive:
        for name, data in sorted(files.items()):
            entry = tarfile.TarInfo(name); entry.size = len(data); entry.mode = 0o644
            archive.addfile(entry, io.BytesIO(data))
    # Full GPL and LGPL texts, supplementing (never replacing) original headers.
    for name, url in [('GPL-3.0.txt', 'https://www.gnu.org/licenses/gpl-3.0.txt'),
                      ('LGPL-3.0.txt', 'https://www.gnu.org/licenses/lgpl-3.0.txt')]:
        download(url, output / name)
        notices.append('\n--- ' + name + ' ---\n' + (output / name).read_text())
    (output / 'THIRD_PARTY_NOTICES.txt').write_text('\n'.join(notices))
    generated = {n: hashlib.sha256(b).hexdigest() for n, b in files.items() if n.startswith(('.box/', 'vendor/composer/'))}
    result = {'binary': binary, 'application': {'reference': APP_REF, **source}, 'vendors': records,
              'generatedPhp': generated, 'generatedPhpRevision': 'exact shipped PHP identified by per-file SHA256; no invented upstream revision',
              'entryCount': len(files)}
    (output / 'manifest.json').write_text(json.dumps(result, indent=2) + '\n')
    print('PHAR captured:', len(records), 'vendors;', len(files), 'verified entries')

if __name__ == '__main__':
    parser = argparse.ArgumentParser(); parser.add_argument('output', type=Path)
    capture(parser.parse_args().output)
