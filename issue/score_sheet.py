import json
from dataclasses import dataclass

from score.proof import Proof


@dataclass(frozen=True)
class ScoreSheet:
    draft_id: str
    revision: int
    proof: Proof

    def beat(self, beat):
        if not 0 <= beat < len(self.proof.beats):
            raise IndexError(f'发行谱没有拍 {beat}')
        return self.proof.beats[beat]


def freeze_score_sheet(draft):
    return ScoreSheet(draft.draft_id, draft.revision, draft.proof)


def encode_score_sheet(sheet):
    return json.dumps({
        'draft': sheet.draft_id,
        'revision': sheet.revision,
        'proof': sheet.proof.to_data(),
    }, ensure_ascii=False, separators=(',', ':'))


def decode_score_sheet(value):
    data = json.loads(value)
    return ScoreSheet(data['draft'], data['revision'], Proof.from_data(data['proof']))
