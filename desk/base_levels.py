from desk.store import BadInput, NotFound, name
from patch.calibration import decode_level, encode_level, parse_level
from patch.channels import get_desk_map


def init_base_schema(connection):
    connection.execute('''
        CREATE TABLE IF NOT EXISTS base_levels (
            desk_id TEXT NOT NULL REFERENCES desk_maps(desk_id),
            channel TEXT NOT NULL,
            role TEXT NOT NULL,
            level TEXT NOT NULL,
            PRIMARY KEY (desk_id, channel)
        )
    ''')


def set_base_level(connection, desk_id, channel_code, raw_level):
    desk_id = name(desk_id, '台面号')
    channel_code = name(channel_code, '灯道号')
    desk = get_desk_map(connection, desk_id)
    if desk is None:
        raise BadInput(f'台面 {desk_id} 尚未标定')
    channel = desk.by_code.get(channel_code)
    if channel is None:
        raise BadInput(f'台面 {desk_id} 没有灯道 {channel_code}')
    level = parse_level(raw_level)
    if not channel.calibration.contains(level):
        raise BadInput(f'灯道 {channel_code} 的亮度超出标定')
    connection.execute('''
        INSERT INTO base_levels (desk_id, channel, role, level) VALUES (?, ?, ?, ?)
        ON CONFLICT(desk_id, channel) DO UPDATE SET role = excluded.role, level = excluded.level
    ''', (desk_id, channel_code, channel.role, encode_level(level)))
    return level


def read_base_levels(connection, desk_id):
    desk = get_desk_map(connection, desk_id)
    if desk is None:
        raise NotFound(f'找不到台面 {desk_id}')
    saved = {entry['channel']: entry for entry in connection.execute(
        'SELECT channel, role, level FROM base_levels WHERE desk_id = ?', (desk_id,),
    )}
    levels = {}
    for channel in desk.channels:
        calibration = channel.calibration
        previous = saved.get(channel.code)
        level = calibration.baseline
        if previous is not None and previous['role'] == channel.role:
            adjusted = decode_level(previous['level'])
            if calibration.contains(adjusted):
                level = adjusted
        levels[channel.code] = level
    return levels
