"""Offline regression checks for reader status and explicit model checks."""
import importlib
import json
import os
import time
import unittest
from unittest.mock import patch

support = importlib.import_module('test-translation')
import reader_openai
import reader_sync


class StatusTest(unittest.TestCase):
    setUp = support.TranslationTest.setUp
    tearDown = support.TranslationTest.tearDown
    request = support.TranslationTest.request
    login = support.TranslationTest.login
    source = support.TranslationTest.source

    def test_check_model(self):
        path = '/app/api/translation/check'
        self.assertEqual(self.request(path, {}, cookie=False)[0], 401)
        self.assertEqual(self.request(path, {}, app_header=False)[0], 403)
        record = dict(access_token='private-value', refresh_token='private-refresh',
                      expires_at=time.time()+3600, model_available=True)
        reader_openai.atomic_json(reader_openai.state_dir() / 'credentials.json', record)
        with patch.object(reader_openai, 'request_json', side_effect=[
                {'models': []}, {'models': [{'slug': reader_openai.MODEL, 'visibility': 'list'}]},
                reader_openai.OpenAIError('network', 'offline')]) as provider:
            self.assertFalse(self.request(path, {})[1]['model_available'])
            result = self.request(path, {})[1]
            self.assertTrue(result['model_available'])
            self.assertTrue(result['model_checked_at'])
            self.assertNotIn('private', json.dumps(result))
            self.assertEqual(self.request(path, {})[0], 400)
            self.assertTrue(self.request('/app/api/translation/account')[1]['model_available'])
            self.assertEqual([c.args[0] for c in provider.call_args_list], [reader_openai.API+'/models']*3)

    def test_lost_translation(self):
        from playwright.sync_api import sync_playwright, expect
        self.source()
        executable = os.environ.get('READER_TEST_BROWSER', r'C:\Program Files\Google\Chrome\Application\chrome.exe')
        with sync_playwright() as driver:
            browser = driver.chromium.launch(headless=True, executable_path=executable)
            try:
                page = browser.new_page(viewport={'width': 390, 'height': 844})
                name, value = self.cookie.split('=', 1)
                page.context.add_cookies([{'name': name, 'value': value, 'url': self.base}])
                page.goto(self.base + '/app?work=69shuba-999&ep=1')
                expect(page.locator('#reader-message')).to_contain_text('번역 대기')
                with reader_sync.connect() as db:
                    db.execute('UPDATE reader_translations SET updated_at=1')
                expect(page.locator('#translation-progress')).to_contain_text('3분 이상')
                with reader_sync.connect() as db:
                    db.execute('DELETE FROM reader_translations')
                expect(page.locator('#reader-message')).to_contain_text('대기를 중단')
                expect(page.locator('#manual-save')).to_be_disabled()
                page.locator('#retry-translation').click()
                expect(page.locator('#reader-message')).to_contain_text('번역 대기')
            finally:
                browser.close()
