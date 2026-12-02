"""单灯推杆练习：模拟推杆登记、移挡与追平接管。

本工程只实现一种接管口径——追平接管：

* 接管仅由「移动」触发。登记只落挡，不接管。
* 一次移动从旧挡 old 到终挡 new，当接管灯道当时的精确实显 L 落在闭区间
  [min(old, new), max(old, new)] 内（即移动触及或越过实显）时取得控制。
* 谱灯自行变化越过静止推杆不触发：未移动时没有新的区间可追。
* 接管前，终挡停在 0 或 100 且与当时实显不同时继续照谱，即端挡先移入内部
  才能接管；这也保证接管锚点是内部挡位。
* 取得控制的那笔提交办完仍显示交接前的精确亮度 L。
* 接管后挡位与亮度按以 (锚挡 p, 锚亮 L) 为节点的分段线性对应，端挡 0、100
  分别对应亮度 0、100；同挡永远同亮，亮度按移动方向单调升降，仅 0 与 100
  两端可以同亮。
"""
import hashlib
from dataclasses import dataclass

from desk.receipts import latest_receipt
from desk.store import BadInput, Conflict, name
from fractions import Fraction


@dataclass(frozen=True)
class FaderState:
    run_id: int
    channel: str
    position: int | None
    taken: bool
    anchor_position: int | None
    anchor_level: Fraction | None

    @property
    def registered(self):
        return self.position is not None


def init_fader_schema(connection):
    connection.execute('''
        CREATE TABLE IF NOT EXISTS fader_states (
            run_id INTEGER PRIMARY KEY REFERENCES practice_runs(run_id),
            channel TEXT NOT NULL,
            position INTEGER CHECK (position IS NULL OR (position >= 0 AND position <= 100)),
            taken INTEGER NOT NULL CHECK (taken IN (0, 1)),
            anchor_position INTEGER,
            anchor_level TEXT
        )
    ''')


def open_fader(connection, run_id, channel):
    connection.execute(
        'INSERT INTO fader_states (run_id, channel, position, taken, anchor_position, anchor_level)'
        ' VALUES (?, ?, NULL, 0, NULL, NULL)',
        (run_id, channel),
    )


def get_fader(connection, run_id):
    row = connection.execute(
        'SELECT channel, position, taken, anchor_position, anchor_level FROM fader_states WHERE run_id = ?',
        (run_id,),
    ).fetchone()
    if row is None:
        return None
    return FaderState(
        run_id, row['channel'], row['position'], bool(row['taken']),
        row['anchor_position'],
        Fraction(row['anchor_level']) if row['anchor_level'] is not None else None,
    )


def seen_token(run, fader):
    """练习页所见令牌：挡位、控制方或待办拍任一变化都会换令牌。"""
    material = '|'.join((
        'v1', str(run.run_id),
        '' if run.next_beat is None else str(run.next_beat),
        fader.channel,
        '' if fader.position is None else str(fader.position),
        '1' if fader.taken else '0',
        '' if fader.anchor_position is None else str(fader.anchor_position),
        '' if fader.anchor_level is None else str(fader.anchor_level),
    ))
    return hashlib.sha256(material.encode('utf-8')).hexdigest()


def check_seen(run, fader, provided):
    token = name(provided, '所见令牌')
    if token != seen_token(run, fader):
        raise Conflict('练习页所见已变更，请按当前待办拍、挡位与控制方重新办理')


def fader_eligible(run):
    """办过一拍且还有待办拍时才有推杆办理资格。"""
    return run.next_beat is not None and run.next_beat > 0


def require_eligible(run):
    if not fader_eligible(run):
        if run.complete:
            raise Conflict('整谱已办理完成，推杆不再办理')
        raise Conflict('首拍实办前没有推杆办理资格')


def actual_display(connection, fader, run):
    """接管灯道在练习页的精确实显。

    接管前为最近一拍收据里该灯道的谱显；接管后为当前挡位按锚点对应的亮度。
    """
    if fader.taken:
        return level_at(fader, fader.position)
    receipt = latest_receipt(connection, run.run_id)
    if receipt is None:
        return None
    for sample in receipt.samples:
        if sample.channel == fader.channel:
            return sample.level
    return None


def level_at(fader, position):
    """接管后某一整数挡位对应的精确亮度（分段线性，两端为 0 和 100）。"""
    if not fader.taken:
        raise Conflict('推杆尚未接管灯道')
    anchor = fader.anchor_position
    anchor_level = fader.anchor_level
    if position == anchor:
        return anchor_level
    if position < anchor:
        return anchor_level * Fraction(position, anchor)
    return anchor_level + (Fraction(100) - anchor_level) * Fraction(position - anchor, 100 - anchor)


def _save(connection, fader):
    connection.execute(
        'UPDATE fader_states SET position = ?, taken = ?, anchor_position = ?, anchor_level = ?'
        ' WHERE run_id = ?',
        (fader.position, 1 if fader.taken else 0, fader.anchor_position,
         None if fader.anchor_level is None else str(fader.anchor_level), fader.run_id),
    )


def _take_over(fader, level):
    return FaderState(
        fader.run_id, fader.channel, fader.position, True,
        fader.position, level,
    )


def register_fader(connection, fader, position, level):
    """登记当前模拟挡位。登记本身不接管，同挡重复登记也不生成拍执。"""
    if position == fader.position:
        return fader, False
    if fader.taken:
        # 已接管后没有独立登记语义：登记同挡为空操作，异挡按移动处理。
        return fader, False
    updated = FaderState(
        fader.run_id, fader.channel, position, False, None, None,
    )
    _save(connection, updated)
    return updated, False


def move_fader(connection, fader, position, level):
    """提交一次移动的终挡，返回 (新状态, 是否在本次移动取得控制)。"""
    old = fader.position
    if old is None:
        raise Conflict('尚未登记推杆挡位，先登记当前挡位再提交移动')
    if position == old:
        # 同挡提交不算移动：不追平、不接管、不改灯态。
        return fader, False
    if not fader.taken:
        crossed = min(old, position) <= level <= max(old, position)
        endpoint_block = position in (0, 100) and level != position
        if crossed and not endpoint_block:
            updated = _take_over(
                FaderState(fader.run_id, fader.channel, position, False, None, None),
                level,
            )
            _save(connection, updated)
            return updated, True
    updated = FaderState(
        fader.run_id, fader.channel, position, fader.taken,
        fader.anchor_position, fader.anchor_level,
    )
    _save(connection, updated)
    return updated, False


def parse_position(fields):
    raw = name(fields.get('position'), '推杆挡位')
    if not raw.isascii() or not raw.isdecimal():
        raise BadInput('推杆挡位须为 0 至 100 的整数')
    position = int(raw)
    if not 0 <= position <= 100:
        raise BadInput('推杆挡位须在 0 至 100 之间')
    return position
