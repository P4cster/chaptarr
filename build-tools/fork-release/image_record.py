import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys

def digest(path):
    with Path(path).open('rb') as f: return hashlib.file_digest(f,'sha256').hexdigest()

def inspect(image):
    value=json.loads(subprocess.check_output(['docker','image','inspect',image],text=True))[0]
    labels=value['Config']['Labels']
    assert value['Os']=='linux' and value['Architecture']=='amd64'
    assert labels['org.opencontainers.image.source']=='https://github.com/P4cster/chaptarr'
    assert labels['org.opencontainers.image.revision']==os.environ['EXPECTED_SHA']
    assert labels['org.opencontainers.image.version']==os.environ['RELEASE_VERSION']
    assert labels['org.opencontainers.image.licenses']=='GPL-3.0-only'
    return value['Id']

if __name__=='__main__':
    mode,folder=sys.argv[1:];folder=Path(folder)
    if mode=='record':
        record={'sha':os.environ['EXPECTED_SHA'],'version':os.environ['RELEASE_VERSION'], 'imageId':inspect('chaptarr-fork:test'),'tarSha256':digest(folder/'image.tar')}
        (folder/'record.json').write_text(json.dumps(record,indent=2)+'\n')
    else:
        r=json.loads((folder/'record.json').read_text())
        assert r['sha']==os.environ['EXPECTED_SHA'] and r['version']==os.environ['RELEASE_VERSION']
        assert r['tarSha256']==digest(folder/'image.tar')
        if mode=='loaded': assert inspect('chaptarr-fork:test')==r['imageId']
        else: assert mode=='verify'
