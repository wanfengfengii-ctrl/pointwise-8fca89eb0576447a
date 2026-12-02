from dataclasses import dataclass

from desk.receipts import BeatReceipt, record_beat
from desk.runs import PracticeRun, advance_run_cursor, get_run
from desk.store import BadInput, Conflict
from issue.releases import get_release


@dataclass(frozen=True)
class PerformResult:
    run: PracticeRun
    receipt: BeatReceipt


def perform_beat(connection, run_id, expected_beat):
    if type(expected_beat) is not int or expected_beat < 0:
        raise BadInput('所见拍须为非负整数')
    run = get_run(connection, run_id)
    if run.complete:
        raise Conflict('整谱已办理完成')
    if expected_beat != run.next_beat:
        raise Conflict(f'所见拍已失效，当前待办拍为 {run.next_beat}')
    sheet = get_release(connection, run.release_id)
    receipt = BeatReceipt(run.run_id, expected_beat, sheet.beat(expected_beat))
    record_beat(connection, receipt)
    advanced = advance_run_cursor(connection, run, len(sheet.proof.beats) - 1)
    return PerformResult(advanced, receipt)
