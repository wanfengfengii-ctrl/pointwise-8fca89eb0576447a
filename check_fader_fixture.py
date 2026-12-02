import json
import unittest
from pathlib import Path

from tests.http_fixture import BrowserCase, cells


FIXTURE = Path(__file__).resolve().parent / 'examples' / 'fader-class.json'


class OrdinaryFaderFixtureTest(BrowserCase):
    def test_three_beat_fixture_as_an_ordinary_run(self):
        sample = json.loads(FIXTURE.read_text(encoding='utf-8'))
        preview = self.get('/preview', draft=sample['draft'], desk=sample['desk'])
        status, preview = self.edit(sample['actions'], base=sample['base'], document=preview)
        self.assertEqual(status, 200)
        release, _ = self.publish(preview)
        status, run_page = self.load(release, desk='annex')
        self.assertEqual(status, 200)
        run_id = self.run_state(run_page)['data-run']

        status, run_page = self.submit_form(run_page, 'perform-form')
        self.assertEqual(status, 200)
        self.assertEqual(self.samples(run_page, 0, 'A'), ('71/2', 'a0'))
        self.assertEqual(self.tune('A', '60')[0], 200)
        status, run_page = self.submit_form(run_page, 'perform-form')
        self.assertEqual(status, 200)
        self.assertEqual(self.samples(run_page, 1, 'A'), ('131/2', 'a1'))
        self.assertEqual(self.samples(run_page, 1, 'B'), ('35', 'b1'))
        status, run_page = self.submit_form(run_page, 'perform-form')
        self.assertEqual(status, 200)
        self.assertEqual(self.samples(run_page, 2, 'A'), ('80', 'a2'))
        self.assertEqual(self.run_state(run_page)['data-status'], 'complete')

        self.stop_server()
        self.start_server()
        history = self.get('/history', run=run_id)
        for channel, level, origin in (('A', '131/2', 'a1'), ('B', '35', 'b1')):
            row = self.beat_row(history, 1, channel)
            self.assertEqual(cells(row)[3:6], (level, level, '0'))
            self.assertEqual(row.findall('td')[7].find('a').attrib['data-action'], origin)
        self.assertEqual(self.base_values(self.get('/base', desk='annex')), {'A': '60', 'B': '25'})


if __name__ == '__main__':
    unittest.main(verbosity=2)
