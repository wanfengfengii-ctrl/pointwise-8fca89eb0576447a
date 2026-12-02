import argparse
import json
from contextlib import closing
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import parse_qsl, urlsplit

from desk.advance import perform_beat
from desk.base_levels import init_base_schema, read_base_levels, set_base_level
from desk.fader import init_fader_schema
from desk.receipts import init_receipt_schema
from desk.run_page import (
    render_base, render_load, render_run, submit_base, submit_fader, submit_load, submit_perform,
)
from desk.runs import init_run_schema, load_release
from desk.store import BadInput, NotFound, Problem, connect, transaction
from desk.web import form_int, page
from issue.issue_page import show_release, submit_publish
from issue.releases import get_release, init_release_schema, publish_release
from patch.channels import init_desk_map_schema
from patch.fixtures import install_example_desks
from patch.setup_page import render_setup, submit_setup
from review.history import get_history
from review.replay_page import show_history
from score.drafts import get_current_proof, init_draft_schema, insert_example_draft
from score.edit_page import render_preview, submit_preview


EXAMPLES = Path(__file__).resolve().parent.parent / 'examples'


def _create_schema(connection):
    init_desk_map_schema(connection)
    init_draft_schema(connection)
    init_release_schema(connection)
    init_run_schema(connection)
    init_base_schema(connection)
    init_receipt_schema(connection)
    init_fader_schema(connection)


def initialize_example(database, sample_dir=EXAMPLES):
    sample_dir = Path(sample_dir)
    with closing(connect(database)) as connection, transaction(connection, write=True):
        _create_schema(connection)
        install_example_desks(connection, sample_dir / 'desks.json')
        data = json.loads((sample_dir / 'score.json').read_text(encoding='utf-8'), parse_float=str)
        insert_example_draft(connection, data)


def _home():
    return page('河湾社区剧场灯光练习台', '''
<p>核对台面后录入整谱，发行给学员逐拍办理，并按练习号查回实办。</p>
<ul>
<li><a href="/setup?desk=studio">核对示例源台 studio</a></li>
<li><a href="/preview?draft=evening">打开示例整谱 evening</a></li>
<li><a href="/load?desk=annex">到相容台 annex 领谱</a></li>
<li><a href="/base?desk=annex">查看 annex 普通底灯</a></li>
<li><a href="/run">找回练习</a>或<a href="/history">查看复盘</a></li>
</ul>''')


def _lookup_id(fields, key, label):
    if key not in fields:
        return None
    return form_int(fields, key, label, minimum=1)


def _get(connection, path, fields):
    if path == '/':
        return _home()
    if path == '/setup':
        return render_setup(connection, fields.get('desk', '').strip())
    if path == '/preview':
        return render_preview(connection, fields.get('draft', '').strip(), desk_id=fields.get('desk', '').strip())
    if path == '/release':
        return show_release(connection, _lookup_id(fields, 'release', '发行号'))
    if path == '/load':
        return render_load(connection, fields.get('desk', '').strip(), fields.get('release', '').strip())
    if path == '/run':
        run_id = _lookup_id(fields, 'run', '练习号')
        if run_id is None:
            from desk.web import field, form
            return page('找回练习', form('/run', 'run-lookup', field('run', '练习号'), '打开练习', method='get'))
        return render_run(connection, run_id)
    if path == '/base':
        return render_base(connection, fields.get('desk', '').strip())
    if path == '/history':
        return show_history(connection, _lookup_id(fields, 'run', '练习号'))
    raise NotFound('找不到这个业务入口')


_POST = {
    '/setup': submit_setup,
    '/preview': submit_preview,
    '/publish': submit_publish,
    '/load': submit_load,
    '/perform': submit_perform,
    '/fader': submit_fader,
    '/base': submit_base,
}


def _post(connection, path, fields):
    submit = _POST.get(path)
    if submit is None:
        raise NotFound('找不到这个提交入口')
    return submit(connection, fields)


def _error_page(connection, path, fields, error, writing):
    message = str(error)
    if writing:
        if path == '/setup':
            return render_setup(connection, fields.get('desk', '').strip(), message)
        if path in ('/preview', '/publish'):
            return render_preview(connection, fields.get('draft', '').strip(), message,
                                  desk_id=fields.get('desk', '').strip())
        if path == '/load':
            return render_load(connection, fields.get('desk', ''), fields.get('release', ''), message)
        if path in ('/perform', '/fader'):
            try:
                run_id = form_int(fields, 'run', '练习号', minimum=1)
            except BadInput:
                run_id = None
            if run_id is not None:
                try:
                    return render_run(connection, run_id, message)
                except Problem:
                    pass
        if path == '/base':
            return render_base(connection, fields.get('desk', '').strip(), message)
    return page('请求未办理', '<p><a href="/">返回业务入口</a></p>', message)


def _parse_fields(raw):
    try:
        pairs = parse_qsl(raw, keep_blank_values=True, encoding='utf-8', errors='strict')
    except ValueError as error:
        raise BadInput('表单须使用 UTF-8 编码') from error
    fields = dict(pairs)
    if len(fields) != len(pairs):
        raise BadInput('表单字段不能重复')
    return fields


