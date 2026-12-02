import json
from pathlib import Path

from desk.store import BadInput, name
from patch.channels import get_desk_map, save_desk_map


def install_example_desks(connection, sample_file):
    entries = json.loads(Path(sample_file).read_text(encoding='utf-8'), parse_float=str)
    if not isinstance(entries, list):
        raise BadInput('示例标定须为 JSON 数组')
    installed = []
    for entry in entries:
        if not isinstance(entry, dict):
            raise BadInput('示例台面须为 JSON 对象')
        desk_id = name(entry.get('desk'), '示例台面号')
        if get_desk_map(connection, desk_id) is None:
            installed.append(save_desk_map(
                connection, desk_id, entry.get('kind'), entry.get('channels'),
            ))
    return tuple(installed)
