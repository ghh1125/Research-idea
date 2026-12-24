"""Reader-facing views shared by terminal, Web and report export."""
from __future__ import annotations

from .agent_models import model_label
from .idea_archive import confirmed_idea
from .method_memory import concept_markdown
from .method_protocol import LABELS
from .method_workflow import current_method, pending_method

RATINGS = {'promising': '值得推进', 'revise': '建议调整', 'rethink': '重新考虑这条路线'}
DECISIONS = {'adopt': '采纳', 'adapt': '调整后采纳', 'decline': '保留原设计'}


def method_markdown(record, citations, *, detail=False):
    design = record['design']
    anchor = record['anchor']
    shifted = (record.get('assessment') or {}).get('alignment') == 'different_goal'
    title = '需对齐原目标的草案' if shifted else '技术方案'
    lines = [f"## {title} · 第 {record['revision']} 版"]
    if detail:
        lines += [f"**已确认 Idea · 第 {anchor['idea_version']} 版**  " + anchor['research_claim'],
                  design['transition']]
    lines += ['**核心思路**', design['thesis']]
    if shifted:
        lines += ['**需调整的目标**  ' + record['assessment']['fit']]

    if detail and record.get('concept'):
        lines.append(concept_markdown({'version': record['concept_version'], 'definition': record['concept']}))
        if record.get('concept_correction'):
            lines.append('**用户澄清**  ' + record['concept_correction'])
        if record.get('commitments'):
            lines.append('### 持续遵守的要求')
            for item in record['commitments']:
                lines.append(f"- {item['source']} · {item['requirement']}")
        for item in record.get('withdrawals', []):
            lines.append(f"**用户更新了 {item['source']}**  " + item['correction'])

    def sources(item):
        links = list(dict.fromkeys(citations.reference(key) for key in item.get('evidence_ids', [])))
        if links:
            lines.append('**论文依据**  ' + '、'.join(links))

    for i, (challenge, part) in enumerate(zip(record['challenges'], design['parts']), 1):
        # Older drafts contain only a full analysis, sometimes several paragraphs long.
        question = part.get('reader_question') or challenge['difficulty']
        short = len(question) <= 72 and '\n' not in question
        lines.append(f"### {i}. {question}" if short else f"### 技术难点 {i}")
        if detail:
            if not short or question != challenge['difficulty']:
                lines.append(challenge['difficulty'])
            lines.append(challenge['cause'])
        lines.append(part['operation'])
        if detail:
            lines += [part['effect'], '**需要的信息**  ' + part['input'], '**怎样获得能力**  ' + part['learning'],
                      '**这一步得到什么**  ' + part['output'],
                      '**关键区别**  ' + challenge['distinguishing_case']]
            lines += ['**对应原意**  ' + challenge['premise'],
                      '**需要改变什么**  ' + challenge['required_change'],
                      '**可借鉴的方向**  ' + challenge['adjacent_field'] + ' · ' + challenge['general_problem']]
            access = {'observed': '运行输入', 'training_only': '离线监督',
                      'upstream': '前一步结果', 'unavailable': '不可直接获得'}
            for signal in part['signals']:
                lines.append(f"- {access[signal['access']]} · {signal['name']}  " + signal['origin'])
            for index, step in enumerate(part['steps'], 1):
                phase = '准备' if step['phase'] == 'prepare' else '使用'
                lines.append(f"{index}. **{phase}**  " + '、'.join(step['uses']) + ' → '
                             + step['compute'] + ' → ' + step['result'])
            sources(part)
    if detail:
        lines.append(design['connection'])
    lines += ['**和已有工作的区别**', design['contribution']]
    if detail:
        lines += ['**可以区分两种解释的现象**', design['prediction']]
    if record.get('feedback'):
        lines += ['**本次调整**', design['changes']]
    if not detail:
        return citations.text('\n\n'.join(lines), compact=True)
    sources(design)
    if record.get('feedback'):
        lines += ['### 本轮意见', record['feedback']]
    if breadth := record.get('cross_field'):
        lines += ['### 跨领域补查', breadth['gap']]
        if breadth['rationale']:
            lines.append(breadth['rationale'])
        for row in breadth['coverage']:
            lines += ['**' + row['field'] + '**  ' + row['operation'], row['question']]
            for attempt in row['searches']:
                label = '检索未完成' if attempt['status'] != 'completed' else (
                    f"找到 {attempt['hits']} 篇，新增候选 {attempt['shortlisted']} 篇")
                lines.append(f"- {attempt['query']} · {label}")
            if row.get('paper_id'):
                label = '已核对正文' if row['read'] else '未取得对应原文依据'
                lines += [label + ' · ' + citations.paper(row['paper_id']),
                          row['why'], row['reading_question']]
            else:
                lines.append('本轮没有选读新论文。')
    if record.get('transfer'):
        lines += ['### 借鉴了什么', record['transfer']['implication']]
        for item in record['transfer']['transfers']:
            lines += ['**原论文要解决什么**  ' + item.get('original_obstacle', ''),
                      '**关键运算**  ' + item['original_operation'], '**所需条件**  ' + item['original_condition'],
                      '**可迁移之处**  ' + item['shared_structure'],
                      '**条件变化**  ' + item.get('missing_input', ''), '**具体改法**  ' + item['adaptation'],
                      '**直接套用会怎样**  ' + item.get('alternative', '')]
            sources(item)
    lines += ['### 路线取舍']
    for key, route in record['routes'].items():
        lines += [f"**路线 {key}**  {route['thesis']}", route['assumption'], route['loss_if_removed']]
        if route.get('interpretation'):
            lines += ['**对原问题的理解**  ' + route['interpretation']]
        for part in route['parts']:
            lines += [part['operation']]
            sources(part)
    if review := record.get('comparison'):
        lines += [review['closest_response'], review['difference'], review['rationale'], review['dispensable']]
        if review.get('resolution'):
            lines += ['**如何处理分歧**  ' + review['resolution']]
        sources(review)
    lines += ['### 技术质询与回应']
    for note in record['walk']['findings']:
        lines += ['**第一轮追问**  ' + note['question'], note['replay'], note['weak_link'], note['correction']]
        sources(note)
    if revised := record.get('rebuild'):
        lines += ['**重构**  ' + revised['change'], revised['assumption']]
        lines.extend(part['operation'] for part in revised['parts'])
        lines.append('**复核**  ' + record['verification']['resolution'])
    for i, (note, response) in enumerate(zip(record['findings'], design['responses']), 1):
        if record.get('verification') or record.get('revision_targets'):
            lines += [f"**推演 {i}**  {note['replay']}", note['weak_link'], note['correction']]
        lines += [f"**难点 {i}**  " + note['question'],
                  f"**{DECISIONS[response['decision']]}**  {response['reason']}"]
        sources(note)
    lines += [record['walk']['strongest_rival'], record['walk']['discriminating_prediction']]
    if record.get('realignment'):
        lines += ['**重新对齐的原因**  ' + record['realignment']['fit']]
    for issue in record.get('flow_issues', []):
        lines.append('**仍要解释的信息来源**  ' + issue['challenge_id'] + ' · ' + issue['reason'])
    if review := record.get('assessment'):
        lines += ['### 独立意见 · ' + RATINGS[review['rating']], review['fit'], review['depth'],
                  review['feasibility'], review['rival'], review['strongest_assumption'], review['next_decision']]
    if record.get('models'):
        lines.append('### 各步骤的模型设置')
        for stage, info in record['models'].items():
            lines.append('- ' + LABELS.get(stage, stage) + ' · ' + model_label(info))
    if record.get('publication_window'):
        dates = record['publication_window']
        lines.append("### 技术文献 · " + dates['since'] + ' 至 ' + dates['until'])
        for paper in record.get('publication_sources', []):
            stamp = paper.get('venue_publication_date') or paper.get('publication_date') or paper.get('publication_period')
            lines.append(f"- {paper.get('venue') or paper.get('venue_name')} · {stamp} · " + citations.paper(paper['id']))
        if not record.get('publication_sources'):
            lines.append('本版没有从符合窗口的论文中提取到正文依据。')
    if record.get('readings'):
        lines += ['### 定向补读']
        for item in record['readings']:
            for question in item.get('question_coverage') or []:
                lines.append(question['question'])
                lines.extend(citations.paper(pid) for pid in question['read_ids'])
                if not question['read_ids']:
                    lines.append('本次没有取得对应正文。')
    return citations.text('\n\n'.join(lines))


