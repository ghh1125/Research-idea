"""Explicit synthetic backend for offline product tests, never a model fallback."""
from __future__ import annotations

import json
from copy import deepcopy
from dataclasses import replace
from .backend_types import BackendResult
from .problem_reviews import REVIEW_STAGES

DEMO_TOPIC = "演示：长上下文中证据冲突的诊断实验（合成资料，不是研究结论）"
DEMO_PAPERS = [
    {"id": "demo-source-a", "title": "SYNTHETIC DEMO A — evidence conflict", "authors": [], "year": None, "url": "", "source": "synthetic_demo", "content_kind": "notes",
     "text": "This is a synthetic demonstration, not a scientific paper.\nIn a hypothetical task, conflicting passages can lead to inconsistent answers even when both passages are supplied.\nNo experiments were performed and no performance numbers are available."},
    {"id": "demo-source-b", "title": "SYNTHETIC DEMO B — diagnostic controls", "authors": [], "year": None, "url": "", "source": "synthetic_demo", "content_kind": "notes",
     "text": "This is a synthetic demonstration, not a scientific paper.\nA hypothetical diagnostic could keep retrieval fixed while varying contradiction and passage order.\nThese statements illustrate data flow only and do not establish novelty or effectiveness."},
]


def demo_design_plan(*, technical=True):
    """Synthetic planning fixture; these are not literature-derived findings."""
    axes = [
        {'id': 'relations', 'question': '怎样保留文本证据之间的关系？',
         'why_needed': '只有保留关系，才能讨论证据齐全时为什么仍发生使用错误。',
         'required_function': '在不使用答案标签的情况下表达支持、冲突与适用条件。',
         'search_directions': ['文本关系表示', '条件性知识表示']},
        {'id': 'use', 'question': '怎样让回答过程使用这些条件关系？',
         'why_needed': '关系记录需要参与推理，才能作用于候选提出的信息使用问题。',
         'required_function': '根据可见条件组织证据，使回答依据可追溯到对应关系。',
         'search_directions': ['条件推理', '证据约束生成']},
    ] if technical else []
    return {'research_question': 'How can supplied evidence support conditional reasoning?',
            'scope': 'Synthetic planning example, not a scientific finding.', 'design_axes': axes,
            'research_routes': [] if technical else [
                {'id': 'information', 'question': 'Is necessary information available?', 'why_relevant': 'Information access can limit the goal.'},
                {'id': 'use', 'question': 'Can available information be used reliably?', 'why_relevant': 'Information use is a different possible obstacle.'}],
            'queries': [{'query': query, 'purpose': 'mechanism', 'rationale': reason,
                         'axis_ids': [axis] if technical else [],
                         'route_ids': [] if technical else ['information' if axis == 'relations' else 'use']}
                        for query, axis, reason in [
                            ('text evidence relation representation', 'relations', 'Find relation representations.'),
                            ('conditional evidence reasoning generation', 'use', 'Find ways to use conditional evidence.')]],
            'assumptions': ['Synthetic demonstration only.']}


