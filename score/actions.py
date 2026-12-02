from dataclasses import dataclass
from fractions import Fraction

from desk.store import BadInput, name
from patch.calibration import decode_level, encode_level, parse_level


@dataclass(frozen=True)
class Action:
    action_id: str
    beat: int
    channel: str
    kind: str
    target: Fraction | None = None
    duration: int | None = None

    @property
    def anchor(self):
        return 'action-' + self.action_id.encode('utf-8').hex()

    def to_data(self):
        data = {'id': self.action_id, 'beat': self.beat, 'channel': self.channel, 'kind': self.kind}
        if self.target is not None:
            data['target'] = encode_level(self.target)
        if self.duration is not None:
            data['duration'] = self.duration
        return data

    @classmethod
    def from_data(cls, data):
        target = decode_level(data['target']) if 'target' in data else None
        return cls(data['id'], data['beat'], data['channel'], data['kind'], target, data.get('duration'))


def _action_from_input(raw, channels):
    if not isinstance(raw, dict):
        raise BadInput('每条动作须为 JSON 对象')
    action_id = name(raw.get('id'), '动作原号')
    channel_code = name(raw.get('channel'), '动作灯道')
    channel = channels.get(channel_code)
    if channel is None:
        raise BadInput(f'动作 {action_id} 使用未知灯道 {channel_code}')
    beat = raw.get('beat')
    if type(beat) is not int or beat < 0:
        raise BadInput(f'动作 {action_id} 的拍号须为非负整数')
    kind = raw.get('kind')
    if kind not in ('set', 'fade', 'release'):
        raise BadInput(f'动作 {action_id} 使用未知动作类型')
    if kind == 'release':
        if 'target' in raw or 'duration' in raw:
            raise BadInput(f'交还动作 {action_id} 只需指定拍号和灯道')
        return Action(action_id, beat, channel_code, kind)
    target = parse_level(raw.get('target'))
    if not channel.calibration.contains(target):
        raise BadInput(f'动作 {action_id} 的目标超出灯道 {channel_code} 的标定')
    if kind == 'set':
        if 'duration' in raw:
            raise BadInput(f'定值动作 {action_id} 不使用时长')
        return Action(action_id, beat, channel_code, kind, target)
    duration = raw.get('duration')
    if type(duration) is not int or duration <= 0:
        raise BadInput(f'渐变动作 {action_id} 的时长须为正整数')
    return Action(action_id, beat, channel_code, kind, target, duration)


def validate_actions(desk, raw_actions):
    if not isinstance(raw_actions, list):
        raise BadInput('动作表须为 JSON 数组')
    channels = desk.by_code
    ids = set()
    occupied = set()
    actions = []
    for raw in raw_actions:
        action = _action_from_input(raw, channels)
        slot = (action.beat, action.channel)
        if slot in occupied:
            raise BadInput(f'灯道 {action.channel} 在拍 {action.beat} 已有动作')
        if action.action_id in ids:
            raise BadInput(f'动作原号 {action.action_id} 重复')
        occupied.add(slot)
        ids.add(action.action_id)
        actions.append(action)
    return tuple(sorted(actions, key=lambda action: (action.beat, action.channel)))
