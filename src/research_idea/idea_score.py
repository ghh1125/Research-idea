"""A separate, advisory read of the exact research claim a person receives."""
from __future__ import annotations

from copy import deepcopy

from .store import digest, now
from .agent_models import for_stage, model_info, model_key
from .judgments import assessment_lines, check_assessment


DIMENSIONS = {
    'importance': '问题价值',
    'novelty': '实质新意',
    'reasoning': '动机与逻辑',
    'tractability': '可研究性',
}
LEARNING = {
    'if_supported': '如果猜想成立',
    'if_refuted': '如果猜想被推翻',
    'decisive_signal': '什么能分清两种解释',
    'inconclusive': '什么情况还分不清',
}


def learning_lines(result):
    """Show the two possible gains separately from an inconclusive observation."""
    learning = result.get('learning') or {}
    return [f'**{label}**  {learning[k]}' for k, label in LEARNING.items() if learning.get(k)]


def _version(store):
    provenance = store.get('question_brief_provenance') or {}
    return digest([provenance.get('key'), store.get('research_brief')])


def current_score(store, config=None):
    """Never display a score on a different brief or a reopened discussion."""
    if store.get('status') != 'completed' or not store.get('research_brief'):
        return None
    record = store.get('idea_score') or {}
    if config is not None:
        from .prompts import stage_version
        if record.get('rubric_version') != stage_version('score_idea'):
            return None
        if record.get('model_key') and record['model_key'] != model_key(for_stage(config, 'score_idea')):
            return None
        if not record.get('model_key') and config.get('agent_models', {}).get('score'):
            return None
    if record.get('brief_version') == _version(store):
        return record.get('result')
    return None


def delivery_for_discussion(store, checkpoint):
    """The first reply about an existing brief needs the text the reader saw.

    Once the problem is edited, use the current discussion instead. Keep the
    review separate from user intent, remembered preferences and future grades.
    """
    provenance = store.get('question_brief_provenance') or {}
    brief = store.get('research_brief')
    revision = checkpoint.get('confirmed_revision')
    if (not brief or checkpoint.get('kind') != 'problem' or revision is None
            or revision != checkpoint.get('revision') or revision != provenance.get('confirmed_revision')):
        return {}
    delivery = {'title': brief.get('title'), 'research_claim': brief.get('research_claim'),
                'why_tractable': brief.get('why_tractable')}
    from .presentation import idea_card
    delivery['idea_card'] = idea_card(brief)
    if brief.get('assessment'):
        delivery['assessment'] = brief['assessment']
    record = store.get('idea_score') or {}
    if record.get('brief_version') == _version(store):
        delivery['advisory_review'] = record['result']
    return {'previous_delivery': delivery}


def assessment_input(brief, context):
    """Omit the selection pitch, reviews, revision trail and any previous mark."""
    selected = {k: brief[k] for k in (
        'title', 'background', 'existing_methods', 'problem', 'motivation', 'research_claim',
        'why_tractable', 'closest_work_ids', 'evidence_ids') if k in brief}
    if brief.get('idea_card'):
        # The first thing a reader sees can lose an important qualification
        # when condensed. Include it, without leaking the author's assessment.
        from .presentation import idea_card
        selected['idea_card'] = idea_card(brief)
    material = {k: context[k] for k in (
        'topic', 'constraints', 'user_notes', 'research_intent', 'papers', 'evidence',
        'literature_landscape', 'source_understandings', 'other_passages_by_paper') if k in context}
    if 'reasoning_notes' in context:
        material['reasoning_notes'] = [n for n in context['reasoning_notes']
                                       if n.get('kind') == 'user_objection']
    return {**material, 'idea': selected}


def score_claim(controller, payload):
    from .model_jobs import inline
    return inline(score_steps(controller, payload))


