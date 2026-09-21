"""Retain MPL/LGPL NuGet sources with source/binary package identities."""
import argparse
import hashlib
import json
from pathlib import Path
from phar_sources import archive_files
from source_delivery import download


def capture(output):
    rows = json.loads(Path(__file__).with_name('managed-source-lock.json').read_text())
    for row in rows:
        name = row['name'].split('/')[0]
        path = output / (name + '.tar.gz')
        download(row['url'], path, row['sha256'])
        files = archive_files(path)
        if name == 'TagLibSharp-Lidarr':
            docs = json.loads(Path(__file__).with_name('taglib-pdb-documents.json').read_text())
            # The original Windows build used CRLF. Verify the compiler-recorded
            # SHA1 document digests; don't substitute the unrelated current HEAD.
            for doc in docs:
                relative = doc['name'].replace('\\', '/').split('/src/', 1)[1]
                source = files['src/' + relative]
                variants = (source, source.replace(b'\r\n', b'\n').replace(b'\n', b'\r\n'))
                if doc['algorithm'] != 'ff1816ec-aa5e-4d10-87f7-6f4963833460' or not any(hashlib.sha1(b).hexdigest() == doc['hash'] for b in variants):
                    raise ValueError('TagLib compiler-source mismatch: ' + relative)
            row['compilerDocumentMatches'] = len(docs)
        notices = {n: b.decode(errors='replace') for n, b in files.items()
                   if Path(n).name.lower().startswith(('license', 'copying', 'notice', 'authors'))}
        if not notices:
            raise ValueError('Source license missing: ' + name)
        (output / (name + '-NOTICES.txt')).write_text('\n'.join(n + '\n' + b for n, b in sorted(notices.items())))
    (output / 'managed-sources.json').write_text(json.dumps(rows, indent=2) + '\n')

if __name__ == '__main__':
    p = argparse.ArgumentParser(); p.add_argument('output', type=Path)
    a = p.parse_args(); a.output.mkdir(parents=True, exist_ok=True); capture(a.output)
