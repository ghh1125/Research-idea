"""Small, explicit JSON Schema subset shared by prompts and local validators."""
from __future__ import annotations

from .problem_reviews import INDEPENDENT_STAGES
from .idea_score import DIMENSIONS, LEARNING
from .judgments import CONFIDENCE, IMPACT


def string(enum=None):
    schema = {"type": "string"}
    if enum is not None:
        schema["enum"] = list(enum)
    return schema


def array(items):
    return {"type": "array", "items": items}


def obj(**properties):
    return {"type": "object", "properties": properties, "required": list(properties), "additionalProperties": False}


STR = string()
STRINGS = array(STR)
JUDGMENT = dict(judgment=STR, confidence=string(CONFIDENCE), basis=STR, assumption=STR, revisit_if=STR)
ASSESSMENT = obj(**JUDGMENT, evidence_ids=STRINGS)
DESIGN_AXIS = obj(id=STR, question=STR, why_needed=STR, required_function=STR, search_directions=STRINGS)
RESEARCH_ROUTE = obj(id=STR, question=STR, why_relevant=STR)
INTENT_SOURCE = obj(message_id=STR, quote=STR)
RESEARCH_INTENT = obj(mode=string(['explore', 'refine', 'assess']), goal=STR,
    goal_sources=array(INTENT_SOURCE),
    concerns=array(obj(id=STR, statement=STR, kind=string(['need', 'hypothesis']), sources=array(INTENT_SOURCE))),
    relationships=array(obj(from_id=STR, to_id=STR,
        relation=string(['alternative', 'joint', 'depends_on', 'shared_cause']), reason=STR)),
    interpretation=STR)
PLAN_SEARCH = obj(research_question=STR, scope=STR,
    research_routes=array(RESEARCH_ROUTE), design_axes=array(DESIGN_AXIS),
    queries=array(obj(query=STR, purpose=string(["background", "motivation", "mechanism", "implementation", "evaluation", "counterevidence"]), rationale=STR, route_ids=STRINGS, axis_ids=STRINGS)),
    assumptions=STRINGS)
SCREEN_PAPERS = obj(selection_summary=STR,
    selected=array(obj(paper_id=STR, reason=STR, reading_question=STR, reading_role=string(["landscape", "method"]), route_ids=STRINGS)))
SKIM_PAPERS = obj(notes=array(obj(paper_id=STR,
    relevance=string(['direct', 'adjacent', 'unrelated', 'insufficient']),
    problem=STR, approach=STR, claimed_progress=STR, conditions=STR, connection=STR, reading_question=STR)))
LITERATURE_LANDSCAPE = obj(background=STR,
    approaches=array(obj(name=STR, principle=STR, achieved_progress=STR, paper_ids=STRINGS)),
    connections=array(obj(question=STR, reasoning=STR, paper_ids=STRINGS)),
    coverage=STR, supplement_queries=array(obj(query=STR, reason=STR,
        purpose=string(['strategy', 'lineage']))))
EVIDENCE = obj(observations=array(obj(statement=STR, quote=STR, kind=string(["reported_result", "author_claim", "limitation"]), conditions=STR, source_section=STR)))
READING_POINT = obj(role=string(['research_problem', 'prior_response', 'core_intuition',
    'input', 'information_source', 'processing', 'output', 'research_impact']),
    text=STR, information_type=string(['paper_claim', 'prior_literature', 'reasoned_inference', 'hypothesis']),
    observation_indices=STRINGS)
PROBLEM_SOURCE = obj(observations=EVIDENCE['properties']['observations'], reading_points=array(READING_POINT))
CLAIM_AUDIT = obj(
    paper_id=STR,
    reading_coverage=obj(experiments=string(["read", "partial", "unavailable"]),
        appendix=string(["read", "partial", "unavailable", "not_present"]), notes=STR),
    claims=array(obj(claim=STR, claim_evidence_ids=STRINGS,
        tested_scope=obj(tasks=STR, data=STR, models=STR, settings=STR, budget=STR),
        result_evidence_ids=STRINGS, warranted_conclusion=STR,
        limitations=STRINGS, confounds=STRINGS, missing_controls=STRINGS,
        support_judgment=string(["supported_within_tested_scope", "overstated", "not_established",
            "contradicted", "insufficient_evidence"]), next_reading=STRINGS)),
)
PROBLEM_ORIGINS = ('unresolved_need', 'emerging_problem')
OPPORTUNITY = obj(id=STR, question=STR, problem_origin=string(PROBLEM_ORIGINS), basis=string(["source_observation", "research_hypothesis"]),
    derivation=STR, bottleneck_hypothesis=STR, why_it_matters=STR, prior_art_delta=STR, research_need=STR,
    evidence_ids=STRINGS, closest_work_ids=STRINGS, research_route_ids=STRINGS)
