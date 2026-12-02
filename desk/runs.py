from dataclasses import dataclass

from desk.fader import open_fader
from desk.store import BadInput, Conflict, NotFound, name
from issue.releases import get_release
from patch.channels import get_desk_map
from patch.compatibility import compare_desk_profiles


@dataclass(frozen=True)
class PracticeRun:
    run_id: int
    desk_id: str
    release_id: int
    next_beat: int | None
    takeover_channel: str | None = None

    @property
    def complete(self):
        return self.next_beat is None


def init_run_schema(connection):
    connection.execute('''
        CREATE TABLE IF NOT EXISTS practice_runs (
            run_id INTEGER PRIMARY KEY,
            desk_id TEXT NOT NULL REFERENCES desk_maps(desk_id),
            release_id INTEGER NOT NULL REFERENCES releases(release_id),
            next_beat INTEGER CHECK (next_beat >= 0),
            takeover_channel TEXT
        )
    ''')


def _validate_takeover_channel(sheet, desk_map, channel):
    channel = name(channel, '接管灯道')
    required = sheet.proof.desk.by_code.get(channel)
    if required is None:
        raise BadInput(f'灯道 {channel} 不在本谱内')
    calibration = required.calibration
    if (calibration.low, calibration.high) != (0, 100):
        raise BadInput(f'灯道 {channel} 的标定范围须为 0 至 100 才能由推杆接管')
    if channel not in desk_map.by_code:
        raise Conflict(f'缺少灯道 {channel}')
    return channel


def load_release(connection, desk_id, release_id, takeover_channel=None):
    sheet = get_release(connection, release_id)
    desk_id = name(desk_id, '台面号')
    current = get_desk_map(connection, desk_id)
    if current is None:
        raise Conflict(f'台面 {desk_id} 尚未标定')
    takeover = None
    if takeover_channel is not None and str(takeover_channel).strip():
        # 灯道本身与标定范围属于输入内容，先于台面相容资格核验，返回 400。
        takeover = _validate_takeover_channel(sheet, current, takeover_channel)
    differences = compare_desk_profiles(sheet.proof.desk, current)
    if differences:
        raise Conflict('；'.join(differences))
    cursor = connection.execute(
        'INSERT INTO practice_runs (desk_id, release_id, next_beat, takeover_channel)'
        ' VALUES (?, ?, 0, ?)',
        (desk_id, release_id, takeover),
    )
    run = PracticeRun(cursor.lastrowid, desk_id, release_id, 0, takeover)
    if takeover is not None:
        open_fader(connection, run.run_id, takeover)
    return run


def get_run(connection, run_id):
    saved = connection.execute(
        'SELECT desk_id, release_id, next_beat, takeover_channel FROM practice_runs WHERE run_id = ?',
        (run_id,),
    ).fetchone()
    if saved is None:
        raise NotFound(f'找不到练习 {run_id}')
    return PracticeRun(run_id, saved['desk_id'], saved['release_id'],
                       saved['next_beat'], saved['takeover_channel'])


def advance_run_cursor(connection, run, last_beat):
    next_beat = None if run.next_beat == last_beat else run.next_beat + 1
    update = connection.execute(
        'UPDATE practice_runs SET next_beat = ? WHERE run_id = ? AND next_beat = ?',
        (next_beat, run.run_id, run.next_beat),
    )
    if update.rowcount != 1:
        raise Conflict('所见拍已变更，请以现态为准')
    return PracticeRun(run.run_id, run.desk_id, run.release_id, next_beat)
