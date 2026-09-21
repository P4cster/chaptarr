"""Retain exact Ubuntu source packages, including superseded base versions.

Input must be dpkg-query from the final runtime, never the build host. HTTPS
Launchpad publication metadata identifies exact name/version; .dsc SHA256 fields
verify every source member. Retain the signed .dsc unchanged (not a claim that
its OpenPGP signature was independently authenticated).
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import time
import urllib.parse
from source_delivery import DOWNLOAD_SECONDS, download, parse_dsc, safe_name


def capture(name, version, output):
    target = output / (name + '_' + version.replace(':', '%3A'))
    target.mkdir(parents=True, exist_ok=True)
    query = 'https://api.launchpad.net/1.0/ubuntu/+archive/primary?' + urllib.parse.urlencode({
        'ws.op': 'getPublishedSources', 'source_name': name, 'version': version, 'exact_match': 'true'})
    download(query, target / 'publication.json')
    entries = json.loads((target / 'publication.json').read_text())['entries']
    entries = [e for e in entries if e['source_package_name'] == name and e['source_package_version'] == version]
    if not entries:
        raise ValueError('Irretrievable exact Ubuntu source: ' + name + '=' + version)
    entries.sort(key=lambda e: (not e['distro_series_link'].endswith('/noble'), e['status'] != 'Published'))
    publication = entries[0]
    url = publication['self_link'] + '?ws.op=sourceFileUrls'
    download(url, target / 'urls.json')
    urls = json.loads((target / 'urls.json').read_text())
    by_name = {urllib.parse.unquote(urllib.parse.urlparse(u).path.rsplit('/', 1)[-1]): u for u in urls}
    dscs = [n for n in by_name if n.endswith('.dsc')]
    if len(dscs) != 1:
        raise ValueError('Missing unique .dsc: ' + name)
    records = []
    def fetch(filename, expected=None, size=None):
        safe_name(filename)
        if '/' in filename:
            raise ValueError('Unsafe source filename')
        # Prefer Ubuntu's archive mirror; Launchpad retains superseded versions.
        # Both routes must satisfy the same .dsc checksum, never a newer version.
        prefix = name[:4] if name.startswith('lib') else name[0]
        mirror = 'https://archive.ubuntu.com/ubuntu/pool/' + publication['component_name'] + '/' + prefix + '/' + name + '/' + filename
        import urllib.error
        old = json.loads((target / 'record.json').read_text()) if (target / 'record.json').exists() else {'files': []}
        retained = next((f for f in old['files'] if Path(f['path']).name == filename), None)
        deadline = time.monotonic() + DOWNLOAD_SECONDS
        first_url = retained['url'] if retained else mirror
        try:
            record = download(first_url, target / filename, expected,
                              expected_size=size, deadline=deadline)
        except (urllib.error.URLError, TimeoutError):
            if first_url == by_name[filename]:
                raise
            record = download(by_name[filename], target / filename, expected,
                              expected_size=size, deadline=deadline)
        if size is not None and record['size'] != size:
            raise ValueError('Source size mismatch')
        record['path'] = str((target / filename).relative_to(output))
        records.append(record)
    fetch(dscs[0])
    for filename, checksum, size in parse_dsc((target / dscs[0]).read_text(), name, version):
        fetch(filename, checksum, size)
    result = {'name': name, 'version': version, 'publication': publication['self_link'], 'files': records}
    (target / 'record.json').write_text(json.dumps(result, indent=2) + '\n')
    print('Captured', name, version, flush=True)
    return result


def main():
    p = argparse.ArgumentParser()
    p.add_argument('inventory', type=Path)
    p.add_argument('output', type=Path)
    p.add_argument('--only', help='Local resolver probe only; not a complete bundle')
    args = p.parse_args()
    rows = [line.split('\t') for line in args.inventory.read_text().splitlines()]
    if any(len(row) != 4 or not all(row) for row in rows):
        raise ValueError('Invalid final runtime inventory')
    sources = sorted({(row[2], row[3]) for row in rows})
    if args.only:
        sources = [s for s in sources if s[0] == args.only]
        if not sources:
            raise ValueError('Probe source not present')
    args.output.mkdir(parents=True, exist_ok=True)
    with ThreadPoolExecutor(max_workers=4) as executor:
        records = list(executor.map(lambda s: capture(*s, args.output), sources))
    (args.output / 'sources.json').write_text(json.dumps({'complete': not bool(args.only), 'packages': rows, 'sources': records}, indent=2) + '\n')

if __name__ == '__main__':
    main()
