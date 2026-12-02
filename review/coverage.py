from dataclasses import dataclass
from fractions import Fraction

from score.levels import LampSample


@dataclass(frozen=True)
class ReviewRow:
    beat: int
    planned: LampSample
    actual: LampSample | None

    @property
    def status(self):
        return 'done' if self.actual is not None else 'owed'

    @property
    def difference(self) -> Fraction | None:
        if self.actual is None:
            return None
        return self.actual.level - self.planned.level


def build_review_rows(sheet, receipts):
    actual_by_beat = {
        receipt.beat: {sample.channel: sample for sample in receipt.samples}
        for receipt in receipts
    }
    rows = []
    for beat, samples in enumerate(sheet.proof.beats):
        actual = actual_by_beat.get(beat, {})
        for planned in samples:
            rows.append(ReviewRow(beat, planned, actual.get(planned.channel)))
    return tuple(rows)
