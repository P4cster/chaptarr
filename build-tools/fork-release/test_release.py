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
        self.assertEqual(caps.find('server').attrib['title'],'Synthetic Indexer')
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