MEMORY_UPDATES = array(obj(action=string(['add', 'replace', 'remove']),
    entry_id=STR, content=STR, source_message_id=STR, scope=string(['research', 'discussion', 'turn'])))
CHAT = obj(answer=STR, memory_updates=MEMORY_UPDATES)
DISCUSS_PROBLEM = obj(answer=STR, memory_updates=MEMORY_UPDATES,
    updated_problems=array(OPPORTUNITY),
    selected_problems=array(obj(opportunity_id=STR, selection_reason=STR)))
RESEARCH_FRAME = obj(user_goal=STR, literature_logic=STR, research_question=STR, scope_connection=STR)
APPROACH = obj(name=STR, principle=STR, achieved_progress=STR, paper_ids=STRINGS, evidence_ids=STRINGS)
CROSS_PAPER = obj(approach_names=STRINGS, shared_premise=STR, achieved_progress=STR,
    changing_condition=STR, possible_consequence=STR, paper_ids=STRINGS, evidence_ids=STRINGS)
PROBLEM_POOL = obj(background_logic=STR, approach_landscape=array(APPROACH),
    cross_paper_synthesis=array(CROSS_PAPER),
    problem_seeds=array(obj(id=STR, question=STR, problem_origin=string(PROBLEM_ORIGINS),
        entry_reason=STR, research_route_ids=STRINGS)))
RESEARCH_REQUEST = obj(question=STR, query=STR, paper_ids=STRINGS)
SOURCE_RELATION = string(['same_problem', 'shared_obstacle', 'information_access'])
REFERENCE_TARGET = obj(title=STR, source_paper_id=STR, source_quote=STR, question=STR)
PROBLEM_READING = obj(reason=STR,
    requests=array(obj(**RESEARCH_REQUEST['properties'], relation=SOURCE_RELATION)),
    citation_targets=array(REFERENCE_TARGET))
REASONING_NOTE = obj(kind=string(['user_objection', 'analysis_revision', 'open_question']),
    problem_id=STR, user_quote=STR, judgment=STR, reason=STR, revisit_when=STR,
    evidence_ids=STRINGS, replaces=STRINGS)
DISCUSSION_FOCUS = array(obj(question=STR, why_it_matters=STR))
DISCUSS_DIRECTION = obj(discussion_focus=DISCUSSION_FOCUS, answer=STR, memory_updates=MEMORY_UPDATES, updated_intent=array(RESEARCH_INTENT),
    updated_pool=array(PROBLEM_POOL), research_requests=array(RESEARCH_REQUEST),
    reasoning_updates=array(REASONING_NOTE))
IDEA_CARD = obj(background=STR, existing_methods=STR, problem=STR, motivation=STR,
                idea=STR, takeaway=STR)
FRAME_QUESTION = obj(title=STR, background=STR, existing_methods=STR, problem=STR,
    motivation=STR, research_claim=STR, why_tractable=STR, why_priority=STR,
    closest_work_ids=STRINGS, evidence_ids=STRINGS, assessment=ASSESSMENT, idea_card=IDEA_CARD)
RESEARCH_ENTRY = obj(signal=STR, access=STR, why_informative=STR, fragile_assumption=STR,
                     evidence_ids=STRINGS)
PROBLEM_CONTRAST = obj(
    closest_responses=array(obj(paper_id=STR, scope=STR, evidence_ids=STRINGS)),
    alternative=STR, distinction=STR, what_changes=STR, entry=RESEARCH_ENTRY)
DISCUSS_QUESTION = obj(discussion_focus=DISCUSSION_FOCUS, answer=STR, memory_updates=MEMORY_UPDATES,
    updated_problems=array(obj(**OPPORTUNITY['properties'], contrast=PROBLEM_CONTRAST)),
    selected_problems=DISCUSS_PROBLEM['properties']['selected_problems'],
    updated_intent=array(RESEARCH_INTENT), research_requests=array(RESEARCH_REQUEST),
    reasoning_updates=array(REASONING_NOTE),
    updated_background=array(obj(research_frame=RESEARCH_FRAME, approach_landscape=array(APPROACH))))
