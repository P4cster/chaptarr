"""Native reuse of the exact CI checks; NEVER evidence of Docker execution.
Usage: native_smoke.py --runtime ABS --guard ABS --output ABS
Requires built UI beside Chaptarr.dll, dotnet, Node and Playwright on the caller's
isolated tool paths. The supplied LD_PRELOAD guard must deny non-loopback connect.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from smoke import ROOT, write_config, sqlite_check


def main():
    parser=argparse.ArgumentParser()
    for name in ('runtime','guard','output'):parser.add_argument('--'+name,type=Path,required=True)
    args=parser.parse_args()
    assert all(p.is_absolute() for p in (args.runtime,args.guard,args.output))
    assert (args.runtime/'Chaptarr.dll').is_file() and (args.runtime/'UI/index.html').is_file()
    assert args.guard.is_file()
    args.output.mkdir(parents=True,exist_ok=False)
    def hashes():
        return {str(p.relative_to(args.runtime)):hashlib.sha256(p.read_bytes()).hexdigest()
                for p in args.runtime.rglob('*') if p.is_file()}
    before=hashes()
    with socket.socket() as sock:
        sock.bind(('127.0.0.1',0));port=sock.getsockname()[1]
    data=Path(tempfile.mkdtemp(prefix='private-',dir=args.output))
    config=data/'config';config.mkdir();empty=data/'empty';empty.mkdir()
    write_config(config,port)
    original_key=ET.parse(config/'config.xml').getroot().findtext('ApiKey')
    env=dict(os.environ,LD_PRELOAD=str(args.guard),DOTNET_SYSTEM_NET_DISABLEIPV6='1',
             SMOKE_PORT=str(port),SMOKE_CONFIG=str(config),SMOKE_OUTPUT=str(args.output),
             SMOKE_EMPTY_ROOT=str(empty),SMOKE_FIXTURE=str(ROOT/'src/Chaptarr.Core.Test/Fixtures/description-work.json'))
    for name in list(env):
        if name.lower() in ('http_proxy','https_proxy','all_proxy') or name.upper().startswith(('CHAPTARR__','ASPNETCORE_')):
            env.pop(name)
    process=None;exits=[]
    def stop():
        nonlocal process
        if process is not None:
            process.terminate()
            try:process.wait(timeout=20)
            except subprocess.TimeoutExpired:process.kill();process.wait()
            exits.append(process.returncode);process=None
    try:
        for phase in ('initial','restart'):
            process=subprocess.Popen(['dotnet',str(args.runtime/'Chaptarr.dll'),'-nobrowser',
                                      '-nosingleinstancecheck','-data='+str(config)],cwd=ROOT,env=env,
                                     stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
            subprocess.run([sys.executable,str(Path(__file__).with_name('api_check.py')),phase],
                           cwd=ROOT,env=env,check=True,timeout=600)
            assert process.poll() is None,'Expected owned application process to remain alive'
            assert ET.parse(config/'config.xml').getroot().findtext('ApiKey')==original_key,'Disposable key changed'
            stop();assert exits[-1]==0,'Application did not stop cleanly'
            sqlite_check(config);assert not list(empty.iterdir())
        assert hashes()==before,'Runtime changed during smoke'
        with socket.socket() as sock:assert sock.connect_ex(('127.0.0.1',port))!=0
        (args.output/'native-smoke.json').write_text(json.dumps({'passed':True,'mode':'native NOT image',
            'exits':exits,'sqliteRestart':True,'emptyMediaRoot':True,'configKeyStable':True,
            'instanceIdentityVerified':True,'portClosed':True,'runtimeSha256':before},indent=2)+'\n')
        print('NATIVE SMOKE PASSED; API/browser/two refreshes/restart/SQLite; not container evidence')
    finally:
        stop()
        shutil.rmtree(data)


if __name__=='__main__':main()
