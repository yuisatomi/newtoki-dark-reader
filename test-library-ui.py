"""Shelf and chapter navigation on a narrow screen."""
import importlib
import os
import unittest

app = importlib.import_module('test-app')


class LibraryUI(unittest.TestCase):
    def test_library(self):
        from playwright.sync_api import sync_playwright, expect
        fixture=app.ReaderAppTest()
        fixture.setUp()
        self.addCleanup(fixture.tearDown)
        with app.reader_sync.connect() as db:
            db.execute("INSERT INTO reader_works VALUES('999','newtoki1.org','서재 테스트',1)")
            for n in range(90,94):
                db.execute("""INSERT INTO reader_episodes
                    (work_id,episode_id,ordinal,title,source_url,state,updated_at)
                    VALUES('999',?,?,?,?,'missing',1)""", (str(n),n if n<93 else -1,str(n)+'화',f'https://newtoki1.org/novel/999/{n}'))
        with sync_playwright() as pw:
            browser=pw.chromium.launch(executable_path=os.environ.get('READER_TEST_BROWSER',r'C:\Program Files\Google\Chrome\Application\chrome.exe'))
            page=browser.new_page(viewport={'width':320,'height':568})
            page.set_default_timeout(5000)
            page.goto(fixture.base+'/app')
            page.fill('#token',app.reader_sync.SYNC_TOKEN)
            page.click('#login-form button')
            expect(page.locator('#resume-title')).to_have_text('서재 테스트')
            page.fill('#shelf-search','다른 제목')
            expect(page.locator('#library-list .item')).to_have_count(0)
            page.fill('#shelf-search','')
            page.click('#library-list .favorite')
            page.select_option('#shelf-order','favorite')
            expect(page.locator('#library-list .item')).to_have_count(1)
            self.assertEqual(page.evaluate('document.documentElement.scrollWidth'),320)
            page.locator('#library-list').get_by_text('목록',exact=True).click()
            expect(page.locator('#episode-list .current')).to_have_text('91화')
            expect(page.locator('#episode-list details summary')).to_be_visible()
            page.fill('#chapter-search','92')
            expect(page.locator('#episode-list button')).to_have_count(1)
            page.click('#chapter-current')
            expect(page.locator('#episode-list .current')).to_be_focused()
            self.assertEqual(page.evaluate('document.documentElement.scrollWidth'),320)
            page.go_back()
            expect(page.locator('#library-list')).to_be_visible()
            page.go_forward()
            expect(page.locator('#episode-list .current')).to_have_text('91화')
            browser.close()
