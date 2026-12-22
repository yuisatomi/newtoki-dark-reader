"""Offline mobile checkpoint and stale replay protection."""
import importlib
import json
import os
from pathlib import Path
import unittest

app = importlib.import_module('test-app')


class MobileCheckpointTest(unittest.TestCase):
    def test_hidden_offline_recovery_and_newer_remote(self):
        try:
            from playwright.sync_api import expect, sync_playwright
        except ImportError:
            self.skipTest('Playwright required')
        chrome = os.environ.get('READER_TEST_BROWSER', r'C:\Program Files\Google\Chrome\Application\chrome.exe')
        if not Path(chrome).exists():
            self.skipTest('Chrome required')
        fixture = app.ReaderAppTest()
        fixture.setUp()
        self.addCleanup(fixture.tearDown)
        with app.reader_sync.connect() as db:
            db.execute("INSERT INTO reader_works VALUES('999','newtoki1.org','mobile',1)")
            for ordinal, eid in enumerate(('91', '20'), 1):
                db.execute("""INSERT INTO reader_episodes
                    (work_id,episode_id,ordinal,title,source_url,paragraphs_json,state,updated_at)
                    VALUES('999',?,?,?,?,?,'ready',1)""", (eid, ordinal, eid,
                    f'https://newtoki1.org/novel/999/{eid}', json.dumps(['page '*20]*100)))

        def progress():
            with app.reader_sync.connect() as db:
                return dict(db.execute("SELECT * FROM progress WHERE work_id='999'").fetchone())

        with sync_playwright() as pw:
            browser = pw.chromium.launch(headless=True, executable_path=chrome)
            context = browser.new_context(viewport={'width': 390, 'height': 800}, is_mobile=True, has_touch=True)
            page = context.new_page()
            page.goto(fixture.base+'/app?work=999&ep=91')
            page.locator('#token').fill(app.reader_sync.SYNC_TOKEN)
            page.locator('#login-form button').click()
            for stale in (False, True):
                expect(page.locator('#manual-save')).to_be_enabled()
                page.wait_for_timeout(900)
                page.route('**/app/api/progress', lambda route: route.abort())
                page.evaluate("""() => {
                    scrollTo(0,(document.documentElement.scrollHeight-innerHeight)*0.85);
                    Object.defineProperty(document,'hidden',{configurable:true,value:true});
                    document.dispatchEvent(new Event('visibilitychange'));
                }""")
                self.assertTrue(page.evaluate("!!localStorage.getItem('readerPending:999')"))
                expect(page.locator('#reader-message')).to_contain_text('저장 확인 실패')
                page.close()
                if stale:
                    app.reader_sync.store_progress(dict(kind='novel',work_id='999',episode_id='20',
                        position=.1,expected_revision=progress()['revision']))
                page = context.new_page()
                page.goto(fixture.base+'/app?work=999&ep=91')
                expect(page.locator('#manual-save')).to_be_enabled()
                self.assertFalse(page.evaluate("!!localStorage.getItem('readerPending:999')"))
                self.assertEqual(progress()['episode_id'], '20' if stale else '91')
                self.assertAlmostEqual(progress()['position'], .1 if stale else .85, delta=.01)
            browser.close()