PROBLEM_CASE = obj(opportunity=OPPORTUNITY, revision_reason=STR, contrast=PROBLEM_CONTRAST,
    explanation_comparison=array(obj(explanation=STR, how_it_arises=STR,
        strongest_response=STR, remaining_obstacle=STR, implication=STR, evidence_ids=STRINGS)),
    response_analysis=array(obj(
    approach=STR, effective_response=STR, remaining_difficulty=STR, why_it_remains=STR)))
COMPARISON_FIELDS = dict(opportunity_id=STR, strongest_case=STR, remaining_obstacle=STR,
    if_resolved=STR, priority_reason=STR)
PROBLEM_COMPARISON = obj(**COMPARISON_FIELDS, assessment=ASSESSMENT)
FORMULATION = obj(strategy=string(['select', 'synthesize', 'reframe']), member_ids=STRINGS,
    opportunity=OPPORTUNITY, relationship_assessment=STR, scope_reason=STR,
    scope_assessment=array(ASSESSMENT),
    outcome=obj(target=STR, same_signal=STR, link=STR), entry=RESEARCH_ENTRY,
    concern_disposition=array(obj(concern_id=STR, treatment=string(['central', 'context', 'revised', 'deferred']), reason=STR)))
MAP = obj(formulation=array(FORMULATION), approach_landscape=array(APPROACH), research_frame=RESEARCH_FRAME, problem=STR, observations=STRINGS, competing_explanations=STRINGS, unresolved_questions=STRINGS,
    opportunity_types=array(string(PROBLEM_ORIGINS)), evidence_ids=STRINGS, opportunities=array(OPPORTUNITY),
    problem_comparisons=array(PROBLEM_COMPARISON),
    selected_problems=array(obj(opportunity_id=STR, selection_reason=STR)))
MOTIVATION = obj(basis=string(["source_observation", "research_hypothesis"]), background=STR, existing_work=STR,
    problem_origin=string(PROBLEM_ORIGINS), problem_derivation=STR,
    problem_observation=STR, evidence_ids=STRINGS, importance=STR, existing_approach_limit=STR,
    causal_explanation=STR, research_need=STR, why_this_method=STR, expected_progress=STR, simplest_alternative=STR, necessity_test=STR)
POSITIONING = obj(paper_id=STR, addressed_problem=STR, remaining_question=STR, contribution=STR, evidence_ids=STRINGS)
FEASIBILITY_SKETCH = obj(inputs=STR, available_path=STR, key_assumption=STR, first_check=STR)
INFORMATION_PATH = obj(information=STR, source=STR, construction=STR,
    reliability_basis=STR, error_handling=STR, applicability=STR, evidence_ids=STRINGS)
IDEA_CORE = obj(concrete_target=STR, construction_path=STR, information_path=array(INFORMATION_PATH),
                capability_bridge=STR, essential_difference=STR)
COMPARISON_SEARCH = obj(method_family=STR, comparison_need=STR,
    acquisition_requests=array(obj(information=STR, question=STR, paper_ids=STRINGS, search_terms=STRINGS)),
    queries=array(obj(query=STR, rationale=STR, time_scope=string(['recent', 'lineage']))))
PROPOSE = obj(candidates=array(obj(opportunity_id=STR, selection_reason=STR, title=STR,
    motivation=MOTIVATION, problem=STR, hypothesis=STR, idea_core=IDEA_CORE,
    comparison_search=COMPARISON_SEARCH,
    mechanism=STR, intervention=STR, prediction=STR, falsifier=STR,
    evidence_ids=STRINGS, closest_work_ids=STRINGS, why_it_matters=STR,
    positioning=array(POSITIONING), feasibility_sketch=FEASIBILITY_SKETCH)), no_candidate_reason=STR)
DESIGN_OPTION = obj(axis_ids=STRINGS, question=STR, source_technique=STR, shared_structure=STR, source_conditions=STR,
    adaptation=STR, why_it_helps=STR, simpler_alternative=STR, first_test=STR, evidence_ids=STRINGS)
DESIGN_TRANSFER = obj(paper_id=STR, options=array(DESIGN_OPTION), reading_gaps=STRINGS)
DESIGN_DECISION = obj(axis_ids=STRINGS, question=STR, choice=STR, rationale=STR, adaptation=STR,
    alternative=STR, first_test=STR, evidence_ids=STRINGS)
