"""CI-only publication; same loaded image, fail closed on registry lookup errors."""
import base64
import json
import os
from pathlib import Path
import subprocess
import tempfile
import urllib.error
import urllib.parse
import urllib.request
from image_record import inspect
from validate import validate

IMAGE='ghcr.io/p4cster/chaptarr'

def registry_request(url, token):
    request=urllib.request.Request(url, headers={'Authorization':'Bearer '+token,'Accept':'application/vnd.docker.distribution.manifest.v2+json'})
    try:
        with urllib.request.urlopen(request,timeout=60) as r:return r.status,json.load(r),dict(r.headers)
    except urllib.error.HTTPError as e:
        if e.code==404:return 404,None,{}
        raise RuntimeError('Registry read failed (HTTP %s)' % e.code) from None

def main():
    e=os.environ
    assert e.get('GITHUB_ACTIONS')=='true','Publication is CI-only'
    sha=e['EXPECTED_SHA'];version=e['RELEASE_VERSION']
    validate(e['GITHUB_REPOSITORY'],e['GITHUB_REF'],e['GITHUB_SHA'],sha,version,False)
    tag_sha=subprocess.check_output(['git','rev-parse','--verify',f'refs/tags/{version}^{{commit}}'],text=True).strip()
    tags=validate(e['GITHUB_REPOSITORY'],e['GITHUB_REF'],e['GITHUB_SHA'],sha,version,True,tag_sha)
    expected=inspect('chaptarr-fork:test')
    basic=base64.b64encode((e['GHCR_USER']+':'+e['GHCR_TOKEN']).encode()).decode()
    url='https://ghcr.io/token?service=ghcr.io&scope=repository:p4cster/chaptarr:pull,push'
    req=urllib.request.Request(url,headers={'Authorization':'Basic '+basic})
    with urllib.request.urlopen(req,timeout=60) as r: token=json.load(r)['token']
    for tag in tags:
        status,_,_=registry_request(f'https://ghcr.io/v2/p4cster/chaptarr/manifests/{tag}',token)
        assert status==404,'Refusing to overwrite an existing image tag'
    # Credentials exist only in an ephemeral CI temp directory, never the source or evidence.
    with tempfile.TemporaryDirectory(prefix='ghcr-',dir=e['RUNNER_TEMP']) as d:
        env=dict(e,DOCKER_CONFIG=d)
        subprocess.run(['docker','login','ghcr.io','-u',e['GHCR_USER'],'--password-stdin'],input=e['GHCR_TOKEN'],text=True,env=env,check=True)
        digests=[]
        for tag in tags:
            target=IMAGE+':'+tag
            subprocess.run(['docker','tag','chaptarr-fork:test',target],check=True,env=env)
            subprocess.run(['docker','push',target],check=True,env=env)
            status,manifest,headers=registry_request(f'https://ghcr.io/v2/p4cster/chaptarr/manifests/{tag}',token)
            assert status==200 and manifest is not None and manifest['config']['digest']==expected
            digest=next(v for k,v in headers.items() if k.lower()=='docker-content-digest')
            digests.append(digest)
            subprocess.run(['docker','pull',IMAGE+'@'+digest],check=True,env=env)
            assert inspect(IMAGE+'@'+digest)==expected
        assert len(set(digests))==1
    out=Path('release-evidence');out.mkdir(exist_ok=True)
    (out/'published.json').write_text(json.dumps({'image':IMAGE,'digest':digests[0],'tags':tags,'source':sha,'testedImageId':expected},indent=2)+'\n')

if __name__=='__main__':main()
