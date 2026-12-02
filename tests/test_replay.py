import json

from desk.application import initialize_example
from tests.http_fixture import BrowserCase, action, cells


class TestReplay(BrowserCase):
    def test_frozen_history(self):
        release, run, document = self.new_run()
        status, _ = self.submit_form(document, 'perform-form')
        self.assertEqual(status, 200)
        status, new_draft = self.edit([action('edited', 0, 'A', 'set', target=77)])
        self.assertEqual(status, 200)
        self.assertEqual(self.samples(new_draft, 0, 'A'), ('77', 'edited'))
        self.stop_server()
        initialize_example(self.database)
        self.start_server()
        self.assertEqual(self.proof(self.preview()), self.proof(new_draft))
        self.assertEqual(self.samples(self.preview(), 0, 'A'), ('77', 'edited'))
        original = self.get('/release', release=release)
        self.assertEqual(self.element(original, 'release-state').attrib['data-revision'], '1')
        self.assertEqual(self.samples(original, 0, 'A'), ('5', 'a_fade'))
        frozen = original.find('.//tr[@data-action="a_fade"]')
        self.assertIsNotNone(frozen)
        self.assertEqual(cells(frozen), ('a_fade', '0', 'A', 'fade', '85', '4'))
        self.assertIsNone(original.find('.//tr[@data-action="edited"]'))
        replay = self.get('/history', run=run)
        state = self.element(replay, 'history-state').attrib
        self.assertEqual((state['data-release'], state['data-completed'], state['data-total']), (str(release), '1', '4'))
        first = self.beat_row(replay, 0, 'A')
        self.assertEqual(cells(first)[:6], ('0', 'A', '已练', '5', '5', '0'))
        for source in first.findall('.//a'):
            self.assertEqual((source.attrib['data-action'], source.attrib['data-source-beat']), ('a_fade', '0'))
            self.assertEqual(source.attrib['href'], f'/release?release={release}#{frozen.attrib["id"]}')
        self.assertEqual(len(first.findall('.//a')), 2)
        later = self.beat_row(replay, 1, 'A')
        self.assertEqual(cells(later), ('1', 'A', '欠练', '25', '', '', 'a_fade（拍 0）', ''))
        self.assertEqual(self.run_state(self.get('/run', run=run))['data-next-beat'], '1')

    def test_missing_receipt(self):
        status, score = self.edit([
            action('hold', 0, 'A', 'set', target=20),
            action('later', 2, 'B', 'set', target=15),
        ])
        self.assertEqual(status, 200)
        release, _ = self.publish(score)
        status, run = self.load(release)
        self.assertEqual(status, 200)
        self.assertEqual(self.submit_form(run, 'perform-form')[0], 200)
        replay = self.get('/history', run=self.run_state(run)['data-run'])
        done = self.beat_row(replay, 0, 'A')
        owed = self.beat_row(replay, 1, 'A')
        self.assertEqual((done.attrib['data-status'], owed.attrib['data-status']), ('done', 'owed'))
        self.assertEqual(cells(done), ('0', 'A', '已练', '20', '20', '0', 'hold（拍 0）', 'hold（拍 0）'))
        self.assertEqual(cells(owed), ('1', 'A', '欠练', '20', '', '', 'hold（拍 0）', ''))
        self.assertIsNotNone(owed.findall('td')[6].find('a'))
        self.assertIsNone(owed.findall('td')[7].find('a'))
        initial_base = self.beat_row(replay, 0, 'B')
        self.assertEqual(cells(initial_base), ('0', 'B', '已练', '15', '15', '0', '', ''))
        self.assertEqual(self.sql('SELECT beat FROM receipts'), [(0,)])

    def test_seed_idempotent(self):
        release, run, document = self.new_run()
        self.assertEqual(self.submit_form(document, 'perform-form')[0], 200)
        setup = self.get('/setup', desk='studio')
        _, fields = self.form_fields(setup, 'setup-form')
        channels = json.loads(fields['channels'])
        channels[0]['baseline'] = '9'
        status, changed = self.submit_form(setup, 'setup-form', channels=json.dumps(channels))
        self.assertEqual(status, 200)
        status, edited = self.edit([action('keep-me', 0, 'B', 'set', target=65)])
        self.assertEqual(status, 200)
        self.stop_server()
        initialize_example(self.database)
        initialize_example(self.database)
        self.start_server()
        saved = self.element(self.get('/setup', desk='studio'), 'desk-profile')
        self.assertEqual(saved.attrib, self.element(changed, 'desk-profile').attrib)
        self.assertEqual(cells(saved.find('.//tr[@data-channel="A"]')), ('A', '面光', '0', '100', '9'))
        current = self.preview()
        self.assertEqual(self.proof(current), self.proof(edited))
        self.assertEqual(self.samples(current, 0, 'B'), ('65', 'keep-me'))
        self.assertEqual(self.samples(self.get('/release', release=release), 0, 'A'), ('5', 'a_fade'))
        history = self.get('/history', run=run)
        self.assertEqual(self.element(history, 'history-state').attrib['data-completed'], '1')
        self.assertEqual(self.sql('SELECT COUNT(*) FROM desk_maps'), [(3,)])
        self.assertEqual(self.sql('SELECT COUNT(*) FROM drafts'), [(1,)])
        self.assertEqual(self.sql('SELECT COUNT(*) FROM receipts'), [(1,)])

    def test_unknown_run(self):
        status, response = self.request('/history', run=999)
        self.assertEqual(status, 404)
        self.assertIn('999', self.element(response, 'message').text)
        self.assertEqual(self.sql('SELECT COUNT(*) FROM receipts'), [(0,)])
