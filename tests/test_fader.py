import json
import threading
from concurrent.futures import ThreadPoolExecutor
from fractions import Fraction
from pathlib import Path

from tests.http_fixture import BrowserCase, cells


FIXTURE = Path(__file__).resolve().parent.parent / 'examples' / 'fader-class.json'


class FaderCase(BrowserCase):
    def setUp(self):
        super().setUp()
        sample = json.loads(FIXTURE.read_text(encoding='utf-8'))
        preview = self.get('/preview', draft=sample['draft'], desk=sample['desk'])
        status, preview = self.edit(sample['actions'], base=sample['base'], document=preview)
        self.assertEqual(status, 200)
        self.release, _ = self.publish(preview)

    def load_takeover(self, channel='A', desk='annex'):
        page = self.get('/load', desk=desk, release=self.release)
        status, document = self.submit_form(
            page, 'load-form', takeover_channel=channel,
        )
        return status, document

    def fader_state(self, document):
        return self.element(document, 'fader-state').attrib

    def fader_form(self, document, form_id, **changes):
        return self.submit_form(document, form_id, **changes)

    def perform(self, document):
        return self.submit_form(document, 'perform-form')

    def fader_register(self, document, position):
        return self.fader_form(document, 'fader-register-form', position=str(position))

    def fader_move(self, document, position):
        return self.fader_form(document, 'fader-move-form', position=str(position))


class TestTakeoverLoad(FaderCase):
    def test_takeover_choices_listed(self):
        page = self.get('/load', desk='annex', release=self.release)
        choices = self.element(page, 'takeover-choices').attrib['data-channels']
        self.assertEqual(set(choices.split(',')), {'A', 'B'})

    def test_unknown_channel_rejected(self):
        status, document = self.load_takeover('Z')
        self.assertEqual(status, 400)
        self.assertIn('不在本谱内', self.element(document, 'message').text)
        self.assertEqual(self.sql('SELECT COUNT(*) FROM practice_runs'), [(0,)])
        self.assertEqual(self.sql('SELECT COUNT(*) FROM fader_states'), [(0,)])

    def test_non_full_range_channel_rejected(self):
        # 新建一个 A 标定仅 0–90 的台面，并基于它出谱：台面相容自洽，
        # 接管灯道范围不足成为唯一拒绝原因，按输入错误返回 400。
        setup = self.get('/setup', desk='studio')
        _, fields = self.form_fields(setup, 'setup-form')
        channels = json.loads(fields['channels'])
        channels[0]['high'] = '90'
        status, _ = self.submit_form(
            setup, 'setup-form', desk='limited', kind='classroom',
            channels=json.dumps(channels),
        )
        self.assertEqual(status, 200)
        sample = json.loads(FIXTURE.read_text(encoding='utf-8'))
        preview = self.get('/preview', draft='limited-score', desk='limited')
        status, preview = self.edit(sample['actions'], base=sample['base'], document=preview)
        self.assertEqual(status, 200)
        limited_release, _ = self.publish(preview)
        page = self.get('/load', desk='limited', release=limited_release)
        status, document = self.submit_form(page, 'load-form', takeover_channel='A')
        self.assertEqual(status, 400)
        self.assertIn('标定范围须为 0 至 100', self.element(document, 'message').text)
        self.assertEqual(self.sql('SELECT COUNT(*) FROM fader_states'), [(0,)])
        # 不选接管灯道的普通领用不受影响。
        status, ordinary = self.submit_form(page, 'load-form', takeover_channel='')
        self.assertEqual(status, 200)
        self.assertEqual(self.run_state(ordinary)['data-takeover'], '')

    def test_takeover_run_marked(self):
        status, document = self.load_takeover('A')
        self.assertEqual(status, 200)
        self.assertEqual(self.run_state(document)['data-takeover'], 'A')
        panel = self.fader_state(document)
        self.assertEqual(panel['data-taken'], '0')
        self.assertEqual(panel['data-controller'], '整谱')
        self.assertIsNone(document.find('.//form[@id="fader-register-form"]'))


