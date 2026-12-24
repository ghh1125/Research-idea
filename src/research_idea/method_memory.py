"""Persist the user's endpoint separately from fallible design summaries."""
from __future__ import annotations

from .agent_models import for_stage, method_model_info
from .idea_archive import confirm_idea, method_key
from .store import now


def current_concept(store):
    versions = store.get('method_concepts', {}).get(method_key(store), [])
    return versions[-1] if versions else None


def concept_markdown(concept):
    info = concept['definition']
    return '\n\n'.join([
        f"### 研究目标和信息边界 · 第 {concept['version']} 版",
        '**原始目标**  ' + info['goal_quote'], '**概念**  ' + info['definition'],
        '**要得到什么**  ' + info['deliverable'], '**什么时候需要**  ' + info['at_use'],
        '**手里有什么**  ' + info['visible'], '**还不知道什么**  ' + info['unknown'],
        '**中间过程起什么作用**  ' + info['role'], '**为什么值得多做这一步**  ' + info['added_value'],
        '**工作假设**  ' + info['assumption'],
    ])


def clarify_concept(controller):
    """Establish the internal concept once, without a separate user action."""
    store = controller.store
    if prior := current_concept(store):
        return prior
    snapshot, _ = confirm_idea(store, controller.config)
    key = snapshot['key']
    versions = store.get('method_concepts', {})
    anchor = snapshot['anchor']
    payload = {'anchor': anchor}

    def verify(value):
        if not all(isinstance(v, str) and v.strip() for v in value.values()):
            raise ValueError('Explain the goal and each part of the concept concisely')
        if value['goal_quote'] not in anchor['research_claim']:
            raise ValueError('Copy a short goal_quote verbatim from anchor.research_claim')

    definition = controller.task('method_concept', payload, verify, publish=False)
    if method_key(store) != key:
        raise ValueError('研究主张已变更，请对新版主张重新澄清。')
    version = 1
    note = {'key': key, 'version': version, 'idea_version': snapshot['version'],
            'definition': definition, 'correction': '', 'time': now(),
            'model': method_model_info(for_stage(controller.config, 'method_concept'))}
    store.set('method_concepts', {**versions, key: [note]})
    store.event('method_concept', {'key': key, 'version': version})
    return note


def update_definition(original, updates, feedback):
    """Only apply a field explicitly grounded in a current user correction."""
    from .method_protocol import CONCEPT_FIELDS
    fields = set()
    revised = dict(original)
    for item in updates:
        field, value, quote = item['field'], item['value'], item['quote']
        if field not in CONCEPT_FIELDS or field in fields or not value.strip():
            raise ValueError('Change each concept field at most once, preserving the verbatim goal')
        if not quote.strip() or quote not in feedback:
            raise ValueError('A concept correction must cite the exact wording of current feedback')
        fields.add(field)
        revised[field] = value
    return revised


def active_version(store, row):
    if not row or not row.get('key') or row['key'] != method_key(store):
        return False
    return row.get('concept_version', 0) == (current_concept(store) or {}).get('version', 0)


def updated_commitments(previous, additions, withdrawals, feedback, turn):
    """An omission never revokes a standing request. Keep the exact wording."""
    active = list(previous)
    for change in withdrawals:
        old = {k: change[k] for k in ('source', 'requirement')}
        quote = change['correction']
        if old not in active or not quote.strip() or quote not in feedback:
            raise ValueError('Withdraw only an existing requirement with an exact quote from this correction')
        active.remove(old)
    for change in additions:
        if change in active:
            continue
        quote = change['requirement']
        if change['source'] != turn or not quote.strip() or quote not in feedback:
            raise ValueError('New requirements must quote this user message and cite feedback_id')
        active.append(change)
    return active


def earlier_decisions(rows, feedback, limit=4):
    """Keep the latest decision and retrieve older design decisions by topic.

    This is a bounded index of the record, not the storage for standing constraints.
    Exact messages, claims and decisions remain in the versioned project.
    """
    import re

    def terms(text):
        lower = text.casefold()
        words = set(re.findall(r'[a-z0-9_]{3,}', lower))
        for block in re.findall(r'[\u3400-\u9fff]+', lower):
            words.update(block[i:i+2] for i in range(len(block)-1))
        return words

    if not rows:
        return []
    query = terms(feedback)
    choices = []
    for row in reversed(rows):
        notes = [f['question'] for f in row['findings']]
        if choice := (row.get('comparison') or {}).get('resolution'):
            notes.append(choice)
        match = terms(' '.join([row['feedback'], *notes, row['design']['changes']]))
        score = len(match & query)
        choices.append((score, {'source': row['feedback_id'], 'question': row['feedback'][:350],
                                 'challenges': [v[:180] for v in notes],
                                 'change': row['design']['changes'][:450]}))
    best = sorted((x for x in choices[1:] if x[0]), key=lambda v: -v[0])
    return [choices[0][1], *(r for _, r in best[:limit - 1])]
