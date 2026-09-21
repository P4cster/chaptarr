"""CI container orchestration. No host media, Docker socket mount or outbound network."""
import json
import os
from pathlib import Path
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import uuid
from image_record import inspect,digest

ROOT=Path(__file__).resolve().parents[2]

def docker(*args):return subprocess.check_output(['docker',*map(str,args)],text=True).strip()

def write_config(config, port):
    """Provision only a new disposable instance; never race lazy key generation."""
    import secrets
    import xml.etree.ElementTree as ET
    values = {'BindAddress':'127.0.0.1', 'Port':str(port), 'ApiKey':secrets.token_hex(16),
              'EnableSsl':'False', 'LaunchBrowser':'False', 'UpdateAutomatically':'False',
              'AuthenticationMethod':'External', 'AuthenticationRequired':'DisabledForLocalAddresses',
              'LogLevel':'Off', 'LogSql':'False', 'AnalyticsEnabled':'False'}
    root=ET.Element('Config')
    for name,value in values.items():ET.SubElement(root,name).text=value
    fd=os.open(config/'config.xml',os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
    with os.fdopen(fd,'wb') as output:ET.ElementTree(root).write(output,encoding='utf-8')

def sqlite_check(data):
    with sqlite3.connect(f'file:{data / "chaptarr.db"}?mode=ro',uri=True) as db:
        rows=db.execute('SELECT Settings FROM Indexers').fetchall();assert len(rows)==2
        for row in rows:
            v=json.loads(row[0]);assert v['useManualCategoryRanges'] is True and v['audiobookCategoryRanges']=='42-59, 60' and v['ebookCategoryRanges']=='73, 7000-7999'
        assert db.execute('SELECT count(*) FROM BookFiles').fetchone()[0]==0
        assert db.execute('SELECT count(*) FROM Books WHERE Overview=?',('Synthetic metadata persistence text, authored for this test.',)).fetchone()[0]>=1

def main():
    assert os.environ.get('GITHUB_ACTIONS')=='true','Container smoke is reserved for authorized CI'
    image=sys.argv[1];identifier=inspect(image)
    evidence=ROOT/'release-evidence';evidence.mkdir(exist_ok=True)
    name='chaptarr-smoke-'+uuid.uuid4().hex
    docker('build','-f','build-tools/fork-release/Dockerfile.smoke','-t','chaptarr-fork:smoke',ROOT)
    with tempfile.TemporaryDirectory(prefix='chaptarr-smoke-',dir=os.environ['RUNNER_TEMP']) as tmp:
        d=Path(tmp);config=d/'config';config.mkdir();output=d/'evidence';output.mkdir()
        write_config(config,8789)
        user=f'{os.getuid()}:{os.getgid()}'
        created=False
        try:
            docker('create','--name',name,'--network','none','--user',user,'--cap-drop','ALL','--security-opt','no-new-privileges','--mount',f'type=bind,src={config},dst=/config',identifier)
            created=True
            cfg=json.loads(docker('inspect',name))[0]
            assert cfg['HostConfig']['NetworkMode']=='none'
            assert not cfg['HostConfig']['PortBindings']
            assert len(cfg['Mounts'])==1 and cfg['Mounts'][0]['Destination']=='/config'
            docker('cp',name+':/usr/share/chaptarr/source/source.tar.gz',d/'source.tar.gz')
            docker('cp',name+':/usr/share/chaptarr/source/revision.txt',d/'revision.txt')
            assert (d/'revision.txt').read_text().strip()==os.environ['EXPECTED_SHA']
            assert digest(d/'source.tar.gz')==digest(ROOT/'release-source/source.tar.gz')
            docker('start',name);docker('exec',name,'mkdir','-p','/tmp/fork-empty')
            (evidence/'runtime-packages.txt').write_text(docker('exec',name,'dpkg-query','-W','-f=${binary:Package}\t${Version}\t${source:Package}\t${source:Version}\n')+'\n')
            (evidence/'ffmpeg-build.txt').write_text(docker('exec',name,'ffmpeg','-version')+'\n')
            assert '--enable-nonfree' not in (evidence/'ffmpeg-build.txt').read_text()
            # Verify retained bytes against THIS image, not the old CI inventory.
            docker('cp',name+':/usr/share/chaptarr/source',d/'source-bundle')
            docker('cp',name+':/app',d/'runtime')
            result = subprocess.check_output([sys.executable, str(ROOT/'build-tools/fork-release/source_manifest.py'),
                'verify', str(d/'source-bundle'), '--inventory', str(evidence/'runtime-packages.txt'),
                '--runtime', str(d/'runtime')], text=True)
            summary = json.loads(result)
            assert summary['integrityPassed'] is True
            (evidence/'source-check.json').write_text(json.dumps(summary, indent=2)+'\n')
            (evidence/'media-tools.txt').write_text(docker('exec',name,'sh','/usr/share/doc/chaptarr/media-smoke.sh')+'\n')
            assert 'm4b-tool 0.5.2' in docker('exec',name,'php','/usr/local/bin/m4b-tool','--version')
            def test(phase):
                subprocess.run(['docker','run','--rm','--network','container:'+name,'--user',user,'--cap-drop','ALL','--security-opt','no-new-privileges','--shm-size','256m','--mount',f'type=bind,src={config},dst=/config,readonly','--mount',f'type=bind,src={output},dst=/evidence','chaptarr-fork:smoke',phase],check=True,timeout=600)
            test('initial')
            assert docker('exec',name,'sh','-c','test -z "$(ls -A /tmp/fork-empty)"')==''
            docker('stop','--time','20',name)
            assert json.loads(docker('inspect',name))[0]['State']['ExitCode']==0
            sqlite_check(config)
            docker('start',name);test('restart')
            docker('stop','--time','20',name)
            assert json.loads(docker('inspect',name))[0]['State']['ExitCode']==0
            sqlite_check(config)
            assert inspect(image)==identifier
            # Allowlist safe assertions only; no config/DB/app logs are uploaded.
            for p in output.glob('*.json'):
                if p.name in ('api-initial.json','api-restart.json','browser-result.json'):
                    shutil.copyfile(p,evidence/p.name)
            (evidence/'image-smoke.json').write_text(json.dumps({'passed':True,'imageId':identifier,'source':os.environ['EXPECTED_SHA'],'network':'none/shared test namespace','sqliteRestart':True,'embeddedSourceVerified':True,'emptyMediaRoot':True},indent=2)+'\n')
        finally:
            if created:docker('rm','-f',name)

if __name__=='__main__':main()
