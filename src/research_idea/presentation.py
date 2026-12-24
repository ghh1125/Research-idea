"""Human-facing research summaries; full structured records stay in the store."""
from __future__ import annotations

import re

from .problem_reviews import REVIEW_ROLES
from .judgments import SOURCE_SCOPE, assessment_lines


from .method_protocol import LABELS as METHOD_LABELS

STAGE_LABELS = {
    **{stage: ('design', label) for stage, label in METHOD_LABELS.items()},
    'skim_papers': ('read', '摘要泛读 · 扩大文献视野'),
    'synthesize_landscape': ('analysis', '综合文献 · 梳理主要思路'),
    "read_problem_source": ("read", "读懂已有方法与当前问题的关系"),
    "interpret_research": ("concept", "理解研究目标与关键关切"),
    "reconsider_problems": ("analysis", "根据补读修订问题论证"),
    "score_idea": ("review", "独立评估最终研究主张"),
    "compare_ideas": ("review", "匿名比较各组答辩前的主张"),
    **{stage: ('analysis', ('交叉复核' if stage == 'review_alternatives' else '独立复核')
               + ' · ' + role.task) for stage, role in REVIEW_ROLES.items()},
    'plan_search': ('search', '第一阶段 · 文献构思 · 找论文'),
    'screen_papers': ('search', '第一阶段 · 文献构思 · 选择论文'),
    'extract': ('read', '第一阶段 · 文献构思 · 阅读论文'),
    'read_section': ('read', '第一阶段 · 文献构思 · 阅读正文'),
    'paper_card': ('analysis', '第一阶段 · 文献构思 · 理解问题、方法与启发'),
    'inspect_source': ('read', '第二阶段 · 方案设计 · 定向阅读'),
    'design_transfer': ('design', '第二阶段 · 方案设计 · 这篇论文怎样帮助方案'),
    'audit_claims': ('analysis', '第一阶段 · 文献构思 · 理解实验支持了什么'),
    'brainstorm_ideas': ('analysis', '头脑风暴 · 独立构思'),
    'merge_directions': ('direction', '比较两份构思 · 保留值得追问的方向'),
    'group_argument': ('analysis', '小课题组 · 独立论证'),
    'group_brainstorm': ('analysis', '小课题组 · 独立构思'),
    'opening_prior': ('review', '总课题组开题 · 已有工作'),
    'opening_evidence': ('review', '总课题组开题 · 可行性'),
    'opening_value': ('review', '总课题组开题 · 研究价值'),
    'opening_alternative': ('review', '总课题组开题 · 其他解释'),
    'opening_score': ('review', '总课题组开题 · 独立评分'),
    'group_contribution': ('concept', '圆桌共同构思 · 主研究者提出修改'),
    'panel_synthesis': ('concept', '圆桌共同构思 · 比较新解释与原题'),
    'route_feedback': ('analysis', '主研究者分派意见'),
    'panel_brainstorm': ('analysis', '总课题组 · 复盘各组遗漏的联系'),
    'group_exchange': ('review', '主研究者圆桌 · 逐组提问'),
    'group_revision': ('analysis', '小课题组 · 回应质询并修订主张'),
    'group_defense': ('review', '联合答辩 · 逐条回应并说明取舍'),
    'explore_problems': ('analysis', '第一阶段 · 探索不同的重要问题'),
    'plan_problem_reading': ('search', '查清问题中的关键疑问'),
    'deepen_problem': ('analysis', '第一阶段 · 深入问题与已有回应'),
    'discuss_direction': ('direction', '讨论并调整调研方向'),
    'discuss_problem': ('problem', '讨论并更新研究问题'),
    'discuss_question': ('problem', '讨论问题与研究动机'),
    'frame_question': ('concept', '整理背景、问题、动机与研究主张'),
    'map': ('analysis', '第一阶段 · 比较问题，说明优先研究什么'),
    'propose': ('concept', '背景 → 现有方法 → 问题 → 动机 → 研究主张'),
    'develop': ('design', '第二阶段 · 技术参考 · 寻找适合 idea 的路线'),
    'refine': ('design', '第二阶段 · 技术参考 · 完善思路'),
    'review': ('review', '第二阶段 · 技术参考 · 讨论关键判断'),
}