def score_steps(controller, payload):
    """Apply the same rubric to one argument without writing the project's final grade."""
    from .controller import check_references
    from .problem_discovery import source_basis

    papers = {p['id']: p for p in payload['papers']}
    evidence = {e['id']: e for e in payload['evidence']}
    notes = {n['paper_id']: n['basis']
             for n in payload.get('literature_landscape', {}).get('paper_notes', [])}

    def check(value):
        check_references(value, evidence, papers)
        check_assessment(value['assessment'])
        if any(not value['learning'][key].strip() for key in LEARNING):
            raise ValueError('Explain what both outcomes teach, the distinguishing signal and an inconclusive case')
        if any(not value[k]['reason'].strip() for k in DIMENSIONS) or any(
                not value[k].strip() for k in ('rationale', 'objection', 'improvement')):
            raise ValueError('Explain the mark, each dimension, the main objection and a specific improvement')
        for ref in value['comparisons']:
            source_basis(ref, papers, evidence, notes)

    result = deepcopy((yield from controller.task_steps('score_idea', payload, check, publish=False)))
    result['overall'] = int(result['overall'])
    for key in DIMENSIONS:
        result[key]['score'] = int(result[key]['score'])
    for ref in result['comparisons']:
        ref['basis'] = source_basis(ref, papers, evidence, notes)
        if ref['basis'] == 'lead':
            ref['overlap'] = ref['difference'] = ''
    return result


def assess_idea(controller, context=None):
    """Score a completed argument once, never change the selection or the brief."""
    from .prompts import stage_version
    store = controller.store
    brief = store.get('research_brief')
    if not brief or store.get('status') != 'completed':
        raise ValueError('请先完成研究主张，再给这版 Idea 评分。')
    existing = current_score(store, controller.config)
    if existing:
        return existing
    payload = assessment_input(brief, context if context is not None else controller.ideation_context())
    controller.progress('[analysis] 独立评分 · 回到原问题和论文，审阅这版研究主张')
    result = score_claim(controller, payload)
    cfg = for_stage(controller.config, 'score_idea')
    if current_score(store):
        store.event('idea_score_archived', store.get('idea_score'))
    store.set('idea_score', {'brief_version': _version(store), 'created_at': now(),
                             'rubric_version': stage_version('score_idea'),
                             'model_key': model_key(cfg), 'model_choice': model_info(cfg),
                             'model': cfg.get('model'), 'result': result})
    return result


def score_after_writing(controller, context):
    """An optional review must not turn a finished research claim into a failed run."""
    from .controller import BackendError, BudgetExhausted
    try:
        return assess_idea(controller, context)
    except (BackendError, BudgetExhausted, OSError, ValueError) as exc:
        category = '预算已用完' if isinstance(exc, BudgetExhausted) else '评分未完成'
        controller.store.event('idea_score_deferred', {'reason': type(exc).__name__})
        controller.progress(f'[gap] {category}，研究主张已保留。可用 /score run 单独补评。')
        return None


def score_markdown(result, citations, *, short=False, model=''):
    lines = [f"**Idea 评分 · {result['overall']}/10**", result['rationale']]
    if model:
        lines.insert(1, f'评分模型 · {model}')
    if not short:
        lines.extend(learning_lines(result))
        lines.extend(assessment_lines(result.get('assessment'), citations))
        for key, label in DIMENSIONS.items():
            part = result[key]
            lines.append(f"**{label} · {part['score']}/10**  {part['reason']}")
        kinds = {'full_text': '正文', 'abstract': '摘要', 'notes': '笔记', 'lead': '检索线索'}
        for ref in result['comparisons']:
            lines.append(f"**最接近的工作 · {kinds[ref['basis']]}**  " + citations.paper(ref['paper_id']))
            if ref['overlap']:
                lines.append('**已有进展**  ' + ref['overlap'])
            if ref['difference']:
                lines.append('**具体差别**  ' + ref['difference'])
            if ref['evidence_ids']:
                lines.append('**原文位置**  ' + '、'.join(dict.fromkeys(
                    citations.location(citations.evidence[eid]) for eid in ref['evidence_ids']
                    if eid in citations.evidence)))
        lines.append('**最强异议**  ' + result['objection'])
    lines.append('**最值得改的一点**  ' + result['improvement'])
    return citations.text('\n\n'.join(lines), compact=True)
