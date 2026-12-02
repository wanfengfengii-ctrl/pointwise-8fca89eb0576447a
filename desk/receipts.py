import json
from dataclasses import dataclass

from score.levels import LampSample


@dataclass(frozen=True)
class BeatReceipt:
    run_id: int
    beat: int
    samples: tuple[LampSample, ...]


def init_receipt_schema(connection):
    connection.execute('''
        CREATE TABLE IF NOT EXISTS receipts (
            run_id INTEGER NOT NULL REFERENCES practice_runs(run_id),
            beat INTEGER NOT NULL CHECK (beat >= 0),
            samples TEXT NOT NULL,
            PRIMARY KEY (run_id, beat)
        )
    ''')


def record_beat(connection, receipt):
    payload = json.dumps([sample.to_data() for sample in receipt.samples], ensure_ascii=False)
    connection.execute(
        'INSERT INTO receipts (run_id, beat, samples) VALUES (?, ?, ?)',
        (receipt.run_id, receipt.beat, payload),
    )


def _decode(run_id, row):
    return BeatReceipt(run_id, row['beat'], tuple(
        LampSample.from_data(sample) for sample in json.loads(row['samples'])
    ))


def list_receipts(connection, run_id):
    rows = connection.execute(
        'SELECT beat, samples FROM receipts WHERE run_id = ? ORDER BY beat', (run_id,),
    )
    return tuple(_decode(run_id, row) for row in rows)


def latest_receipt(connection, run_id):
    row = connection.execute(
        'SELECT beat, samples FROM receipts WHERE run_id = ? ORDER BY beat DESC LIMIT 1', (run_id,),
    ).fetchone()
    return _decode(run_id, row) if row else None