class TestCatchUpTakeover(FaderCase):
    def _beat_zero_then_register(self, position=80):
        status, document = self.load_takeover('A')
        self.assertEqual(status, 200)
        run_id = self.run_state(document)['data-run']
        status, _ = self.request('/fader', {
            'run': run_id, 'seen': 'not-a-token', 'operation': 'register', 'position': '0',
        })
        self.assertEqual(status, 409)
        status, document = self.perform(document)
        self.assertEqual(status, 200)
        self.assertEqual(self.samples(document, 0, 'A')[0], '71/2')
        status, registered = self.fader_register(document, position)
        self.assertEqual(status, 200)
        panel = self.fader_state(registered)
        self.assertEqual(panel['data-position'], str(position))
        self.assertEqual(panel['data-taken'], '0')
        self.assertEqual(panel['data-actual'], '71/2')
        self.assertEqual(panel['data-controller'], '整谱')
        return registered

    def test_register_does_not_take_over(self):
        document = self._beat_zero_then_register(35)
        # 登记到与实显同挡也不接管：登记不是移动。
        self.assertEqual(self.fader_state(document)['data-taken'], '0')

    def test_move_crossing_actual_takes_over_without_jump(self):
        document = self._beat_zero_then_register(80)
        first_seen = self.fader_state(document)['data-seen']
        status, document = self.fader_move(document, 35)
        self.assertEqual(status, 200)
        panel = self.fader_state(document)
        self.assertEqual(panel['data-taken'], '1')
        self.assertEqual(panel['data-controller'], '推杆')
        # 取得控制的当笔仍显示交接前精确亮度。
        self.assertEqual(panel['data-actual'], '71/2')
        self.assertEqual(panel['data-position'], '35')
        self.assertNotEqual(panel['data-seen'], first_seen)
        self.assertIn('71/2', self.element(document, 'message').text)

    def test_endpoint_final_position_blocks_takeover(self):
        document = self._beat_zero_then_register(80)
        # 80 -> 0 虽越过 35.5，但终挡为 0 且与实显不同，继续照谱。
        status, document = self.fader_move(document, 0)
        self.assertEqual(status, 200)
        panel = self.fader_state(document)
        self.assertEqual(panel['data-taken'], '0')
        self.assertEqual(panel['data-position'], '0')
        self.assertEqual(panel['data-actual'], '71/2')

    def test_same_position_is_no_move(self):
        document = self._beat_zero_then_register(80)
        seen = self.fader_state(document)['data-seen']
        status, document = self.fader_move(document, 80)
        self.assertEqual(status, 200)
        panel = self.fader_state(document)
        self.assertEqual(panel['data-taken'], '0')
        self.assertEqual(panel['data-seen'], seen)
        self.assertEqual(self.sql('SELECT COUNT(*) FROM receipts'), [(1,)])

    def test_move_before_register_rejected(self):
        status, document = self.load_takeover('A')
        self.assertEqual(status, 200)
        status, document = self.perform(document)
        self.assertEqual(status, 200)
        status, rejected = self.fader_move(document, 40)
        self.assertEqual(status, 409)
        self.assertIn('尚未登记', self.element(rejected, 'message').text)

    def test_score_crossing_stationary_fader_does_not_take_over(self):
        # 挡 60 静止；拍 1 谱显升至 131/2，越过静止挡，不触发接管。
        document = self._beat_zero_then_register(60)
        status, document = self.perform(document)
        self.assertEqual(status, 200)
        panel = self.fader_state(document)
        self.assertEqual(panel['data-taken'], '0')
        self.assertEqual(panel['data-actual'], '131/2')
        self.assertEqual(panel['data-position'], '60')

    def test_post_takeover_beat_uses_fader_level_and_replay(self):
        document = self._beat_zero_then_register(80)
        status, document = self.fader_move(document, 35)
        self.assertEqual(status, 200)
        # 保持挡 35 办拍 1：A 计划 131/2，推杆实办仍为 71/2；B 照谱为 35。
        status, document = self.perform(document)
        self.assertEqual(status, 200)
        self.assertEqual(self.samples(document, 1, 'A'), ('71/2', '推杆（挡 35）'))
        self.assertEqual(self.samples(document, 1, 'B'), ('35', 'b1'))
        run_id = self.run_state(document)['data-run']
        history = self.get('/history', run=run_id)
        row = self.beat_row(history, 1, 'A')
        self.assertEqual(cells(row)[:6], ('1', 'A', '已练', '131/2', '71/2', '-30'))
        actual_cell = row.findall('td')[7]
        self.assertEqual(actual_cell.attrib.get('data-controller'), 'fader')
        self.assertEqual(actual_cell.attrib.get('data-gear'), '35')
        self.assertEqual(''.join(actual_cell.itertext()), '推杆（挡 35）')
        # 计划出处仍指向原谱动作。
        self.assertEqual(row.findall('td')[6].find('a').attrib['data-action'], 'a1')

    def test_mapping_same_gear_same_level_endpoints_and_direction(self):
        document = self._beat_zero_then_register(80)
        status, document = self.fader_move(document, 60)
        # 未越过 71/2，不接管。
        self.assertEqual(self.fader_state(document)['data-taken'], '0')
        status, document = self.fader_move(document, 30)
        self.assertEqual(status, 200)
        self.assertEqual(self.fader_state(document)['data-taken'], '1')
        anchor_panel = self.fader_state(document)
        self.assertEqual(anchor_panel['data-actual'], '71/2')
        self.assertEqual(anchor_panel['data-position'], '30')
        run_id = self.run_state(document)['data-run']

        def actual_after_move(target):
            nonlocal document
            status, document = self.fader_move(document, target)
            self.assertEqual(status, 200)
            return Fraction(self.fader_state(document)['data-actual'])

        # 离开再回到锚挡，亮度与锚亮一致。
        actual_after_move(40)
        returning = actual_after_move(30)
        self.assertEqual(returning, Fraction(71, 2))
        # 单调升降。
        up = [actual_after_move(gear) for gear in (70, 80, 90)]
        self.assertEqual(up, sorted(up))
        down = [actual_after_move(gear) for gear in (80, 66, 33)]
        self.assertEqual(down, sorted(down, reverse=True))
        # 两端分别为 0 和 100。
        self.assertEqual(actual_after_move(0), 0)
        self.assertEqual(actual_after_move(100), 100)
        # 内部挡互不重合：同亮只发生在两端。
        seen_levels = {Fraction(0), Fraction(100)}
        for gear in range(1, 100):
            level = actual_after_move(gear)
            self.assertNotIn(level, seen_levels, f'挡 {gear} 与他挡同亮')
            seen_levels.add(level)
        self.stop_server()
        self.start_server()
        reopened = self.get('/run', run=run_id)
        panel = self.fader_state(reopened)
        self.assertEqual(panel['data-taken'], '1')
        self.assertEqual(panel['data-position'], '99')

    def test_stale_perform_and_stale_fader_return_409(self):
        document = self._beat_zero_then_register(80)
        stale_page = self.get('/run', run=self.run_state(document)['data-run'])
        # 先从一页移挡取得控制。
        status, moved = self.fader_move(document, 35)
        self.assertEqual(status, 200)
        # 旧页的办拍表单所见失效。
        status, rejected = self.perform(stale_page)
        self.assertEqual(status, 409)
        self.assertEqual(self.fader_state(rejected)['data-position'], '35')
        self.assertEqual(self.fader_state(rejected)['data-taken'], '1')
        self.assertIsNone(rejected.find(f'.//tr[@data-beat="1"]'))
        # 用新页推进该拍。
        status, advanced = self.perform(moved)
        self.assertEqual(status, 200)
        # 旧待办拍上的推杆表单也失效。
        status, rejected_fader = self.fader_move(stale_page, 40)
        self.assertEqual(status, 409)
        self.assertEqual(self.run_state(rejected_fader)['data-next-beat'], '2')
        self.assertEqual(self.sql('SELECT beat FROM receipts ORDER BY beat'), [(0,), (1,)])

    def test_parallel_fader_submissions(self):
        document = self._beat_zero_then_register(80)
        second = self.get('/run', run=self.run_state(document)['data-run'])
        gate = threading.Barrier(2, timeout=5)

        def submit(page, target):
            gate.wait()
            return self.fader_move(page, target)

        with ThreadPoolExecutor(max_workers=2) as pool:
            replies = list(pool.submit(submit, page, target)
                           for page, target in ((document, 35), (second, 50)))
            results = [future.result(timeout=15) for future in replies]
        self.assertEqual(sorted(status for status, _ in results), [200, 409])
        for _, page in results:
            self.assertEqual(self.fader_state(page)['data-taken'], '1')

    def test_reopen_keeps_progress_and_review(self):
        document = self._beat_zero_then_register(80)
        status, document = self.fader_move(document, 35)
        self.assertEqual(status, 200)
        status, document = self.perform(document)
        self.assertEqual(status, 200)
        run_id = self.run_state(document)['data-run']
        self.stop_server()
        self.start_server()
        run_page = self.get('/run', run=run_id)
        self.assertEqual(self.run_state(run_page)['data-next-beat'], '2')
        panel = self.fader_state(run_page)
        self.assertEqual((panel['data-position'], panel['data-taken'], panel['data-actual']),
                         ('35', '1', '71/2'))
        history = self.get('/history', run=run_id)
        self.assertEqual(cells(self.beat_row(history, 1, 'A'))[:6],
                         ('1', 'A', '已练', '131/2', '71/2', '-30'))
        self.assertEqual(cells(self.beat_row(history, 1, 'B'))[:6],
                         ('1', 'B', '已练', '35', '35', '0'))


