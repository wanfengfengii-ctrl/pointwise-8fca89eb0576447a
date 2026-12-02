import json
import sqlite3
import threading
import unittest
from contextlib import closing
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import urlencode
from xml.etree import ElementTree

from desk.application import initialize_example, make_handler


def action(action_id, beat, channel, kind, **parameters):
    return {'id': action_id, 'beat': beat, 'channel': channel, 'kind': kind, **parameters}


def cells(element):
    return tuple(''.join(cell.itertext()) for cell in element.findall('td'))


class BrowserCase(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory(prefix='river-light-test-')
        self.addCleanup(directory.cleanup)
        self.database = Path(directory.name) / 'test.sqlite3'
        initialize_example(self.database)
        self.server = None
        self.addCleanup(self.stop_server)
        self.start_server()

    def start_server(self):
        self.server = ThreadingHTTPServer(('127.0.0.1', 0), make_handler(self.database))
        self.thread = threading.Thread(target=self.server.serve_forever, kwargs={'poll_interval': 0.025})
        self.thread.start()

    def stop_server(self):
        if self.server is not None:
            self.server.shutdown()
            self.server.server_close()
            self.thread.join(timeout=5)
            self.assertFalse(self.thread.is_alive())
            self.server = None

    def request(self, path, fields=None, **query):
        if query:
            path += '?' + urlencode(query)
        with closing(HTTPConnection('127.0.0.1', self.server.server_port, timeout=12)) as connection:
            if fields is None:
                connection.request('GET', path)
            else:
                connection.request('POST', path, urlencode(fields), {
                    'Content-Type': 'application/x-www-form-urlencoded',
                })
            response = connection.getresponse()
            body = response.read()
        self.assertEqual(response.getheader('Content-Type'), 'text/html; charset=utf-8')
        return response.status, ElementTree.fromstring(body)

    def get(self, path, **query):
        status, document = self.request(path, **query)
        self.assertEqual(status, 200)
        return document

    def element(self, document, element_id):
        element = document.find(f'.//*[@id="{element_id}"]')
        self.assertIsNotNone(element, element_id)
        return element

    def form_fields(self, document, form_id):
        form = self.element(document, form_id)
        fields = {item.attrib['name']: item.attrib.get('value', '') for item in form.findall('.//input')}
        fields.update({item.attrib['name']: item.text or '' for item in form.findall('.//textarea')})
        return form.attrib['action'], fields

    def submit_form(self, document, form_id, **changes):
        path, fields = self.form_fields(document, form_id)
        fields.update(changes)
        return self.request(path, fields)

    def preview(self):
        return self.get('/preview', draft='evening')

    def edit(self, actions, *, base=None, document=None):
        if document is None:
            document = self.preview()
        changes = {'actions': json.dumps(actions, ensure_ascii=False)}
        if base is not None:
            changes['base'] = json.dumps(base, ensure_ascii=False)
        return self.submit_form(document, 'preview-form', **changes)

    def proof(self, document):
        return self.element(document, 'proof-state').attrib

    def publish(self, document=None):
        if document is None:
            document = self.preview()
        status, release = self.submit_form(document, 'publish-form')
        self.assertEqual(status, 200)
        return int(self.element(release, 'release-state').attrib['data-release']), release

    def load(self, release, desk='annex'):
        return self.submit_form(self.get('/load', desk=desk, release=release), 'load-form')

    def new_run(self):
        release, _ = self.publish()
        status, document = self.load(release)
        self.assertEqual(status, 200)
        return release, self.run_state(document)['data-run'], document

    def run_state(self, document):
        return self.element(document, 'run-state').attrib

    def tune(self, channel, level, desk='annex'):
        return self.submit_form(self.get('/base', desk=desk), 'base-form', channel=channel, level=level)

    def samples(self, document, beat, channel):
        element = self.beat_row(document, beat, channel)
        return cells(element)[2:]

    def beat_row(self, document, beat, channel):
        row = document.find(f'.//tr[@data-beat="{beat}"][@data-channel="{channel}"]')
        self.assertIsNotNone(row, (beat, channel))
        return row

    def base_values(self, document):
        state = self.element(document, 'base-state')
        return dict(cells(row) for row in state.findall('.//tr[@data-channel]'))

    def sql(self, statement, params=()):
        with closing(sqlite3.connect(self.database)) as connection:
            return connection.execute(statement, params).fetchall()
