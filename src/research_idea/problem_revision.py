"""Keep the current argument consistent while retaining past versions in the checkpoint."""
from copy import deepcopy


def affected_arguments(before, after):
    """Find changed arguments, including a synthesis that uses a changed premise."""
    old = {p['id']: p for p in before.get('opportunities', [])}
    changed = {p['id'] for p in after.get('opportunities', [])
               if old.get(p['id']) != p or before.get('problem_contrasts', {}).get(p['id'])
               != after.get('problem_contrasts', {}).get(p['id'])}
    scope_changed = (
        before.get('research_intent') != after.get('research_intent')
        or before.get('approach_landscape') != after.get('approach_landscape')
        or before.get('research_frame', {}).get('literature_logic')
        != after.get('research_frame', {}).get('literature_logic'))
    if scope_changed:
        changed.update(old)
    for form in before.get('formulation', []):
        if changed.intersection(form['member_ids']):
            changed.add(form['opportunity']['id'])
    joint = before.get('joint_idea') or {}
    if changed.intersection(joint.get('member_ids', [])):
        changed.add(joint['id'])
    return changed, scope_changed


def refresh_arguments(before, working, updates):
    """Invalidate inferences that depended on the old premise, never the sources."""
    changed, scope_changed = affected_arguments(before, working)
    choices = working['selected_problems']
    if not changed and choices == before['selected_problems']:
        return
    cases = {p['id']: p for p in working['opportunities']}
    previous = {c['opportunity_id']: c['selection_reason'] for c in before['selected_problems']}
    selected = {c['opportunity_id'] for c in choices}
    frame = working['research_frame']
    old_scope = before['research_frame'].get('scope_connection')
    dependencies = {f['opportunity']['id']: f['member_ids'] for f in before.get('formulation', [])}
    joint = before.get('joint_idea')
    if joint:
        dependencies[joint['id']] = joint['member_ids']
    for choice in choices:
        pid = choice['opportunity_id']
        # Model may change the selected argument without changing the selection.
        # Keep a newly supplied reason. Never silently carry over the old one.
        if pid in changed and choice['selection_reason'] == previous.get(pid):
            if pid in updates:
                contrast = working.get('problem_contrasts', {}).get(pid, {})
                choice['selection_reason'] = contrast.get('what_changes') or cases[pid]['why_it_matters']
            elif frame.get('scope_connection') and frame['scope_connection'] != old_scope:
                choice['selection_reason'] = frame['scope_connection']
            else:
                # A changed member may affect a composite question even if
                # the user only rewrote one premise. Carry the new stakes.
                member_reasons = [working.get('problem_contrasts', {}).get(mid, {}).get('what_changes')
                                  or cases[mid]['why_it_matters']
                                  for mid in dependencies.get(pid, []) if mid in updates]
                intent = working.get('research_intent') or {}
                new_goal = intent.get('goal') if intent != before.get('research_intent') else ''
                choice['selection_reason'] = ('；'.join(member_reasons) or new_goal
                                              or frame.get('literature_logic') or cases[pid]['why_it_matters'])
    if selected.intersection(changed) or selected != set(previous):
        working['formulation'] = []
    elif choices != before['selected_problems']:
        for form in working.get('formulation', []):
            form['scope_reason'] = choices[0]['selection_reason']
    if (selected.intersection(changed) or choices != before['selected_problems']) and frame.get('scope_connection') == old_scope:
        frame['scope_connection'] = '；'.join(c['selection_reason'] for c in choices)
    # Relative priorities depend on the alternatives too. A newly chosen
    # direction can still use its independent analysis.
    working['problem_comparisons'] = []
    for form in working.get('formulation', []):
        form.pop('scope_assessment', None)
    working.pop('joint_comparison', None)
    if not changed:
        return
    if (working.get('joint_idea') or {}).get('id') in changed:
        working.pop('joint_idea')
    for pid in changed:
        working.get('defenses', {}).pop(pid, None)
        working.get('explanation_comparisons', {}).pop(pid, None)
        if pid not in updates:
            working.get('problem_contrasts', {}).pop(pid, None)
    # A withdrawn premise must not travel back into the final writer's input
    # through a different group's reply. Keep the original debate in the
    # checkpoint and team session, including the actual questions and answers.
    for row in working.get('defenses', {}).values():
        for key in ('questions', 'replies'):
            if isinstance(row.get(key), list):
                row[key] = [item for item in row[key] if item.get('from_id') not in changed]
    # These summaries have no per-problem provenance. The original discussion,
    # approach landscape, quotes and other independent cases remain available.
    for field in ('competing_explanations', 'unresolved_questions', 'cross_paper_synthesis'):
        working[field] = []
    if scope_changed:
        working['observations'] = []


def current_analysis_state(store, before, working, notes, message_id):
    """Prepare the matching report/notes snapshot for the same atomic turn."""
    changed, _ = affected_arguments(before, working)
    if not changed:
        return {}
    for note in notes:
        if (note['active'] and note['kind'] == 'analysis_revision'
                and note['problem_id'] in changed and note['source_message_id'] != message_id):
            note.update(active=False, retired_by_message=message_id)
    current = {p['id']: p for p in working['opportunities']}
    return {
        'problem_cases': [deepcopy(current.get(p['id'], p)) for p in store.get('problem_cases', [])],
        'problem_response_analyses': {k: v for k, v in store.get('problem_response_analyses', {}).items()
                                      if k not in changed},
        'problem_explanations': working.get('explanation_comparisons', {}),
        'problem_contrasts': working.get('problem_contrasts', {}),
        'cross_paper_synthesis': working.get('cross_paper_synthesis', []),
    }