class TestFaderGuards(FaderCase):
    def test_no_fader_before_first_beat_or_after_completion(self):
        status, document = self.load_takeover('A')
        self.assertEqual(status, 200)
        self.assertIsNotNone(document.find('.//*[@id="fader-locked"]'))
        path, fields = self.form_fields(document, 'perform-form')
        locked = dict(fields)
        status, locked_page = self.request('/fader', {
            'run': locked['run'], 'seen': locked.get('seen', ''),
            'operation': 'register', 'position': '50',
        })
        self.assertEqual(status, 409)
        for _ in range(3):
            status, document = self.perform(document)
            self.assertEqual(status, 200)
        self.assertEqual(self.run_state(document)['data-status'], 'complete')
        self.assertIsNotNone(document.find('.//*[@id="fader-locked"]'))
        run_id = self.run_state(document)['data-run']
        for operation in ('register', 'move'):
            status, _ = self.request('/fader', {
                'run': run_id, 'seen': 'stale', 'operation': operation, 'position': '50',
            })
            self.assertEqual(status, 409)

    def test_bad_position_and_operation(self):
        status, document = self.load_takeover('A')
        self.assertEqual(status, 200)
        status, document = self.perform(document)
        self.assertEqual(status, 200)
        # 直接构造请求覆盖空串、越界与非整数。
        for bad in ('-1', '101', '35.5', 'abc', ''):
            with self.subTest(position=bad):
                path, fields = self.form_fields(document, 'fader-register-form')
                fields['position'] = bad
                status, _ = self.request(path, fields)
                self.assertEqual(status, 400)
        path, fields = self.form_fields(document, 'fader-register-form')
        fields['operation'] = 'jump'
        status, rejected = self.request(path, fields)
        self.assertEqual(status, 400)
        self.assertIn('register 或移动 move', self.element(rejected, 'message').text)

    def test_unknown_run_and_ordinary_run(self):
        status, _ = self.request('/fader', {'run': 999, 'seen': 'x',
                                            'operation': 'register', 'position': '10'})
        self.assertEqual(status, 404)
        # 普通练习没有推杆状态。
        page = self.get('/load', desk='annex', release=self.release)
        status, ordinary = self.submit_form(page, 'load-form')
        self.assertEqual(status, 200)
        run_id = self.run_state(ordinary)['data-run']
        self.assertIsNone(ordinary.find('.//*[@id="fader-state"]'))
        status, ordinary = self.perform(ordinary)
        self.assertEqual(status, 200)
        status, rejected = self.request('/fader', {
            'run': run_id, 'seen': 'x', 'operation': 'register', 'position': '10',
        })
        self.assertEqual(status, 409)
        # 普通练习办拍不需要 seen，仍照谱。
        status, ordinary = self.perform(ordinary)
        self.assertEqual(status, 200)
        self.assertEqual(self.samples(ordinary, 1, 'A'), ('131/2', 'a1'))

    def test_ordinary_run_and_base_light_coexist(self):
        page = self.get('/load', desk='annex', release=self.release)
        status, document = self.submit_form(page, 'load-form')
        self.assertEqual(status, 200)
        status, document = self.perform(document)
        self.assertEqual(status, 200)
        self.assertEqual(self.tune('A', '60')[0], 200)
        status, document = self.perform(document)
        self.assertEqual(status, 200)
        self.assertEqual(self.samples(document, 1, 'A'), ('131/2', 'a1'))
        self.assertEqual(self.base_values(self.get('/base', desk='annex'))['A'], '60')
