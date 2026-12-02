from urllib.parse import urlencode

from desk.advance import perform_beat
from desk.base_levels import read_base_levels, set_base_level
from desk.receipts import latest_receipt
from desk.runs import get_run, load_release
from desk.store import NotFound, name
from desk.web import data_attrs, field, form, form_int, hidden, page, row, table, text
from patch.calibration import encode_level
from score.edit_page import render_samples


def render_load(desk_id='', release_id='', message=''):
    controls = field('desk', '练习台面', desk_id) + field('release', '整谱发行号', release_id)
    return page('领用整谱', form('/load', 'load-form', controls, '领谱并开始练习'), message)


def _run_body(run, latest, message):
    next_beat = '' if run.complete else run.next_beat
    status = 'complete' if run.complete else 'ready'
    markers = data_attrs(run=run.run_id, desk=run.desk_id, release=run.release_id,
                         next_beat=next_beat, status=status)
    progress = '已完成整谱' if run.complete else f'待办拍 {run.next_beat}'
    body = (
        f'<section id="run-state"{markers}><p>练习 {run.run_id}，台面 {text(run.desk_id)}，'
        f'发行 {run.release_id}。{progress}。</p>'
    )
    if latest is not None:
        body += render_samples(((latest.beat, latest.samples),), '最近实办')
    if not run.complete:
        controls = hidden('run', run.run_id) + hidden('beat', run.next_beat)
        body += form('/perform', 'perform-form', controls, f'办理拍 {run.next_beat}')
    base_url = '/base?' + urlencode({'desk': run.desk_id})
    body += (
        f'<p><a href="{text(base_url)}">普通底灯</a> · '
        f'<a href="/history?run={run.run_id}">复盘练习</a></p></section>'
    )
    lookup = form('/run', 'run-lookup', field('run', '练习号', run.run_id), '打开练习', method='get')
    return page('整谱练习', lookup + body, message)


def render_run(connection, run_id, message=''):
    return _run_body(get_run(connection, run_id), latest_receipt(connection, run_id), message)


def submit_load(connection, fields):
    release_id = form_int(fields, 'release', '发行号', minimum=1)
    run = load_release(connection, fields.get('desk'), release_id)
    return _run_body(run, None, f'已领入发行 {release_id}')


def submit_perform(connection, fields):
    run_id = form_int(fields, 'run', '练习号', minimum=1)
    result = perform_beat(connection, run_id, form_int(fields, 'beat', '所见拍'))
    return _run_body(result.run, result.receipt, f'已办理拍 {result.receipt.beat}')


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
