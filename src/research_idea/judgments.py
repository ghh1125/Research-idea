"""Explain a decision without treating a model's assurance as evidence or a grade."""
from __future__ import annotations


CONFIDENCE = {'high': '较有把握', 'medium': '有一定把握', 'low': '初步猜想'}
IMPACT = {'pivotal': '影响选题', 'supporting': '补充理解'}
SOURCE_SCOPE = {'lead': '检索线索', 'abstract': '摘要', 'notes': '笔记', 'full_text': '正文'}


def check_assessment(item):
    """Check for an explanation, never require a strong verdict or a citation quota."""
    if any(not item[key].strip() for key in ('judgment', 'basis', 'assumption', 'revisit_if')):
        raise ValueError('Explain the judgment, its basis, the uncertain step and what would change it')


def review_focus(findings):
    """Point the next reader at consequential premises, within a single question.

    Use only source kinds established by the controller. A confident statement
    with no full-text support can still need a check. Ties stay visible and no
    priority here determines the choice of research topic.
    """
    targets = []
    for role, finding in findings.items():
        item = finding.get('assessment')
        if not item or item['impact'] != 'pivotal':
            continue
        has_text = any(s.get('basis') == 'full_text' and s.get('evidence_ids')
                       for s in finding.get('sources', []))
        if item['confidence'] == 'high' and has_text:
            continue
        rank = ('low', 'medium', 'high').index(item['confidence'])
        targets.append((rank, has_text, role))
    return [role for _, _, role in sorted(targets)]


def current_decisions(problem):
    """Use only decisions from the current discussion, keyed to their actual subject."""
    result = {}
    for comparison in problem.get('problem_comparisons', []):
        decision = comparison.get('review_decision') or comparison.get('assessment')
        if decision:
            result[comparison['opportunity_id']] = decision
    for form in problem.get('formulation', []):
        if form.get('strategy') != 'select' and form.get('scope_assessment'):
            result[form['opportunity']['id']] = form['scope_assessment'][0]
    return result


def assessment_sources(citations, ids):
    """Use the actual origin of each excerpt, even for a confident reviewer."""
    refs = {}
    for eid in ids:
        kind = citations.evidence.get(eid, {}).get('source_kind')
        prefix = SOURCE_SCOPE[kind] + ' · ' if kind in SOURCE_SCOPE else ''
        refs[prefix + citations.reference(eid)] = None
    return list(refs)


def assessment_lines(item, citations=None):
    """Shared short, readable explanation for CLI, Web and Markdown reports."""
    if not item or item.get('confidence') not in CONFIDENCE:
        return []
    level = CONFIDENCE[item['confidence']]
    impact = IMPACT.get(item.get('impact'))
    heading = '关键判断 · ' + level + (' · ' + impact if impact else '')
    lines = [f"**{heading}**  {item['judgment']}",
             "**为什么这样判断**  " + item['basis'],
             "**最拿不准的地方**  " + item['assumption'],
             "**什么会改变判断**  " + item['revisit_if']]
    if citations and item.get('evidence_ids'):
        refs = assessment_sources(citations, item['evidence_ids'])
        lines.append('**判断依据**  ' + '、'.join(refs))
    return lines


def why_text(store, role='main'):
    """Read back the original rationale, without asking a model to justify it later."""
    from .agent_models import MAX_GROUPS, ROLE_LABELS, ROLE_STAGES, model_label
    from .citations import Citations
    from .idea_score import current_score, learning_lines
    from .presentation import activity_summary

    citations = Citations.from_store(store)
    if role == 'joint':
        from .team_view import joint_notes
        return joint_notes(store.get('group_session') or {}, citations) or '本轮还没有共同构思记录。'
    if role in {f'g{i}' for i in range(1, MAX_GROUPS + 1)}:
        from .team_view import team_notes
        teams = (store.get('group_session') or {}).get('teams', {})
        team = next((row for row in teams.values() if row['number'] == int(role[1:])), None)
        if not team:
            return '本轮还没有这个小组的讨论记录。'
        return '\n\n'.join([f"### 第 {team['number']} 组 · {team['question']}"] + [
            '**' + step['title'] + '**  ' + step['text'] for step in team_notes(team, teams, citations)])
    if role not in ROLE_LABELS:
        raise ValueError('用 /why 查看选择理由，或指定角色 ' + '、'.join(ROLE_LABELS) + '、joint 或 g1 至 g5。')
    checkpoint = store.get('problem_checkpoint') or {}
    current = checkpoint.get('current') or {}
    lines = []
    if role not in ('main', 'brainstorm') and checkpoint.get('kind') == 'direction':
        from .team_view import opening_reviews
        review = opening_reviews(store.get('brainstorm') or {}, citations).get(role)
        if review:
            return f'## 总课题组开题 · {ROLE_LABELS[role]}\n\n{review}'
    if role == 'brainstorm':
        from .team_view import _original_proposals
        record = store.get('brainstorm') or {}
        if not record:
            return '本轮没有独立构思记录。'
        return '\n\n'.join([f"## {ROLE_LABELS[name]}\n\n{text}" for name, text in
                            _original_proposals(record, citations).items()] +
                          ['## 综合取舍', activity_summary('merge_directions', record, citations)])
    if role == 'score':
        score = current_score(store)
        if not score:
            return '当前主张没有已保存的评分。用 /score 查看评分选项。'
        lines = [f"**评分理由 · {score['overall']}/10**  " + score['rationale'],
                 *learning_lines(score),
                 *assessment_lines(score.get('assessment'), citations)]
    elif role != 'main':
        stage = ROLE_STAGES[role]
        review = (store.get('problem_reviews') or {}).get(stage)
        if not review:
            return '还没有这个角色的复核记录。'
        model = model_label((store.get('problem_review_models') or {}).get(stage))
        lines = [f"**{ROLE_LABELS[role]} · 选题时的原始意见**" + ('  ' + model if model else ''),
                 '以下保留评审当时的判断。用 /why 查看当前取舍。',
                 activity_summary(stage, review, citations)]
    else:
        brief = store.get('research_brief') if store.get('status') == 'completed' else None
        if brief and brief.get('assessment'):
            lines = ['**研究主张**  ' + brief['title'], *assessment_lines(brief['assessment'], citations)]
        decisions = current_decisions(current)
        cases = {c['id']: c for c in current.get('opportunities', [])}
        for selected in current.get('selected_problems', []):
            pid = selected['opportunity_id']
            lines.extend(['**优先研究**  ' + cases.get(pid, {}).get('question', ''),
                          '**选择理由**  ' + selected['selection_reason']])
            decision = decisions.get(pid)
            if decision and not decision.get('confidence'):
                lines.extend([decision['judgment'], '**什么会改变判断**  ' + decision['revisit_if']])
            lines.extend(assessment_lines(decision, citations))
        for seed in current.get('problem_seeds', []):
            lines.extend(['**考虑的方向**  ' + seed['question'], seed['entry_reason']])
        if not lines:
            return (brief or {}).get('why_priority') or '形成研究方向后，用 /why 查看当时的理由。'
    return citations.text('\n\n'.join(lines), compact=True)
