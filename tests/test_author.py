import json

from tests.http_fixture import BrowserCase, action, cells


class TestAuthor(BrowserCase):
    def test_baseline_proof(self):
        status, document = self.edit([
            action('rise', 0, 'A', 'fade', target=80, duration=4),
            action('side', 2, 'B', 'set', target=15),
        ], base={'A': 0, 'B': 0})
        self.assertEqual(status, 200)
        self.assertEqual(self.samples(document, 2, 'A'), ('40', 'rise'))
        self.assertEqual(self.samples(document, 2, 'B'), ('15', 'side'))
        self.assertEqual(self.samples(document, 0, 'B'), ('0', ''))
        self.assertEqual(self.samples(document, 4, 'A'), ('80', 'rise'))

    def test_same_beat(self):
        status, document = self.edit([
            action('a', 2, 'A', 'set', target=33),
            action('b', 2, 'B', 'set', target=44),
        ])
        self.assertEqual(status, 200)
        self.assertEqual(self.samples(document, 2, 'A'), ('33', 'a'))
        self.assertEqual(self.samples(document, 2, 'B'), ('44', 'b'))

    def test_exact_levels(self):
        score = [action('thirds', 0, 'A', 'fade', target=1, duration=3)]
        status, document = self.edit(score, base={'A': 0, 'B': 0})
        self.assertEqual(status, 200)
        expected = [('0', 'thirds'), ('1/3', 'thirds'), ('2/3', 'thirds'), ('1', 'thirds')]
        actual = [self.samples(document, beat, 'A') for beat in range(4)]
        self.assertEqual(actual, expected)
        release, _ = self.publish(document)
        found = self.get('/release', release=release)
        frozen = [self.samples(found, beat, 'A') for beat in range(4)]
        self.assertEqual(frozen, expected)
        print('POINTWISE_SCENARIO ' + json.dumps({
            'case_id': 'v1.exact_levels', 'input': {'base': {'A': 0, 'B': 0}, 'actions': score},
            'expected': expected, 'actual': actual,
            'downstream_expected': expected, 'downstream_actual': frozen,
            'code_paths': ['score/levels.py', 'score/proof.py', 'issue/releases.py'],
            'oracle': '从 0 到 1 用三拍，每拍亮度增加 1/3，始终沿用原动作号 thirds。',
        }, ensure_ascii=False))

    def test_interrupt_fade(self):
        status, document = self.edit([
            action('first', 0, 'A', 'fade', target=80, duration=4),
            action('change', 2, 'A', 'fade', target=100, duration=2),
        ], base={'A': 0, 'B': 0})
        self.assertEqual(status, 200)
        self.assertEqual([self.samples(document, beat, 'A') for beat in (2, 3, 4)], [
            ('40', 'change'), ('70', 'change'), ('100', 'change'),
        ])

    def test_canceled_tail(self):
        status, document = self.edit([
            action('long', 0, 'A', 'fade', target=80, duration=8),
            action('short', 2, 'A', 'fade', target=100, duration=2),
        ], base={'A': 0, 'B': 0})
        self.assertEqual(status, 200)
        self.assertEqual([self.samples(document, beat, 'A') for beat in (2, 3, 4)], [
            ('20', 'short'), ('60', 'short'), ('100', 'short'),
        ])
        rows = document.findall('.//tr[@data-beat][@data-channel="A"]')
        self.assertEqual([row.attrib['data-beat'] for row in rows], ['0', '1', '2', '3', '4'])

    def test_reject_bad_action(self):
        original = self.preview()
        bad_scores = (
            [action('unknown', 2, 'Z', 'set', target=10)],
            [action('one', 2, 'A', 'set', target=15), action('two', 2, 'A', 'fade', target=90, duration=1)],
            [action('negative', -1, 'A', 'set', target=10)],
            [action('instant', 2, 'A', 'fade', target=10, duration=0)],
        )
        for bad in bad_scores:
            with self.subTest(actions=bad):
                status, document = self.edit(bad, document=original)
                self.assertEqual(status, 400)
                self.assertEqual(self.proof(document), self.proof(original))
                self.assertEqual(self.samples(document, 2, 'A'), ('45', 'a_fade'))
        self.assertEqual(self.proof(self.preview()), self.proof(original))

    def test_setup_bounds(self):
        original = self.get('/setup', desk='studio')
        _, fields = self.form_fields(original, 'setup-form')
        channels = json.loads(fields['channels'])
        reversed_range = [dict(channels[0], low=90, high=10), channels[1]]
        invalid_base = [dict(channels[0], high=10, baseline=11), channels[1]]
        repeated = [channels[0], dict(channels[1], channel='A')]
        profile = self.element(original, 'desk-profile')
        for invalid in (reversed_range, invalid_base, repeated):
            with self.subTest(channels=invalid):
                status, document = self.submit_form(original, 'setup-form', channels=json.dumps(invalid))
                self.assertEqual(status, 400)
                current = self.element(document, 'desk-profile')
                self.assertEqual(current.attrib, profile.attrib)
                self.assertEqual([cells(row) for row in current.findall('.//tr[@data-channel]')], [
                    ('A', '面光', '0', '100', '0'), ('B', '侧光', '0', '100', '15'),
                ])
        saved = self.element(self.get('/setup', desk='studio'), 'desk-profile')
        self.assertEqual(saved.attrib, profile.attrib)

    def test_calibrated_action(self):
        setup = self.get('/setup', desk='studio')
        _, fields = self.form_fields(setup, 'setup-form')
        channels = json.loads(fields['channels'])
        channels[0].update(low=10, high=70, baseline=10)
        status, _ = self.submit_form(setup, 'setup-form', channels=json.dumps(channels))
        self.assertEqual(status, 200)
        valid = [action('within', 0, 'A', 'fade', target=70, duration=2)]
        status, original = self.edit(valid, base={'A': 10, 'B': 15})
        self.assertEqual(status, 200)
        for actions, base in (
            ([action('outside', 0, 'A', 'fade', target=71, duration=2)], {'A': 10, 'B': 15}),
            (valid, {'A': 9, 'B': 15}),
        ):
            status, document = self.edit(actions, base=base, document=original)
            self.assertEqual(status, 400)
            self.assertEqual(self.proof(document), self.proof(original))
            self.assertEqual(self.samples(document, 2, 'A'), ('70', 'within'))
        self.assertEqual(self.proof(self.preview()), self.proof(original))

    def test_stale_revision(self):
        first = self.preview()
        second = self.preview()
        status, winner = self.edit([action('winner', 0, 'A', 'set', target=31)], document=first)
        self.assertEqual(status, 200)
        status, rejected = self.edit([action('older', 0, 'A', 'set', target=42)], document=second)
        self.assertEqual(status, 409)
        self.assertEqual(self.proof(rejected), self.proof(winner))
        self.assertEqual(self.samples(self.preview(), 0, 'A'), ('31', 'winner'))

    def test_reject_stale_proof(self):
        original = self.preview()
        status, updated = self.edit([action('new', 0, 'A', 'set', target=61)])
        self.assertEqual(status, 200)
        status, rejected = self.submit_form(original, 'publish-form')
        self.assertEqual(status, 409)
        self.assertEqual(self.proof(rejected), self.proof(updated))
        self.assertEqual(self.sql('SELECT COUNT(*) FROM releases'), [(0,)])
        _, issued = self.publish(updated)
        self.assertEqual(self.samples(issued, 0, 'A'), ('61', 'new'))
        self.assertEqual(self.sql('SELECT COUNT(*) FROM releases'), [(1,)])

    def test_empty_score(self):
        status, document = self.edit([])
        self.assertEqual(status, 200)
        self.element(document, 'empty-proof')
        status, _ = self.submit_form(document, 'publish-form')
        self.assertEqual(status, 409)
        self.assertEqual(self.sql('SELECT COUNT(*) FROM releases'), [(0,)])

    def test_changed_desk_map(self):
        original = self.preview()
        setup = self.get('/setup', desk='studio')
        _, fields = self.form_fields(setup, 'setup-form')
        channels = json.loads(fields['channels'])
        status, same = self.submit_form(setup, 'setup-form', channels=json.dumps(channels[::-1]))
        self.assertEqual(status, 200)
        self.assertEqual(self.element(same, 'desk-profile').attrib['data-version'], '1')
        channels[0]['role'] = '顶光'
        status, changed = self.submit_form(setup, 'setup-form', channels=json.dumps(channels))
        self.assertEqual(status, 200)
        self.assertEqual(self.element(changed, 'desk-profile').attrib['data-version'], '2')
        status, _ = self.submit_form(original, 'publish-form')
        self.assertEqual(status, 409)
        self.assertEqual(self.sql('SELECT COUNT(*) FROM releases'), [(0,)])
        status, refreshed = self.submit_form(original, 'preview-form')
        self.assertEqual(status, 200)
        self.assertEqual(self.proof(refreshed)['data-map-version'], '2')
        _, issued = self.publish(refreshed)
        self.assertEqual(self.element(issued, 'release-state').attrib['data-map-version'], '2')
        self.assertEqual(self.sql('SELECT COUNT(*) FROM releases'), [(1,)])

    def test_unknown_release(self):
        lookup = self.get('/release')
        path, _ = self.form_fields(lookup, 'release-lookup')
        status, document = self.request(path, release=999)
        self.assertEqual(status, 404)
        self.assertIn('999', self.element(document, 'message').text)