def history_text(store):
    rows = store.get('method_history', [])
    return '\n\n'.join(f"**记录 {i} · 第 {row['revision']} 版**  {row['anchor']['research_claim']}\n\n"
                       + row['design']['thesis'] + '\n\n' + row['design']['changes']
                       for i, row in enumerate(rows, 1)) or '还没有技术方案记录。'


def method_status(store):
    """Describe design progress without changing the underlying question stage."""
    snapshot = confirmed_idea(store)
    if not snapshot:
        return None
    current, pending = current_method(store), pending_method(store)
    if store.task_summary().get('running') and (pending or store.get('method_seed')):
        state = 'running'
    elif pending or store.get('method_new_materials'):
        state = 'pending'
    else:
        state = 'completed' if current else 'saved'
    return {'state': state, 'idea_version': snapshot['version'],
            'revision': current['revision'] if current else 0}


def method_view(store, citations):
    row = current_method(store)
    pending = pending_method(store)
    if not (row or pending):
        return None
    view = {'pending': bool(pending), 'revision': 0, 'standalone': bool(
        store.get('method_seed') and not store.get('research_brief'))}
    if row:
        view.update(revision=row['revision'], time=row['completed'], thesis=row['design']['thesis'],
                    aligned=(row.get('assessment') or {}).get('alignment') != 'different_goal',
                    card=method_markdown(row, citations), detail=method_markdown(row, citations, detail=True),
                    history=citations.text(history_text(store), compact=True))
    return view
