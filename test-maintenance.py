import os
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).parent / 'server'))
import reader_app as app
import reader_sync as sync
import reader_cleanup as cleanup


class Maintenance(unittest.TestCase):
    def test_shared_pause(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(sync, 'DB_PATH', str(Path(folder)/'test.db')):
            sync.init_db()
            with sync.connect() as db:
                for key in ('101', '102'):
                    app.set_work_source(db, key, 'toki36.com')
                db.execute("UPDATE reader_jobs SET state='verification'")
                db.execute("INSERT INTO reader_paused_sources VALUES ('toki36.com','waiting')")
                app.set_work_source(db, '101', 'toki37.com')
                self.assertEqual(app.verification_message(db,'102'), 'waiting')
                db.execute("DELETE FROM reader_jobs WHERE work_id='102'")
                self.assertFalse(app.verification_message(db,'102'))
                db.execute("INSERT INTO reader_paused_sources VALUES ('toki36.com','stale')")
            sync.init_db()
            with sync.connect() as db:
                self.assertFalse(app.verification_message(db,'102'))

    def test_retention(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(cleanup, 'BACKUPS', Path(folder).resolve()), patch.object(os, 'geteuid', return_value=Path(folder).stat().st_uid, create=True):
            paths=[]
            for i in range(8):
                p=cleanup.BACKUPS / f'deploy-2026120100000{i}-abcdef0'
                paths.append(p)
                p.mkdir()
                if i != 0:
                    (p/'.complete').touch()
                if i == 1:
                    (p/'.keep').touch()
                if i != 2:
                    os.utime(p,(1,1))
            self.assertEqual(cleanup.backups(False),0)
            self.assertEqual(cleanup.backups(True),2)
            self.assertEqual([i for i,p in enumerate(paths) if p.exists()],[0,1,2,5,6,7])

class BackupBrowser(unittest.TestCase):
    def test_gzip_roundtrip(self):
        from playwright.sync_api import sync_playwright, expect
        import importlib
        import json
        import gzip
        fixture = importlib.import_module('test-app').ReaderAppTest()
        fixture.setUp()
        self.addCleanup(fixture.tearDown)
        content = ['한글 본문 ' * 100] * 1000
        with sync.connect() as db:
            db.execute("INSERT INTO reader_works VALUES('999','newtoki1.org','backup',1)")
            db.execute("""INSERT INTO reader_episodes
                (work_id,episode_id,ordinal,title,source_url,paragraphs_json,state,updated_at)
                VALUES('999','91',1,'91','https://newtoki1.org/novel/999/91',?,'ready',1)""",
                (json.dumps(content,ensure_ascii=False),))
        with sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=os.environ.get('READER_TEST_BROWSER'), headless=True)
            page = browser.new_page()
            page.set_default_timeout(7000)
            page.goto(fixture.base+'/app/manage')
            page.locator('#token').fill(sync.SYNC_TOKEN)
            page.locator('#login-form button').first.click()
            page.locator('.work-options > summary').click()
            with page.expect_download() as result:
                page.get_by_role('button',name='작품 백업',exact=True).click()
            download = result.value
            self.assertTrue(download.suggested_filename.endswith('.json.gz'))
            raw = download.path().read_bytes()
            data = json.loads(gzip.decompress(raw))
            self.assertIn('checksum',data)
            page.locator('#tab-server').click()
            page.locator('#restore-form').evaluate('(form)=>form.closest("details").open=true')
            def upload(payload):
                page.locator('#restore-file').set_input_files(dict(name='test.json.gz',mimeType='application/gzip',buffer=payload))
                page.locator('#restore-form button').click()
            data['work']['title']='changed'
            upload(gzip.compress(json.dumps(data).encode()))
            expect(page.locator('#manage-message')).to_contain_text('검증값')
            page.on('dialog',lambda dlg:dlg.accept())
            with page.expect_response('**/manage/restore') as response:
                upload(raw)
            self.assertEqual(response.value.status,200)
            with sync.connect() as db:
                self.assertEqual(json.loads(db.execute("select paragraphs_json from reader_episodes").fetchone()[0]),content)
            browser.close()
