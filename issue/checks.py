from desk.store import Conflict
from patch.channels import get_desk_map
from score.drafts import get_current_proof


def check_publishable(connection, draft_id, seen):
    draft = get_current_proof(connection, draft_id)
    if draft is None or seen != draft.seen:
        raise Conflict('所见校样已失效，请打开当前草稿重新核认')
    desk = draft.proof.desk
    current_desk = get_desk_map(connection, desk.desk_id)
    if current_desk is None or current_desk.version != desk.version:
        raise Conflict('台面标定已变化，请按现行标定重新校样')
    if not draft.proof.beats:
        raise Conflict('空谱不能发行')
    return draft
