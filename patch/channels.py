import json
from dataclasses import dataclass

from desk.store import BadInput, name
from patch.calibration import Calibration, encode_level


@dataclass(frozen=True)
class Channel:
    code: str
    role: str
    calibration: Calibration

    @classmethod
    def from_data(cls, data):
        if not isinstance(data, dict):
            raise BadInput('每条灯道须为 JSON 对象')
        return cls(
            name(data.get('channel'), '灯道号'),
            name(data.get('role'), '灯道角色'),
            Calibration(data.get('low'), data.get('high'), data.get('baseline')),
        )

    def to_data(self):
        return {
            'channel': self.code,
            'role': self.role,
            'low': encode_level(self.calibration.low),
            'high': encode_level(self.calibration.high),
            'baseline': encode_level(self.calibration.baseline),
        }


@dataclass(frozen=True)
class DeskMap:
    desk_id: str
    desk_type: str
    version: int
    channels: tuple[Channel, ...]

    @property
    def by_code(self):
        return {channel.code: channel for channel in self.channels}

    def to_data(self):
        return {
            'desk': self.desk_id,
            'kind': self.desk_type,
            'version': self.version,
            'channels': [channel.to_data() for channel in self.channels],
        }

    @classmethod
    def from_data(cls, data):
        return cls(
            data['desk'], data['kind'], data['version'],
            tuple(Channel.from_data(channel) for channel in data['channels']),
        )


def init_desk_map_schema(connection):
    connection.execute('''
        CREATE TABLE IF NOT EXISTS desk_maps (
            desk_id TEXT PRIMARY KEY,
            desk_type TEXT NOT NULL,
            version INTEGER NOT NULL CHECK (version > 0),
            channels TEXT NOT NULL
        )
    ''')


def get_desk_map(connection, desk_id):
    saved = connection.execute(
        'SELECT desk_type, version, channels FROM desk_maps WHERE desk_id = ?',
        (desk_id,),
    ).fetchone()
    if saved is None:
        return None
    return DeskMap.from_data({
        'desk': desk_id,
        'kind': saved['desk_type'],
        'version': saved['version'],
        'channels': json.loads(saved['channels']),
    })


def save_desk_map(connection, desk_id, desk_type, raw_channels):
    desk_id = name(desk_id, '台面号')
    desk_type = name(desk_type, '台面类型')
    if not isinstance(raw_channels, list) or not raw_channels:
        raise BadInput('标定至少须包含一条灯道')
    channels = tuple(sorted(
        (Channel.from_data(item) for item in raw_channels),
        key=lambda channel: channel.code,
    ))
    if len({channel.code for channel in channels}) != len(channels):
        raise BadInput('同一台面的灯道号不能重复')
    previous = get_desk_map(connection, desk_id)
    if previous and (previous.desk_type, previous.channels) == (desk_type, channels):
        return previous
    version = previous.version + 1 if previous else 1
    snapshot = DeskMap(desk_id, desk_type, version, channels)
    connection.execute('''
        INSERT INTO desk_maps (desk_id, desk_type, version, channels) VALUES (?, ?, ?, ?)
        ON CONFLICT(desk_id) DO UPDATE SET
            desk_type = excluded.desk_type,
            version = excluded.version,
            channels = excluded.channels
    ''', (desk_id, desk_type, version, json.dumps(snapshot.to_data()['channels'], ensure_ascii=False)))
    return snapshot
