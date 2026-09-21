"""Synthetic API/browser checks. Run inside the application's network-none namespace.
Never print API keys, raw config, logs, payloads or databases. No real providers.
"""
import copy
import http.server
import json
import os
from pathlib import Path
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET

PORT=int(os.environ.get('SMOKE_PORT','8789'))
CONFIG=Path(os.environ.get('SMOKE_CONFIG','/config'))
HERE=Path(__file__).resolve().parent
OUTPUT=Path(os.environ.get('SMOKE_OUTPUT','/evidence'))
FIXTURE=Path(os.environ.get('SMOKE_FIXTURE',str(HERE/'description-work.json')))
ROOT=os.environ.get('SMOKE_EMPTY_ROOT','/tmp/fork-empty')
TEXT='Synthetic metadata persistence text, authored for this test.'
key=''

def api(path,method='GET',body=None,expected=None):
    req=urllib.request.Request(f'http://127.0.0.1:{PORT}/api/v1/'+path,method=method,headers={'X-Api-Key':key,'Content-Type':'application/json'},data=None if body is None else json.dumps(body).encode())
    try:
        with urllib.request.urlopen(req,timeout=30) as r:status,value=r.status,json.load(r)
    except urllib.error.HTTPError as e:
        status=e.code
        try:value=json.load(e)
        except json.JSONDecodeError:
            raise AssertionError(f'API not ready or non-JSON error (HTTP {status})') from None
    assert status==expected if expected is not None else 200<=status<300, f'{method} {path}: unexpected status {status}'
    return value

def ready():
    global key
    deadline=time.monotonic()+120
    last='No API key yet'
    while time.monotonic()<deadline:
        try:
            config=ET.parse(CONFIG/'config.xml').getroot()
            if config.findtext('Port')!=str(PORT):
                raise RuntimeError('Disposable config port does not match requested API port')
            key=config.findtext('ApiKey') or ''
            if key:
                status=api('system/status')
                if status.get('appData')!=str(CONFIG):
                    raise RuntimeError('API responded from an unexpected instance')
                return
        except (OSError,ET.ParseError,urllib.error.URLError,AssertionError,json.JSONDecodeError) as error:
            last=str(error) if isinstance(error,AssertionError) else type(error).__name__
        time.sleep(.5)
    raise TimeoutError('Application/API readiness failed: '+last)

def fields(r):return {f['name']:f for f in r['fields']}

def state(r,audio):
    f=fields(r)
    assert f['useManualCategoryRanges']['value'] is True
    assert f['audiobookCategoryRanges']['value']==audio
    assert f['ebookCategoryRanges']['value']=='73, 7000-7999'
    assert f['categories']['value']==[42,50,60,73,7020]
    assert not any(r.get(k) for k in ('enableRss','enableAutomaticSearch','enableInteractiveSearch'))

def settings_initial():
    assert api('rootfolder')==[] and api('book')==[] and api('downloadclient')==[]
    templates=api('indexer/schema')
    for kind in ('Newznab','Torznab'):
        r=copy.deepcopy(next(t for t in templates if t['implementation']==kind)); f=fields(r)
        assert f['useManualCategoryRanges']['value'] is False
        assert f['useManualCategoryRanges']['type']=='checkbox'
        for n in ('audiobookCategoryRanges','ebookCategoryRanges'):assert f[n]['type']=='textbox'
        r.update(name='Isolated '+kind,enableRss=False,enableAutomaticSearch=False,enableInteractiveSearch=False,priority=25)
        for n,v in {'baseUrl':'http://indexer.invalid','categories':[42,50,60,73,7020],'useManualCategoryRanges':True,'audiobookCategoryRanges':'42-60','ebookCategoryRanges':'73, 7000-7999'}.items():f[n]['value']=v
        bad=copy.deepcopy(r);fields(bad)['audiobookCategoryRanges']['value']='60-42';api('indexer','POST',bad,400)
        saved=api('indexer','POST',r,201);path='indexer/'+str(saved['id']);current=api(path);state(current,'42-60')
        for n,v in [('audiobookCategoryRanges','0'),('ebookCategoryRanges','2147483648'),('ebookCategoryRanges','60-80')]:
            bad=copy.deepcopy(current);fields(bad)[n]['value']=v;api(path,'PUT',bad,400);state(api(path),'42-60')
        bad=copy.deepcopy(current);fields(bad)['useManualCategoryRanges']['value']=False;fields(bad)['ebookCategoryRanges']['value']='60';api(path+'?forceSave=true','PUT',bad,400);state(api(path),'42-60')
    subprocess.run(['node',str(HERE/'browser/check.cjs'),str(PORT)],cwd=OUTPUT,check=True)

def snapshot():
    books=[b for b in api('book') if b.get('mediaType')=='audiobook']
    assert len(books)==1
    b=api('book/'+str(books[0]['id']));assert b['overview']==TEXT
    editions=api('edition?bookId='+str(b['id']))
    selected=next(e for e in editions if e['foreignEditionId']=='gr:229993331-audiobook')
    assert selected['monitored'] is True and selected['manualAdd'] is True
    assert selected['title']=='Synthetisches Testbuch' and selected['language'] in ('deu','de','ger')
    return {'bookId':b['id'],'overview':b['overview'],'selected':{k:selected.get(k) for k in ('id','foreignEditionId','title','language','monitored','manualAdd','narratorNames')}}

