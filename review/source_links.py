from dataclasses import dataclass

from score.actions import Action


@dataclass(frozen=True)
class SourceLink:
    release_id: int
    channel: str
    action: Action

    @property
    def href(self):
        return f'/release?release={self.release_id}#{self.action.anchor}'


def resolve_action_source(release_id, frozen_actions, sample):
    if sample is None or sample.action_id is None:
        return None
    action = frozen_actions[sample.action_id]
    if action.channel != sample.channel:
        raise ValueError('实办动作出处与灯道不一致')
    return SourceLink(release_id, sample.channel, action)
