from desk.web import data_attrs, field, form, json_field, json_text, page, row, table, textarea
from patch.channels import get_desk_map, save_desk_map


def render_setup(connection, desk_id='', message=''):
    desk = get_desk_map(connection, desk_id) if desk_id else None
    current = ''
    if desk is not None:
        current = (
            f'<section id="desk-profile"{data_attrs(desk=desk.desk_id, kind=desk.desk_type, version=desk.version)}>'
            + table('现行标定', ('灯道', '角色', '下界', '上界', '基准'), (
                row((channel.code, channel.role, channel.calibration.low,
                     channel.calibration.high, channel.calibration.baseline), channel=channel.code)
                for channel in desk.channels
            ))
            + '</section>'
        )
    lookup = form('/setup', 'setup-lookup', field('desk', '台面号', desk_id), '打开台面', method='get')
    example = [{'channel': 'A', 'role': '面光', 'low': 0, 'high': 100, 'baseline': 0}]
    controls = (
        field('desk', '台面号', desk_id)
        + field('kind', '台面类型', desk.desk_type if desk else 'classroom')
        + textarea('channels', '灯道标定 JSON', json_text(desk.to_data()['channels'] if desk else example))
    )
    return page('灯道标定', lookup + current + form('/setup', 'setup-form', controls, '保存整份标定'), message)


def submit_setup(connection, fields):
    desk = save_desk_map(
        connection, fields.get('desk'), fields.get('kind'), json_field(fields, 'channels', '灯道标定'),
    )
    return render_setup(connection, desk.desk_id, f'已保存标定版本 {desk.version}')
