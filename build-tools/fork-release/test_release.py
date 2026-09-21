import unittest
from validate import validate, BRANCH, REPOSITORY
from pathlib import Path

SHA = 'a' * 40
class ReleaseTests(unittest.TestCase):
    def test_version_and_sha_only(self):
        self.assertEqual(validate(REPOSITORY, BRANCH, SHA, SHA, 'fork-v0.9.958-german.1', True, SHA), ['fork-v0.9.958-german.1', 'sha-' + SHA])
    def test_reject_unsafe_inputs(self):
        good = [REPOSITORY, BRANCH, SHA, SHA, 'fork-v0.9.958-german.1', True, SHA]
        for i, value in [(0,'Chaptarr/chaptarr'),(1,'refs/heads/main'),(2,'b'*40),(3,'abc'),(4,'latest'),(4,'x\ncommand'),(6,'b'*40),(6,None)]:
            args=good.copy();args[i]=value
            with self.subTest(i=i,value=value),self.assertRaises(ValueError): validate(*args)
    def test_dry_run_needs_no_tag(self):
        validate(REPOSITORY, BRANCH, SHA, SHA, 'fork-v0.9.958-german.1', False)
    def test_synthetic_fixtures_have_no_provider_content_or_urls(self):
        import json
        import xml.etree.ElementTree as ET
        root=Path(__file__).resolve().parents[2]
        data=json.loads((root/'src/Chaptarr.Core.Test/Fixtures/description-work.json').read_text())
        self.assertEqual(data['work']['editions'],data['editions'])
        self.assertEqual(len(data['editions']),2)
        def walk(value):
            if isinstance(value,dict):
                for key,child in value.items():
                    self.assertNotIn(key.lower(),('description','biography','coverurl','links','providerurls'))
                    walk(child)
            elif isinstance(value,list):
                for child in value:walk(child)
            elif isinstance(value,str):
                self.assertLess(len(value),80)
                self.assertNotIn('http',value)
        walk(data)
        caps=ET.parse(root/'src/Chaptarr.Core.Test/Fixtures/routing-caps.xml')
        server=caps.find('server')
        assert server is not None
        self.assertEqual(server.attrib['title'],'Synthetic Indexer')
        self.assertEqual(len(caps.findall('./categories/category')),4)
    def test_archive_checksum_uses_real_bytes(self):
        import hashlib
        import tempfile
        from image_record import digest
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'image.tar';p.write_bytes(b'synthetic test bytes')
            before=digest(p)
            self.assertEqual(before,hashlib.sha256(p.read_bytes()).hexdigest())
            p.write_bytes(b'changed bytes');self.assertNotEqual(before,digest(p))
    def test_readiness_waits_for_api_after_config_key_exists(self):
        import http.server
        import tempfile
        import threading
        import api_check
        class Handler(http.server.BaseHTTPRequestHandler):
            calls=0
            def log_message(self,format,*args):pass
            def do_GET(self):
                Handler.calls+=1
                self.send_response(503 if Handler.calls==1 else 200)
                self.end_headers()
                import json
                self.wfile.write(b'Initializing' if Handler.calls==1 else json.dumps({'version':'synthetic','appData':str(p)}).encode())
        previous=(api_check.PORT,api_check.CONFIG)
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)
            server=http.server.ThreadingHTTPServer(('127.0.0.1',0),Handler)
            from smoke import write_config
            write_config(p,server.server_port)
            thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
            try:
                api_check.PORT=server.server_port;api_check.CONFIG=p
                api_check.ready()
                self.assertEqual(Handler.calls,2)
            finally:
                server.shutdown();server.server_close();thread.join()
                api_check.PORT,api_check.CONFIG=previous
    def test_disposable_config_has_private_unique_key_before_start(self):
        import tempfile
        import xml.etree.ElementTree as ET
        import smoke
        self.assertTrue(callable(getattr(smoke,'write_config',None)),
                        'Harness must provision its key before concurrent application startup')
        with tempfile.TemporaryDirectory() as d:
            first=Path(d)/'first';second=Path(d)/'second'
            first.mkdir();second.mkdir()
            smoke.write_config(first,12345);smoke.write_config(second,23456)
            a=ET.parse(first/'config.xml').getroot();b=ET.parse(second/'config.xml').getroot()
            self.assertTrue(len(a.findtext('ApiKey') or '')==32)
            self.assertTrue(a.findtext('ApiKey')!=b.findtext('ApiKey'))
            self.assertEqual(a.findtext('Port'),'12345')
            self.assertEqual(a.findtext('BindAddress'),'127.0.0.1')
            self.assertEqual((first/'config.xml').stat().st_mode & 0o777,0o600)
            with self.assertRaises(FileExistsError):smoke.write_config(first,12345)
    def test_readiness_rejects_another_instance(self):
        import tempfile
        from unittest.mock import patch
        import api_check
        import smoke
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);smoke.write_config(p,12345)
            with patch.object(api_check,'CONFIG',p),patch.object(api_check,'PORT',12345),patch.object(api_check,'api',return_value={'appData':'/wrong-instance'}):
                with self.assertRaisesRegex(RuntimeError,'instance'):
                    api_check.ready()
            with patch.object(api_check,'CONFIG',p),patch.object(api_check,'PORT',23456),patch.object(api_check,'api',return_value={'appData':str(p)}):
                with self.assertRaisesRegex(RuntimeError,'port'):
                    api_check.ready()
    def test_workflow_security_contract(self):
        root=Path(__file__).resolve().parents[2]
        workflows=list((root/'.github/workflows').glob('*.yml'))
        self.assertEqual([p.name for p in workflows],['fork-release.yml'])
        text=workflows[0].read_text()
        self.assertNotIn('pull_request',text)
        self.assertNotIn('contents: write',text)
        self.assertNotIn('DOCKER_PASSWORD',text)
        self.assertIn('persist-credentials: false',text)
        self.assertIn('FORK_PUBLICATION_APPROVED',text)
        for line in text.splitlines():
            if 'uses:' in line:
                self.assertRegex(line,r'@[0-9a-f]{40}(\s|$)')
if __name__=='__main__': unittest.main()
