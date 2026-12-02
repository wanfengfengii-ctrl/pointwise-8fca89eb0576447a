from desk.web import cells, data_attrs, field, form, form_int, hidden, json_field, json_text, page, row, table, text, textarea
from patch.calibration import encode_level
from score.drafts import get_current_proof, save_preview


def render_samples(numbered_beats, caption):
    def origin(sample):
        if sample.controller == 'fader':
            return f'推杆（挡 {sample.gear}）'
        return sample.action_id or ''

    return table(caption, ('拍', '灯道', '亮度', '原动作号'), (
        row((beat, sample.channel, encode_level(sample.level), origin(sample)),
            beat=beat, channel=sample.channel,
            **({'controller': 'fader', 'gear': sample.gear} if sample.controller == 'fader' else {}))
        for beat, samples in numbered_beats
        for sample in samples
    ))


def render_actions(actions):
    return table('动作原表', ('原号', '拍', '灯道', '动作', '目标', '时长'), (
        f'<tr id="{action.anchor}"{data_attrs(action=action.action_id)}>'
        + cells((action.action_id, action.beat, action.channel, action.kind,
                 '' if action.target is None else action.target,
                 '' if action.duration is None else action.duration))
        + '</tr>'
        for action in actions
    ))


def _render_proof(draft):
    proof = draft.proof
    markers = data_attrs(draft=draft.draft_id, revision=draft.revision,
                         seen=draft.seen, map_version=proof.desk.version)
    body = (
        f'<section id="proof-state"{markers}><p>草稿 {text(draft.draft_id)}，修订 {draft.revision}，'
        f'台面 {text(proof.desk.desk_id)} 标定版本 {proof.desk.version}</p>'
    )
    if proof.beats:
        body += render_actions(proof.actions)
        body += render_samples(enumerate(proof.beats), '逐拍校样')
    else:
        body += '<p id="empty-proof">空谱，无可办拍。</p>'
    controls = hidden('draft', draft.draft_id) + hidden('seen', draft.seen)
    return body + form('/publish', 'publish-form', controls, '核认并发行整谱') + '</section>'


def render_preview(connection, draft_id='', message='', desk_id=''):
    draft = get_current_proof(connection, draft_id) if draft_id else None
    proof = draft.proof if draft else None
    lookup = form('/preview', 'preview-lookup', field('draft', '草稿号', draft_id), '打开草稿', method='get')
    controls = (
        field('draft', '草稿号', draft_id)
        + field('desk', '录谱台面', proof.desk.desk_id if proof else desk_id)
        + hidden('revision', draft.revision if draft else 0)
        + textarea('base', '逐灯固定基础 JSON', json_text(
            {channel: encode_level(value) for channel, value in proof.base.items()} if proof else {},
        ))
        + textarea('actions', '动作表 JSON', json_text(
            [action.to_data() for action in proof.actions] if proof else [],
        ))
    )
    editor = form('/preview', 'preview-form', controls, '保存修订并校样')
    return page('整谱校样', lookup + editor + (_render_proof(draft) if draft else ''), message)


def submit_preview(connection, fields):
    draft = save_preview(
        connection, fields.get('draft'), form_int(fields, 'revision', '所见修订'), fields.get('desk'),
        json_field(fields, 'base', '固定基础'), json_field(fields, 'actions', '动作表'),
    )
    return render_preview(connection, draft.draft_id, f'已保存修订 {draft.revision}')
