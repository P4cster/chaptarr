"""Inventory actual published .deps.json packages and preserve their notices.

No blanket MIT/GPL label; nuspec license expressions/file names and original
copyrights are retained verbatim. node_modules is archived separately because
webpack bundles transformed/minified source from that build input.
"""
import argparse
import json
from pathlib import Path
import re
import shutil
import xml.etree.ElementTree as ET
from source_delivery import sha256, download


def lock_entry(lock, name, digest):
    if name not in lock or lock[name]['packageSha256'] != digest:
        raise ValueError('Unreviewed managed package identity: ' + name)
    return lock[name]


def validate_runtime(runtime):
    """Fail closed on provider creep or stale copied files, not just deps names."""
    required = {'FluentMigrator.Runner.' + p + '/7.2.0' for p in ('Core', 'SQLite', 'Postgres')}
    packages = set()
    for dep in runtime.glob('*.deps.json'):
        packages.update(n for n, row in json.loads(dep.read_text())['libraries'].items()
                        if row['type'] == 'package')
    if not required <= packages:
        raise ValueError('Required pinned migration providers missing')
    for name in packages:
        lower = name.lower()
        if (lower.startswith('fluentmigrator.runner') and name not in required or
                lower.startswith('net.ibm.') or 'db2' in lower):
            raise ValueError('Unwanted runtime dependency: ' + name)
    allowed = {'FluentMigrator.Runner.' + p for p in ('Core', 'SQLite', 'Postgres')}
    for path in runtime.rglob('*'):
        if not path.is_file():
            continue
        name = path.name
        if (name.startswith('FluentMigrator.Runner') and path.stem not in allowed or
                'ibm.' in name.lower() or 'db2' in name.lower() or
                name.lower().startswith('testconn') or 'clidriver' in path.relative_to(runtime).parts):
            raise ValueError('Unwanted copied runtime file: ' + str(path.relative_to(runtime)))


def capture(runtime, cache, output):
    validate_runtime(runtime)
    lock = json.loads(Path(__file__).with_name('notice-lock.json').read_text())
    output.mkdir(parents=True, exist_ok=True)
    packages = {}
    for dep in sorted(runtime.glob('*.deps.json')):
        shutil.copy2(dep, output / dep.name)
        data = json.loads(dep.read_text())
        for name, entry in data['libraries'].items():
            if entry['type'] == 'package':
                packages[name] = entry
    rows = []
    if set(packages) != set(lock):
        raise ValueError('Published package set differs from reviewed notice lock')
    for name, info in sorted(packages.items()):
        directory = cache / name.lower()
        spec = next(directory.glob('*.nuspec'))
        root = ET.parse(spec).getroot()
        metadata = [{**node.attrib, 'field': node.tag.rsplit('}', 1)[-1], 'text': node.text}
                    for node in root.iter() if node.tag.rsplit('}', 1)[-1] in
                    ('id', 'version', 'authors', 'copyright', 'license', 'licenseUrl', 'repository', 'projectUrl')]
        destination = output / 'nuget' / name
        destination.mkdir(parents=True, exist_ok=True)
        shutil.copy2(spec, destination / spec.name)
        notices = []
        declared = {m['text'] for m in metadata if m['field'] == 'license' and m.get('type') == 'file'}
        for file in sorted(directory.rglob('*')):
            if file.is_file() and (str(file.relative_to(directory)) in declared or re.search(r'(licen[sc]e|lic_|copying|copyright|notice|readme)', file.name, re.I)):
                relative = file.relative_to(directory)
                target = destination / relative
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(file, target)
                notices.append(str(relative))
        license_downloads = []
        expression = next((m['text'] for m in metadata if m['field'] == 'license' and m.get('type') == 'expression'), None)
        if expression and re.fullmatch(r'[A-Za-z0-9.+-]+', expression):
            # Exact SPDX text supplements, never replaces, package copyright fields.
            # Original nuspec and any supplied license/notice files stay verbatim.
            url = 'https://raw.githubusercontent.com/spdx/license-list-data/v3.27.0/text/' + expression + '.txt'
            text_path = output / 'license-texts' / (expression + '.txt')
            license_downloads.append(download(url, text_path))
        package = next(directory.glob('*.nupkg'))
        reviewed = lock_entry(lock, name, sha256(package))
        supplements = []
        for index, item in enumerate(reviewed['supplements']):
            target = destination / 'supplements' / (str(index) + '-' + Path(item['name']).name)
            record = download(item['url'], target, item['sha256'])
            supplements.append({'path': str(target.relative_to(output)), **record})
        rows.append({'name': name, 'metadata': metadata, 'notices': notices, 'licenseTexts': license_downloads,
                     'supplements': supplements, 'noticeBasis': reviewed['basis'],
                     'packageSha256': sha256(package), 'deps': info,
                     'packageUrl': 'https://api.nuget.org/v3-flatcontainer/' + name.lower() + '/' + name.lower().replace('/', '.') + '.nupkg'})
    (output / 'nuget.json').write_text(json.dumps(rows, indent=2) + '\n')
    (output / 'runtime-files.json').write_text(json.dumps(
        {str(p.relative_to(runtime)): sha256(p) for p in sorted(runtime.rglob('*')) if p.is_file()}, indent=2) + '\n')
    print('Inventoried actual deps.json packages:', len(rows))

if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('runtime', type=Path); p.add_argument('cache', type=Path); p.add_argument('output', type=Path)
    a = p.parse_args(); capture(a.runtime, a.cache, a.output)
