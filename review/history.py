from dataclasses import dataclass

from desk.receipts import list_receipts
from desk.runs import PracticeRun, get_run
from issue.releases import get_release
from issue.score_sheet import ScoreSheet
from review.coverage import ReviewRow, build_review_rows
from review.source_links import SourceLink, resolve_action_source


@dataclass(frozen=True)
class RunHistory:
    run: PracticeRun
    sheet: ScoreSheet
    rows: tuple[ReviewRow, ...]
    sources: tuple[tuple[SourceLink | None, SourceLink | None], ...]
    completed_beats: int


def get_history(connection, run_id):
    run = get_run(connection, run_id)
    sheet = get_release(connection, run.release_id)
    receipts = list_receipts(connection, run_id)
    rows = build_review_rows(sheet, receipts)
    actions = {action.action_id: action for action in sheet.proof.actions}
    sources = tuple((
        resolve_action_source(run.release_id, actions, row.planned),
        resolve_action_source(run.release_id, actions, row.actual),
    ) for row in rows)
    return RunHistory(run, sheet, rows, sources, len(receipts))
