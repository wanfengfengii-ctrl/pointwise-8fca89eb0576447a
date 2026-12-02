import sqlite3
from contextlib import contextmanager


class Problem(Exception):
    status = 500


class BadInput(Problem):
    status = 400


class NotFound(Problem):
    status = 404


class Conflict(Problem):
    status = 409


def connect(path):
    connection = sqlite3.connect(path, isolation_level=None, timeout=10)
    connection.row_factory = sqlite3.Row
    connection.execute('PRAGMA foreign_keys = ON')
    return connection


@contextmanager
def transaction(connection, *, write=False):
    connection.execute('BEGIN IMMEDIATE' if write else 'BEGIN')
    try:
        yield connection
        connection.commit()
    except BaseException:
        connection.rollback()
        raise


def name(value, label):
    if not isinstance(value, str) or not value.strip():
        raise BadInput(f'{label}不能为空')
    try:
        value.encode('utf-8')
    except UnicodeEncodeError as error:
        raise BadInput(f'{label}包含无效字符') from error
    if any(ord(character) < 32 for character in value):
        raise BadInput(f'{label}包含控制字符')
    return value.strip()
