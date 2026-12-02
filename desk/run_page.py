from urllib.parse import urlencode

from desk.advance import perform_beat
from desk.base_levels import read_base_levels, set_base_level
from desk.fader import (
    actual_display, check_seen, fader_eligible, get_fader, move_fader,
    parse_position, register_fader, require_eligible, seen_token,
)
from desk.receipts import latest_receipt
from desk.runs import get_run, load_release
from desk.store import BadInput, Conflict, NotFound, name
from desk.web import data_attrs, field, form, form_int, hidden, page, row, table, text
from issue.releases import get_release
from patch.calibration import encode_level
from score.edit_page import render_samples


def render_load(connection, desk_id='', release_id='', message=''):
    takeover_hint = ''
    raw_release = release_id.strip() if isinstance(release_id, str) else ''
    if desk_id and raw_release.isdecimal():
        try:
            sheet = get_release(connection, int(raw_release))
        except NotFound:
            pass
        else:
            choices = [
                channel.code for channel in sheet.proof.desk.channels
                if (channel.calibration.low, channel.calibration.high) == (0, 100)
            ]
            if choices:
                takeover_hint = (
                    f'<p id="takeover-choices"{data_attrs(channels=",".join(choices))}>'
                    f'可接管的 0–100 谱内灯道：{text("、".join(choices))}。留空则领用普通练习。</p>'
                )
    controls = (
        field('desk', '练习台面', desk_id)
        + field('release', '整谱发行号', release_id)
        + field('takeover_channel', '接管灯道（可空，口径：追平接管）', '')
    )
    body = takeover_hint + form('/load', 'load-form', controls, '领谱并开始练习')
    return page('领用整谱', body, message)


def _fader_panel(connection, run, fader):
    if fader is None:
        return ''
    level = actual_display(connection, fader, run)
    eligible = fader_eligible(run)
    controller = '推杆' if fader.taken else '整谱'
    markers = data_attrs(
        channel=fader.channel,
        position='' if fader.position is None else fader.position,
        taken='1' if fader.taken else '0',
        controller=controller,
        actual='' if level is None else str(level),
        seen=seen_token(run, fader),
        eligible='1' if eligible else '0',
        policy='catch-up',
    )
    body = f'<section id="fader-state"{markers}>'
    body += (
        f'<h2>模拟推杆 · 灯道 {text(fader.channel)}（追平接管口径）</h2>'
        '<p>接管仅由推杆移动触及或越过当时实显触发；谱灯越过静止推杆不触发。'
        '终挡在 0 或 100 且与实显不同时继续照谱。</p>'
        f'<p>待办拍：{text("已完成整谱" if run.complete else run.next_beat)}；'
        f'精确实显：{text("—" if level is None else encode_level(level))}；'
        f'挡位：{text("未登记" if fader.position is None else fader.position)}；'
        f'控制方：{text(controller)}。</p>'
    )
    if eligible:
        common = (
            hidden('run', run.run_id) + hidden('seen', seen_token(run, fader))
            + field('position', '整数挡位 0–100', fader.position if fader.position is not None else '')
        )
        register_controls = common + hidden('operation', 'register')
        move_controls = common + hidden('operation', 'move')
        body += form('/fader', 'fader-register-form', register_controls, '登记当前挡位')
        body += form('/fader', 'fader-move-form', move_controls, '提交移动终挡')
    else:
        reason = '整谱已办理完成' if run.complete else '首拍实办前无推杆办理资格'
        body += f'<p id="fader-locked">{text(reason)}</p>'
    return body + '</section>'


