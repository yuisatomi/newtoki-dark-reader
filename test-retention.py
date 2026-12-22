"""Offline regression tests for catalog changes and legacy archives."""
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).parent / 'server'))
import reader_app as app
import reader_sync as sync
import reader_translate as tr


class Retention(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        override = patch.object(sync, 'DB_PATH', str(Path(temp.name) / 'test.db'))
        override.start()
        self.addCleanup(override.stop)
        sync.init_db()
        self.refresh(['1','2','3'])

    def refresh(self, ids, suffix=''):
        rows = [(i, i + suffix, f'https://www.69shuba.com/txt/999/{i}') for i in ids]
        with sync.connect() as db:
            app.set_work_source(db, '69shuba-999', 'www.69shuba.com')
            app.enqueue(db, '69shuba-999', force=True)
        with patch.object(app, 'collect_episode_list', return_value=('test',rows)):
            self.assertTrue(app.run_one_job(sync.connect))

    def test_retention_and_reappearance(self):
        with sync.connect() as db:
            db.execute("""UPDATE reader_episodes SET state='ready', paragraphs_json='["original"]'
                          WHERE episode_id='2'""")
            tr.restore(db,'69shuba-999',[dict(episode_id='2',source_hash=tr.fingerprint('2',['original']),
                       model=tr.MODEL, language=tr.LANGUAGE, prompt_version=tr.PROMPT_VERSION,
                       title='translated', paragraphs=['kept'])])
        self.refresh(['1','3'])
        sync.init_db()
        with sync.connect() as db:
            backup = app.checked_backup(app.export_work(db, '69shuba-999'))
            self.assertEqual([(e['episode_id'],e['ordinal']) for e in backup['episodes']],
                             [('1',1),('3',2),('2',-1)])
            app.queue_prefetch(db,'69shuba-999','2')
            self.assertFalse(db.execute("SELECT 1 FROM reader_jobs WHERE episode_id!=''").fetchall())
        self.refresh(['1','2','3'],' revised')
        with sync.connect() as db:
            item = db.execute("SELECT * FROM reader_episodes WHERE episode_id='2'").fetchone()
            self.assertEqual(item['ordinal'],2)
            self.assertEqual(tr.status(db,item)['paragraphs'],['kept'])
            self.assertEqual(len(app.export_work(db,'69shuba-999')['translations']),1)

    def test_legacy_duplicates_repaired(self):
        with sync.connect() as db:
            archive = app.export_work(db,'69shuba-999')
            archive['episodes'][2]['ordinal']=2
            self.assertEqual([e['ordinal'] for e in app.checked_backup(archive)['episodes']], [1,2,3])
            db.execute("UPDATE reader_episodes SET ordinal=2 WHERE episode_id='3'")
        sync.init_db()
        with sync.connect() as db:
            self.assertEqual([r[0] for r in db.execute('SELECT ordinal FROM reader_episodes ORDER BY ordinal')],[1,2,3])


if __name__ == '__main__':
    unittest.main()