def make_handler(database):
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            self._request(writing=False)

        def do_POST(self):
            self._request(writing=True)

        def _form_body(self):
            if self.headers.get_content_type() != 'application/x-www-form-urlencoded':
                raise BadInput('请使用标准网页表单提交')
            try:
                length = int(self.headers.get('Content-Length', '0'))
                if length < 0:
                    raise ValueError('negative length')
                payload = self.rfile.read(length)
                if len(payload) != length:
                    raise ValueError('truncated form')
                return payload.decode('utf-8')
            except (ValueError, OverflowError) as error:
                raise BadInput('表单内容不完整或编码无效') from error

        def _request(self, *, writing):
            target = urlsplit(self.path)
            path = target.path
            fields = {}
            with closing(connect(database)) as connection:
                try:
                    raw = self._form_body() if writing else target.query
                    fields = _parse_fields(raw)
                    with transaction(connection, write=writing):
                        body = _post(connection, path, fields) if writing else _get(connection, path, fields)
                    status = 200
                except Problem as error:
                    status = error.status
                    with transaction(connection):
                        body = _error_page(connection, path, fields, error, writing)
            encoded = body.encode('utf-8')
            self.send_response(status)
            self.send_header('Content-Type', 'text/html; charset=utf-8')
            self.send_header('Content-Length', str(len(encoded)))
            self.send_header('Cache-Control', 'no-store')
            self.end_headers()
            self.wfile.write(encoded)

    return Handler


def serve(database, host='127.0.0.1', port=8080):
    with closing(connect(database)) as connection, transaction(connection, write=True):
        _create_schema(connection)
    with ThreadingHTTPServer((host, port), make_handler(database)) as server:
        print(f'河湾灯光练习台 http://{host}:{server.server_port}/', flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            return


def _demo():
    with TemporaryDirectory(prefix='river-light-demo-') as directory:
        database = Path(directory) / 'classroom.sqlite3'
        initialize_example(database)
        with closing(connect(database)) as connection, transaction(connection, write=True):
            draft = get_current_proof(connection, 'evening')
            release_id = publish_release(connection, draft.draft_id, draft.seen)
            run = load_release(connection, 'annex', release_id)
            sheet = get_release(connection, release_id)
            for beat in range(len(sheet.proof.beats)):
                if beat == 3:
                    set_base_level(connection, 'annex', 'A', '60')
                perform_beat(connection, run.run_id, beat)
        with closing(connect(database)) as connection, transaction(connection):
            history = get_history(connection, run.run_id)
            planned = [str(row.planned.level) for row in history.rows if row.planned.channel == 'A']
            actual = [str(row.actual.level) for row in history.rows
                      if row.planned.channel == 'A' and row.actual is not None]
            base = str(read_base_levels(connection, 'annex')['A'])
            release_sources = [actual_source.action.action_id for row, (_, actual_source)
                               in zip(history.rows, history.sources, strict=True)
                               if row.beat == 3 and row.planned.channel == 'A' and actual_source is not None]
            expected = ['5', '25', '45', '5']
            downstream_expected = {'actual': expected, 'base': '60', 'sources': ['a_return'], 'complete': True}
            downstream_actual = {'actual': actual, 'base': base, 'sources': release_sources,
                                 'complete': history.run.complete}
            if planned != expected or downstream_actual != downstream_expected:
                raise RuntimeError(f'整谱实办演示不符：{planned!r} {downstream_actual!r}')
            print(f'整谱 {release_id}，练习 {run.run_id}，A 实办 {", ".join(actual)}，普通底灯 {base}')
            print('POINTWISE_SCENARIO ' + json.dumps({
                'case_id': 'v5.fixed_return',
                'input': {'draft': draft.draft_id, 'base': str(draft.proof.base['A']),
                          'actions': [action.to_data() for action in draft.proof.actions],
                          'desk': 'annex', 'adjust_before_beat': 3, 'adjust_to': '60'},
                'expected': expected, 'actual': planned,
                'downstream_expected': downstream_expected, 'downstream_actual': downstream_actual,
                'code_paths': ['score/levels.py', 'issue/releases.py', 'desk/advance.py',
                               'desk/base_levels.py', 'review/history.py'],
                'oracle': '从 5 到 85 每拍加 20，第三拍执行交还到固定基础 5，独立调灯保持 60。',
            }, ensure_ascii=False))


def main(argv=None):
    parser = argparse.ArgumentParser(description='河湾社区剧场灯光练习台')
    commands = parser.add_subparsers(dest='command', required=True)
    bootstrap = commands.add_parser('init', help='安装缺失的示例标定和草稿')
    bootstrap.add_argument('--db', default='classroom.sqlite3', type=Path)
    web = commands.add_parser('serve', help='运行本地练习台网页')
    web.add_argument('--db', default='classroom.sqlite3', type=Path)
    web.add_argument('--host', default='127.0.0.1')
    web.add_argument('--port', default=8080, type=int)
    commands.add_parser('demo', help='演示冻结、实办及重开复盘')
    args = parser.parse_args(argv)
    if args.command == 'init':
        initialize_example(args.db)
        print(f'示例已就绪：{args.db}')
    elif args.command == 'serve':
        serve(args.db, args.host, args.port)
    else:
        _demo()
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