def _run_body(run, latest, message, connection=None):
    next_beat = '' if run.complete else run.next_beat
    status = 'complete' if run.complete else 'ready'
    fader = get_fader(connection, run.run_id) if connection is not None else None
    markers = data_attrs(run=run.run_id, desk=run.desk_id, release=run.release_id,
                         next_beat=next_beat, status=status,
                         takeover=run.takeover_channel or '')
    progress = '已完成整谱' if run.complete else f'待办拍 {run.next_beat}'
    takeover_note = (
        f'，接管灯道 {run.takeover_channel}' if run.takeover_channel is not None else ''
    )
    body = (
        f'<section id="run-state"{markers}><p>练习 {run.run_id}，台面 {text(run.desk_id)}，'
        f'发行 {run.release_id}{text(takeover_note)}。{progress}。</p>'
    )
    if latest is not None:
        body += render_samples(((latest.beat, latest.samples),), '最近实办')
    if not run.complete:
        controls = hidden('run', run.run_id) + hidden('beat', run.next_beat)
        if fader is not None:
            controls += hidden('seen', seen_token(run, fader))
        body += form('/perform', 'perform-form', controls, f'办理拍 {run.next_beat}')
    if fader is not None:
        body += _fader_panel(connection, run, fader)
    base_url = '/base?' + urlencode({'desk': run.desk_id})
    body += (
        f'<p><a href="{text(base_url)}">普通底灯</a> · '
        f'<a href="/history?run={run.run_id}">复盘练习</a></p></section>'
    )
    lookup = form('/run', 'run-lookup', field('run', '练习号', run.run_id), '打开练习', method='get')
    return page('整谱练习', lookup + body, message)


def render_run(connection, run_id, message=''):
    run = get_run(connection, run_id)
    return _run_body(run, latest_receipt(connection, run_id), message, connection)


def submit_load(connection, fields):
    release_id = form_int(fields, 'release', '发行号', minimum=1)
    takeover_channel = fields.get('takeover_channel')
    if takeover_channel is None or not takeover_channel.strip():
        takeover_channel = None
    else:
        takeover_channel = takeover_channel.strip()
    run = load_release(connection, fields.get('desk'), release_id, takeover_channel)
    message = f'已领入发行 {release_id}'
    if run.takeover_channel is not None:
        message += f'，接管灯道 {run.takeover_channel}（追平接管口径）'
    return _run_body(run, None, message, connection)


def submit_perform(connection, fields):
    run_id = form_int(fields, 'run', '练习号', minimum=1)
    result = perform_beat(
        connection, run_id, form_int(fields, 'beat', '所见拍'), fields.get('seen'),
    )
    return _run_body(result.run, result.receipt, f'已办理拍 {result.receipt.beat}', connection)


def submit_fader(connection, fields):
    run_id = form_int(fields, 'run', '练习号', minimum=1)
    run = get_run(connection, run_id)
    fader = get_fader(connection, run_id)
    if fader is None:
        raise Conflict('该练习不是推杆接管练习')
    check_seen(run, fader, fields.get('seen'))
    require_eligible(run)
    operation = name(fields.get('operation'), '推杆操作')
    if operation not in ('register', 'move'):
        raise BadInput('推杆操作须为登记 register 或移动 move')
    position = parse_position(fields)
    level = actual_display(connection, fader, run)
    if operation == 'register':
        fader, acquired = register_fader(connection, fader, position, level)
        message = f'灯道 {fader.channel} 已登记挡位 {position}'
    else:
        fader, acquired = move_fader(connection, fader, position, level)
        if acquired:
            message = (
                f'移动触及实显 {encode_level(level)}，推杆自挡 {position} 起接管灯道 '
                f'{fader.channel}；本笔仍显示交接前亮度 {encode_level(level)}'
            )
        else:
            message = f'已提交移动终挡 {position}，灯道 {fader.channel} 仍由整谱控制'
    run = get_run(connection, run_id)
    return _run_body(run, latest_receipt(connection, run_id), message, connection)


def render_base(connection, desk_id='', message=''):
    lookup = form('/base', 'base-lookup', field('desk', '台面号', desk_id), '查看底灯', method='get')
    controls = field('desk', '台面号', desk_id) + field('channel', '灯道号') + field('level', '亮度')
    editor = form('/base', 'base-form', controls, '调整普通底灯')
    current = ''
    if desk_id:
        try:
            levels = read_base_levels(connection, desk_id)
        except NotFound as error:
            message = message or str(error)
        else:
            current = (
                f'<section id="base-state"{data_attrs(desk=desk_id)}>'
                + table('当前普通底灯', ('灯道', '亮度'), (
                    row((channel, encode_level(level)), channel=channel)
                    for channel, level in levels.items()
                ))
                + '</section>'
            )
    return page('普通底灯', lookup + current + editor, message)


def submit_base(connection, fields):
    desk_id = name(fields.get('desk'), '台面号')
    channel = name(fields.get('channel'), '灯道号')
    level = set_base_level(connection, desk_id, channel, fields.get('level'))
    return render_base(connection, desk_id, f'灯道 {channel} 的普通底灯已调为 {encode_level(level)}')
