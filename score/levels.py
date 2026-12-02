from dataclasses import dataclass
from fractions import Fraction

from patch.calibration import decode_level, encode_level


@dataclass(frozen=True)
class Fade:
    start_beat: int
    duration: int
    start_level: Fraction
    target: Fraction


@dataclass(frozen=True)
class LampSample:
    channel: str
    level: Fraction
    action_id: str | None
    controller: str = 'score'
    gear: int | None = None

    def to_data(self):
        data = [self.channel, encode_level(self.level), self.action_id]
        if self.controller != 'score':
            data.append([self.controller, self.gear])
        return data

    @classmethod
    def from_data(cls, data):
        channel, level, action_id = data[0], data[1], data[2]
        if len(data) >= 4 and data[3] is not None:
            controller, gear = data[3]
        else:
            controller, gear = 'score', None
        return cls(channel, decode_level(level), action_id, controller, gear)


@dataclass
class _LampState:
    level: Fraction
    action_id: str | None = None
    fade: Fade | None = None


def sample_fade(fade, beat):
    elapsed = min(fade.duration, max(0, beat - fade.start_beat))
    return fade.start_level + (fade.target - fade.start_level) * Fraction(elapsed, fade.duration)


def last_score_beat(actions):
    latest = {}
    for action in actions:
        current = latest.get(action.channel)
        if current is None or action.beat > current.beat:
            latest[action.channel] = action
    return max((
        action.beat + (action.duration if action.kind == 'fade' else 0)
        for action in latest.values()
    ), default=None)


def _process_lamp(state, beat, action, base):
    if state.fade is not None:
        state.level = sample_fade(state.fade, beat)
        if beat >= state.fade.start_beat + state.fade.duration:
            state.fade = None
    if action is None:
        return
    state.action_id = action.action_id
    if action.kind == 'fade':
        state.fade = Fade(beat, action.duration, state.level, action.target)
    else:
        state.fade = None
        state.level = base if action.kind == 'release' else action.target


def evaluate_score(base, actions):
    end = last_score_beat(actions)
    if end is None:
        return ()
    action_at = {(action.beat, action.channel): action for action in actions}
    states = {channel: _LampState(base[channel]) for channel in sorted(base)}
    rows = []
    for beat in range(end + 1):
        samples = []
        for channel, state in states.items():
            _process_lamp(state, beat, action_at.get((beat, channel)), base[channel])
            samples.append(LampSample(channel, state.level, state.action_id))
        rows.append(tuple(samples))
    return tuple(rows)