SOURCE_RELATION_LABELS = {'same_problem': '直接回应', 'shared_obstacle': '相似困难',
                          'information_access': '线索来源', 'lead': '仅作检索线索'}


def stage_label(stage, phase='ideation'):
    tag, label = STAGE_LABELS.get(stage, ('analysis', stage))
    if phase == 'orientation':
        return ('read' if stage in {'inspect_source', 'extract'} else tag), '梳理背景与主要方法'
    if phase == 'problem' and stage == 'inspect_source':
        return 'read', '问题补读 · 弄清最接近工作的实际回应'
    if phase == 'neighbor':
        return ('read' if stage == 'inspect_source' else 'search'), '第一阶段 · 弄清最接近的方法与关键信息来源'
    if phase == 'ideation_draft' and stage == 'propose':
        return 'analysis', '第一阶段 · 构思核心想法与需要补充的方法细节'
    if phase == 'design' and stage == 'plan_search':
        return 'design', '第二阶段 · 从 idea 推导技术角度与检索方向'
    if phase == 'design':
        label = label.replace('第一阶段 · 文献构思', '第二阶段 · 方案设计')
    return tag, label
SKILL_LABELS = {
    'research-idea-read-evidence': '定位原文依据',
    'research-idea-analyze-paper': '理解方法与研究启发',
    'research-idea-audit-claims': '理解实验与结论',
    'research-idea-motivation': '建立问题与动机',
    'research-idea-compare-methods': '对比动机与贡献',
    'research-idea-build-mechanism': '设计作用机制',
    'research-idea-check-feasibility': '安排实施路径',
    'research-idea-design-falsification': '检视核心解释',
}
DISCUSSION_LABELS = {'direction': ('方向讨论', '深入比较问题'),
                     'problem': ('问题讨论', '整理研究主张'),
                     'idea': ('Idea 讨论', '整理研究主张')}
STATUS_LABELS = {'awaiting_direction_discussion': '方向讨论中',
                 'awaiting_problem_discussion': '问题讨论中',
                 'awaiting_idea_discussion': 'Idea 讨论中',
                 'initialized': '准备开始', 'running': '研究中', 'completed': '研究主张已生成',
                 'budget_exhausted': '本轮预算用完，可增加预算后继续', 'blocked': '运行中断，可继续',
                 'interrupted': '已停止，可继续'}


def skill_label(name):
    return SKILL_LABELS.get(name, name)


def points(items):
    return '\n'.join('• ' + str(item) for item in items if str(item).strip())