METHOD = obj(
    summary=STR, base_implementation=STR, changes=STRINGS, inputs=STR, outputs=STR,
    trainable_parameters=STR, frozen_parameters=STR, objective=STR,
    supervision=STR, inference_steps=STRINGS, resource_requirements=STR,
    assumptions=array(obj(statement=STR, status=string(["unverified", "source_supported"]), evidence_ids=STRINGS, check=STR)),
)
COMPARISON = obj(dimension=string(["problem", "mechanism", "information", "objective", "evaluation", "claim"]),
    prior_detail=STR, proposed_detail=STR, relation=string(["same", "different", "unknown"]), evidence_ids=STRINGS)
PRIOR = obj(verdict=string(["uncertain", "difference_supported", "covered"]), justification=STR,
    overlaps=array(obj(paper_id=STR, level=string(["topic", "problem", "mechanism", "core_claim"]), covered_claim=STR,
        evidence_ids=STRINGS, remaining_gap=STR, comparisons=array(COMPARISON))), search_queries=STRINGS)
NOVELTY = obj(type=string(["mechanism", "explanation", "boundary", "efficiency", "evaluation"]),
    claim=STR, changed_variable=STR, observable_consequence=STR, falsifier=STR, nontriviality=STR)
FEASIBILITY = obj(
    checks=array(obj(dimension=string(["data_access", "inference_signal", "interface", "learning_signal", "compute", "evaluation", "minimal_test"]),
        status=string(["source_supported", "unverified", "blocked", "not_applicable"]), requirement=STR,
        evidence_ids=STRINGS, verification_plan=STR, failure_action=STR)),
    required_signals=array(obj(name=STR, needed_at=string(["training", "inference", "evaluation"]),
        availability=string(["source_supported", "unverified", "unavailable"]), evidence_ids=STRINGS,
        acquisition_plan=STR, substitute=STR)),
)
VALIDATION = obj(summary=STR, weakest_assumption=STR, first_test=STR, baselines=STRINGS, controls=STRINGS,
    positive=STR, negative=STR, inconclusive=STR, budget_estimate=STR)
ACTION = obj(kind=string(["search", "read_source", "inspect_code", "run_experiment", "revise", "stop"]), description=STR, decision_impact=STR)
RESPONSE = obj(issue=STR, decision=string(["adopt", "adapt", "decline", "test"]), change=STR, reason=STR, evidence_ids=STRINGS)
DEVELOP = obj(design_axes=array(DESIGN_AXIS), method=METHOD, motivation=MOTIVATION, idea_core=IDEA_CORE, prior_art=PRIOR, novelty_claim=NOVELTY, feasibility=FEASIBILITY, validation=VALIDATION, next_action=ACTION,
              design_decisions=array(DESIGN_DECISION), review_responses=array(RESPONSE))
REVIEW = obj(verdict=string(["continue", "refine", "covered", "blocked"]),
    issues=array(obj(severity=string(["critical", "important", "minor"]), issue=STR, evidence_ids=STRINGS, action=STR)),
    unresolved_questions=STRINGS, revision_instructions=STR, next_action=ACTION,
    motivation_assessment=obj(problem_significance=string(["substantial", "limited", "unclear"]),
        causal_link=string(["plausible", "unsupported", "unclear"]), progress=string(["substantive", "incremental", "unclear"]), reason=STR, decisive_test=STR))
PAPER_CARD = obj(paper_id=STR, paper_type=string(["method", "empirical", "theory", "resource", "review", "mixed"]),
    framework=array(obj(dimension=string(["problem", "motivation", "insight", "method", "prior_work_delta", "experiment_design", "results", "conclusion_boundary", "idea_relevance"]),
        status=string(["source_supported", "analysis", "not_assessable", "not_applicable"]), summary=STR, evidence_ids=STRINGS)),
    components=array(obj(name=STR, function=STR, inputs=STR, outputs=STR, necessity=STR,
        assumptions=STRINGS, contribution_test=STR, evidence_ids=STRINGS)),
    experiments=array(obj(name=STR, tested_claim=STR, setup=STR, comparator=STR, controls=STR,
        reported_result=STR, supported_conclusion=STR, unsupported_inference=STR, evidence_ids=STRINGS, asset_ids=STRINGS)),
    author_limitations=array(obj(statement=STR, evidence_ids=STRINGS)),
    analyst_concerns=array(obj(concern=STR, evidence_ids=STRINGS, alternative_explanation=STR, discriminating_test=STR)),
    opportunities=array(obj(hypothesis=STR, evidence_ids=STRINGS, why_meaningful=STR, first_test=STR, falsifier=STR)),
    reading_gaps=STRINGS,
    followup_requests=array(obj(target_id=STR, question=STR, decision_impact=STR)))
