from desk.web import data_attrs, field, form, page, row, table, text
from issue.releases import get_release, publish_release
from score.edit_page import render_actions, render_samples


def _lookup(release_id=''):
    return form('/release', 'release-lookup', field('release', '发行号', release_id), '查领整谱', method='get')


def render_release(release_id, sheet, message=''):
    proof = sheet.proof
    desk = proof.desk
    markers = data_attrs(release=release_id, draft=sheet.draft_id, revision=sheet.revision,
                         map_version=desk.version)
    profile = table('冻结灯道及固定基础', ('灯道', '角色', '下界', '上界', '标定基准', '固定基础'), (
        row((channel.code, channel.role, channel.calibration.low, channel.calibration.high,
             channel.calibration.baseline, proof.base[channel.code]), channel=channel.code)
        for channel in desk.channels
    ))
    body = (
        f'<section id="release-state"{markers}><p>发行 {release_id}，草稿 {text(sheet.draft_id)} '
        f'修订 {sheet.revision}，台面类型 {text(desk.desk_type)}，'
        f'源台 {text(desk.desk_id)} 标定版本 {desk.version}</p>'
        f'{profile}{render_actions(proof.actions)}'
        f'{render_samples(enumerate(proof.beats), "冻结校样")}</section>'
    )
    return page('整谱发行', _lookup(release_id) + body, message)


def submit_publish(connection, fields):
    release_id = publish_release(connection, fields.get('draft'), fields.get('seen'))
    return render_release(release_id, get_release(connection, release_id), f'已发行整谱 {release_id}')


def show_release(connection, release_id=None):
    if release_id is None:
        return page('查领整谱', _lookup())
    return render_release(release_id, get_release(connection, release_id))
