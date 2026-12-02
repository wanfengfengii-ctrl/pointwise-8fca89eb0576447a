import json
from dataclasses import dataclass
from fractions import Fraction
from types import MappingProxyType
from typing import Mapping

from desk.store import BadInput
from patch.calibration import decode_level, encode_level, parse_level
from patch.channels import DeskMap
from score.actions import Action, validate_actions
from score.levels import LampSample, evaluate_score


@dataclass(frozen=True)
class Proof:
    desk: DeskMap
    base: Mapping[str, Fraction]
    actions: tuple[Action, ...]
    beats: tuple[tuple[LampSample, ...], ...]

    def to_data(self):
        return {
            'desk': self.desk.to_data(),
            'base': {channel: encode_level(level) for channel, level in self.base.items()},
            'actions': [action.to_data() for action in self.actions],
            'beats': [[sample.to_data() for sample in beat] for beat in self.beats],
        }

    @classmethod
    def from_data(cls, data):
        return cls(
            DeskMap.from_data(data['desk']),
            MappingProxyType({channel: decode_level(level) for channel, level in data['base'].items()}),
            tuple(Action.from_data(action) for action in data['actions']),
            tuple(tuple(LampSample.from_data(sample) for sample in row) for row in data['beats']),
        )


def build_proof(desk, raw_base, raw_actions):
    if not isinstance(raw_base, dict) or raw_base.keys() != desk.by_code.keys():
        raise BadInput('固定基础须为覆盖台面全部灯道的 JSON 对象')
    base = {}
    for channel in desk.channels:
        level = parse_level(raw_base[channel.code])
        if not channel.calibration.contains(level):
            raise BadInput(f'灯道 {channel.code} 的固定基础超出标定')
        base[channel.code] = level
    actions = validate_actions(desk, raw_actions)
    return Proof(desk, MappingProxyType(base), actions, evaluate_score(base, actions))


def encode_proof(proof):
    return json.dumps(proof.to_data(), ensure_ascii=False, separators=(',', ':'))


def decode_proof(value):
    return Proof.from_data(json.loads(value))