def activity_preview(text, limit=6000):
    """Bound the live transcript, keeping complete analysis in the saved detail."""
    text = str(text)
    if len(text) <= limit:
        return text
    # Keep the opening context and the final choice. The middle contains the
    # detailed comparisons; preserve paragraph boundaries when possible.
    head_limit = limit * 2 // 3
    end = text.rfind('\n\n', head_limit // 2, head_limit)
    if end == -1:
        end = text.rfind('\n', head_limit // 2, head_limit)
    if end == -1:
        end = head_limit
    tail_start = text.find('\n\n', len(text) - (limit - head_limit))
    note = '… 中间的详细分析已保存。输入 /details 展开上一步，或 /details on 显示完整过程。'
    tail = '\n\n' + text[tail_start:].strip() if tail_start != -1 else ''
    return text[:end].rstrip() + '\n\n' + note + tail


CARD_SECTIONS = (
    ('background', '背景', 90), ('existing_methods', '现有方法', 115),
    ('problem', '我们发现的潜在问题', 170), ('motivation', '研究动机', 105),
    ('idea', '我们的 Idea', 135), ('takeaway', '核心猜想', 85),
)


def _short_passage(text, limit):
    """Prefer complete sentences in older reports, without a new model request."""
    text = ' '.join(text.split())
    if not re.search(r'[\u3400-\u9fff]', text):
        limit *= 3
    if len(text) <= limit:
        return text
    ends = [m.end() for m in re.finditer(r'[。！？!?][”’」]?|\.(?=\s)', text[:limit])]
    if ends:
        return text[:ends[-1]]
    prefix = text[:limit]
    boundary = max(prefix.rfind(c) for c in '，、；, ')
    return (prefix[:boundary] if boundary > limit // 2 else prefix).rstrip() + '…'


def idea_card(brief, citations=None):
    """Single presentation for Web, terminal and pre-card projects."""
    card = brief.get('idea_card') or {}
    fallback = dict(brief, idea=brief.get('research_claim'),
                    takeaway=(brief.get('assessment') or {}).get('judgment'))
    result = {}
    for key, _, limit in CARD_SECTIONS:
        value = (card.get(key) or '').strip() or fallback.get(key) or ''
        if citations:
            value = citations.text(value, compact=True)
        value = _short_passage(value, limit)
        if value and value not in result.values():
            result[key] = value
    return result


def idea_card_markdown(brief, citations=None):
    card = idea_card(brief, citations)
    title = brief['title']
    lines = ['### ' + (citations.text(title, compact=True) if citations else title)]
    for key, label, _ in CARD_SECTIONS:
        if key in card:
            lines.append('**' + label + '**\n' + card[key])
    return '\n\n'.join(lines)


def research_brief_markdown(brief, citations=None):
    """Present the research argument without turning it into a technical plan."""
    lines = ['### ' + brief['title']]
    for key, label in (
        ('background', 'Background · 背景'),
        ('existing_methods', 'Existing methods · 现有方法'),
        ('problem', 'Problem · 重要问题'),
        ('motivation', 'Motivation · 研究动机'),
        ('research_claim', 'Research idea · 研究主张'),
    ):
        if brief.get(key):
            lines.append('**' + label + '**\n\n' + brief[key])
    if brief.get('why_tractable'):
        lines.append('**从哪里入手，为什么有希望**\n\n' + brief['why_tractable'])
    if brief.get('why_priority'):
        lines.append('**为什么优先研究这个问题：** ' + brief['why_priority'])
    lines.extend(assessment_lines(brief.get('assessment'), citations))
    if citations:
        paper_ids = list(brief.get('closest_work_ids', []))
        paper_ids.extend(citations.evidence[eid]['paper_id'] for eid in brief.get('evidence_ids', [])
                         if eid in citations.evidence)
        if paper_ids:
            lines.append('**相关论文**\n\n' + '\n'.join(
                '• ' + citations.paper(paper_id) for paper_id in dict.fromkeys(paper_ids)))
    text = '\n\n'.join(lines)
    return citations.text(text, compact=True) if citations else text


def argument_markdown(motivation, proposal, *, include_intervention=True, idea_core=None):
    """Lead with the intended change, then explain the argument without its ledger."""
    existing = motivation.get('existing_work') or '；'.join(
        p.get('addressed_problem', '') for p in proposal.get('positioning', []))
    core = proposal.get('idea_core', {}) if idea_core is None else idea_core
    concrete_idea = ['**' + label + '：** ' + core[key] for key, label in (
        ('concrete_target', '具体利用什么'), ('construction_path', '这些信息怎样得到'),
        ('capability_bridge', '为什么能解决这个问题'), ('essential_difference', '与已有方法的本质区别'))
        if core.get(key)]
    intended_change = motivation.get('why_this_method') or (
        proposal.get('intervention') if include_intervention else core.get('concrete_target'))
    overview = '\n\n'.join('**' + label + '：** ' + value.strip() for label, value in (
        ('要解决什么', motivation.get('problem_observation') or proposal.get('problem')),
        ('我们的想法', intended_change)) if value and value.strip())
    parts = [
        ('Background · 研究背景', [motivation.get('background')]),
        ('Existing methods · 现有方法做到了什么', [existing]),
        ('Possible problem · 从已有进展推导研究问题', [motivation.get('existing_approach_limit'),
            motivation.get('causal_explanation', proposal.get('hypothesis')),
            motivation.get('problem_derivation')]),
        ('Motivation · 为什么需要这项研究', [motivation.get('research_need')]),
        ('Idea · 基于动机提出核心想法', concrete_idea or [
            proposal.get('intervention') if include_intervention else None,
            motivation.get('expected_progress') or intended_change]),
    ]
    argument = '\n\n'.join('**' + label + '**\n\n' + '\n\n'.join(dict.fromkeys(v.strip() for v in values if v and v.strip()))
                           for label, values in parts)
    return '\n\n'.join(part for part in (overview, argument) if part)


def argument_details_markdown(motivation, proposal, *, idea_core=None):
    """Keep acquisition reasoning available without repeating it in the main view."""
    core = proposal.get('idea_core', {}) if idea_core is None else idea_core
    lines = []
    for key, label in (('importance', '研究价值'), ('expected_progress', '预期进展')):
        if motivation.get(key):
            lines.append('**' + label + '：** ' + motivation[key])
    for item in core.get('information_path', []):
        lines.append('**关键信息：' + item['information'] + '**\n\n' + '\n\n'.join(
            '**' + label + '：** ' + item[key] for key, label in (
                ('source', '从哪里获得'), ('construction', '怎样取得'),
                ('reliability_basis', '判断依据'), ('error_handling', '信息有误时怎样处理'),
                ('applicability', '适用条件'))))
        if item.get('evidence_ids'):
            lines.append('来源：' + '、'.join(item['evidence_ids']))
    return '\n\n'.join(lines)


def design_axes_markdown(axes):
    return '\n\n'.join(
        f"**技术角度 {index}：{axis['question']}**\n\n{axis['why_needed']}\n\n"
        f"需要解决：{axis['required_function']}"
        for index, axis in enumerate(axes, 1))


def activity_summary(stage, result, citations=None, *, headings=True):
    """Show decisions and findings at every stage, rather than nested schema fields."""
    if stage == 'frame_question':
        return research_brief_markdown(result, citations)
    if stage == 'read_problem_source':
        from .source_understanding import understanding_text
        return understanding_text(result, citations)
    lines = []
    def add(label, value):
        if value:
            lines.append('**' + label + '：** ' + ('\n' + points(value) if isinstance(value, list) else str(value)))
    def section(title):
        lines.append('### ' + title)
    def source(paper_id):
        if citations:
            add('论文', citations.paper(paper_id))
    def source_refs(ids, paper_id):
        if citations:
            # The paper link is already directly above this source's findings.
            refs = [citations.location(citations.evidence[eid])
                    if eid in citations.evidence and citations.evidence[eid]['paper_id'] == paper_id
                    else citations.reference(eid) for eid in ids]
            add('原文依据', list(dict.fromkeys(refs)))
        else:
            add('原文依据', ids)
    if stage == 'synthesize_landscape':
        add('背景与已有进展', result.get('background'))
        for approach in result.get('approaches', []):
            section(approach['name'])
            add('主要思路', approach['principle'])
            add('作者报告的进展', approach['achieved_progress'])
            for paper_id in approach['paper_ids']:
                source(paper_id)
        for connection in result.get('connections', []):
            add('值得讨论的关系', connection['question'])
            add('为什么', connection['reasoning'])
        add('文献覆盖', result.get('coverage'))
    elif stage in {'discuss_direction', 'discuss_question', 'discuss_problem'}:
        add('本轮讨论', result.get('answer'))
    elif stage in {'extract', 'read_section', 'inspect_source'}:
        for item in result.get('observations', []):
            add('读到的内容', item['statement'])
        if lines:
            lines.append('完整条件与分析见 /details；原文可通过 /evidence 查看。')
        if not lines:
            lines.append('这段没有新增引用，继续分析其他材料。')
    elif stage == 'plan_problem_reading':
        add('这次补读要弄清什么', result.get('reason'))
        for target in result.get('citation_targets', []):
            add('沿引用查找代表工作', target['title'])
            add('要弄清什么', target['question'])
            source(target['source_paper_id'])
        for request in result.get('requests', []):
            section(request['question'])
            add('补读目的', SOURCE_RELATION_LABELS.get(request.get('relation')))
            add('检索', request.get('query'))
            for paper_id in request.get('paper_ids', []):
                source(paper_id)
    elif stage == 'plan_search':
        for route in result.get('research_routes', []):
            section('探索路线 · ' + route['question'])
            add('为什么看这条路线', route['why_relevant'])
        add('研究问题', result.get('research_question'))
        if result.get('design_axes'):
            lines.append(design_axes_markdown(result['design_axes']))
        for item in result.get('queries', []):
            add('检索', item['query'])
            add('为什么找它', item['rationale'])
    elif stage == 'screen_papers':
        add('选读思路', result.get('selection_summary'))
        for item in result.get('selected', []):
            source(item['paper_id'])
            add('选读原因', item['reason'])
            add('要从正文确认什么', item['reading_question'])
    elif stage == 'paper_card':
        labels = {'problem': '它解决什么问题', 'motivation': '为什么这样设计',
                  'method': '具体做法', 'results': '主要结果', 'idea_relevance': '对 idea 的启发'}
        for item in result.get('framework', []):
            if item['dimension'] in labels:
                add(labels[item['dimension']], item['summary'])
        for item in result.get('opportunities', []):
            add('可以进一步研究', item['hypothesis'])
            add('为什么值得研究', item['why_meaningful'])
    elif stage == 'audit_claims':
        for item in result.get('claims', []):
            add('论文主张', item['claim'])
            add('实验支持', item['warranted_conclusion'])
            add('值得区分的解释', item.get('confounds'))
    elif stage == 'merge_directions':
        from .agent_models import ROLE_LABELS
        for row in result.get('directions', []):
            section(row['question'])
            add('构思来源', '、'.join(ROLE_LABELS[role] for role in row['authors']))
            add('为什么保留', row['reason'])
        for row in result.get('deferred', []):
            section('这次没选的方向 · ' + row['question'])
            add('为什么先研究其他问题', row['reason'])
    elif stage == 'group_brainstorm':
        for key, label in [('premise', '起点'), ('insight', '独立想法'), ('alternative', '另一种解释'),
                           ('decisive_condition', '什么情况下能分清'), ('available_signal', '可取得的线索'),
                           ('evidence_ids', '原文依据')]:
            add(label, result.get(key))
    elif stage == 'group_exchange':
        for question in result.get('questions', []):
            add('两题的关系', question['contrast'])
            add('主研究者追问', question['question'])
            add('原文依据', question['evidence_ids'])
    elif stage == 'group_contribution':
        for key, label in [('contribution', '本组带来的认识'), ('revision', '修改建议'),
                           ('counterexample', '原题可能更好的情形'), ('signal', '能从哪里看出区别'),
                           ('evidence_ids', '原文依据')]:
            add(label, result[key])
    elif stage == 'panel_synthesis':
        add('共同构思后的判断', result['reason'])
        for item in result['candidates']:
            add('共同提出的问题', item['opportunity']['question'])
            add('多解释了什么', item['gain'])
            add('不同的预期', item['prediction'])
            add('关键线索', item['contrast']['entry']['access'])
            add('原文依据', item['opportunity']['evidence_ids'])
    elif stage == 'panel_brainstorm':
        for seed in result.get('joint_seed', []):
            add('圆桌提出的猜想', seed['question'])
            add('两个问题的联系', seed['interaction'])
        add('各组之间的联系', result['connecting_insight'])
        add('什么会改变选择', result['deciding_condition'])
        for item in result['perspectives']:
            add('最值得保留', item['strongest_case'])
            add('还要想清楚', item['blind_spot'])
        add('原文依据', result.get('evidence_ids'))
    elif stage == 'group_critique':
        for key, label in [('strongest_response', '已有工作最强的回应'), ('competing_cause', '另一种原因'),
                           ('access_risk', '能否取得关键线索'), ('consequence', '怎样改变取舍'),
                           ('reading_question', '准备查证')]:
            add(label, result.get(key))
        for ref in result['sources']:
            source(ref['paper_id'])
            source_refs(ref['evidence_ids'], ref['paper_id'])
    elif stage == 'group_defense':
        for reply in result.get('replies', []):
            add('回应其他组', reply['reply'])
            add('如何影响本题', reply['effect'])
            add('原文依据', reply['evidence_ids'])
        for key, label in [('prior_work_reply', '与已有工作的区别'), ('feasibility_reply', '可行性'),
                           ('peer_reply', '回应其他组'), ('revision', '答辩后的取舍'),
                           ('final_claim', '本组主张'), ('remaining_assumption', '关键假设'),
                           ('evidence_ids', '原文依据')]:
            add(label, result.get(key))
    elif stage in {'explore_problems', 'brainstorm_ideas'}:
        add('从背景和已有进展出发', result.get('background_logic'))
        for seed in result.get('problem_seeds', []):
            section('值得深入的问题 · ' + seed['question'])
            add('为什么考虑它', seed['entry_reason'])
            for key, label in [('premise', '文献中的起点'), ('competing_explanation', '另一种解释'),
                               ('decisive_condition', '什么时候两种解释会分开'), ('available_signal', '能看到的线索')]:
                add(label, seed.get(key))
            for pid in seed.get('paper_ids', []):
                source(pid)
                if citations:
                    source_refs([eid for eid in seed.get('evidence_ids', [])
                                 if citations.evidence.get(eid, {}).get('paper_id') == pid], pid)
    elif stage in REVIEW_ROLES:
        role = REVIEW_ROLES[stage]
        for index, item in enumerate(result['findings'], 1):
            if headings:
                section(item.get('question') or f'问题 {index}')
            peer = REVIEW_ROLES.get(item.get('responds_to'))
            if peer:
                add('重点回应', peer.task)
            lines.extend(assessment_lines(item.get('assessment'), citations))
            add(role.upside, item['upside'])
            add(role.challenge, item['challenge'])
            add(role.implication, item['implication'])
            add('值得补读的疑问', item['reading_question'])
            for ref in item['sources']:
                source(ref['paper_id'])
                add('依据范围', SOURCE_SCOPE.get(ref.get('basis')))
                add('与问题的关系', SOURCE_RELATION_LABELS.get(ref['relation']))
                source_refs(ref['evidence_ids'], ref['paper_id'])
        add('放在一起看', result['cross_case_insight'])
    elif stage == 'reconsider_problems':
        for change in result.get('changes', []):
            add('新材料带来的调整', change['reason'])
        if not result.get('changes'):
            add('新材料与当前方向', '新阅读未改变当前论证，接下来比较各问题的研究价值。')
        for seed in result['pool']['problem_seeds']:
            add('当前问题', seed['question'])
    elif stage in {'deepen_problem', 'group_argument', 'group_revision'}:
        item = result['opportunity']
        section(item['question'])
        add('问题来源', {'unresolved_need': '已有进展之后仍值得解决的重要需要',
                       'emerging_problem': '已有方法使用或发展中产生的新困难'}.get(item.get('problem_origin')))
        for key, label in (('prior_art_delta', '已有办法怎样回应'),
                           ('bottleneck_hypothesis', '为什么仍会遇到这个困难'),
                           ('derivation', '由此怎样引出问题'), ('why_it_matters', '解决它有什么价值'),
                           ('research_need', '因此需要研究什么'), ('evidence_ids', '原文依据')):
            add(label, item.get(key))
        contrast = result.get('contrast', {})
        if result.get('grounding'):
            ground = result['grounding']
            add('问题从哪来', ground['starting_point'])
            add('论文观察' if ground['kind'] == 'observation' else '由此推断', ground['reason'])
            add('本组主张', result['claim'])
            add('组内回应', result.get('reply'))
            add('向其他组提问', result.get('peer_question'))
        add('关键分歧', contrast.get('distinction'))
        add('弄清后会改变什么', contrast.get('what_changes'))
        entry = contrast.get('entry', {})
        add('能利用的线索', entry.get('signal'))
        add('为什么能区分', entry.get('why_informative'))
        for explanation in result.get('explanation_comparison', []):
            add('另一种需要区分的解释', explanation['explanation'])
            add('它会怎样改变研究重点', explanation['implication'])
        add('这次改变了什么判断', result.get('revision_reason'))
    elif stage == 'map':
        frame = result.get('research_frame', {})
        add('我们要解决的大问题', frame.get('user_goal'))
        for approach in result.get('approach_landscape', []):
            section('已有思路 · ' + approach['name'])
            add('怎样起作用', approach['principle'])
            add('已经做到什么', approach['achieved_progress'])
            add('原文依据', approach['evidence_ids'])
        add('把相关研究连起来看', frame.get('literature_logic'))
        add('由此提出的研究问题', frame.get('research_question'))
        add('值得研究的问题', result.get('problem'))
        for form in result.get('formulation', []):
            add('这些困难有什么关系', form['relationship_assessment'])
            add('为什么这样聚焦', form['scope_reason'])
            for assessment in form.get('scope_assessment', []):
                lines.extend(assessment_lines(assessment, citations))
        directions = {item['id']: item for item in result.get('opportunities', [])}
        for comparison in result.get('problem_comparisons', []):
            item = directions.get(comparison['opportunity_id'], {})
            section('问题比较 · ' + item.get('question', comparison['opportunity_id']))
            add('最值得研究之处', comparison['strongest_case'])
            add('已有回应后仍留下什么', comparison['remaining_obstacle'])
            add('有了答案之后', comparison.get('if_resolved'))
            add('与其他问题相比', comparison['priority_reason'])
            decision = comparison.get('review_decision') or comparison.get('assessment')
            if decision:
                add('关键争议', decision.get('issue'))
            if decision and decision.get('confidence'):
                lines.extend(assessment_lines(decision, citations))
            elif decision:
                add('取舍理由', decision['judgment'])
                add('什么会改变判断', decision['revisit_if'])
                add('取舍依据', [citations.reference(e) for e in decision['evidence_ids']]
                    if citations else decision['evidence_ids'])
            add('原文依据', item.get('evidence_ids'))
        if result.get('opportunities') and not result.get('problem_comparisons'):
            for opportunity in result['opportunities']:
                section('研究切口 · ' + opportunity['question'])
                add('问题来源', {'unresolved_need': '从背景需求提出新问题，现有主要方法难以解决',
                    'emerging_problem': '已有方法解决问题的过程又暴露新问题'}.get(opportunity.get('problem_origin')))
                add('文献怎样导出这个问题', opportunity['derivation'])
                if opportunity.get('bottleneck_hypothesis'):
                    add('可能的根本原因', opportunity['bottleneck_hypothesis'])
                else:
                    add('核心洞见', opportunity.get('insight'))
                add('已有思路怎样回应这个问题', opportunity.get('prior_art_delta'))
                add('由此产生的研究需要', opportunity.get('research_need'))
                add('研究价值', opportunity['why_it_matters'])
                add('原文依据', opportunity['evidence_ids'])
        elif not result.get('opportunities'):
            add('观察', result.get('observations'))
            add('可能的原因', result.get('competing_explanations'))
        choices = result.get('selected_problems', [])
        for choice in choices:
            question = directions.get(choice['opportunity_id'], {}).get('question', choice['opportunity_id'])
            section('先选定问题 · ' + question)
            add('为什么优先研究它', choice['selection_reason'])
        if choices:
            lines.append('问题与选择理由已保存，可据此讨论和构思 idea。')
    elif stage == 'propose':
        for item in result.get('candidates', []):
            section('Idea · ' + item['title'])
            lines.append(argument_markdown(item['motivation'], item))
            if citations and item.get('closest_work_ids'):
                section('相关论文')
                for paper_id in dict.fromkeys(item['closest_work_ids']):
                    source(paper_id)
        if lines:
            lines.append('背景、问题、动机与研究主张已整理。可以继续讨论，或用 /report 查看当前结果。')
        if not lines:
            add('构思结果', result.get('no_candidate_reason'))
    elif stage == 'design_transfer':
        source(result['paper_id'])
        for option in result.get('options', []):
            section(option['question'])
            for key, label in [('source_technique', '可借鉴的技术'),
                               ('shared_structure', '为什么可以迁移'), ('source_conditions', '原技术的适用条件'),
                               ('adaptation', '在本方案中怎么改'), ('why_it_helps', '如何解决当前问题'),
                               ('simpler_alternative', '简单替代方案')]:
                add(label, option[key])
            source_refs(option['evidence_ids'], result['paper_id'])
        if not result.get('options'):
            add('接下来重点读', result.get('reading_gaps'))
    elif stage in {'develop', 'refine'}:
        if result.get('design_axes'):
            lines.append(design_axes_markdown(result['design_axes']))
        section('技术路线')
        add('具体方法', result['method'].get('summary') or result['method']['changes'])
        for decision in result.get('design_decisions', []):
            section(decision['question'])
            add('采用', decision['choice'])
            add('选择理由', decision['rationale'])
            add('针对本场景的改造', decision['adaptation'])
            add('原文依据', decision['evidence_ids'])
        section('与 idea 的关系')
        add('与已有工作的差异', result['prior_art']['justification'])
        for response in result.get('review_responses', []):
            add('回应讨论', response['issue'])
            add('采用的处理', response['change'])
            add('原因', response['reason'])
    elif stage == 'review':
        add('问题与动机', result['motivation_assessment']['reason'])
        for item in result.get('issues', []):
            add('设计讨论', item['issue'])
            add('改进办法', item['action'])
    text = '\n\n'.join(lines)
    return citations.text(text, compact=True) if citations else text


def idea_markdown(candidate):
    """Lead with the idea; technical references support it without an experiment plan."""
    proposal = candidate['proposal']
    spec = candidate.get('spec') or {}
    motivation = spec.get('motivation', proposal.get('motivation', {}))
    method = spec.get('method', {})
    claim = spec.get('novelty_claim', {})
    lines = ['### ' + proposal['title'], '']
    def add(label, value):
        if value:
            lines.extend(['**' + label + '：** ' + str(value), ''])
    lines.extend(['#### 第一部分 · Background → Existing methods → Possible problem → Motivation → Idea', '',
                  argument_markdown(motivation, proposal, include_intervention=not spec,
                      idea_core=spec.get('idea_core', proposal.get('idea_core', {}))), ''])
    add('与已有工作的差异', claim.get('claim') or spec.get('prior_art', {}).get('justification'))
    if not spec:
        return '\n'.join(lines)
    lines.extend(['#### 第二部分 · Idea → Method · 技术参考', ''])
    axes = spec.get('design_axes') or candidate.get('design_search_plan', {}).get('design_axes', [])
    if axes:
        lines.extend([design_axes_markdown(axes), ''])
    by_id = {a['id']: a['question'] for a in axes}
    for decision in spec.get('design_decisions', []):
        add('对应技术问题', '；'.join(by_id[i] for i in decision.get('axis_ids', []) if i in by_id))
        add('可借鉴的技术', decision['choice'])
        add('为什么适合', decision['rationale'])
        add('如何用于这个 idea', decision['adaptation'])
        add('来源', '、'.join(decision.get('evidence_ids', [])))
    add('参考路线 · 怎样共同实现 Idea' if axes else '参考路线', method.get('summary') or '\n'.join(method.get('changes', [])))
    # Specific impossible inputs need an alternative in the design, not a status badge.
    for item in spec.get('feasibility', {}).get('required_signals', []):
        if item.get('availability') == 'unavailable':
            add('实施替代', item['name'] + '当前不可用；' + item['substitute'])
    return '\n'.join(lines)


def error_summary(error):
    """Turn operational failures into a next action in the terminal."""
    import re
    from .backend_errors import RetryExhausted
    message = str(error)
    if isinstance(error, RetryExhausted):
        return message
    timeout = re.search(r'exceeded the ([0-9.]+)s task timeout', message)
    if timeout:
        seconds = float(timeout.group(1))
        suggested = max(300, int(seconds * 1.5 / 60 + 1) * 60)
        return (f'本次模型调用超过 {seconds / 60:.1f} 分钟，已停止等待。已保存的分析可以继续。\n'
                f'可用 /budget timeout_s {suggested} 延长单次等待，再输入 /run；/budget 查看剩余总预算。')
    return message
