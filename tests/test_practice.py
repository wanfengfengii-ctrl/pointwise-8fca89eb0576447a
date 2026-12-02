import json
import threading
from concurrent.futures import ThreadPoolExecutor

from tests.http_fixture import BrowserCase, cells


class TestPractice(BrowserCase):
    def test_run_and_base(self):
        release, run, document = self.new_run()
        self.assertEqual(self.run_state(document)['data-release'], str(release))
        self.assertEqual(self.base_values(self.get('/base', desk='annex')), {'A': '20', 'B': '25'})
        status, bottom = self.tune('B', '37')
        self.assertEqual(status, 200)
        self.assertEqual(self.base_values(bottom), {'A': '20', 'B': '37'})
        for beat, expected in enumerate(('5', '25', '45', '5')):
            self.assertEqual(self.run_state(document)['data-next-beat'], str(beat))
            status, document = self.submit_form(document, 'perform-form')
            self.assertEqual(status, 200)
            self.assertEqual(self.samples(document, beat, 'A')[0], expected)
        self.assertEqual(self.run_state(document)['data-status'], 'complete')
        self.assertEqual(self.base_values(self.get('/base', desk='annex')), {'A': '20', 'B': '37'})
        self.assertEqual(self.sql('SELECT beat FROM receipts WHERE run_id = ? ORDER BY beat', (run,)),
                         [(0,), (1,), (2,), (3,)])

    def test_fixed_return(self):
        _, run, document = self.new_run()
        for _ in range(3):
            status, document = self.submit_form(document, 'perform-form')
            self.assertEqual(status, 200)
        status, _ = self.tune('A', '60')
        self.assertEqual(status, 200)
        status, finish = self.submit_form(document, 'perform-form')
        self.assertEqual(status, 200)
        self.assertEqual(self.samples(finish, 3, 'A'), ('5', 'a_return'))
        self.assertEqual(self.base_values(self.get('/base', desk='annex'))['A'], '60')
        replay = self.get('/history', run=run)
        returned = self.beat_row(replay, 3, 'A')
        self.assertEqual(cells(returned)[:6], ('3', 'A', '已练', '5', '5', '0'))
        self.assertEqual(returned.findall('td')[7].find('a').attrib['data-action'], 'a_return')

    def test_base_validation(self):
        self.new_run()
        status, _ = self.tune('A', '49')
        self.assertEqual(status, 200)
        self.assertEqual(self.tune('A', '101')[0], 400)
        self.assertEqual(self.tune('Z', '30')[0], 400)
        self.assertEqual(self.tune('A', '1/0')[0], 400)
        self.assertEqual(self.base_values(self.get('/base', desk='annex')), {'A': '49', 'B': '25'})
        self.assertEqual(self.sql('SELECT COUNT(*) FROM base_levels'), [(1,)])
        self.assertEqual(self.sql('SELECT COUNT(*) FROM receipts'), [(0,)])

    def test_recalibrated_base(self):
        self.assertEqual(self.tune('A', '60')[0], 200)
        self.assertEqual(self.tune('B', '41')[0], 200)
        setup = self.get('/setup', desk='annex')
        _, fields = self.form_fields(setup, 'setup-form')
        channels = json.loads(fields['channels'])
        channels[0]['baseline'] = '30'
        self.assertEqual(self.submit_form(setup, 'setup-form', channels=json.dumps(channels))[0], 200)
        self.assertEqual(self.base_values(self.get('/base', desk='annex')), {'A': '60', 'B': '41'})
        channels[0]['high'] = '55'
        channels[1]['role'] = '背光'
        self.assertEqual(self.submit_form(setup, 'setup-form', channels=json.dumps(channels))[0], 200)
        self.assertEqual(self.base_values(self.get('/base', desk='annex')), {'A': '30', 'B': '25'})
        status, rejected = self.tune('A', '56')
        self.assertEqual(status, 400)
        self.assertEqual(self.base_values(rejected)['A'], '30')

    def test_finish(self):
        _, run, document = self.new_run()
        for _ in range(3):
            status, document = self.submit_form(document, 'perform-form')
            self.assertEqual(status, 200)
        terminal_form = document
        status, final = self.submit_form(terminal_form, 'perform-form')
        self.assertEqual(status, 200)
        self.assertEqual(self.run_state(final)['data-status'], 'complete')
        self.assertIsNone(final.find('.//form[@id="perform-form"]'))
        status, stale = self.submit_form(terminal_form, 'perform-form')
        self.assertEqual(status, 409)
        self.assertEqual(self.run_state(stale)['data-status'], 'complete')
        self.assertEqual(self.samples(stale, 3, 'A'), ('5', 'a_return'))
        self.assertEqual(self.sql('SELECT next_beat FROM practice_runs WHERE run_id = ?', (run,)), [(None,)])
        self.assertEqual(self.sql('SELECT COUNT(*) FROM receipts WHERE run_id = ?', (run,)), [(4,)])

    def test_reject_incompatible_desk(self):
        release, _ = self.publish()
        status, rejected = self.load(release, 'solo')
        self.assertEqual(status, 409)
        self.assertIn('缺少灯道 B', self.element(rejected, 'message').text)
        self.assertEqual(self.sql('SELECT COUNT(*) FROM practice_runs'), [(0,)])
        self.assertEqual(self.sql('SELECT COUNT(*) FROM receipts'), [(0,)])

    def test_role_and_range(self):
        release, _ = self.publish()
        setup = self.get('/setup', desk='annex')
        _, fields = self.form_fields(setup, 'setup-form')
        original = json.loads(fields['channels'])
        for desk, alteration, expected in (
            ('wrong-role', {'role': '背光'}, '角色不符'),
            ('wrong-range', {'high': 90}, '范围不符'),
        ):
            with self.subTest(desk=desk):
                channels = [original[0], dict(original[1], **alteration)]
                status, _ = self.submit_form(setup, 'setup-form', desk=desk, channels=json.dumps(channels))
                self.assertEqual(status, 200)
                status, rejected = self.load(release, desk)
                self.assertEqual(status, 409)
                self.assertIn(expected, self.element(rejected, 'message').text)
        self.assertEqual(self.sql('SELECT COUNT(*) FROM practice_runs'), [(0,)])
        self.assertEqual(self.sql('SELECT COUNT(*) FROM receipts'), [(0,)])

    def test_unknown_release(self):
        self.assertEqual(self.load(999)[0], 404)
        self.assertEqual(self.sql('SELECT COUNT(*) FROM practice_runs'), [(0,)])

    def test_stale_beat(self):
        _, run, first = self.new_run()
        second = self.get('/run', run=run)
        status, advanced = self.submit_form(first, 'perform-form')
        self.assertEqual(status, 200)
        self.assertEqual(self.run_state(advanced)['data-next-beat'], '1')
        status, stale = self.submit_form(second, 'perform-form')
        self.assertEqual(status, 409)
        self.assertEqual(self.run_state(stale)['data-next-beat'], '1')
        self.assertEqual(self.samples(stale, 0, 'A'), ('5', 'a_fade'))
        self.assertEqual(self.sql('SELECT beat FROM receipts WHERE run_id = ?', (run,)), [(0,)])

    def test_parallel_submit(self):
        _, run, first = self.new_run()
        second = self.get('/run', run=run)
        gate = threading.Barrier(2, timeout=5)

        def submit(document):
            gate.wait()
            return self.submit_form(document, 'perform-form')

        with ThreadPoolExecutor(max_workers=2) as pool:
            futures = [pool.submit(submit, document) for document in (first, second)]
            replies = [future.result(timeout=15) for future in futures]
        self.assertEqual(sorted(status for status, _ in replies), [200, 409])
        for _, document in replies:
            self.assertEqual(self.run_state(document)['data-next-beat'], '1')
            self.assertEqual(self.samples(document, 0, 'A'), ('5', 'a_fade'))
        self.assertEqual(self.sql('SELECT beat FROM receipts WHERE run_id = ?', (run,)), [(0,)])
        self.assertEqual(self.sql('SELECT next_beat FROM practice_runs WHERE run_id = ?', (run,)), [(1,)])
