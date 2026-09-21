"""Pinned, redacted full-history secret scan. Does not publish reports containing values."""
import argparse
import hashlib
from pathlib import Path
import subprocess
import tarfile
import tempfile
import urllib.request

VERSION='8.24.3'
SHA256='9991e0b2903da4c8f6122b5c3186448b927a5da4deef1fe45271c3793f4ee29c'

def run(scanner):
    Path('release-evidence').mkdir(exist_ok=True)
    subprocess.run([str(scanner),'git','.', '--log-opts=--all','--ignore-gitleaks-allow','--max-decode-depth=2','--redact=100','--no-color','--report-format=json','--report-path=release-evidence/secrets-redacted.json'],check=True)

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--scanner',type=Path);a=p.parse_args()
    if a.scanner:run(a.scanner.resolve())
    else:
        with tempfile.TemporaryDirectory(prefix='fork-scanner-') as tmp:
            d=Path(tmp);archive=d/'scanner.tar.gz'
            url=f'https://github.com/gitleaks/gitleaks/releases/download/v{VERSION}/gitleaks_{VERSION}_linux_x64.tar.gz'
            with urllib.request.urlopen(url,timeout=60) as r:archive.write_bytes(r.read())
            assert hashlib.sha256(archive.read_bytes()).hexdigest()==SHA256,'Scanner checksum mismatch'
            with tarfile.open(archive) as tar:tar.extract('gitleaks',path=d,filter='data')
            run(d/'gitleaks')