class DemoBackend:
    name = "demo-synthetic"

    def generate(self, task):
        payload = json.loads(task.prompt.split("BEGIN_RESEARCH_DATA\n", 1)[1].split("\nEND_RESEARCH_DATA", 1)[0])
        from .research_context import expand_task_payload
        payload = expand_task_payload(payload)
        refs = [e["id"] for e in payload.get("evidence", [])]
        papers = [p["id"] for p in payload.get("papers", [])]
        if task.stage == 'interpret_research':
            output = {'mode': 'explore', 'goal': payload['topic'],
                      'goal_sources': [{'message_id': 'topic', 'quote': payload['topic']}],
                      'concerns': [], 'relationships': [], 'interpretation': '合成演示：探索研究方向。'}
        elif task.stage == 'frame_question':
            model = payload['problem_model']
            chosen = {c['opportunity_id'] for c in model['selected_problems']}
            cases = [c for c in model['opportunities'] if c['id'] in chosen]
            entries = [a['entry'] for a in payload.get('argument_handoff', []) if a.get('entry')]
            output = dict(title='合成演示：' + cases[0]['question'],
                background=model['research_frame']['literature_logic'],
                existing_methods='\n\n'.join(a['name'] + '：' + a['achieved_progress'] for a in model['approach_landscape']),
                problem='\n\n'.join(c['prior_art_delta'] + c['bottleneck_hypothesis'] + c['derivation'] for c in cases),
                motivation='\n\n'.join(c['why_it_matters'] + c['research_need'] for c in cases),
                research_claim='我们希望弄清：' + '；'.join(c['question'] for c in cases),
                idea_card=dict(background=model['research_frame']['literature_logic'],
                    existing_methods=cases[0]['prior_art_delta'], problem=cases[0]['question'],
                    motivation=cases[0]['why_it_matters'], idea=cases[0]['research_need'],
                    takeaway=cases[0]['bottleneck_hypothesis']),
                why_tractable=' '.join(e['access'] + e['why_informative'] for e in entries),
                why_priority='；'.join(c['selection_reason'] for c in model['selected_problems']),
                assessment=dict(judgment='模型可能看到了两条信息，却选错了适用条件。',
                    confidence='low', basis='两条相反的结论可能各有适用范围，单看相关性无法分辨。',
                    assumption='还需要知道模型实际收到的内容是否完整。',
                    revisit_if='如果缺少决定适用范围的那句话，应当先看信息在哪里丢失。', evidence_ids=[]),
                closest_work_ids=papers, evidence_ids=refs)
        elif task.stage == 'compare_ideas':
            ids = [row['case_id'] for row in payload['cases']]
            output = dict(
                findings=[dict(case_id=key, gain='能看清检索遗漏和依据误用的区别。',
                               risk='输入记录不完整时可能分不清。', evidence_ids=refs[:1]) for key in ids],
                priority_ids=ids, reason='合成演示材料无法区分几组的优先级。',
                switch_if='若能查到当时输入，优先研究可直接核对的判断。',
                upside_id=ids[0], upside_reason='合成示例中，这个方向可能改变补充资料的决定。')
        elif task.stage == 'score_idea':
            output = {
                'learning': dict(
                    if_supported='若资料齐全时仍用错条件，就值得检查模型怎样选择依据。',
                    if_refuted='若补齐资料后错误就消失，应先追查检索漏掉了什么。',
                    decisive_signal='从实际输入记录核对两条依据是否同时可见，遗漏和误用对资料齐全时的错误有不同预期。',
                    inconclusive='只保存检索列表，看不到送给模型的原文，就分不清两种原因。'),
                'assessment': dict(judgment='区分查不到资料和用错资料，会改变下一步的研究选择。',
                    confidence='medium', basis='前者要改进检索，后者即使补齐材料也可能继续选错。',
                    assumption='两种原因在现有记录里未必能区分。',
                    revisit_if='如果记录不保留实际输入，就需要降低对可研究性的评价。', evidence_ids=[]),
                'overall': '6', 'rationale': '合成演示分数，仅用于展示如何阅读评分。',
                'importance': dict(score='7', reason='知道答错的原因会改变补充资料的决定。'),
                'novelty': dict(score='5', reason='合成材料不支持实际的新意判断。'),
                'reasoning': dict(score='6', reason='需要分开证据可见和证据适用两件事。'),
                'tractability': dict(score='6', reason='原始输入可供核对，但不能直接看到模型的判断。'),
                'comparisons': [], 'objection': '资料齐全时答对，也可能只用了排列线索。',
                'improvement': '把核心问题说成模型能否分清相反结论各自适用的条件。'}
        elif task.stage in REVIEW_STAGES:
            overview = {
                'review_prior_work': '拿到全部资料后，选择依据和受排列影响仍是两个不同问题。',
                'review_tractability': '要区分两种解释，需要同时知道资料内容和实际呈现顺序。',
                'review_significance': '就算回答稳定了，采用的依据也可能一直不适用。',
                'review_alternatives': '同样的顺序变化可能同时改变可见内容和阅读位置。',
            }
            output = {'findings': [], 'cross_case_insight': '合成演示：' + overview[task.stage]}
            for card in payload['comparison_cards']:
                competing = card['competing_explanation']
                finding = dict(opportunity_id=card['id'], reading_question='', sources=[])
                if task.stage == 'review_prior_work':
                    finding.update(upside=card['what_changes'], challenge=competing['alternative'],
                                   implication=competing['distinction'])
                elif task.stage == 'review_tractability':
                    finding.update(upside=card['entry']['signal'], challenge=card['entry']['fragile_assumption'],
                                   implication=card['entry']['why_informative'])
                elif task.stage == 'review_significance':
                    finding.update(upside=card['what_changes'],
                                   challenge='如果模型一直选错依据，单看回答稳定性就会误判。',
                                   implication='先弄清依据是否适用，才能解释顺序变化造成的影响。')
                else:
                    thread = next(p for p in payload['peer_findings'] if p['opportunity_id'] == card['id'])
                    peer = (thread.get('focus_roles') or ['review_tractability'])[0]
                    finding.update(responds_to=peer, upside=thread['opinions'][peer]['upside'],
                                   challenge='顺序改变也可能让一条来源被截断，模型根本没看见它。',
                                   implication='若实际输入仍然完整，截断就解释不了回答的变化。')
                finding['assessment'] = dict(judgment=overview[task.stage],
                    confidence='low' if task.stage == 'review_tractability' else 'medium',
                    impact='supporting' if task.stage == 'review_significance' else 'pivotal',
                    basis=finding['upside'], assumption=finding['challenge'],
                    revisit_if='如果原始输入里少了关键资料，应优先追查缺失发生在哪一步。')
                output['findings'].append(finding)
        elif task.stage == 'plan_problem_reading':
            output = {'reason': '合成演示不执行真实检索。', 'requests': [], 'citation_targets': []}
        elif task.stage == 'reconsider_problems':
            output = {'pool': deepcopy(payload['previous_pool']), 'case_updates': [], 'changes': []}
            output['pool'].setdefault('cross_paper_synthesis', [])
        elif task.stage in {'discuss_direction', 'discuss_question'}:
            output = {'answer': '已保留当前问题，可以继续讨论或 /continue。',
                      'memory_updates': [], 'research_requests': [], 'reasoning_updates': [], 'updated_intent': [], 'discussion_focus': []}
            output.update({'updated_pool': []} if task.stage == 'discuss_direction' else
                          {'updated_problems': [], 'selected_problems': [], 'updated_background': []})
        elif task.stage == 'plan_search':
            output = demo_design_plan(technical=payload.get('purpose') == 'technical_design')
        elif task.stage == "screen_papers":
            output = {'selection_summary': 'Synthetic selection for workflow demonstration.',
                'selected': [{'paper_id': p['id'], 'reason': 'Synthetic topic-related source.',
                              'reading_question': 'Which synthetic statement illustrates the workflow?',
                              'reading_role': 'method', 'route_ids': [r['id'] for r in payload.get('discovery_plan', {}).get('research_routes', [])]}
                             for p in payload['papers'][:payload['max_papers']]]}
        elif task.stage == 'read_problem_source':
            base = DemoBackend.generate(self, replace(task, stage='extract')).output
            output = {**base, 'reading_points': [dict(role='research_impact',
                text='合成材料仅演示已有回应怎样进入问题讨论，不构成研究结论。',
                information_type='reasoned_inference', observation_indices=['0'] if base['observations'] else [])]}
        elif task.stage == "extract":
            lines = [x for x in payload["excerpt"].splitlines() if len(x) >= 15]
            output = {"observations": [{"statement": "合成资料提出一个待检验的诊断场景；没有实测结果。", "quote": lines[1] if len(lines) > 1 else lines[0], "kind": "author_claim", "conditions": "synthetic example only", "source_section": "demo paragraph"}]}
        elif task.stage.startswith('opening_'):
            angle = {'prior': '要区分找齐资料和用对资料。', 'evidence': '可以核对模型真正收到的原文。',
                     'value': '答错的原因会改变补充材料的决定。', 'alternative': '输入也可能被截断。',
                     'score': '两种解释指向不同的改进方向。'}[task.stage[8:]]
            output = {'findings': [dict(proposal_id=p['id'], reason=angle,
                consequence=p['entry_reason'], evidence_ids=refs,
                **({'score': '6'} if task.stage == 'opening_score' else {}))
                for p in payload['proposals']]}
        elif task.stage == 'brainstorm_ideas':
            output = DemoBackend.generate(self, replace(task, stage='explore_problems')).output
            seed = output['problem_seeds'][-1]
            seed['entry_reason'] = '同一份材料改变位置后，模型也许转而依赖另一条依据。'
            seed.update(premise='获取到的材料可能相同。', competing_explanation='输入可能被截断。',
                        decisive_condition='完整保留所有原句。', available_signal='实际输入和位置。',
                        paper_ids=papers, evidence_ids=refs)
            output = {'problem_seeds': [seed]}
        elif task.stage == 'merge_directions':
            pool = DemoBackend.generate(self, replace(task, stage='explore_problems')).output
            origins = [dict(direction_id=s['id'], reason=s['entry_reason'],
                proposal_ids=[c['id'] for c in payload['proposals'] if c['question'] == s['question']])
                for s in pool['problem_seeds']]
            used = {pid for item in origins for pid in item['proposal_ids']}
            output = dict(pool=pool, origins=origins, deferred=[
                dict(proposal_id=p['id'], reason='演示只深入讨论与当前研究目标直接相关的两条线索。')
                for p in payload['proposals'] if p['id'] not in used])
        elif task.stage in {'group_argument', 'group_revision'}:
            output = DemoBackend.generate(self, replace(task, stage='deepen_problem')).output
            case = output['opportunity']
            output.update(claim=case['bottleneck_hypothesis'],
                grounding=dict(kind='inference', starting_point=case['prior_art_delta'],
                               reason=case['derivation'], evidence_ids=refs))
            if task.stage == 'group_revision':
                output['reply'] = '先确认材料是否完整，再讨论采用哪条依据。'
                output['claim'] = '在材料完整时，' + output['claim']
        elif task.stage == 'group_brainstorm':
            order = payload['opportunity_id'] == 'order'
            output = dict(opportunity_id=payload['opportunity_id'], premise='输入中可能包含相反的说法。',
                insight='只改变排列顺序也可能改变选择。' if order else '模型可能认错了结论的适用对象。',
                alternative='输入也可能被截断。', decisive_condition='全部原句都已进入输入。',
                available_signal='保留下来的原句及位置。', evidence_ids=refs)
        elif task.stage == 'group_exchange':
            output = dict(opportunity_id=payload['opportunity_id'], questions=[
                dict(target_id=other, contrast='两种解释都可能产生相同的回答。',
                     question=('如果每次都选错同一条依据，顺序稳定还有意义吗？' if other == 'order'
                               else '如果适用条件没有变，为什么调换顺序会改变回答？'),
                     evidence_ids=refs) for other in payload['targets']])
        elif task.stage == 'group_defense':
            output = dict(opportunity_id=payload['opportunity_id'],
                replies=[dict(from_id=q['from_id'], reply='材料完整时，依据是否适用和位置影响可以分开讨论。',
                              effect='同时保留依据是否适用的判断。', evidence_ids=refs)
                         for q in payload['questions']],
                position='revise', final_claim=payload['assigned'],
                revision='把完整输入作为比较的前提。', remaining_assumption='需要能看到完整输入。', evidence_ids=refs)
        elif task.stage == 'panel_brainstorm':
            output = dict(perspectives=[dict(opportunity_id=item['opportunity_id'],
                    strongest_case=item['final_claim'], blind_spot='材料不完整也可能带来相同表现。')
                for item in payload['defenses']],
                connecting_insight='回答不受顺序影响，依然可能稳定地用错依据。',
                deciding_condition='如果材料完整，判断应随适用条件变化。', evidence_ids=refs)
            if len(payload['defenses']) > 1:
                ids = {x['opportunity_id'] for x in payload['defenses']}
                output['joint_seed'] = [dict(from_id='order', target_id='conflict',
                    question='什么时候模型会拿排列顺序代替适用条件？',
                    interaction='模型也许只在分不清哪条规则适用时，才依赖它在材料中的位置。',
                    prediction='如果写清适用对象，调换顺序的影响应当变小。', evidence_ids=refs)
                    ] if {'conflict', 'order'} <= ids else []
        elif task.stage == 'route_feedback':
            output = {'routes': [dict(message_id=m['id'], recipients=[g['id'] for g in payload['teams']],
                                      reason='合成演示，提醒各组复核共同前提。') for m in payload['messages']]}
        elif task.stage == 'group_contribution':
            order = payload['opportunity_id'] == 'order'
            output = dict(opportunity_id=payload['opportunity_id'],
                contribution='可以保持材料内容不变，只调换位置。' if order else '同一个答案在不同适用对象上可能对错相反。',
                revision='看换序是否改变被采用的原句。' if order else '先分清适用对象容易混淆和清楚的情况。',
                counterexample='如果位置代表时间，调换顺序本身会改变语义。' if order else '如果题目没有指定对象，可能两种回答都合理。',
                signal='保留发给模型的完整原句及实际顺序。' if order else '核对题目和原文各自写明的对象。', evidence_ids=refs)
        elif task.stage == 'panel_synthesis':
            case = dict(id=payload['candidate_id'], question='模型分不清规则适用对象时，会改用排列顺序选答案吗？',
                basis='research_hypothesis', problem_origin='emerging_problem', research_route_ids=[],
                derivation='两份资料都在时，模型仍得判断哪条适合眼前的人。条件难分时，模型可能转而选择排在前面的说法。',
                bottleneck_hypothesis='模型也许会拿先后顺序代替对适用对象的判断。',
                why_it_matters='这决定了回答不稳定时，该调整资料排序，还是先把规则适用对象讲清楚。',
                prior_art_delta='把资料找全能保证两条规则都出现，却没告诉我们模型在哪些情况下才会依赖位置。',
                research_need='弄清模型什么时候会拿顺序代替对适用条件的判断。', evidence_ids=refs, closest_work_ids=papers)
            prediction='若两条规则的适用对象写得更清楚，换序带来的答案变化就会减少。'
            entry = dict(signal='答案采用了哪条规则。', access='对照原文适用对象、实际输入顺序和回答引用的原句。',
                why_informative='能分清先看到和实际选用。', fragile_assumption='顺序可能自带时间含义。', evidence_ids=refs)
            contrast = dict(closest_responses=[], alternative='模型总爱选第一条。', distinction=prediction,
                            what_changes=case['why_it_matters'], entry=entry)
            output = dict(reason='一组提醒我们看适用对象，另一组建议追踪回答实际用了哪句。能把两点放在同一次判断里。',
                candidates=[dict(opportunity=case, contrast=contrast, gain='能解释为什么有时换序会改口，有时却不受影响。', prediction=prediction)])
        elif task.stage in {'explore_problems', 'deepen_problem'}:
            base = DemoBackend.generate(self, replace(task, stage='map')).output
            if task.stage == 'explore_problems':
                output = {'background_logic': base['research_frame']['literature_logic'],
                          'cross_paper_synthesis': [],
                          'approach_landscape': base['approach_landscape'],
                          'problem_seeds': [{key: item[key] for key in (
                              'id', 'question', 'problem_origin', 'research_route_ids')}
                              | {'entry_reason': item['derivation']} for item in base['opportunities']]}
            else:
                seed = payload['problem_seed']
                case = deepcopy(next((item for item in base['opportunities'] if item['id'] == seed['id']),
                                     base['opportunities'][0]))
                case.update({key: seed[key] for key in ('id', 'question', 'problem_origin', 'research_route_ids')})
                entry = dict(signal='输入材料中是否已经写明了每个说法的适用条件。',
                    access='在演示材料中，把每条陈述的适用条件和当前问题逐一对应。',
                    why_informative='这样能区分条件没有给出，还是给出了却没有被正确使用。',
                    fragile_assumption='如果材料未标明条件，单看答案就无法分清两种原因。',
                    evidence_ids=[])
                contrast = dict(closest_responses=[], entry=entry, alternative='也可能是所需条件没有进入输入。',
                    distinction='条件齐全时，错误是否仍随证据的适用范围变化？',
                    what_changes='这会改变我们对继续补资料能否改善回答的判断。')
                if case['id'] == 'order':
                    entry.update(signal='相同材料在不同位置时被采用的情况。',
                        access='演示材料保留了原句和排列顺序，可以逐句核对回答采用了哪条陈述。',
                        why_informative='相同陈述在不同位置被采用的情况能反映顺序的影响。',
                        fragile_assumption='如果顺序本身表示时间，调换它会同时改变内容含义。')
                    contrast.update(alternative='错误也可能来自来源之间的冲突。',
                        distinction='内容和适用条件都相同，只换位置，判断是否仍会变化？',
                        what_changes='这会区分材料本身的分歧和排列带来的不稳定。')
                output = {'opportunity': case, 'revision_reason': '', 'contrast': contrast, 'explanation_comparison': [
                    dict(explanation='信息仍然缺少', how_it_arises='输入未覆盖所需条件',
                         strongest_response='补充相关来源', remaining_obstacle='来源之间的条件可能不同',
                         implication='区分资料不足和已有资料的使用困难', evidence_ids=refs)],
                    'response_analysis': [dict(approach='合成资料获取方法',
                    effective_response='补充最初缺少的资料', remaining_difficulty='怎样使用相互冲突的内容',
                    why_it_remains='获取内容本身不决定冲突时采用哪个条件；这里只演示数据流。')]}
        elif task.stage == "map":
            output = {"problem": "演示问题：区分检索遗漏与冲突处理失误。", "observations": ["输入是合成笔记，不提供经验证的现象。"], "competing_explanations": ["证据缺失", "证据冲突", "顺序影响"], "unresolved_questions": ["实际任务中是否存在该现象？"], "opportunity_types": ["unresolved_need", "emerging_problem"], "evidence_ids": refs}
            output['approach_landscape'] = [dict(name='获取资料', principle='检索相关内容', achieved_progress='提供原先缺少的资料', paper_ids=papers, evidence_ids=refs), dict(name='使用资料', principle='比较条件与证据关系', achieved_progress='合成笔记提供研究思路，没有真实测量', paper_ids=papers, evidence_ids=refs)]
            output['research_frame'] = {
                'user_goal': payload.get('topic') or '理解模型怎样更可靠地使用已有信息。',
                'literature_logic': '合成材料涉及两类解释：没有获得足够信息，以及没有用好已经获得的信息。这两类解释意味着不同的研究方向。',
                'research_question': '怎样分清信息缺失和信息使用困难，进而改善回答的可靠性？',
                'scope_connection': '合成笔记只演示推理流程；其中的任务不替代用户的总体研究目标，也不提供真实研究结论。'}
            output['opportunities'] = [
                {'id': key, 'question': question, 'basis': 'research_hypothesis',
                 'problem_origin': 'unresolved_need' if key == 'conflict' else 'emerging_problem',
                 'research_route_ids': [],
                 'derivation': ('合成场景希望回答可靠；检索已经能提供相关信息，但冲突材料仍可能使模型选错依据，继续增加信息不能解决如何使用它的问题。'
                     if key == 'conflict' else '合成场景为扩大信息覆盖而拼接更多来源，但拼接顺序可能改变回答，使完整资料仍无法稳定使用；单纯扩大覆盖没有消除这种顺序影响。'),
                 'bottleneck_hypothesis': bottleneck, 'why_it_matters': '若实际存在，可帮助解释已有证据为什么未被有效使用。',
                 'prior_art_delta': '演示把错误来源区分为可讨论的问题；合成材料不能证明科学创新。',
                 'research_need': need,
                 'evidence_ids': refs, 'closest_work_ids': papers}
                for key, question, bottleneck, need in [
                    ('conflict', '完整证据存在时，冲突关系如何影响回答？',
                     '我们怀疑相关性排序不足以说明冲突陈述中哪一条适用于当前问题，增加相关材料仍可能留下选择困难。',
                     '需要理解已有证据的适用条件怎样影响回答，才能分清何时应补充信息、何时应改善信息使用。'),
                    ('order', '相同证据的顺序为何影响回答？',
                     '我们怀疑更多来源拼接后，模型对信息位置的不同关注会改变实际使用的依据，即使完整内容没有变化。',
                     '需要弄清扩大信息覆盖时，怎样维持对关键内容的稳定使用，避免新增信息使回答更加依赖排列。')]]
            if 'problem_cases' in payload:
                output['opportunities'] = deepcopy(payload['problem_cases'])
                output['approach_landscape'] = deepcopy(payload['approach_landscape'])
                output['opportunity_types'] = list(dict.fromkeys(item['problem_origin'] for item in output['opportunities']))
            output['problem_comparisons'] = [dict(opportunity_id=item['id'],
                strongest_case=item['why_it_matters'], remaining_obstacle=item['bottleneck_hypothesis'],
                if_resolved=('知道该采用哪份资料后，排列仍可能影响回答。' if item['id'] == 'conflict' else
                             '即使顺序不影响结果，也可能稳定地选错依据。'),
                priority_reason='合成比较：根据对可靠回答的影响与其他问题比较；不表示真实研究结论。')
                for item in output['opportunities']]
            for comparison in output['problem_comparisons']:
                comparison['assessment'] = dict(
                    judgment=comparison['if_resolved'], confidence='medium',
                    basis=comparison['strongest_case'], assumption=comparison['remaining_obstacle'],
                    revisit_if='若实际输入中的来源不全，就先查清信息是在哪一步丢失的。',
                    evidence_ids=[])
            if payload.get('independent_reviews'):
                replies = {f['opportunity_id']: f for f in
                           payload['independent_reviews']['review_alternatives']['findings']}
                routes = {r['current_id']: r['previous_ids'] for r in payload['review_routes']}
                for comparison in output['problem_comparisons']:
                    ids = routes[comparison['opportunity_id']]
                    reply = replies[ids[0]] if ids else {}
                    comparison['review_decision'] = dict(comparison.pop('assessment'),
                        issue=reply.get('challenge', comparison['remaining_obstacle']),
                        judgment=reply.get('implication', comparison['strongest_case']))
            output['selected_problems'] = [
                {'opportunity_id': item['id'],
                 'selection_reason': '合成演示优先区分信息缺失与使用困难：这关系到已有资料能否支持可靠回答，单纯增加资料仍可能留下依据选择问题。'}
                for item in output['opportunities'][:payload.get('max_candidates', 1)]]
            output['formulation'] = []
            if payload.get('research_intent') and payload.get('problem_cases'):
                case = output['opportunities'][0]
                output['formulation'] = [dict(strategy='select', member_ids=[case['id']], scope_assessment=[],
                    opportunity=deepcopy(case), relationship_assessment='合成演示：比较独立问题。',
                    outcome=dict(target='回答能否采用适用的依据',
                                 same_signal='两条来源都出现在输入里，回答仍可能采用不适用的那条。',
                                 link='将回答给出的理由与原文写明的适用条件对照，才能区分选对依据与碰巧答对。'),
                    entry=deepcopy(payload['problem_contrasts'][case['id']]['entry']),
                    scope_reason='合成演示选择第一个问题，不表示科学判断。', concern_disposition=[
                        dict(concern_id=c['id'], treatment='central', reason='合成演示关联。')
                        for c in payload['research_intent']['concerns']])]
            if joint := payload.get('joint_idea'):
                case = next(c for c in output['opportunities'] if c['id'] == joint['id'])
                reason = '共同问题预期只有适用条件难分时，换序才容易使回答改变。单看回答稳定性会忽略稳定地用错依据。'
                output['joint_comparison'] = dict(strongest_original_id='conflict',
                    added_value=joint['gain'], limitation='顺序必须与时间含义分开。', reason=reason)
                output['selected_problems'] = [dict(opportunity_id=case['id'], selection_reason=reason)]
                if output['formulation']:
                    output['formulation'][0].update(member_ids=[case['id']], opportunity=case, scope_reason=reason,
                        entry=payload['problem_contrasts'][case['id']]['entry'])
        elif task.stage == "propose":
            candidates = []
            opportunities = {item['id']: item for item in payload['problem_model']['opportunities']}
            decisions = payload['problem_model'].get('selected_problems') or [
                {'opportunity_id': item['id'], 'selection_reason': '旧演示问题的构思。'}
                for item in payload['problem_model']['opportunities'][:payload['max_candidates']]]
            for decision in decisions:
                selected = opportunities[decision['opportunity_id']]
                title = '演示候选：' + selected['question']
                intervention = ('保持证据内容，随机交换段落顺序' if selected['id'] == 'order'
                                else '保持证据完整，改变冲突程度')
                candidates.append({"title": title, "problem": "诊断假想错误来源", "hypothesis": "待检验：输入证据的关系会影响答案稳定性。", "mechanism": "在信息保持可用时分离冲突或顺序因素。", "intervention": intervention, "prediction": "如果假设成立，控制条件之间会出现可重复差异。", "falsifier": "正确实现且测量充分时没有差异，或简单控制解释全部差异。", "evidence_ids": refs, "closest_work_ids": papers, "why_it_matters": "演示如何把假设转化为诊断，不宣称创新或有效。"})
                candidates[-1]['opportunity_id'] = selected['id']
                candidates[-1]['selection_reason'] = decision['selection_reason']
                candidates[-1]["motivation"] = {"basis": "research_hypothesis", "background": "多来源问答需要可靠地使用已经取得的证据。", "problem_observation": "合成笔记描述假想的证据冲突错误；尚无实测现象。", "evidence_ids": refs,
                    "problem_origin": selected['problem_origin'], "problem_derivation": selected['derivation'],
                    "existing_work": "合成场景中的现有做法通过检索向回答模型提供相关文本，以缓解信息缺失。",
                    "importance": "若实际存在，将影响依据多来源材料回答的可靠性；重要性仍待真实数据验证。",
                    "existing_approach_limit": "假设只增加检索无法区分证据缺失和冲突处理失误；尚需文献验证。",
                    "causal_explanation": selected.get('bottleneck_hypothesis', '候选解释：证据关系或顺序影响模型使用已有信息。'), "why_this_method": "固定检索与内容，对冲突或顺序作干预以区分原因。",
                    "research_need": selected.get('research_need', '因此需要在证据已经提供的条件下，弄清关系与顺序怎样影响使用过程，才能确定问题应从检索还是推理环节解决。'),
                    "expected_progress": "在限定条件下区分错误来源，形成可证伪解释；不是声称提升指标。",
                    "simplest_alternative": "随机交换顺序而不使用候选机制。", "necessity_test": "如果随机对照解释全部差异，则该机制没有额外解释力。"}
                candidates[-1]['positioning'] = [{'paper_id': p, 'addressed_problem': '合成材料提出证据冲突诊断。',
                    'remaining_question': '实际错误由缺失还是冲突引起？', 'contribution': '分离两类原因的可检验解释。',
                    'evidence_ids': [e['id'] for e in payload['evidence'] if e['paper_id'] == p]} for p in papers]
                candidates[-1]['feasibility_sketch'] = {
                    'inputs': '模型只接收问题和证据；参考答案只用于评测。',
                    'available_path': '先人工构造少量配对文本，通过普通文本生成接口比较输出，无需权重或 logits。',
                    'key_assumption': '输入变换保持任务语义，只改变研究因素。',
                    'first_check': '人工检查配对样本，确认随机变换不能解释全部差异。'}
                candidates[-1]['comparison_search'] = {'method_family': '证据使用与顺序', 'comparison_need': '离线演示不检索真实文献', 'acquisition_requests': [], 'queries': []}
                candidates[-1]['idea_core'] = {
                    'information_path': [],
                    'concrete_target': '合成资料中，同一问题的两条证据在结论上的冲突，以及证据出现的先后关系。',
                    'construction_path': '由资料中的陈述和条件组成配对输入，保留原句以核对内容是否变化；不让模型生成的判断充当真实标签。',
                    'capability_bridge': '固定已经取得的内容，只改变冲突或顺序，从回答变化中区分资料缺失与使用困难；这里提出解释，不宣称获得实测能力。',
                    'essential_difference': '相比继续增加检索内容，合成候选改变的是已有证据之间的关系，关注信息已提供时的使用困难；真实贡献仍需真实文献判断。'}
            output = {"candidates": candidates, "no_candidate_reason": ""}
        elif task.stage in {"develop", "refine"}:
            overlap_evidence = payload["evidence"][0] if payload["evidence"] else None
            comparisons = [{"dimension": dim, "prior_detail": "只有合成笔记，尚无真实论文方法细节。",
                "proposed_detail": "固定模型与检索条件，诊断证据冲突及顺序影响。", "relation": "unknown", "evidence_ids": []}
                for dim in ("problem", "mechanism", "information", "objective", "evaluation", "claim")]
            checks = [{"dimension": dim, "status": "unverified", "requirement": requirement, "evidence_ids": [],
                "verification_plan": plan, "failure_action": "先解决该前提；未解决时不开始正式实验。"}
                for dim, requirement, plan in [
                    ("data_access", "可合法访问包含冲突条件的数据", "检查数据许可和十个样本"),
                    ("inference_signal", "问题和证据可在推理时获得", "记录模型实际输入并检查答案泄漏"),
                    ("interface", "模型接受文本并返回可解析答案", "运行一个真实模型接口样本"),
                    ("learning_signal", "当前仅诊断，无训练监督", "核对实现未调用训练，评测答案仅进入评测器"),
                    ("compute", "预算覆盖配对推理", "测量十对样本的费用与时延，再估算总预算"),
                    ("evaluation", "变换保持任务语义且标签正确", "盲审成对样本并测试评测器"),
                    ("minimal_test", "小样本能测出所操纵因素", "先做人工验证与oracle诊断，不能当作部署方法"),
                ]]
            changes = ["实现输入条件变换器", "保存逐样本预测和条件标签"]
            if task.stage == "refine":
                changes.append("增加随机信号对照")
            output = {
                "design_axes": payload.get('design_search_plan', demo_design_plan()).get('design_axes', []),
                "design_decisions": [{'axis_ids': ['relations', 'use'], 'question': '怎样分离输入因素？', 'choice': '保持证据内容，做成对条件干预。',
                    'rationale': '直接操纵候选原因并观察预测变化。', 'adaptation': '将通用配对设计用于证据冲突。',
                    'alternative': '随机改变输入条件。', 'first_test': '先比较少量成对样本与随机对照。', 'evidence_ids': refs}],
                "review_responses": [{"issue": item['issue'], "decision": "adopt", "change": "增加随机信号对照", "reason": "区分机制收益与随机变化", "evidence_ids": []} for item in payload.get('review', {}).get('issues', [])],
                "motivation": payload["candidate"]["motivation"],
                "idea_core": payload["candidate"]["idea_core"],
                "method": {"summary": "固定模型与检索结果，只改变证据冲突程度或段落顺序；保存配对答案，比较错误与稳定性。先用随机变换作为简单对照，再判断专门干预是否有额外作用。", "base_implementation": "尚未选择；需要检查实际模型推理接口。", "changes": changes, "inputs": "问题、完整证据、条件标签；答案只供评测。", "outputs": "答案和逐样本诊断结果", "trainable_parameters": "不训练：首先诊断现象", "frozen_parameters": "模型参数保持不变", "objective": "不适用：无训练阶段", "supervision": "需要人工核对的评测答案；当前尚未获取", "inference_steps": ["构造匹配输入", "固定预算调用模型", "保存预测"], "resource_requirements": "未知，先测少量样本延迟与调用成本", "assumptions": [{"statement": "数据中存在可控制的证据冲突", "status": "unverified", "evidence_ids": [], "check": "人工检查样本并验证变换保留任务语义"}]},
                "prior_art": {"verdict": "uncertain", "justification": "合成资料不能支持查新结论。", "overlaps": [{"paper_id": (overlap_evidence or {}).get("paper_id", ""), "level": "topic", "covered_claim": "合成资料讨论相似主题", "evidence_ids": ([overlap_evidence["id"]] if overlap_evidence else []), "remaining_gap": "所有真实文献与机制仍待核查", "comparisons": comparisons}], "search_queries": ["long context conflicting evidence controlled evaluation"]},
                "novelty_claim": {"type": "explanation", "claim": "演示待检验解释：输入证据关系可能影响回答稳定性。", "changed_variable": "冲突程度或段落顺序", "observable_consequence": "内容固定时，配对条件之间的答案稳定性差异", "falsifier": "检查充分后没有差异，或简单控制解释全部差异", "nontriviality": "拟区分错误来源而非增加模块；真实贡献尚需文献与实验验证。"},
                "feasibility": {"checks": checks, "required_signals": [{"name": "问题与检索证据", "needed_at": "inference", "availability": "unverified", "evidence_ids": [], "acquisition_plan": "先取得并检查真实数据样本", "substitute": "没有合适样本则暂缓实验"}, {"name": "真实答案", "needed_at": "evaluation", "availability": "unverified", "evidence_ids": [], "acquisition_plan": "人工核对评测标签，禁止传入模型推理", "substitute": "缺少标签时只做人工诊断"}]},
                "validation": {"summary": "先人工检查少量成对样本，再用固定模型和预算比较原始输入、候选干预与随机对照。观察答案变化是否由研究因素解释。", "weakest_assumption": "输入变换真实操纵了待研究因素", "first_test": "人工检查成对样本，再运行固定预算的配对诊断。", "baselines": ["原始输入", "简单顺序随机化"], "controls": ["相同模型和预算", "真实答案不进入推理输入"], "positive": "只支持该设置下存在值得进一步验证的诊断信号。", "negative": "检查实现和测量能力，再判断是否削弱假设。", "inconclusive": "记录不确定性，不能直接否定方向。", "budget_estimate": "未测量；执行前确定样本量、模型和费用上限。"},
                "next_action": {"kind": "inspect_code", "description": "检查模型接口和数据条件变换器", "decision_impact": "确定关键输入与测量是否可获得。"},
            }
            if not overlap_evidence:
                output['prior_art']['overlaps'] = []
        elif task.stage == "review":
            needs_revision = "增加随机信号对照" not in payload["method_spec"]["method"]["changes"]
            output = {"verdict": "refine" if needs_revision else "continue", "issues": [{"severity": "important", "issue": "需要区分策略收益与随机选择带来的变化。", "evidence_ids": [], "action": "增加简单随机对照。"}] if needs_revision else [], "unresolved_questions": ["真实文献、数据和实测结果尚缺。"], "revision_instructions": "增加随机信号对照，保持原始问题。" if needs_revision else "", "next_action": {"kind": "revise" if needs_revision else "run_experiment", "description": "补充对照" if needs_revision else "在显式配置的实验环境运行诊断", "decision_impact": "区分方法机制与简单解释。"}}
            output["motivation_assessment"] = {"problem_significance": "unclear", "causal_link": "plausible", "progress": "unclear",
                "reason": "动机链可用于演示，但合成笔记不能证明真实问题的重要性或研究贡献。", "decisive_test": "先在真实样本确认问题，再比较干预与随机对照。"}
        else:
            raise ValueError(f"Unsupported demo stage {task.stage}")
        return BackendResult(output=output, usage={"synthetic": True, "cost_usd": None})
