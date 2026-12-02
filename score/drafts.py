import hashlib
import json
from dataclasses import dataclass

from desk.store import BadInput, Conflict, name
from patch.channels import get_desk_map
from score.proof import Proof, build_proof, decode_proof, encode_proof


@dataclass(frozen=True)
class Draft:
    draft_id: str
    revision: int
    proof: Proof

    @property
    def seen(self):
        desk = self.proof.desk
        identity = json.dumps([self.draft_id, self.revision, desk.desk_id, desk.version])
        return hashlib.sha256(identity.encode('utf-8')).hexdigest()


def init_draft_schema(connection):
    connection.execute('''
        CREATE TABLE IF NOT EXISTS drafts (
            draft_id TEXT PRIMARY KEY,
            revision INTEGER NOT NULL CHECK (revision > 0),
            proof TEXT NOT NULL
        )
    ''')


def get_current_proof(connection, draft_id):
    saved = connection.execute(
        'SELECT revision, proof FROM drafts WHERE draft_id = ?', (draft_id,),
    ).fetchone()
    if saved is None:
        return None
    return Draft(draft_id, saved['revision'], decode_proof(saved['proof']))


def save_preview(connection, draft_id, expected_revision, desk_id, raw_base, raw_actions):
    draft_id = name(draft_id, '草稿号')
    desk_id = name(desk_id, '台面号')
    if type(expected_revision) is not int or expected_revision < 0:
        raise BadInput('所见修订须为非负整数')
    current = get_current_proof(connection, draft_id)
    revision = current.revision if current else 0
    if expected_revision != revision:
        raise Conflict(f'所见修订已过期，当前为 {revision}')
    desk = get_desk_map(connection, desk_id)
    if desk is None:
        raise BadInput(f'台面 {desk_id} 尚未标定')
    proof = build_proof(desk, raw_base, raw_actions)
    saved = Draft(draft_id, revision + 1, proof)
    connection.execute('''
        INSERT INTO drafts (draft_id, revision, proof) VALUES (?, ?, ?)
        ON CONFLICT(draft_id) DO UPDATE SET revision = excluded.revision, proof = excluded.proof
    ''', (saved.draft_id, saved.revision, encode_proof(saved.proof)))
    return saved


def insert_example_draft(connection, data):
    if not isinstance(data, dict):
        raise BadInput('示例整谱须为 JSON 对象')
    draft_id = name(data.get('draft'), '示例草稿号')
    current = get_current_proof(connection, draft_id)
    if current is not None:
        return current
    return save_preview(
        connection, draft_id, 0, data.get('desk'), data.get('base'), data.get('actions'),
    )
