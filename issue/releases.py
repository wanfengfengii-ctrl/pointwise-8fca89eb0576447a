from desk.store import NotFound, name
from issue.checks import check_publishable
from issue.score_sheet import decode_score_sheet, encode_score_sheet, freeze_score_sheet


def init_release_schema(connection):
    connection.execute('''
        CREATE TABLE IF NOT EXISTS releases (
            release_id INTEGER PRIMARY KEY,
            sheet TEXT NOT NULL
        )
    ''')


def publish_release(connection, draft_id, seen):
    draft = check_publishable(connection, name(draft_id, '草稿号'), name(seen, '所见校样号'))
    sheet = freeze_score_sheet(draft)
    cursor = connection.execute('INSERT INTO releases (sheet) VALUES (?)', (encode_score_sheet(sheet),))
    return cursor.lastrowid


def get_release(connection, release_id):
    saved = connection.execute('SELECT sheet FROM releases WHERE release_id = ?', (release_id,)).fetchone()
    if saved is None:
        raise NotFound(f'找不到发行 {release_id}')
    return decode_score_sheet(saved['sheet'])