SCHEMAS = {"plan_search": PLAN_SEARCH, "screen_papers": SCREEN_PAPERS, "extract": EVIDENCE, "read_section": EVIDENCE, "paper_card": PAPER_CARD, "design_transfer": DESIGN_TRANSFER,
    "inspect_source": EVIDENCE, "audit_claims": CLAIM_AUDIT, "explore_problems": PROBLEM_POOL,
    "deepen_problem": PROBLEM_CASE, "discuss_problem": DISCUSS_PROBLEM,
    "map": MAP, "propose": PROPOSE, "develop": DEVELOP, "refine": DEVELOP, "review": REVIEW}
SCHEMAS.update(plan_problem_reading=PROBLEM_READING, discuss_direction=DISCUSS_DIRECTION,
               discuss_question=DISCUSS_QUESTION, frame_question=FRAME_QUESTION)
SCHEMAS['interpret_research'] = RESEARCH_INTENT
SCHEMAS.update(skim_papers=SKIM_PAPERS, synthesize_landscape=LITERATURE_LANDSCAPE)
SCHEMAS['read_problem_source'] = PROBLEM_SOURCE
SCHEMAS['brainstorm_ideas'] = obj(problem_seeds=array(obj(
    **PROBLEM_POOL['properties']['problem_seeds']['items']['properties'],
    premise=STR, competing_explanation=STR, decisive_condition=STR, available_signal=STR,
    paper_ids=STRINGS, evidence_ids=STRINGS)))
OPENING_REVIEW = obj(findings=array(obj(proposal_id=STR, reason=STR,
    consequence=STR, evidence_ids=STRINGS)))
for role in ('prior', 'evidence', 'value', 'alternative'):
    SCHEMAS['opening_' + role] = OPENING_REVIEW
SCHEMAS['opening_score'] = obj(findings=array(obj(
    **OPENING_REVIEW['properties']['findings']['items']['properties'],
    score=string(str(i) for i in range(1, 11)))))
SCHEMAS['merge_directions'] = obj(pool=PROBLEM_POOL,
    origins=array(obj(direction_id=STR, proposal_ids=STRINGS, reason=STR)),
    deferred=array(obj(proposal_id=STR, reason=STR)))
GROUP_ARGUMENT = dict(**PROBLEM_CASE['properties'], claim=STR,
    grounding=obj(kind=string(['observation', 'inference']), starting_point=STR,
                  reason=STR, evidence_ids=STRINGS))
SCHEMAS['group_argument'] = obj(**GROUP_ARGUMENT)
SCHEMAS['group_brainstorm'] = obj(opportunity_id=STR, premise=STR, insight=STR,
    alternative=STR, decisive_condition=STR, available_signal=STR, evidence_ids=STRINGS)
SCHEMAS['group_revision'] = obj(**GROUP_ARGUMENT, reply=STR)
SCHEMAS['group_exchange'] = obj(opportunity_id=STR,
    questions=array(obj(target_id=STR, contrast=STR, question=STR, evidence_ids=STRINGS)))
SCHEMAS['group_defense'] = obj(opportunity_id=STR,
    replies=array(obj(from_id=STR, reply=STR, effect=STR, evidence_ids=STRINGS)),
    position=string(['keep', 'revise', 'yield']), final_claim=STR,
    revision=STR, remaining_assumption=STR, evidence_ids=STRINGS)
SCHEMAS['panel_brainstorm'] = obj(
    perspectives=array(obj(opportunity_id=STR, strongest_case=STR, blind_spot=STR)),
    connecting_insight=STR, deciding_condition=STR, evidence_ids=STRINGS)
SCHEMAS['route_feedback'] = obj(routes=array(obj(message_id=STR, recipients=STRINGS, reason=STR)))
JOINT_SEED = obj(from_id=STR, target_id=STR, question=STR, interaction=STR,
                 prediction=STR, evidence_ids=STRINGS)
SCHEMAS['group_contribution'] = obj(opportunity_id=STR, contribution=STR, revision=STR,
    counterexample=STR, signal=STR, evidence_ids=STRINGS)
