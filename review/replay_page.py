from desk.web import cells, data_attrs, field, form, page, table, text
from patch.calibration import encode_level
from review.history import get_history


def _source_cell(source):
    if source is None:
        return '<td></td>'
    action = source.action
    markers = data_attrs(action=action.action_id, source_beat=action.beat)
    return f'<td><a href="{text(source.href)}"{markers}>{text(action.action_id)}（拍 {action.beat}）</a></td>'


def _actual_source_cell(row, actual_source):
    if row.actual is not None and row.actual.controller == 'fader':
        markers = data_attrs(controller='fader', gear=row.actual.gear)
        return f'<td{markers}>{text(f"推杆（挡 {row.actual.gear}）")}</td>'
    return _source_cell(actual_source)


def _review_row(row, planned_source, actual_source):
    marker = data_attrs(beat=row.beat, channel=row.planned.channel, status=row.status)
    actual = encode_level(row.actual.level) if row.actual is not None else ''
    difference = encode_level(row.difference) if row.difference is not None else ''
    body = cells((row.beat, row.planned.channel, '已练' if row.actual is not None else '欠练',
                  encode_level(row.planned.level), actual, difference))
    return (f'<tr{marker}>{body}{_source_cell(planned_source)}'
            f'{_actual_source_cell(row, actual_source)}</tr>')


def render_history(history=None):
    run_id = history.run.run_id if history else ''
    lookup = form('/history', 'history-lookup', field('run', '练习号', run_id), '查看复盘', method='get')
    if history is None:
        return page('练习复盘', lookup)
    run = history.run
    count = len(history.sheet.proof.beats)
    markers = data_attrs(run=run_id, release=run.release_id, completed=history.completed_beats, total=count)
    rows = table('逐拍计划与实办', ('拍', '灯道', '进度', '计划', '实办', '实办减计划', '计划出处', '实办出处'), (
        _review_row(row, *source_pair) for row, source_pair in zip(history.rows, history.sources, strict=True)
    ))
    content = (
        f'<section id="history-state"{markers}><p>练习 {run_id}，台面 {text(run.desk_id)}，'
        f'<a href="/release?release={run.release_id}">发行 {run.release_id}</a>。'
        f'已练 {history.completed_beats} / {count} 拍。</p>{rows}</section>'
    )
    return page('练习复盘', lookup + content)


def show_history(connection, run_id=None):
    return render_history(get_history(connection, run_id) if run_id is not None else None)
