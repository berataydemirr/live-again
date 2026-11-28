"""Memory tree, branch lineage resolution, pending-choice gating, and selection validation."""

from __future__ import annotations

from app.privacy.text import redact
from app.schemas.models import (
    GenImage,
    Memory,
    MemoryTreeResponse,
    MomentTree,
    Person,
    TreeNode,
)

MAX_LINEAGE_CHARS = 400


def get_lineage(m: Memory, image_id: str) -> list[GenImage]:
    """Return the ordered ancestor chain `root -> ... -> image_id` for a node."""
    by_id = {img.id: img for img in m.images}
    if image_id not in by_id:
        return []
    chain: list[GenImage] = []
    visited: set[str] = set()
    cur: GenImage | None = by_id[image_id]
    while cur is not None and cur.id not in visited:
        visited.add(cur.id)
        chain.append(cur)
        cur = by_id.get(cur.parent_id) if cur.parent_id else None
    chain.reverse()
    return chain


def branch_context(m: Memory, image_id: str, person: Person | None) -> str:
    """Summarize KVKK-redacted branch labels and edits along the ancestor path."""
    lineage = get_lineage(m, image_id)
    steps: list[str] = []
    for node in lineage:
        if node.kind == "draft" and not node.branch_label and not node.feedback:
            continue
        label = redact(node.branch_label, person).text.strip() if node.branch_label else ""
        fb = redact(node.feedback, person).text.strip() if node.feedback else ""
        if label and fb:
            steps.append(f"{label} ({fb})")
        elif label:
            steps.append(label)
        elif fb:
            steps.append(fb)
    if not steps:
        return ""
    joined = " -> ".join(steps)
    return joined[:MAX_LINEAGE_CHARS]


def pending_choices_for_moment(m: Memory, moment: int) -> tuple[str, list[str]]:
    """Return `(round_id, sibling_ids)` if the latest multi-branch round still awaits selection."""
    imgs = [i for i in m.images if i.moment == moment]
    latest_round_id = next(
        (i.round_id for i in reversed(imgs) if i.kind == "refine" and i.round_id),
        "",
    )
    if not latest_round_id:
        return "", []
    siblings = [i for i in imgs if i.kind == "refine" and i.round_id == latest_round_id]
    if len(siblings) < 2:
        return "", []
    sibling_ids = {s.id for s in siblings}
    selected_id = m.selected.get(moment)
    if selected_id in sibling_ids:
        return "", []
    # If the user already refined from any sibling, that round is no longer pending.
    if any(i.parent_id in sibling_ids for i in imgs):
        return "", []
    return latest_round_id, [s.id for s in siblings]


def resolve_target_image(m: Memory, image_id: str | None, moment: int = 0) -> GenImage:
    """Resolve the target image node for refinement, defaulting to the selected branch."""
    if image_id is not None:
        src = next((i for i in m.images if i.id == image_id), None)
        if src is None:
            raise ValueError("Görsel bulunamadı")
        return src

    _, pending_ids = pending_choices_for_moment(m, moment)
    if pending_ids:
        raise ValueError("Önce bekleyen alternatif dallardan birini seçin.")

    moment_imgs = [i for i in m.images if i.moment == moment]
    selected_id = m.selected.get(moment)
    if selected_id:
        selected = next((i for i in moment_imgs if i.id == selected_id), None)
        if selected is not None:
            return selected

    if moment_imgs:
        return moment_imgs[-1]
    raise ValueError("Önce bu an için bir görsel üretin veya seçin.")


def validate_selection(m: Memory, moment: int, image_id: str) -> GenImage:
    """Verify `image_id` exists in `m.images` and belongs to `moment`."""
    img = next((i for i in m.images if i.id == image_id), None)
    if img is None:
        raise KeyError(image_id)
    if img.moment != moment:
        raise ValueError("Görsel seçilen ana ait değil.")
    return img


def build_moment_tree(m: Memory, moment: int) -> MomentTree:
    """Build the nested tree, active ancestor path, and pending choices for one moment."""
    imgs = [i for i in m.images if i.moment == moment]
    id_set = {i.id for i in imgs}
    raw_selected = m.selected.get(moment)
    selected_id = raw_selected if raw_selected and raw_selected in id_set else None

    active_path = get_lineage(m, selected_id) if selected_id else []
    active_ids = {n.id for n in active_path}
    pending_round_id, pending_choice_ids = pending_choices_for_moment(m, moment)

    children_by_parent: dict[str | None, list[GenImage]] = {}
    for img in imgs:
        p_key = img.parent_id if img.parent_id and img.parent_id in id_set else None
        children_by_parent.setdefault(p_key, []).append(img)

    visited: set[str] = set()

    def _node(img: GenImage) -> TreeNode:
        if img.id in visited:
            return TreeNode(
                image=img,
                is_selected=(img.id == selected_id),
                on_active_path=(img.id in active_ids),
                children=[],
            )
        visited.add(img.id)
        return TreeNode(
            image=img,
            is_selected=(img.id == selected_id),
            on_active_path=(img.id in active_ids),
            children=[_node(c) for c in children_by_parent.get(img.id, [])],
        )

    roots = [_node(root_img) for root_img in children_by_parent.get(None, [])]
    # Promote any orphaned cyclic nodes so roots never drops nodes counted in node_count.
    for img in imgs:
        if img.id not in visited:
            roots.append(_node(img))
    return MomentTree(
        moment=moment,
        selected_id=selected_id,
        active_path_ids=[n.id for n in active_path],
        active_path=active_path,
        pending_round_id=pending_round_id,
        pending_choice_ids=pending_choice_ids,
        roots=roots,
        node_count=len(imgs),
    )


def build_memory_tree(m: Memory, moment: int | None = None) -> MemoryTreeResponse:
    """Build the memory tree response for a single moment or all moments in `m`."""
    if moment is not None:
        return MemoryTreeResponse(memory_id=m.id, moments=[build_moment_tree(m, moment)])
    moments = sorted({i.moment for i in m.images} | set(m.selected.keys()))
    return MemoryTreeResponse(
        memory_id=m.id,
        moments=[build_moment_tree(m, idx) for idx in moments],
    )