SCHEMAS['panel_synthesis'] = obj(reason=STR, candidates=array(obj(
    opportunity=OPPORTUNITY, contrast=PROBLEM_CONTRAST, gain=STR, prediction=STR)))
JOINT_COMPARISON = obj(strongest_original_id=STR, added_value=STR, limitation=STR, reason=STR)
REVIEW_FINDING = obj(opportunity_id=STR, upside=STR, challenge=STR,
    implication=STR, reading_question=STR,
    assessment=obj(**JUDGMENT, impact=string(IMPACT)),
    sources=array(obj(paper_id=STR, evidence_ids=STRINGS, relation=SOURCE_RELATION)))
PROBLEM_REVIEW = obj(findings=array(REVIEW_FINDING), cross_case_insight=STR)
SCHEMAS.update({stage: PROBLEM_REVIEW for stage in INDEPENDENT_STAGES})
SCHEMAS['review_alternatives'] = obj(findings=array(obj(
    **REVIEW_FINDING['properties'], responds_to=string(INDEPENDENT_STAGES))), cross_case_insight=STR)

# Only a reviewed selection has a disagreement to account for. Both modes
# explain the priority decision once. Keep the existing reviewed field names.
REVIEW_DECISION = obj(issue=STR, **ASSESSMENT['properties'])
REVIEWED_MAP = obj(**{**MAP['properties'], 'problem_comparisons': array(
    obj(**COMPARISON_FIELDS, review_decision=REVIEW_DECISION))})
MARK = string(str(i) for i in range(1, 11))
SCHEMAS['compare_ideas'] = obj(
    findings=array(obj(case_id=STR, gain=STR, risk=STR, evidence_ids=STRINGS)),
    priority_ids=STRINGS, reason=STR, switch_if=STR, upside_id=STR, upside_reason=STR)
SCHEMAS['score_idea'] = obj(
    comparisons=array(obj(paper_id=STR, overlap=STR, difference=STR, evidence_ids=STRINGS)),
    objection=STR, learning=obj(**dict.fromkeys(LEARNING, STR)), assessment=ASSESSMENT,
    **{key: obj(score=MARK, reason=STR) for key in DIMENSIONS},
    overall=MARK, rationale=STR, improvement=STR)
SCHEMAS['reconsider_problems'] = obj(pool=PROBLEM_POOL,
    case_updates=array(PROBLEM_CASE),
    changes=array(obj(previous_ids=STRINGS, current_ids=STRINGS, reason=STR, evidence_ids=STRINGS)))


from .method_protocol import schemas as method_schemas
SCHEMAS.update(method_schemas(obj, array, string))


def task_schema(stage, payload):
    if stage.startswith('method_') and payload.get('evidence'):
        references = list(dict.fromkeys(e['id'] for e in payload['evidence']))
        return method_schemas(obj, array, string, references=references,
                              source_groups=payload.get('source_groups'))[stage]
    if stage == 'panel_brainstorm' and len(payload.get('defenses', [])) >= 2:
        return obj(**SCHEMAS[stage]['properties'], joint_seed=array(JOINT_SEED))
    if stage == 'map' and payload.get('independent_reviews'):
        if payload.get('joint_idea'):
            return obj(**REVIEWED_MAP['properties'], joint_comparison=JOINT_COMPARISON)
        return REVIEWED_MAP
    return SCHEMAS[stage]


def validate(value, schema, path="$", depth=0):
    if depth > 40:
        raise ValueError("Response nesting exceeds limit")
    kind = schema["type"]
    if kind == "object":
        if not isinstance(value, dict):
            raise ValueError(f"{path}: expected object")
        properties = schema["properties"]
        missing = set(schema["required"]) - set(value)
        extra = set(value) - set(properties)
        if missing or extra:
            raise ValueError(f"{path}: missing={sorted(missing)}, unexpected={sorted(extra)}")
        for key, child in properties.items():
            validate(value[key], child, path + "." + key, depth + 1)
    elif kind == "array":
        if not isinstance(value, list) or len(value) > 200:
            raise ValueError(f"{path}: expected array of at most 200 entries")
        for i, item in enumerate(value):
            validate(item, schema["items"], f"{path}[{i}]", depth + 1)
    elif kind == "string":
        if not isinstance(value, str) or len(value) > 50000:
            raise ValueError(f"{path}: expected string of at most 50000 characters")
        if "enum" in schema and value not in schema["enum"]:
            raise ValueError(f"{path}: invalid enum value")
    else:
        raise ValueError(f"Unsupported schema type: {kind}")
