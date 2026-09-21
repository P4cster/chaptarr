"""Retain MPL/LGPL NuGet sources with source/binary package identities."""
import argparse
import hashlib
import json
from pathlib import Path
from phar_sources import archive_files
from source_delivery import download, safe_name, sha256


def original_notices(files, scopes=()):
    # Keep whole original files: headers may carry multiple authors, conditions,
    # exceptions or notices beyond a one-line copyright. Never fill placeholders.
    return {n: b for n, b in files.items()
            if Path(n).name.lower().startswith(('license', 'copying', 'notice', 'authors', 'patents'))
            or any(n.startswith(scope) for scope in scopes)}


def retain_notices(output, prefix, files, scopes):
    notices = original_notices(files, scopes)
    if not notices:
        raise ValueError('Source license missing: ' + prefix)
    hashes = {}
    for name, data in sorted(notices.items()):
        safe_name(name)
        path = output / (prefix + '-original-notices') / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        hashes[str(path.relative_to(output))] = sha256(path)
    return hashes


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
        scopes = row.get('noticeScopes', [])
        row['originalNoticeFiles'] = retain_notices(output, name, files, scopes)
        notices = original_notices(files, scopes)
        (output / (name + '-NOTICES.txt')).write_bytes(b'\n'.join(
            n.encode() + b'\n' + b for n, b in sorted(notices.items())))
        for item in row.get('additionalSources', []):
            safe_name(item['file'])
            download(item['url'], output / item['file'], item['sha256'])
        if 'provenanceFile' in row:
            evidence = Path(__file__).with_name(row['provenanceFile'])
            if sha256(evidence) != row['provenanceSha256']:
                raise ValueError('Package provenance record changed')
            (output / evidence.name).write_bytes(evidence.read_bytes())
    (output / 'managed-sources.json').write_text(json.dumps(rows, indent=2) + '\n')

if __name__ == '__main__':
    p = argparse.ArgumentParser(); p.add_argument('output', type=Path)
    a = p.parse_args(); a.output.mkdir(parents=True, exist_ok=True); capture(a.output)
