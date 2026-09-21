"""Compare complete ESLint diagnostics against upstream with the same toolchain."""
import json
import os
from pathlib import Path
import subprocess
import tarfile
import tempfile

ROOT = Path(__file__).resolve().parents[2]
BASE = 'fb1a55b2424206c1479f13b6a801a70ed2c14184'

def lint(root):
    command = [str(ROOT/'node_modules/.bin/eslint'), '--format', 'json', '--config', str(root/'.eslintrc'), 'frontend/']
    # Use the actual upstream script arguments, not a reduced file selection.
    import shlex
    script = json.loads((ROOT/'package.json').read_text())['scripts']['lint']
    args=shlex.split(script)
    if args[0]!='eslint': raise RuntimeError('Review changed lint script')
    command=[str(ROOT/'node_modules/.bin/eslint'), *args[1:], '--format','json']
    p=subprocess.run(command,cwd=root,text=True,capture_output=True)
    if p.returncode not in (0,1): raise RuntimeError('ESLint failed to execute: '+p.stderr)
    records=json.loads(p.stdout)
    return sorted([{'file':str(Path(r['filePath']).relative_to(root)), 'messages':r['messages']} for r in records if r['messages']],key=lambda r:r['file'])

if __name__=='__main__':
    with tempfile.TemporaryDirectory(prefix='chaptarr-lint-') as d:
        base=Path(d)
        archive=base/'source.tar'
        with archive.open('wb') as f: subprocess.run(['git','archive',BASE],cwd=ROOT,stdout=f,check=True)
        with tarfile.open(archive) as f:f.extractall(base,filter='data')
        (base/'node_modules').symlink_to(ROOT/'node_modules',target_is_directory=True)
        before=lint(base); after=lint(ROOT)
        out=ROOT/'release-evidence';out.mkdir(exist_ok=True)
        (out/'lint-comparison.json').write_text(json.dumps({'baseline':before,'candidate':after,'equal':before==after},indent=2)+'\n')
        assert before==after,'New or changed lint diagnostics; inspect comparison'
        print('Lint diagnostics equal baseline; global lint is NOT clean' if after else 'Lint clean')