def metadata_initial():
    fixture=json.loads(FIXTURE.read_text());fixture['work']['description']=TEXT
    author={'author':{'id':'hc:85052','name':'Synthetic Author','sortName':'Author, Synthetic','slug':'synthetic-author','hardcoverAuthorId':'hc:85052','goodreadsAuthorId':'gr:4192148'},'books':[fixture['work']],'series':[],'pagination':{'page':1,'totalPages':1,'hasNext':False},'summary':{'totalBooks':1}}
    class Handler(http.server.BaseHTTPRequestHandler):
        def log_message(self,format,*args):pass
        def do_GET(self):
            payload=fixture if '/work/' in self.path else author if '/author' in self.path else None
            self.send_response(200 if payload else 404);self.send_header('Content-Type','application/json');self.end_headers();self.wfile.write(json.dumps(payload or {}).encode())
    server=http.server.ThreadingHTTPServer(('127.0.0.1',0),Handler);thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
    try:
        config=api('config/development');config['metadataServerUrl']=f'http://127.0.0.1:{server.server_port}';api('config/development/1','PUT',config)
        metadata=api('config/metadataprovider');assert metadata['writeAudioTags']=='no'
        lookup=api('book/lookup?term=hc%3A463439&mediaType=audiobook');assert len(lookup)==1;book=lookup[0];assert book['overview']==TEXT
        quality=api('qualityprofile')[0]['id'];profile=api('metadataprofile')[0]['id']
        api('rootfolder','POST',{'name':'Synthetic empty root','path':ROOT,'folderType':1,'isCalibreLibrary':False,'defaultTags':[],'audiobookQualityProfileId':quality,'audiobookMetadataProfileId':profile,'audiobookMonitored':False,'audiobookMonitorExistingMode':'none','audiobookMonitorNewItems':'none','audiobookWriteAudioBookShelfMetadataJson':False,'audiobookWriteAudioBookShelfCover':False})
        book['author'].update(qualityProfileId=quality,audiobookQualityProfileId=quality,metadataProfileId=profile,audiobookMetadataProfileId=profile,rootFolderPath=ROOT,audiobookRootFolderPath=ROOT,monitored=False,audiobookMonitored=False,ebookMonitored=False,addOptions={'monitor':'specificBook','searchForMissingBooks':False})
        book.update(mediaType='audiobook',monitored=False,audiobookMonitored=False,ebookMonitored=False,addOptions={'searchForNewBook':False})
        api('book?mediaType=audiobook','POST',book)
        deadline=time.monotonic()+90
        while True:
            books=[b for b in api('book') if b.get('mediaType')=='audiobook']
            if books:break
            assert time.monotonic()<deadline;time.sleep(.5)
        b=api('book/'+str(books[0]['id'])); editions=api('edition?bookId='+str(b['id']))
        for edition in editions:edition.update(monitored=edition['foreignEditionId']=='gr:229993331-audiobook',manualAdd=edition['foreignEditionId']=='gr:229993331-audiobook')
        b.update(editions=editions,anyEditionOk=False);api('book/'+str(b['id']),'PUT',b)
        before=snapshot()
        for _ in range(2):
            cmd=api('command','POST',{'name':'RefreshBook','bookId':b['id']});deadline=time.monotonic()+90
            while True:
                status=api('command/'+str(cmd['id']))['status']
                if status=='completed':break
                assert status not in ('failed','aborted') and time.monotonic()<deadline;time.sleep(.5)
            assert snapshot()==before
        (OUTPUT/'metadata-before.json').write_text(json.dumps(before,indent=2)+'\n')
    finally:server.shutdown();server.server_close();thread.join()

def main():
    OUTPUT.mkdir(exist_ok=True,parents=True);ready()
    # Successful readiness must not be an accidental authentication bypass.
    for headers in ({},{'X-Api-Key':'deliberately-invalid-smoke-key'}):
        request=urllib.request.Request(f'http://127.0.0.1:{PORT}/api/v1/system/status',headers=headers)
        try:
            with urllib.request.urlopen(request,timeout=10):
                raise AssertionError('API accepted missing or invalid authentication')
        except urllib.error.HTTPError as error:
            assert error.code==401,'Unexpected unauthenticated API status'
    assert api('downloadclient')==[] and api('config/metadataprovider')['writeAudioTags']=='no'
    if sys.argv[1]=='initial':settings_initial();metadata_initial()
    elif sys.argv[1]=='restart':
        indexers=api('indexer');assert len(indexers)==2
        for r in indexers:state(r,'42-59, 60')
        assert snapshot()==json.loads((OUTPUT/'metadata-before.json').read_text())
    else:raise ValueError('Expected initial or restart phase')
    (OUTPUT/('api-'+sys.argv[1]+'.json')).write_text(json.dumps({'passed':True,'phase':sys.argv[1],'metadata':'synthetic V5, not authenticated Hardcover fallback','noDownloaders':True})+'\n')

if __name__=='__main__':main()
