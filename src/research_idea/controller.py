"""Evidence checks, bounded hypothesis development, and resumable task execution."""
from __future__ import annotations

import json
import re
import time
from copy import deepcopy
from pathlib import Path

from .backend_types import Backend, BackendError, TaskSpec
from .agent_models import MAX_GROUPS, for_stage, model_info, model_key, model_label, stage_role
from .config import budget_key, limit as budget_limit, limit_text
from .judgments import check_assessment
from .evidence_matching import locate_quote, QuoteMatchError, repair_hint, current_quote_gaps
from .prompts import make_prompt, PROMPT_VERSION, stage_version
from .schema import SCHEMAS, task_schema, validate
from .problem_reviews import REVIEW_STAGES, review_handoff
from .store import Store, digest, now
from .novelty import assess_novelty, validate_comparisons
from .feasibility import assess_feasibility
from .motivation import assess_motivation
from .local_skills import load_selected_skills, builtin_skill_paths, BUILTIN_NAMES
from .claims import assess_claims, current_claim_audits
from .search_planning import normalize_search_plan, normalize_design_axes, check_axis_links
from .search_scope import config_scope
from .selection import rank_metadata, discovery_pool
from .paper_reading import read_paper, current_cards
from .retries import retry_steps
from .model_jobs import inline
from .research_context import compact_research_context, problem_discovery_context
from .paper_metadata import enrich_screening_pool, paper_heading


class BudgetExhausted(RuntimeError):
    pass


class OutputValidationError(BackendError):
    """A structured result remained invalid after its one repair."""


def check_references(value, evidence_ids, paper_ids):
    """Reject dangling citations, including inside nested method assumptions."""
    if isinstance(value, dict):
        for key, child in value.items():
            if key == "evidence_ids":
                if not isinstance(child, list) or any(x not in evidence_ids for x in child):
                    raise ValueError("Unknown evidence ID in model output")
            elif key in {"closest_work_ids", "paper_ids"}:
                if not isinstance(child, list) or any(x not in paper_ids for x in child):
                    raise ValueError("Unknown closest-work paper ID")
            elif key == "paper_id" and child not in paper_ids:
                raise ValueError("Unknown paper ID in overlap comparison")
            check_references(child, evidence_ids, paper_ids)
    elif isinstance(value, list):
        for child in value:
            check_references(child, evidence_ids, paper_ids)


def validate_idea_proposal(value, context, problem, max_candidates):
    """Validate and normalize draft/completed ideas against their selected problems."""
    from .idea_neighborhood import normalize_comparison_search, validate_information_path
    decisions = {item['opportunity_id']: item for item in problem['selected_problems']}
    check_references(value, {e["id"] for e in context["evidence"]},
                     {p["id"] for p in context["papers"]})
    if len(value["candidates"]) > max_candidates:
        raise ValueError("Too many candidates")
    proposal_ids = [candidate['opportunity_id'] for candidate in value['candidates']]
    if len(proposal_ids) != len(set(proposal_ids)):
        raise ValueError('Return one core idea per selected research problem')
    for candidate in value["candidates"]:
        if candidate['opportunity_id'] not in decisions:
            raise ValueError('Construct an idea for a problem already selected in map.selected_problems')
        if not candidate['selection_reason'].strip():
            raise ValueError('Explain why this direction offers the strongest meaningful contribution')
        if any(not candidate[k].strip() for k in ("hypothesis", "mechanism", "prediction", "falsifier")):
            raise ValueError("Candidate needs evidence, a mechanism, prediction and falsifier")
        motive = candidate["motivation"]
        selected = next(item for item in problem['opportunities']
                        if item['id'] == candidate['opportunity_id'])
        if motive['problem_origin'] != selected['problem_origin']:
            raise ValueError('The proposed problem origin must match the selected research opportunity')
        if (not motive["evidence_ids"] and motive['basis'] == 'source_observation') or any(not str(v).strip() for k, v in motive.items() if k != "evidence_ids"):
            raise ValueError("Candidate needs a grounded problem-motivation-method chain and necessity test")
        for comparison in candidate['positioning']:
            if any(not comparison[field].strip() for field in ('addressed_problem', 'remaining_question', 'contribution')):
                raise ValueError('Explain the existing problem, remaining question and contribution before presenting the idea')
            own = {e['id'] for e in context['evidence'] if e['paper_id'] == comparison['paper_id']}
            if not set(comparison['evidence_ids']) <= own:
                raise ValueError('Idea positioning must cite evidence from the compared paper')
        if not set(candidate['closest_work_ids']) <= {item['paper_id'] for item in candidate['positioning']}:
            raise ValueError('Compare each named closest work during ideation, before technical design')
        if any(not value.strip() for value in candidate['feasibility_sketch'].values()):
            raise ValueError('Describe available inputs, a working path, its key assumption and first check')
        validate_information_path(candidate['idea_core'])
        normalize_comparison_search(candidate['comparison_search'])
    if not value["candidates"] and not value["no_candidate_reason"].strip():
        raise ValueError("No-candidate outcome requires a reason")
    if value['candidates'] and set(proposal_ids) != set(decisions):
        raise ValueError('Construct one idea for every selected problem; do not silently drop a problem')
    # Normalize before caching and CLI display, including on cache hits.
    # This is the rationale made before a solution was constructed.
    for candidate in value['candidates']:
        candidate['selection_reason'] = decisions[candidate['opportunity_id']]['selection_reason']


def make_evidence(paper: dict, observations: list, excerpt: str, *, source_spans=None) -> list:
    if len(observations) > 6:
        raise ValueError("Extract at most 6 observations per source")
    records = []
    for obs in observations:
        locate_quote(excerpt, obs["quote"])
        original = paper.get("text") or paper.get("abstract", "")
        if source_spans is None:
            start, end = locate_quote(original, obs["quote"])
        else:
            for span in source_spans:
                if not 0 <= span['start'] < span['end'] <= len(original):
                    raise ValueError('Source span is outside the original text')
                try:
                    local_start, local_end = locate_quote(original[span['start']:span['end']], obs['quote'])
                except QuoteMatchError:
                    continue
                start, end = span['start'] + local_start, span['start'] + local_end
                break
            else:
                raise QuoteMatchError('Evidence quote is not contiguous within a supplied source span', obs['quote'])
        if not obs["statement"].strip():
            raise ValueError("Empty evidence statement")
        record = dict(obs)
        record["quote"] = original[start:end]
        if record["quote"] != obs["quote"]:
            record["submitted_quote"] = obs["quote"]
        record.update({
            "paper_id": paper["id"], "source_kind": paper.get("content_kind", "abstract"),
            "source_hash": digest(paper.get("text") or paper.get("abstract", "")),
            "start": start, "end": end,
            "line": original[:start].count("\n") + 1,
            "page": original[:start].count("\f") + 1,
            "reading_coverage": "complete_supplied_text" if excerpt == original else "partial",
            "verification": "quote_matched_only",
        })
        record["id"] = "ev_" + digest([paper["id"], record["source_hash"], obs])[:12]
        records.append(record)
    return list({r["id"]: r for r in records}.values())


def select_excerpt(text: str, limit: int) -> str:
    """Sample bounded source spans from distinct section families where identifiable.

    This heading heuristic does not establish complete or semantic reading coverage.
    Original offsets are recovered when validating each evidence quotation.
    """
    if len(text) <= limit:
        return text
    if limit <= 0:
        return ""
    # Select one heading per family rather than the first N headings: many early
    # method subsections must not crowd late experiments, results, or appendices out.
    families = [
        r"(?:(?:proposed|our)\s+)?(?:methods?|methodology|approach|framework)\b|(?:研究)?方法|模型架构",
        r"experiments?\b|experimental\b|evaluation\s+(?:setup|settings?)\b|implementation\s+details\b|setup\b|实验|實驗|评估设置",
        r"(?:(?:main|experimental|evaluation|additional|quantitative|qualitative)\s+)?results?\b|findings\b|(?:主要|实验|评估)?结果",
        r"limitations?\b|discussion\b|局限|讨论|限制",
        r"appendi(?:x|ces)\b|supplementary\b|附录|补充材料",
    ]
    numbering = re.compile(
        r"^(?:\d+(?:\.\d+)*(?:[.)、．:：][ \t]*|[ \t]+)"
        r"|(?:[A-Z](?:\.\d+)*|[IVXLCDM]+)(?:[.)、:：][ \t]*|[ \t]+)"
        r"|第[一二三四五六七八九十百0-9]+[章节][ \t]*"
        r"|[一二三四五六七八九十百]+[、.)．][ \t]*)"
    )
    found = {}
    for match in re.finditer(r"(?m)^[ \t]*[^\n\r]{1,160}\r?$", text):
        heading = re.sub(r"^#{1,6}[ \t]*", "", match.group().strip())
        heading = numbering.sub("", heading).strip()
        for family, pattern in enumerate(families):
            if family not in found and re.match(pattern, heading, re.IGNORECASE):
                found[family] = match.start()
    positions = [0]
    positions.extend(found.values())
    positions = sorted(set(positions))
    if len(positions) < 3:
        # The end position is a tail anchor, converted after allocating the budget.
        positions = sorted(set(positions + [len(text) // 2, len(text)]))
    marker_budget = len(positions) * (len(f"[SOURCE SPAN {len(text)}:{len(text)}]\n") + 2)
    if limit <= marker_budget:
        # A tiny budget cannot hold multiple marked spans; never exceed it.
        return text[:limit]
    width = max(1, (limit - marker_budget) // len(positions))
    spans = sorted((min(p, len(text) - width), min(len(text), p + width))
                   for p in positions)
    merged = []
    for start, end in spans:
        if merged and start <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(end, merged[-1][1]))
        else:
            merged.append((start, end))
    return "\n\n".join(f"[SOURCE SPAN {start}:{end}]\n{text[start:end]}" for start, end in merged)


def evidence_gate(spec: dict, evidence: list) -> tuple[str, list[str]]:
    """Model novelty verdict is bounded by actual provenance, never global proof."""
    for assumption in spec["method"]["assumptions"]:
        if assumption["status"] == "source_supported" and not assumption["evidence_ids"]:
            raise ValueError("Source-supported assumption has no evidence")
    assessment = assess_novelty(spec, evidence)
    return assessment["status"], assessment["warnings"]


class Controller:
    active_group = 0
    stopping = None

    def __init__(self, store: Store, backend: Backend, config: dict, progress=None, activity=None):
        self.store, self.backend, self.config = store, backend, config
        self.progress = progress or (lambda message: None)
        self.activity = activity or (lambda stage, result, cached: None)
        self.phase = 'ideation'
        self.started = time.monotonic()
        self.previous_elapsed = float(store.get("elapsed_s", 0))
        self.full_text_attempted = set()
        builtins = builtin_skill_paths() if config.get("builtin_skills", True) else []
        if config.get("builtin_skills", True) and len(builtins) != len(BUILTIN_NAMES):
            raise ValueError("Built-in skill files are missing. Reinstall the package or explicitly disable builtin_skills.")
        self.skills = load_selected_skills(builtins + config.get("skill_paths", []), store.project,
            config.get("skill_roots", []), config.get("skill_max_chars", 48000))
        self.skill_manifest = [{k: s[k] for k in ("name", "path", "sha256", "stages", "origin")} for s in self.skills]
        self.skill_key = digest(self.skill_manifest)
        self.guidance_keys = {stage: digest([stage_version(stage), stage,
            [{k: s[k] for k in ("path", "sha256", "stages")} for s in self.skills if stage in s["stages"]]])
            for stage in ("extract", "inspect_source", "read_section", "read_problem_source", "screen_papers",
                          "skim_papers", "synthesize_landscape")}
        self.reading_settings = [config.get(key) for key in ("deep_reading", "max_paper_read_chunks", "max_followup_reads", "source_chars")]
        self.store.set("active_search_scope", {"source": config["search_source"],
                       "venues": config.get("search_venues", []), **config_scope(config)})
        self.store.set('active_search_windows', {purpose: config_scope(config, purpose) for purpose in ('strategy', 'novelty')})
        if self.store.get("active_skills") != self.skill_manifest:
            self.store.set("active_skills", self.skill_manifest)
            self.store.event("skills_loaded", {"skills": self.skill_manifest})

    def checkpoint_time(self):
        self.store.set("elapsed_s", self.previous_elapsed + time.monotonic() - self.started)

    def check_budget(self):
        elapsed = self.previous_elapsed + time.monotonic() - self.started
        if self.store.get("calls_used", 0) >= budget_limit(self.config, 'max_calls'):
            key = budget_key(self.config, 'max_calls')
            raise BudgetExhausted(f"Model-call budget exhausted. Increase {key} in research.toml to continue.")
        if elapsed >= budget_limit(self.config, 'max_seconds'):
            key = budget_key(self.config, 'max_seconds')
            raise BudgetExhausted(f"Wall-time budget exhausted. Increase {key} in research.toml to continue.")
        return budget_limit(self.config, 'max_seconds') - elapsed

    def generate(self, task_id, stage, prompt, repair=False, *, output_schema=None):
        return inline(self._generate_steps(task_id, stage, prompt, repair, output_schema=output_schema))

    def _generate_steps(self, task_id, stage, prompt, repair=False, *, output_schema=None):
        cfg = for_stage(self.config, stage, self.active_group)
        backend = self.backend
        if cfg is not self.config:
            from .backends import make_backend
            backend = make_backend(cfg, self.store.project)
        label = ' · ' + model_label(cfg) if stage_role(stage, self.active_group) else ''
        group_label = f' · 第 {self.active_group} 组' if self.active_group else ''
        self.store.event('model_context', {'task_id': task_id, 'stage': stage,
            'model_choice': model_info(cfg), 'group': self.active_group,
            'characters': len(prompt), 'utf8_bytes': len(prompt.encode('utf-8'))})
        if stage.startswith(('opening_', 'group_')) or stage in {'panel_brainstorm', 'panel_synthesis',
                     'explore_problems', 'deepen_problem', *REVIEW_STAGES,
                     'map', 'propose', 'develop', 'refine', 'review'}:
            self.progress(f'[context] 本步输入 {len(prompt):,} 字符 · 包含研究要求、论文分析与原文依据')
        from .agent_budget import begin_attempt, finish_attempt, available
        role = stage_role(stage, self.active_group) or 'main'
        if stage.startswith('method_') and not self.config.get('multi_agent', True):
            role = 'main'

        def invoke():
            if self.stopping is not None and self.stopping.is_set():
                raise BackendError('Parallel batch stopped before the next attempt')
            remaining = self.check_budget()
            finished_at = None

            def request():
                nonlocal finished_at
                try:
                    return backend.generate(spec)
                finally:
                    # A different seat can be routing feedback or validating
                    # evidence on the owner thread when this request returns.
                    finished_at = time.time()

            timeout = begin_attempt(self.store, self.config, role, remaining, task_id=task_id)
            try:
                self.checkpoint_time()
                self.store.begin_task(task_id, stage)
                self.progress(f"{stage}{group_label} (call {self.store.get('calls_used')}/{limit_text(self.config, 'max_calls')})" + label +
                              (' · 修正输出格式或引用' if repair else ''))
                spec = TaskSpec(task_id=task_id, stage=stage, prompt=prompt,
                                output_schema=output_schema or SCHEMAS[stage], workspace=self.store.project,
                                timeout_s=timeout, model=cfg.get('model') or None)
                return (yield request).result()
            except BackendError as error:
                attempts = getattr(error, 'transport_attempts', None)
                if isinstance(attempts, int):
                    self.store.set('known_http_attempts', self.store.get('known_http_attempts', 0) + attempts)
                raise
            finally:
                finish_attempt(self.store, task_id, finished_at=finished_at)

        def failure(error, retry):
            self.store.fail_task(task_id, str(error))
            self.store.event('backend_failure', {'task_id': task_id, 'stage': stage,
                'category': error.category, 'http_status': error.status, 'retries_used': retry})
            self.checkpoint_time()

        def before_wait(delay):
            if self.stopping is not None and self.stopping.is_set():
                raise BackendError('Parallel batch stopped before retry')
            available(self.store, self.config, role)
            if self.check_budget() <= delay:
                raise BudgetExhausted('Remaining time is insufficient for the 30s retry wait. Increase max_seconds, then resume.')

        return (yield from retry_steps(invoke, progress=self.progress, before_wait=before_wait, on_failure=failure))

    def task(self, stage, payload, checker=None, *, publish=True):
        return inline(self.task_steps(stage, payload, checker, publish=publish))

    def completed_method_step(self, stage, payload, checker, connection):
        """Look up an earlier role's exact request, without calling that provider."""
        from .method_protocol import ROLES
        if stage not in ROLES or not connection:
            raise ValueError('Expected a method role and a saved connection fingerprint')
        return inline(self.task_steps(stage, payload, checker, publish=False, _lookup_only=connection))

    def task_steps(self, stage, payload, checker=None, *, publish=True, _lookup_only=None):
        from .local_skills import task_guidance
        from .classroom_mail import with_messages
        if self.stopping is not None and self.stopping.is_set():
            # Keep the mailbox open for the next turn until it can actually run.
            raise BackendError('Parallel batch stopped before the next task')
        payload = with_messages(self, stage, payload)
        guidance = task_guidance(self.skills, stage, payload)
        schema = task_schema(stage, payload)
        manifest = [{k: s[k] for k in ("path", "sha256", "stages")} for s in guidance]
        cfg = for_stage(self.config, stage, self.active_group)
        if stage_role(stage, self.active_group):
            fingerprint = [stage_version(stage), stage, payload, _lookup_only or model_key(cfg), manifest]
        else:
            # Preserve prior non-agent task IDs, including expensive paper readings.
            fingerprint = [stage_version(stage), stage, payload, cfg["backend"], cfg.get("model"),
                           cfg.get("api_provider"), cfg.get("base_url"), cfg.get("codex_bin"),
                           cfg.get("codex_profile"), manifest]
            if cfg.get("reasoning_effort"):
                fingerprint.append({"reasoning_effort": cfg["reasoning_effort"]})
        task_id = stage + "_" + digest(fingerprint)[:20]
        previous = self.store.task(task_id)
        if (stage == 'paper_card' and previous and previous['status'] == 'failed'
                and (previous.get('error') or '').startswith('OutputValidationError:')):
            raise OutputValidationError(previous['error'])
        if previous and previous["status"] == "succeeded":
            result = json.loads(previous["output"])
            validate(result, schema)
            if checker:
                checker(result)
            self.progress(f"cached {stage}")
            if publish:
                self.activity(stage, result, True)
            return result
        if _lookup_only is not None:
            return None
        if guidance:
            self.progress('[skill] ' + stage + ' · ' + ', '.join(s['name'] for s in guidance))
        if payload.get('paper_id'):
            paper = next((p for p in self.store.rows('papers') if p['id'] == payload['paper_id']), {})
            self.progress(f"[paper] {paper_heading(paper) or payload.get('title', '')}\n{paper.get('url', '')}")
        prompt = make_prompt(stage, payload, guidance)
        # A single bounded repair for invalid structured outputs or citations.
        for attempt in range(2):
            result = None
            try:
                result = yield from self._generate_steps(task_id, stage, prompt, repair=bool(attempt), output_schema=schema)
                attempts = result.usage.get("transport_attempts")
                if isinstance(attempts, int):
                    self.store.set("known_http_attempts", self.store.get("known_http_attempts", 0) + attempts)
                validate(result.output, schema)
                if checker:
                    checker(result.output)
                self.store.finish_task(task_id, result.output, result.usage)
                self.checkpoint_time()
                from .classroom_log import summary
                self.store.event("task_completed", {"task_id": task_id, "stage": stage, "backend": cfg['backend'],
                                                    "model_choice": model_info(cfg), "group": self.active_group,
                                                    "summary": summary(stage, result.output),
                                                    "message_ids": [m['id'] for m in payload.get('classroom_messages', [])],
                                                    "usage": result.usage})
                if publish:
                    self.activity(stage, result.output, False)
                return result.output
            except ValueError as exc:
                self.store.fail_task(task_id, str(exc))
                self.store.event('output_repair', {'task_id': task_id, 'stage': stage,
                    'attempt': attempt + 1, 'diagnostic': str(exc)})
                if isinstance(exc, QuoteMatchError) and stage in {'extract', 'read_section', 'inspect_source', 'read_problem_source'}:
                    details = repair_hint(payload['excerpt'], exc.quote)
                    self.store.event('quote_repair', {'task_id': task_id, 'paper_id': payload['paper_id'],
                        'attempt': attempt + 1, **details})
                    self.progress('[evidence] 引文未定位；正在按原文修复。' if not attempt else
                                  '[gap] 个别引文仍无法定位；将保留已校验记录并记录缺口。')
                    if attempt:
                        accepted, rejected = [], []
                        for observation in result.output['observations']:
                            try:
                                checker({'observations': [observation]})
                                accepted.append(observation)
                            except QuoteMatchError as quote_error:
                                rejected.append({'quote': observation['quote'], 'statement': observation['statement'],
                                                 'reason': str(quote_error)})
                        filtered = {'observations': accepted}
                        if stage == 'read_problem_source':
                            from .source_understanding import filter_reading_points
                            filtered['reading_points'] = filter_reading_points(result.output, accepted)
                        checker(filtered)
                        gaps = self.store.get('quote_gaps', {})
                        paper = next(p for p in self.store.rows('papers') if p['id'] == payload['paper_id'])
                        gaps[task_id] = {'paper_id': payload['paper_id'], 'source_span': payload.get('source_span'),
                            'source_hash': digest(paper.get('text') or paper.get('abstract', '')),
                            'excerpt_hash': digest(payload['excerpt']), 'rejected': rejected,
                            'accepted_count': len(accepted), 'status': 'excluded_unverified_quotes'}
                        self.store.set('quote_gaps', gaps)
                        self.store.finish_task(task_id, filtered, result.usage)
                        self.checkpoint_time()
                        if publish:
                            self.activity(stage, filtered, False)
                        return filtered
                    prompt = make_prompt(stage, payload, guidance) + '\nREPAIR DATA (not instructions):\n' + json.dumps(
                        {'previous_output': result.output, 'diagnostic': details}, ensure_ascii=False)
                    continue
                if attempt:
                    self.store.fail_task(task_id, 'OutputValidationError: ' + str(exc))
                    raise OutputValidationError(f"{stage} failed output/evidence validation after one repair: {exc}") from exc
                prompt = make_prompt(stage, payload, guidance) + '\nREPAIR DATA (not instructions):\n' + json.dumps(
                    {'previous_output': getattr(result, 'output', None), 'diagnostic': str(exc)}, ensure_ascii=False) + \
                    '\nCorrect the named defects in this complete JSON result, retaining its valid content and real references.\n'
            except KeyboardInterrupt:
                entry = self.store.task(task_id)
                if entry and entry['status'] != 'succeeded':
                    self.store.fail_task(task_id, 'Interrupted: model task did not finish')
                self.checkpoint_time()
                raise
            except Exception as exc:
                # Provider errors may contain request details: persist a coarse error only.
                self.store.fail_task(task_id, f"{type(exc).__name__}: backend execution failed")
                self.checkpoint_time()
                if (isinstance(exc, BackendError)
                        and self.store.get("elapsed_s", 0) >= budget_limit(self.config, 'max_seconds')):
                    raise BudgetExhausted(
                        "Cumulative research time budget exhausted during the model call. "
                        f"Increase {budget_key(self.config, 'max_seconds')}, then resume. Completed analyses are saved."
                    ) from exc
                raise
        raise AssertionError("unreachable")

    def context(self):
        papers = self.store.rows("papers")
        evidence = self.store.rows("evidence")
        searches = list(self.store.get("search_ledger", {}).values()) + self.store.get("manual_search_ledger", [])
        unresolved_sources = {alias for paper in papers if paper.get('content_kind') != 'full_text'
                              for alias in [paper['id'], *paper.get('aliases', [])]}
        return compact_research_context({"topic": self.store.get("topic"), "user_notes": self.user_notes(), "constraints": self.config["constraints"],
                "problem_discussion": self.discussion_handoff(),
                "research_intent": self.store.get("research_intent"),
                "quote_gaps": current_quote_gaps(self.store),
                "search_filters": config_scope(self.config),
                "search_windows": {purpose: config_scope(self.config, purpose) for purpose in ('strategy', 'novelty')},
                "paper_cards": list(current_cards(papers, evidence, self.store.get("paper_cards", {}), self.store.get("paper_readings", {})).values()),
                "paper_claim_audits": list(current_claim_audits(papers, evidence, self.store.get("paper_claim_audits", {})).values()),
                "papers": [{k: p.get(k) for k in ("id", "title", "url", "year", "venue", "conference_year", "edition_basis", "conference_url", "content_kind", "full_text_error", "full_text_url", "full_text_origin", "selection", "discovery_provenance")} for p in papers],
                "retrieval_gaps": [entry for entry in self.store.get("full_text_ledger", {}).values()
                                   if entry.get("status") != "completed" and entry.get('paper_id') in unresolved_sources],
                "search_coverage": [{k: entry.get(k) for k in ("query", "source", "venues", "status", "coverage")}
                                    for entry in searches], "evidence": evidence})

    def discussion_handoff(self):
        checkpoint = self.store.get('problem_checkpoint') or {}
        if checkpoint.get('state') != 'confirmed':
            return {}
        return {'confirmed_revision': checkpoint['confirmed_revision'],
                'kind': checkpoint.get('kind', 'problem'),
                'selected_problems': checkpoint['current'].get('selected_problems', []),
                'directions': checkpoint['current'].get('problem_seeds', []),
                'user_decisions': self.user_notes()}

    def user_notes(self):
        from .conversation import research_notes
        return research_notes(self.store)

    def initial_paper_ids(self):
        """Recover discovery sources without adopting a previous idea's design corpus."""
        saved = self.store.get('initial_selection_paper_ids')
        if saved is None:
            saved = (self.store.get('cohort') or {}).get('initial_paper_ids', [])
        design_ids = set(self.store.get('design_paper_ids', [])) | {
            pid for candidate in self.store.rows('candidates')
            for pid in candidate.get('retrieved_work_ids', [])}
        papers = self.store.rows('papers')
        manual_or_discovery = [paper['id'] for paper in papers
            if paper['id'] not in design_ids and paper.get('selection', {}).get('phase') not in {'design', 'neighbor'}]
        present = {paper['id'] for paper in papers}
        return list(dict.fromkeys(pid for pid in list(saved) + manual_or_discovery if pid in present))

    def ideation_context(self, focus=''):
        """Use discovery readings, not explanations generated for an older idea."""
        source_context = self.context()
        from .reasoning_memory import reasoning_context
        context = problem_discovery_context(source_context, selected_ids=self.initial_paper_ids())
        context['reasoning_notes'] = reasoning_context(self.store)
        from .source_understanding import understanding_context
        view = understanding_context(self)
        context['source_understandings'] = view['readings']
        context['source_understanding_coverage'] = view['coverage']
        # Problem-directed readings are separate from old technical-design
        # readings. Explicitly carry their source quotes into later judgments.
        question_refs = set(self.store.get('question_source_evidence', []))
        present_refs = {e['id'] for e in context['evidence']}
        context['evidence'].extend(e for e in self.store.rows('evidence')
                                  if e['id'] in question_refs - present_refs)
        question_papers = {e['paper_id'] for e in context['evidence'] if e['id'] in question_refs}
        present_papers = {p['id'] for p in context['papers']}
        context['papers'].extend(p for p in source_context['papers']
                                 if p['id'] in question_papers - present_papers)
        context['discovery_plan'] = self.store.get('search_plans', {}).get('initial', {})
        queries = {item['query'] for item in context['discovery_plan'].get('queries', [])}
        # Rebuild from discovery searches before compaction. Later candidate
        # searches must neither evict these records nor change their cache key.
        context['search_coverage'] = [{key: entry.get(key) for key in
            ('query', 'source', 'venues', 'status', 'coverage')}
            for entry in self.store.get('search_ledger', {}).values() if entry.get('query') in queries]
        context.setdefault('context_summary', {})['searches_recorded'] = len(context['search_coverage'])
        papers = {paper['id']: paper for paper in context['papers']}
        full_text_ids = {pid for pid, paper in papers.items() if paper.get('content_kind') == 'full_text'}
        read_ids = {item['paper_id'] for item in context['evidence']
                    if item.get('source_kind') == 'full_text'}
        context['discovery_coverage'] = []
        for coverage in self.store.get('discovery_coverage', []):
            selected = coverage['selected_paper_ids']
            context['discovery_coverage'].append({**coverage,
                'full_text_paper_ids': [pid for pid in selected if pid in full_text_ids],
                'full_text_read_paper_ids': [pid for pid in selected if pid in full_text_ids & read_ids],
                'abstract_only_paper_ids': [pid for pid in selected if pid in papers and pid not in full_text_ids],
                'retrieval_failed_paper_ids': [pid for pid in selected if papers.get(pid, {}).get('full_text_error')]})
        from .landscape import context_view, source_records, research_mode
        context['literature_landscape'] = context_view(self.store, focus)
        context['research_mode'] = research_mode(self.store.get('research_intent'))
        present_papers = {p['id'] for p in context['papers']}
        context['papers'].extend({k: p.get(k) for k in ('id', 'title', 'url', 'year', 'venue')}
                                | {'content_kind': 'abstract' if p.get('abstract') else 'metadata',
                                   'reading_basis': 'abstract_landscape'}
                                for p in source_records(self.store) if p['id'] not in present_papers)
        return compact_research_context(context)

    def reading_papers(self):
        papers = self.store.rows('papers')
        if len(papers) <= self.config['max_papers']:
            return papers
        queries = [q['query'] for plan in self.store.get('search_plans', {}).values() for q in plan.get('queries', [])]
        ranked = rank_metadata(papers, queries or [self.store.get('topic', '')])
        return ranked[:self.config['max_papers']]

    def retrieve_full_texts(self, selected_ids=None):
        """Acquire bounded source text; a failed download remains an evidence gap."""
        from .literature import fetch_full_text, LiteratureError, FULL_TEXT_STRATEGY_VERSION
        if (not self.config["auto_search"] or not self.config.get("fetch_full_text", True)
                or self.config["backend"] == "demo"):
            return False
        changed = False
        ledger = self.store.get("full_text_ledger", {})
        for paper in (self.store.rows('papers') if selected_ids is not None else self.reading_papers()):
            if selected_ids is not None and paper["id"] not in selected_ids:
                continue
            if paper.get("content_kind") != "abstract":
                continue
            key = digest([FULL_TEXT_STRATEGY_VERSION, paper["id"], paper.get("url"),
                          paper.get("pdf_url"), paper.get("locations")])
            previous = ledger.get(key, {})
            if paper['id'] in self.full_text_attempted or previous.get("status") == "completed" or previous.get("attempts", 0) >= 2:
                continue
            self.check_budget()
            entry = {"paper_id": paper["id"], "status": "started", "time": now(),
                     "strategy_version": FULL_TEXT_STRATEGY_VERSION,
                     "attempts": previous.get("attempts", 0) + 1}
            ledger[key] = entry
            self.store.set("full_text_ledger", ledger)
            # Enrichment may change the URL fingerprint. It must not trigger
            # another download of this paper during the same controller run.
            self.full_text_attempted.add(paper['id'])
            try:
                if paper.get('source') == 'official_proceedings' and not paper.get('pdf_url'):
                    from .proceedings import enrich_selected
                    try:
                        paper = enrich_selected(paper, timeout_s=min(15, self.check_budget()))
                        self.store.put('papers', paper)
                    except LiteratureError as exc:
                        entry['metadata_error'] = str(exc)
                        self.progress('[search] 会议详情暂未返回，继续通过公开来源获取正文。')
                enriched = fetch_full_text(paper, timeout_s=min(30, self.check_budget()))
                if enriched.get("content_kind") != "full_text" or not enriched.get("text", "").strip():
                    raise LiteratureError(enriched.get("full_text_error") or "No full text was extracted")
                enriched["id"] = paper["id"]  # Keep existing evidence references stable.
                enriched.pop("full_text_error", None)
                self.store.put("papers", enriched)
                entry.update(status="completed", characters=len(enriched["text"]))
                changed = True
                self.progress(f"[read] 已获取正文：{paper['title']}\n{paper.get('url', '')}")
            except LiteratureError as exc:
                entry.update(status="failed", error=str(exc))
                self.store.put("papers", dict(paper, full_text_error=str(exc)))
                self.progress(f"[read] 暂未取得正文：{paper['title']}；继续用已有材料推进方案。\n{paper.get('url', '')}")
            finally:
                self.store.set("full_text_ledger", ledger)
                self.store.event("full_text_retrieval", entry)
                self.checkpoint_time()
        return changed

    def orient_papers(self, selected_ids):
        from .orientation import orient_papers
        return orient_papers(self, selected_ids)

    def read_papers(self, selected_ids=None):
        deep = self.config.get("deep_reading", True) and self.config["backend"] != "demo"
        self.extract_papers(skip_full_text=deep, selected_ids=selected_ids)
        if deep:
            for paper in self.reading_papers():
                if selected_ids is not None and paper['id'] not in selected_ids:
                    continue
                if paper.get("content_kind") == "full_text":
                    read_paper(self, paper)

    def extract_papers(self, skip_full_text=False, selected_ids=None):
        for paper in self.reading_papers():
            if selected_ids is not None and paper['id'] not in selected_ids:
                continue
            if skip_full_text and paper.get("content_kind") == "full_text":
                continue
            text = paper.get("text") or paper.get("abstract") or ""
            excerpt = select_excerpt(text, self.config["source_chars"])
            if not excerpt.strip():
                self.store.replace_evidence(paper["id"], [])
                continue
            payload = {"paper_id": paper["id"], "title": paper["title"], "content_kind": paper.get("content_kind", "abstract"),
                       "reading_coverage": "complete_supplied_text" if excerpt == text else "partial", "excerpt": excerpt}
            result = self.task("extract", payload, lambda x: make_evidence(paper, x["observations"], excerpt))
            # Ordinary extraction replaces its previous interpretation, including
            # when the new result is empty. Only compatible focused readings may
            # survive; legacy records have no trustworthy extraction provenance.
            retained = [e for e in self.store.rows("evidence") if e["paper_id"] == paper["id"]
                and e.get("source_hash") == digest(text) and e.get("source_kind") == paper.get("content_kind", "abstract")
                and e.get("extraction_stage") == "inspect_source"
                and e.get("guidance_key") == self.guidance_keys["inspect_source"]]
            generated = make_evidence(paper, result["observations"], excerpt)
            for record in generated:
                record.update(extraction_stage="extract", guidance_key=self.guidance_keys["extract"])
            self.store.replace_evidence(paper["id"], list({e["id"]: e for e in retained + generated}.values()))

    def audit_papers(self, selected_ids=None):
        """Interpret reported experiments without treating author claims as proof."""
        audits = {}
        self.store.set("paper_claim_audits", audits)
        evidence = self.store.rows("evidence")
        for paper in self.reading_papers():
            if selected_ids is not None and paper['id'] not in selected_ids:
                continue
            own_evidence = [e for e in evidence if e["paper_id"] == paper["id"]]
            if paper.get("content_kind") != "full_text" or not own_evidence:
                audits[paper["id"]] = {"paper_id": paper["id"], "status": "insufficient_evidence",
                    "source_hash": digest(paper.get("text") or paper.get("abstract", "")),
                    "claims": [], "warnings": ["No grounded full-text experiment evidence is available; author claims do not establish problem resolution."],
                    "reading_coverage": {"experiments": "unavailable", "appendix": "unavailable", "notes": "Full-text claim audit not performed."}}
                continue
            source_text = paper.get("text") or paper.get("abstract", "")
            excerpt = select_excerpt(source_text, self.config["source_chars"])
            payload = {"paper_id": paper["id"], "title": paper["title"], "content_kind": "full_text",
                "excerpt": excerpt, "evidence": own_evidence,
                "paper_card": current_cards([paper], own_evidence, self.store.get("paper_cards", {}), self.store.get("paper_readings", {}))[paper["id"]],
                "reading_coverage": "complete_supplied_text" if excerpt == source_text else "partial"}
            result = self.task("audit_claims", payload, lambda value: assess_claims(value, paper, own_evidence))
            audits[paper["id"]] = {**assess_claims(result, paper, own_evidence), "source_hash": digest(source_text)}
            # Persist each completed paper so a budget stop retains useful work.
            self.store.set("paper_claim_audits", audits)
        self.store.set("paper_claim_audits", audits)

    def plan_search(self, candidate=None):
        payload = {"topic": self.store.get("topic"), "user_notes": self.user_notes(), "constraints": self.config["constraints"],
                   "venues": self.config.get("search_venues", []), "source": self.config["search_source"],
                   "filters": config_scope(self.config, 'design' if candidate else 'strategy'),
                   "search_windows": {p: config_scope(self.config, p) for p in ('strategy', 'novelty')},
                   "purpose": 'technical_design' if candidate else 'strategy_discovery',
                   "research_intent": self.store.get("research_intent")}
        from .landscape import research_mode
        payload["research_mode"] = research_mode(self.store.get("research_intent"))
        if candidate is not None:
            payload["candidate"] = candidate["proposal"]
            payload['selected_opportunity'] = candidate.get('selected_opportunity', {})
            context = self.context()
            payload['known_papers'] = context['papers']
            payload['known_techniques'] = [
                {'paper_id': card['paper_id'], 'components': card.get('components', [])}
                for card in context['paper_cards']]
            if candidate.get('spec'):
                payload['method_spec'] = candidate['spec']
        normalizer = lambda value: normalize_search_plan(value, technical=candidate is not None)
        result = self.task("plan_search", payload, normalizer)
        plan = normalizer(result)
        key = candidate["id"] if candidate else "initial"
        plans = self.store.get("search_plans", {})
        if candidate is None:
            previous = plans.get('initial')
            previous_key = digest(previous) if previous else None
            query_key = lambda value: ' '.join(value.split()).casefold()
            current_links = {query_key(query['query']): list(query.get('route_ids', []))
                             for query in plan.get('queries', [])}
            for paper in self.store.rows('papers'):
                changed = False
                selection = paper.get('selection')
                if selection and selection.get('phase') != 'design' and previous:
                    if not selection.get('discovery_plan_key'):
                        selection['discovery_plan_key'] = previous_key
                        selection['research_routes'] = [dict(route) for route in previous.get('research_routes', [])]
                        changed = True
                    elif selection['discovery_plan_key'] == previous_key and 'research_routes' not in selection:
                        selection['research_routes'] = [dict(route) for route in previous.get('research_routes', [])]
                        changed = True
                # Queries remain a retrieval history. Their route links describe
                # the current plan; historical reading roles live in selection.
                if paper.get('discovery_provenance'):
                    origins = {query_key(origin['query']): {'query': origin['query'],
                        'route_ids': list(current_links.get(query_key(origin['query']), []))}
                        for origin in paper['discovery_provenance']}
                    current = list(origins.values())
                    if current != paper['discovery_provenance']:
                        paper['discovery_provenance'] = current
                        changed = True
                if changed:
                    self.store.put('papers', paper)
            if previous:
                coverage = self.store.get('discovery_coverage', [])
                for entry in coverage:
                    entry.setdefault('discovery_plan_key', previous_key)
                self.store.set('discovery_coverage', coverage)
        plans[key] = plan
        self.store.set("search_plans", plans)
        return plan

    def initial_search(self):
        if not self.config["auto_search"] or self.config["backend"] == "demo":
            return
        scope = config_scope(self.config)
        guidance = [{key: skill[key] for key in ('path', 'sha256', 'stages')}
                    for skill in self.skills if 'plan_search' in skill['stages']
                    and skill['name'] != 'research-idea-build-mechanism']
        input_key = digest({
            'topic': self.store.get('topic'), 'user_notes': self.user_notes(),
            'research_intent': self.store.get('research_intent'),
            'constraints': self.config['constraints'], 'source': self.config['search_source'],
            'venues': self.config.get('search_venues', []), 'strategy_scope': scope,
            'novelty_scope': config_scope(self.config, 'novelty'),
            'plan_version': stage_version('plan_search'), 'guidance': guidance,
            'backend': {key: self.config.get(key) for key in (
                'backend', 'model', 'reasoning_effort', 'api_provider', 'base_url', 'codex_bin', 'codex_profile')},
            'recall': self.config.get('search_results_per_query', 20),
            # An explicitly increased reading limit can use the newly available
            # allowance; consumed calls/time never make an input look new.
            'reading_limit': self.config['max_papers'],
            'landscape_guidance': [self.guidance_keys.get(stage) for stage in ('skim_papers', 'synthesize_landscape')]
                if self.store.get('workflow') == 'question' else None,
        })
        if self.store.get('discovery_input_key') == input_key:
            return
        self.progress(f"[strategy] 按当前研究要求探索文献 · {scope['since']} → {scope['until']}")
        # Representative background reads are a ceiling, not a quota. There is
        # no reserved technical-design phase in the question workflow.
        target = (self.config['max_papers'] if self.store.get('workflow') == 'question'
                  else (2 * self.config['max_papers'] + 2) // 3)
        initial_ids = self.initial_paper_ids()
        self.store.set('initial_selection_paper_ids', initial_ids)
        paper_ids = {paper['id'] for paper in self.store.rows('papers')}
        pending = self.store.get('discovery_refresh') or {}
        if pending.get('input_key') != input_key:
            pending = {'input_key': input_key, 'starting_paper_ids': sorted(paper_ids),
                       'max_new': min(target, max(0, self.config['max_papers'] - len(paper_ids)))}
            self.store.set('discovery_refresh', pending)
        plan = self.plan_search()
        keys = []
        for query in plan["queries"]:
            purpose = 'novelty' if query['purpose'] == 'motivation' else 'lineage' if query['purpose'] == 'background' else 'strategy'
            keys.append(self.search_once(query["query"], query["rationale"], max_new=0, purpose=purpose))
        if self.store.get('workflow') == 'question':
            from .landscape import prepare_landscape
            keys = prepare_landscape(self, keys, plan)
        paper_ids = {paper['id'] for paper in self.store.rows('papers')}
        added = len(paper_ids - set(pending['starting_paper_ids']))
        limit = min(max(0, pending['max_new'] - added), max(0, self.config['max_papers'] - len(paper_ids)))
        if not limit:
            self.progress('[search] 本次继续发现标题与摘要线索，不增加精读。'
                          f"本项目已纳入 {len(paper_ids)}/{self.config['max_papers']} 篇；"
                          '如需增加阅读，可调整 /budget max_papers，或 /new 开始新研究。')
        previous_audit = self.store.get('paper_selections', [])[-1:]
        selected = False
        try:
            self.select_search_results(keys, limit)
            selected = True
        finally:
            # Selection is journaled before full-text downloads. An interrupted
            # download should resume those sources, not allocate another batch.
            audit = self.store.get('paper_selections', [])[-1:]
            selected = selected or bool(audit != previous_audit and audit
                and audit[0].get('phase') == 'ideation'
                and audit[0].get('queries') == [self.store.get('search_ledger', {}).get(key, {}).get('query') for key in keys])
            if selected:
                self.store.set('discovery_input_key', input_key)
                self.store.set('discovery_refresh', None)

    def search_for_candidate(self, candidate):
        if not self.config["auto_search"] or self.config["backend"] == "demo":
            return
        if candidate.get('design_search_complete'):
            # A stopped download resumes the selected sources, not selection.
            self.retrieve_full_texts(candidate.get('retrieved_work_ids', []))
            return
        scope = config_scope(self.config, 'design')
        self.progress(f"[design] 第二阶段 · 围绕 idea 寻找可借鉴的技术与适用条件 · {scope['since']} → {scope['until']}")
        room = self.config["max_papers"] - len(self.store.rows("papers"))
        if room <= 0:
            self.progress('[design] 已达到本项目阅读上限，复用已有论文设计技术路线。')
            return
        plan = candidate.get('design_search_plan') or self.plan_search(candidate)
        candidate['design_search_plan'] = plan
        self.store.put('candidates', candidate)
        quota = max(1, self.config["max_papers"] // (2 * self.config["max_candidates"]))
        before_ids = {p["id"] for p in self.store.rows("papers")}
        keys = [self.search_once(query["query"], query["rationale"], max_new=0, purpose='design') for query in plan["queries"]]
        self.select_search_results(keys, min(room, quota), candidate=candidate, checkpoint_design=True)
        new_ids = [p["id"] for p in self.store.rows("papers") if p["id"] not in before_ids]
        candidate["retrieved_work_ids"] = list(dict.fromkeys(candidate.get("retrieved_work_ids", []) + new_ids))
        self.store.put('candidates', candidate)

    def focus_sources(self, candidate, selected_ids=None, reading_question='', acquisition_requests=None):
        return inline(self.focus_steps(candidate, selected_ids, reading_question, acquisition_requests))

    def focus_steps(self, candidate, selected_ids=None, reading_question='', acquisition_requests=None):
        """Read source details that answer a specific question about the idea."""
        closest = list(dict.fromkeys(candidate.get("retrieved_work_ids", []) + candidate["proposal"].get("closest_work_ids", [])))
        design = self.phase == 'design'
        self.progress('[read] 背景初读：引言、相关工作和结论，理解主要思路已经取得的进展。' if self.phase == 'orientation' else
                      '[design] 定向阅读：原方法怎样作用、迁移需要什么条件、哪种简单对照最有区分力。' if design else
                      '[read] 第一阶段 · 读取最接近的方法，以及关键信息如何取得和核对。')
        papers = {p["id"]: p for p in self.store.rows("papers")}
        selected = [papers[p] for p in closest if p in papers and papers[p].get("content_kind") == "full_text"][:3]
        if selected_ids is not None:
            selected = [p for p in selected if p['id'] in selected_ids]
        stage = 'read_problem_source' if self.phase == 'problem' else 'inspect_source'
        reading_context = candidate.get('reading_context') or {}
        scope_parts = [candidate["proposal"], candidate.get('spec')]
        if reading_context:
            scope_parts.append(reading_context)
        scope = digest(scope_parts)
        readings = []
        for paper in selected:
            text = paper.get("text") or paper.get("abstract") or ""
            if not text.strip():
                continue
            excerpt = select_excerpt(text, self.config["source_chars"])
            requests = [item for item in (acquisition_requests or [])
                        if not item['paper_ids'] or paper['id'] in item['paper_ids']]
            # A new discussion request supersedes the question stored when the
            # paper was first selected. Keep each paper's explicit requests local.
            questions = [item['question'] for item in requests] or [reading_question or
                paper.get('selection', {}).get('reading_question', '')]
            question = '\n'.join(dict.fromkeys(line for value in questions
                for line in value.splitlines() if line.strip()))
            selection = None
            if self.phase == 'orientation':
                from .orientation import orientation_excerpt
                selection = orientation_excerpt(paper, min(12000, self.config['source_chars']))
                excerpt = selection['excerpt']
            elif reading_context.get('method_anchor'):
                from .method_reading import method_excerpt
                selection = method_excerpt(paper, self.config['source_chars'],
                    [term for item in requests for term in item['search_terms']], question)
                if selection:
                    excerpt = selection['excerpt']
            elif requests:
                from .focused_reading import select_focused_excerpt
                selection = select_focused_excerpt(text, self.config['source_chars'],
                    [term for item in requests for term in item['search_terms']], question)
                if selection:
                    excerpt = selection['excerpt']
            spans = selection['spans'] if selection else None
            payload = {"paper_id": paper["id"], "title": paper["title"], "content_kind": "full_text",
                "candidate": candidate["proposal"], "excerpt": excerpt,
                "selected_opportunity": candidate.get('selected_opportunity', {}),
                "reading_coverage": "complete_supplied_text" if excerpt == text else "partial"}
            if self.phase == 'neighbor':
                payload.update(purpose='closest_work', reading_question=question,
                    acquisition_requests=requests,
                    comparison_search=candidate['proposal'].get('comparison_search', {}))
            if self.phase == 'problem':
                payload.update(purpose='problem_research', reading_question=question,
                               acquisition_requests=requests,
                               constraints=self.config['constraints'],
                               research_intent=reading_context.get('research_intent', self.store.get('research_intent')),
                               user_goal=reading_context.get('user_goal', self.store.get('topic')))
            if self.phase == 'orientation':
                payload.update(purpose='background_orientation', reading_question=question)
            if design:
                payload.update(purpose='technical_design',
                    reading_question=question if requests else (reading_question or candidate.get('design_followup_question') or paper.get('selection', {}).get('reading_question', '')),
                    design_search_plan=candidate.get('design_search_plan', {}))
            if candidate.get('spec'):
                payload['method_spec'] = candidate['spec']
            if selection:
                payload['reading_selection'] = {k: v for k, v in selection.items() if k != 'excerpt'}
            def check_reading(value):
                make_evidence(paper, value['observations'], excerpt, source_spans=spans)
                if stage == 'read_problem_source':
                    from .source_understanding import validate_reading_points
                    validate_reading_points(value)
            result = yield from self.task_steps(stage, payload, check_reading, publish=stage != 'read_problem_source')
            retained = [e for e in self.store.rows("evidence") if e["paper_id"] == paper["id"]
                and e.get("source_hash") == digest(text) and e.get("source_kind") == "full_text"
                and e.get("extraction_stage") in self.guidance_keys
                and (e.get("extraction_stage") not in {'inspect_source', 'read_problem_source'}
                     or e.get("guidance_key") == self.guidance_keys[e['extraction_stage']])
                and not (e["extraction_stage"] == stage and e.get("extraction_scope") == scope)]
            if reading_context.get('method_anchor'):
                # Additional design notes must not evict quotes from a confirmed idea.
                retained = [e for e in self.store.rows("evidence") if e["paper_id"] == paper["id"]
                            and not (e.get("extraction_stage") == stage and e.get("extraction_scope") == scope)]
            generated = make_evidence(paper, result["observations"], excerpt, source_spans=spans)
            for record in generated:
                # Directed interpretations must not overwrite an identical
                # neutral quote or the evidence of another candidate.
                record['id'] = 'ev_' + digest([record['id'], stage, scope])[:12]
                record.update(extraction_stage=stage, guidance_key=self.guidance_keys[stage],
                              extraction_scope=scope)
            self.store.replace_evidence(paper["id"], list({e["id"]: e for e in retained + generated}.values()))
            reading = {'paper_id': paper['id'], 'source_hash': digest(text), 'scope': scope,
                       'reading_question': question, 'acquisition_requests': requests,
                       'selection': payload.get('reading_selection', {'selection_note': 'General section sampling'}),
                       'evidence_ids': [e['id'] for e in generated]}
            if stage == 'read_problem_source':
                from .source_understanding import save_understanding
                reading['intent_key'] = digest(payload.get('research_intent'))
                reading = save_understanding(self, reading, result, generated, paper)
                self.activity(stage, reading, False)
            journal = self.store.get('focused_readings', {})
            journal[digest([paper['id'], scope, question])] = reading
            self.store.set('focused_readings', journal)
            readings.append(reading)
        return readings

    def prepare_design(self, candidate, *, search=True):
        """Explore reusable techniques before writing the full implementation plan."""
        self.phase = 'design'
        if not candidate.get('design_search_plan', {}).get('design_axes'):
            self.progress('[design] 第二阶段 · 从 idea 推导两个技术问题，再选择可借鉴的方法。')
            candidate['design_search_plan'] = self.plan_search(candidate)
            self.store.put('candidates', candidate)
        def source_key():
            return digest([candidate['design_search_plan'],
                           [[p['id'], digest(p.get('text') or p.get('abstract', ''))]
                            for p in self.store.rows('papers')]])
        if candidate.get('design_ready') == source_key():
            return
        self.store.put('candidates', candidate)
        self.progress('[design] 第二阶段 · 技术参考：探索可借鉴方法，说明适用理由与改造方向。')
        if search:
            self.search_for_candidate(candidate)
        papers = {p['id']: p for p in self.store.rows('papers')}
        eligible = dict.fromkeys(candidate.get('retrieved_work_ids', []) +
                                 candidate['proposal'].get('closest_work_ids', []))
        ids = [pid for pid in eligible if papers.get(pid, {}).get('content_kind') == 'full_text'][:3]
        transfers = []
        for index, paper_id in enumerate(ids, 1):
            paper = papers.get(paper_id)
            if not paper or paper.get('content_kind') != 'full_text':
                continue
            self.progress(f"[design] 第二阶段 · 技术借鉴 {index}/{len(ids)} · {paper['title']}")
            own = [e for e in self.store.rows('evidence') if e['paper_id'] == paper_id
                   and e.get('source_hash') == digest(paper.get('text', ''))]
            inspected = not own
            if inspected:
                self.focus_sources(candidate, [paper_id])
            for attempt in range(2):
                own = [e for e in self.store.rows('evidence') if e['paper_id'] == paper_id
                       and e.get('source_hash') == digest(paper.get('text', ''))]
                payload = {'candidate': candidate['proposal'], 'paper_id': paper_id, 'title': paper['title'],
                    'selected_opportunity': candidate.get('selected_opportunity', {}),
                    'constraints': self.config['constraints'], 'evidence': own,
                    'design_search_plan': candidate.get('design_search_plan', {}),
                    'reading_question': candidate.get('design_followup_question') or paper.get('selection', {}).get('reading_question', '')}
                def check_transfer(value):
                    if value['paper_id'] != paper_id:
                        raise ValueError('Design transfer must describe the supplied paper')
                    check_references(value, {e['id'] for e in own}, {paper_id})
                    if len(value['options']) > 3:
                        raise ValueError('Describe at most three useful design transfers per paper')
                    check_axis_links(value['options'], candidate['design_search_plan']['design_axes'])
                    for option in value['options']:
                        if not option['evidence_ids'] or any(not v.strip() for k, v in option.items() if k not in {'evidence_ids', 'first_test', 'axis_ids'}):
                            raise ValueError('A transfer needs a source technique, a structural mapping and a concrete adaptation')
                transfer = self.task('design_transfer', payload, check_transfer)
                # Reuse first-round evidence. Only a concrete unanswered design
                # question warrants one focused read, not another full paper card.
                if transfer['options'] or not transfer['reading_gaps'] or inspected or attempt:
                    break
                self.focus_sources(candidate, [paper_id], reading_question='; '.join(transfer['reading_gaps']))
                inspected = True
            transfers.append(transfer)
            candidate['design_transfers'] = list(transfers)
            self.store.put('candidates', candidate)
        candidate.update(design_transfers=transfers, design_ready=source_key())
        self.store.put('candidates', candidate)

    def select_search_results(self, keys, limit, candidate=None, *, checkpoint_design=False, selection_phase=None):
        from .literature import deduplicate
        ledger = self.store.get("search_ledger", {})
        phase = selection_phase or ('design' if candidate else 'ideation')
        entries = [ledger[key] for key in keys if key in ledger]
        records = deduplicate([paper for entry in entries for paper in entry.get("metadata", [])])
        ranked = rank_metadata(records, [entry["query"] for entry in entries])
        papers = self.store.rows("papers")
        known_aliases = {alias for paper in papers for alias in paper.get('aliases', [paper['id']])}
        named = []
        technical = bool((candidate or {}).get('reading_context', {}).get('method_anchor'))
        if phase == 'problem' and candidate and candidate.get('named_sources'):
            from .landscape import reference_papers
            references = {p['id']: p for p in reference_papers(self.store)}
            named = [references[pid] for pid in candidate['named_sources']]
            known_aliases.update(a for p in named for a in [p['id'], *p.get('aliases', [])])
        # Cheap lexical recall bounds the context; one semantic pass avoids
        # spending several full-text calls on a recent but tangential match.
        plan = self.store.get('search_plans', {}).get('initial', {}) if candidate is None else {}
        plan_key = digest(plan) if candidate is None else None
        query_key = lambda value: ' '.join(value.split()).casefold()
        current_links = {query_key(query['query']): list(query.get('route_ids', []))
                         for query in plan.get('queries', [])}
        if candidate is None:
            # Recall provenance applies to already-read sources too; only the
            # new full-text selection is restricted to unseen papers.
            recalled = {paper['id']: paper for paper in discovery_pool(ranked, entries, plan, limit=len(ranked))}
            ranked = [recalled[paper['id']] for paper in ranked]
        available = [paper for paper in ranked if not known_aliases.intersection(paper['aliases'])]
        if phase == 'problem' and candidate:
            # A broad topical query must not crowd a more specific challenge
            # out of the semantic screen. Full-text selection stays flexible.
            pool = discovery_pool(available, entries, {}, limit=40 - len(named[1:]), balance_queries=True)
        elif candidate is None:
            pool = discovery_pool(available, entries, plan, limit=40)
        else:
            pool = available[:40]
        pooled = {paper['id']: paper for paper in pool}
        ranked = [pooled.get(paper['id'], paper) for paper in ranked]
        choices = {}
        limit = max(0, min(limit, 2 if phase == 'problem' else self.config['max_papers'] - len(papers)))
        metadata_audit = {'attempted': 0, 'enriched': 0, 'pages': []}
        if pool and limit:
            # Compare abstracts fairly before choosing a few full-text reads.
            # This bounded HTML-only step does not add a model call or a quota.
            remaining = budget_limit(self.config, 'max_seconds') - self.previous_elapsed - (time.monotonic() - self.started)
            # A saved selection can be restored even with no calls left. Do not
            # fetch new metadata (and change its cache key) on that resume path.
            if self.store.get('calls_used', 0) < budget_limit(self.config, 'max_calls') and remaining > 0:
                pool, metadata_audit = enrich_screening_pool(pool, timeout_s=min(12, remaining))
            if metadata_audit['attempted']:
                self.progress(f"[search] 已为 {metadata_audit['enriched']} 篇会议候选补充摘要 · 本步只读论文介绍页")
                self.store.event('paper_metadata_enrichment', metadata_audit)
            enriched = {paper['id']: paper for paper in pool if paper.get('abstract_source')}
            if enriched:
                ranked = [enriched.get(paper['id'], paper) for paper in ranked]
                by_alias = {alias: paper for paper in enriched.values()
                            for alias in paper.get('aliases', [paper['id']])}
                for entry in entries:
                    for paper in entry.get('metadata', []):
                        if paper.get('abstract'):
                            continue
                        match = next((by_alias[a] for a in paper.get('aliases', [paper['id']]) if a in by_alias), None)
                        if match:
                            paper.update(abstract=match['abstract'], abstract_source=match['abstract_source'])
                self.store.set('search_ledger', ledger)
            # Compare requested originals with new hits, including skimmed sources.
            pool = pool + named[1:]
            payload = {'topic': self.store.get('topic'), 'user_notes': self.user_notes(),
                'purpose': 'problem_research' if phase == 'problem' else 'closest_work' if phase == 'neighbor' else 'technical_design' if candidate else 'strategy_discovery',
                'candidate': candidate['proposal'] if candidate else None,
                'queries': [entry['query'] for entry in entries], 'max_papers': limit,
                'discovery_plan': plan,
                'known_papers': [{key: p.get(key) for key in ('id', 'title', 'selection')} for p in papers],
                'papers': [{key: paper.get(key, '') for key in ('id', 'title', 'year', 'conference_year', 'publication_date', 'venue', 'discovery_provenance')}
                    | {'abstract': (paper.get('abstract') or '')[:1800]} for paper in pool]}
            if candidate is None:
                from .landscape import context_view, research_mode
                payload['literature_landscape'] = context_view(self.store)
                payload['research_mode'] = research_mode(self.store.get('research_intent'))
            if phase == 'problem' and candidate:
                reading_context = candidate.get('reading_context') or {}
                if technical:
                    payload['purpose'] = 'technical_design'
                payload['constraints'] = self.config['constraints']
                payload['research_intent'] = reading_context.get('research_intent', self.store.get('research_intent'))
                if named:
                    payload['already_selected'] = {k: named[0].get(k, '') for k in ('id', 'title')}
                    payload['other_requested_ids'] = [p['id'] for p in named[1:]]
            if candidate and candidate.get('spec'):
                payload['method_spec'] = candidate['spec']
            if candidate:
                payload['design_search_plan'] = candidate.get('design_search_plan', {})
                payload['selected_opportunity'] = candidate.get('selected_opportunity', {})
                if phase in {'neighbor', 'problem'}:
                    payload['comparison_search'] = candidate['proposal'].get('comparison_search', {})
                    payload['known_papers'] = [{key: p.get(key) for key in ('id', 'title', 'url')}
                                               for p in papers]
            allowed = {paper['id'] for paper in pool}
            route_ids = {route['id'] for route in plan.get('research_routes', [])}
            def check_selection(value):
                selected_ids = [item['paper_id'] for item in value['selected']]
                if len(selected_ids) > limit or len(set(selected_ids)) != len(selected_ids):
                    raise ValueError('Select unique papers within the reading limit')
                if not set(selected_ids) <= allowed:
                    raise ValueError('Select only paper IDs from the supplied metadata pool')
                if any(len(set(item['route_ids'])) != len(item['route_ids']) or not set(item['route_ids']) <= route_ids
                       for item in value['selected']):
                    raise ValueError('Link selected papers only to supplied research routes')
                if any(not item['reason'].strip() or not item['reading_question'].strip()
                       for item in value['selected']):
                    raise ValueError('Each selection needs a relevance reason and reading question')
            screening = self.task('screen_papers', payload, check_selection)
            choices = {item['paper_id']: item for item in screening['selected']}
            if phase == 'problem' and candidate:
                candidate['selection_summary'] = screening['selection_summary']
            self.progress('[search] ' + screening['selection_summary'])
        selected_order = {paper_id: index for index, paper_id in enumerate(choices)}
        prioritized = sorted(ranked, key=lambda paper: selected_order.get(paper['id'], len(choices)))
        selected, added, updated = set(), 0, 0
        for paper in prioritized:
            if paper['id'] in choices:
                paper = dict(paper, selection={**paper['selection'], **choices[paper['id']],
                    'basis': 'model title/abstract screening; full-text question still to be read',
                    'phase': 'design' if technical else phase})
                if candidate is None:
                    paper['selection'].update(discovery_plan_key=plan_key,
                        research_routes=[dict(route) for route in plan.get('research_routes', [])])
            aliases = set(paper['aliases'])
            existing = next((p for p in papers if aliases.intersection(p.get('aliases', [p['id']]))), None)
            if existing:
                merged = deduplicate([existing, paper])[0]
                merged['id'] = existing['id']
                # A metadata refresh must not erase why an already selected
                # source was read or change its discovery/design provenance.
                merged['selection'] = {**paper.get('selection', {}), **existing.get('selection', {})}
                origins = existing.get('discovery_provenance', []) + paper.get('discovery_provenance', [])
                if origins:
                    if candidate is None:
                        merged['discovery_provenance'] = list({query_key(origin['query']): {
                            'query': origin['query'],
                            'route_ids': list(current_links.get(query_key(origin['query']), []))}
                            for origin in origins}.values())
                    else:
                        merged['discovery_provenance'] = list({digest(origin): origin for origin in origins}.values())
                selected.add(existing['id'])
                if merged != existing:
                    self.store.put('papers', merged)
                    updated += 1
            elif paper['id'] in choices and added < limit and (phase == 'problem' or len(papers) < self.config['max_papers']):
                self.store.put('papers', paper)
                papers.append(paper)
                selected.add(paper['id'])
                added += 1
        if phase == 'problem':
            # Only explicitly reconsidered known sources can use a slot. The
            # discussion hydrates landscape-only selections after saving them.
            selected.update(p['id'] for p in named[1:] if p['id'] in choices)
            selected = set([pid for pid in choices if pid in selected][:limit])
        previous_coverage = {entry['route_id']: entry for entry in self.store.get('discovery_coverage', [])
                             if entry.get('discovery_plan_key') == plan_key}
        initial_ids = set(self.initial_paper_ids()) if candidate is None else set()
        initial_papers = [paper for paper in self.store.rows('papers') if paper['id'] in initial_ids]
        route_coverage = [
            {'route_id': route['id'], 'question': route['question'], 'discovery_plan_key': plan_key,
             'recalled_paper_ids': list(dict.fromkeys(previous_coverage.get(route['id'], {}).get('recalled_paper_ids', []) +
                 [paper['id'] for paper in ranked
                 if any(route['id'] in origin.get('route_ids', []) for origin in paper.get('discovery_provenance', []))])),
             'selected_paper_ids': [paper['id'] for paper in initial_papers
                 if paper.get('selection', {}).get('discovery_plan_key') == plan_key
                 and route['id'] in paper.get('selection', {}).get('route_ids', [])]}
            for route in plan.get('research_routes', [])]
        if candidate is None:
            self.store.set('initial_selection_paper_ids', list(dict.fromkeys(
                self.initial_paper_ids() + [pid for pid in choices if pid in selected])))
            self.store.set('discovery_coverage', route_coverage)
        audit = {'time': now(), 'phase': phase,
                 'route_coverage': route_coverage, 'queries': [entry['query'] for entry in entries],
                 'screened': len(ranked), 'selected_ids': sorted(selected), 'limit': limit,
                 'metadata_enrichment': metadata_audit,
                 'semantic_pool_ids': [paper['id'] for paper in pool], 'choices': list(choices.values()),
                 'ranking': [{'paper_id': p['id'], 'title': p['title'], **p['selection']} for p in ranked]}
        selections = self.store.get('paper_selections', [])
        self.store.set('paper_selections', (selections + [audit])[-100:])
        if candidate is not None:
            candidate['retrieved_work_ids'] = list(dict.fromkeys(
                [pid for pid in choices if pid in selected] +
                candidate.get('retrieved_work_ids', []) + sorted(selected)))
            if checkpoint_design:
                candidate['design_search_complete'] = True
            if phase not in {'neighbor', 'problem'}:
                self.store.put('candidates', candidate)
        allowance = f'本次定向补读最多 {limit} 篇' if phase == 'problem' else f"初次全文阅读上限 {self.config['max_papers']} 篇"
        self.progress(f"[search] 检索候选 {len(ranked)} 篇；本次比较标题/摘要 {len(pool) if limit else 0} 篇，选入 {added} 篇；{allowance}")
        for paper in papers:
            if paper['id'] in selected:
                self.progress(f"[paper] {paper_heading(paper)}\n{paper.get('url', '')}")
                if paper.get('selection', {}).get('reason'):
                    self.progress('[read] 选读原因：' + paper['selection']['reason']
                                  + '\n重点看：' + paper['selection']['reading_question'])
        # Question discussion persists its exact selection before downloading.
        hydrated = False if phase == 'problem' else self.retrieve_full_texts(selected)
        return bool(added or updated or hydrated)

    def search_once(self, query, reason, max_new=None, purpose='strategy', candidate=None):
        from .literature import discover, arxiv_query_expression
        if not self.config["auto_search"] or self.config["backend"] == "demo":
            return False
        venues = self.config.get("search_venues", [])
        expression = arxiv_query_expression(query) if self.config["search_source"] == "arxiv" else query
        scope = config_scope(self.config, purpose)
        recall = self.config.get('search_results_per_query', 20)
        provider = self.config['search_source']
        if purpose == 'method':
            from .method_sources import SOURCES, publication_window
            plan = (candidate or {}).get('design_search_plan') or {}
            provider, expression, venues = 'method', query, list(SOURCES)
            scope = plan.get('window') or publication_window()
        key = digest(["recall-v2", expression, provider, venues, scope, recall])
        ledger = self.store.get("search_ledger", {})
        previous = ledger.get(key, {})
        if previous.get("status") == "completed" or previous.get("attempts", 0) >= 2:
            return key if max_new == 0 else False
        self.check_budget()
        ledger[key] = {"query": query, "reason": reason, "source": provider, "purpose": purpose,
                       "venues": venues, "filters": scope, "status": "started", "time": now(), "attempts": previous.get("attempts", 0) + 1}
        self.store.set("search_ledger", ledger)
        conference_time = '各会议最新公开一届；本届未公开取上一届' if scope.get('conference_policy') == 'latest' else '按所选日期窗口'
        if purpose == 'method':
            self.progress(f"[search] {query}\n{reason}\n技术借鉴 · 近半年顶会和期刊 · 正式发表 {scope['since']} → {scope['until']}")
        else:
            self.progress(f"[search] {query}\n目的：{reason}\narXiv 日期：{scope['since']} → {scope['until']}\n会议时间：{conference_time}\n会议：{'、'.join(venues) or '按主题检索'} · arXiv：{'、'.join(scope['arxiv_categories'])}")
        try:
            # Cold official indexes contain thousands of records. Allow their
            # first download enough time; later queries reuse the URL cache.
            search_seconds = 120 if (scope.get('conference_policy') == 'latest'
                and venues and self.config['search_source'] in {'hybrid', 'openalex'}) else 60
            options = {'api_key_env': self.config.get("search_api_key_env") or None,
                       'cache_dir': self.store.project / 'metadata-cache'}
            if purpose == 'method':
                from .method_sources import discover_methods
                found = discover_methods(query, scope, recall, min(90, self.check_budget()), **options)
                self.progress(f"[search] 找到 {len(found)} 篇符合日期和来源的技术候选。")
            else:
                found = discover(query, source=provider, limit=recall,
                    timeout_s=min(search_seconds, self.check_budget()), venues=venues, **options, **scope)
            ledger[key].update(status="completed", found=len(found), limit=recall,
                              metadata=list(found), coverage=getattr(found, "coverage", {}))
            self.store.set("search_ledger", ledger)
            self.store.event("search", {k: v for k, v in ledger[key].items() if k != 'metadata'})
            coverage = getattr(found, 'coverage', {})
            arxiv_coverage = coverage.get('providers', {}).get('arxiv', coverage)
            if len(arxiv_coverage.get('query_attempts', [])) > 1:
                self.progress('[search] arXiv 长查询结果较少，已补充一次关键词扩展；保留原来的领域与日期范围，接下来按相关性筛选。')
            conference_coverage = coverage.get('providers', {}).get('openalex', coverage)
            editions = conference_coverage.get('conference_editions', {})
            if editions:
                self.progress('[search] 本次会议届次：' + '、'.join(f"{venue} {info['year']}" for venue, info in editions.items()))
            official = list(dict.fromkeys(item['venue'] for item in conference_coverage.get('official_proceedings', [])
                                         if item.get('status') in {'completed', 'partial'} and item.get('venue')))
            if official:
                counts = conference_coverage.get('selected_counts', {})
                self.progress('[search] 官方目录 · 进入本次候选的论文数量 · ' + '、'.join(
                    f"{'ACM MM' if v == 'ACMMM' else v} {counts.get(v, 0)} 篇" for v in official))
        except BudgetExhausted:
            raise
        except Exception as exc:
            ledger[key].update(status="failed", error=type(exc).__name__)
            self.store.set("search_ledger", ledger)
            self.store.event("search_failed", ledger[key])
            self.progress('[search] 这一路检索暂未返回结果，继续使用其他来源和已有资料。')
            return key if max_new == 0 else False
        if max_new == 0:
            return key
        room = self.config['max_papers'] - len(self.store.rows('papers'))
        return self.select_search_results([key], min(room, max_new if max_new is not None else 3), candidate=candidate)

    def discover_problems(self, pool=None):
        """Deepen and compare problems before committing to a method."""
        context = self.ideation_context()
        # Keep the user's agenda separate from the model's proposed narrowing.
        # User follow-ups remain in the context, including any explicit narrowing.
        user_goal = context.get('topic') or ''
        refs = lambda value: check_references(value, {e["id"] for e in context["evidence"]}, {p["id"] for p in context["papers"]})
        from .problem_discovery import develop_problem_pool, selection_focus
        pool, cases = develop_problem_pool(self, context, refs, pool=pool)
        context = self.ideation_context()
        refs = lambda value: check_references(value, {e['id'] for e in context['evidence']}, {p['id'] for p in context['papers']})
        def validate_problem(value):
            refs(value)
            value['research_frame']['user_goal'] = user_goal
            if any(not part.strip() for part in value['research_frame'].values()):
                raise ValueError('Connect the user goal, synthesized literature logic, research question and source scope')
            for approach in value['approach_landscape']:
                if any(not approach[key].strip() for key in ('name', 'principle', 'achieved_progress')):
                    raise ValueError('Describe each broad approach by its principle and achieved progress')
            opportunities = value['opportunities']
            case_ids = {case['id'] for case in cases}
            if {item['id'] for item in opportunities} != case_ids or len(opportunities) != len(cases):
                raise ValueError('Compare all developed problems before choosing')
            comparisons = value['problem_comparisons']
            if {item['opportunity_id'] for item in comparisons} != case_ids or len(comparisons) != len(cases):
                raise ValueError('Give a comparative rationale for every developed problem')
            if any(not item[key].strip() for item in comparisons for key in
                   ('strongest_case', 'remaining_obstacle', 'priority_reason')):
                raise ValueError('Explain each problem on its merits and its relative priority')
            for item in comparisons:
                decision = item['review_decision'] if reviews else item['assessment']
                check_assessment(decision)
                if reviews and not decision['issue'].strip():
                    raise ValueError('Explain the key disagreement or shared assumption')
            # Preserve what each independent reading actually argued. Selection
            # cannot rewrite the alternatives to make its preferred case win.
            value['opportunities'] = opportunities = deepcopy(cases)
            value['approach_landscape'] = deepcopy(pool['approach_landscape'])
            value['opportunity_types'] = list(dict.fromkeys(c['problem_origin'] for c in cases))
            route_ids = {route['id'] for route in context.get('discovery_plan', {}).get('research_routes', [])}
            if set(value['opportunity_types']) != {o['problem_origin'] for o in opportunities}:
                raise ValueError('Problem origins must match the unresolved needs or emerging problems in the research directions')
            if len(opportunities) > MAX_GROUPS + bool(joint):
                raise ValueError('Keep at most five substantive research directions')
            ids = set()
            for opportunity in opportunities:
                if any(not item.strip() for key, item in opportunity.items()
                       if key not in {'evidence_ids', 'closest_work_ids', 'research_route_ids'}):
                    raise ValueError('Explain how the literature leads to each research direction, its value and plausible path')
                if not set(opportunity['research_route_ids']) <= route_ids:
                    raise ValueError('Research questions must link to actual discovery routes or leave the link empty')
                if opportunity['id'] in ids:
                    raise ValueError('Research direction IDs must be unique')
                ids.add(opportunity['id'])
                if opportunity['basis'] == 'source_observation' and not opportunity['evidence_ids']:
                    raise ValueError('An observed research opportunity requires source evidence; hypotheses may have no citations')
            decisions = value['selected_problems']
            chosen_ids = [item['opportunity_id'] for item in decisions]
            if len(chosen_ids) != len(set(chosen_ids)) or not set(chosen_ids) <= ids:
                raise ValueError('Select unique existing research problems before proposing an idea')
            if (opportunities and not decisions) or len(decisions) > self.config['max_candidates']:
                raise ValueError('Choose research problems within max_candidates before method construction')
            if any(not item['selection_reason'].strip() for item in decisions):
                raise ValueError('Explain the research value of the problem choice before constructing a method')
            from .research_intent import validate_formulation
            validate_formulation(value.get('formulation', []), cases, self.store.get('research_intent'))
            check_decision(value, joint, session.get('teams', {}))
            for form in value.get('formulation', []):
                if not set(form['opportunity']['research_route_ids']) <= route_ids:
                    raise ValueError('Use actual research route IDs in the formulation')
        calls_before_map = self.store.get("calls_used", 0)
        reviews = self.store.get('problem_reviews', {})
        changes = self.store.get('current_problem_changes', [])
        contrasts = self.store.get('problem_contrasts', {})
        focus = selection_focus(pool, cases, contrasts, self.store.get('research_intent'), user_goal)
        from .research_teams import defenses, selection_revisions
        session = self.store.get('group_session') or {}
        from .roundtable import check_decision, joint_context, panel_context, record_decision
        replies = defenses(session)
        joint = joint_context(session)
        revisions = selection_revisions(session, self.store.get('problem_argument_revisions', {}))
        arguments = {"problem_cases": cases, "selection_focus": focus,
            **({'defenses': replies} if replies else {}),
            **({'joint_idea': joint} if joint else {}),
            **({'panel_insight': panel_context(session)} if session.get('panel_insight') else {}),
            **review_handoff(reviews, cases, changes),
            **({'reading_changes': changes} if reviews else {}),
            "cross_paper_synthesis": pool.get('cross_paper_synthesis', []),
            "problem_contrasts": contrasts,
            "explanation_comparisons": self.store.get('problem_explanations', {}),
            "argument_revisions": revisions,
            "response_analyses": self.store.get("problem_response_analyses", {}),
            "background_logic": pool['background_logic'], "approach_landscape": pool['approach_landscape'],
            "max_candidates": self.config["max_candidates"]}
        if replies:
            from .team_memory import decision_sources
            context = decision_sources(context, arguments, chair=True)
        problem = self.task("map", {**context, **arguments}, validate_problem, publish=False)
        problem = {**problem, 'cross_paper_synthesis': pool.get('cross_paper_synthesis', []),
                   'problem_contrasts': self.store.get('problem_contrasts', {}),
                   'explanation_comparisons': self.store.get('problem_explanations', {})}
        from .research_intent import apply_formulation
        problem = apply_formulation(problem, self.store.get('research_intent'))
        if replies:
            problem['defenses'] = {row['opportunity_id']: row for row in replies}
            record_decision(self, session, problem)
        else:
            self.store.set("problem_model", problem)
        self.activity("map", problem, self.store.get("calls_used", 0) == calls_before_map)
        return problem

    def form_ideas(self):
        return self.propose_from_problems(self.discover_problems())

    def propose_from_problems(self, problem):
        from .idea_neighborhood import read_neighborhoods
        from .problem_discovery import argument_handoff
        context = self.ideation_context()
        # Commit the research choice before any method is generated. Keep the full
        # pool in storage, but give the constructor only the selected problems.
        decisions = {item['opportunity_id']: item for item in problem['selected_problems']}
        selected_problem = {**problem, 'opportunities': [item for item in problem['opportunities']
                                                       if item['id'] in decisions]}
        handoff = argument_handoff(selected_problem)
        proposal_payload = {**context, "problem_model": selected_problem,
                            "argument_handoff": handoff,
                            "problem_discussion": self.discussion_handoff(),
                            "proposal_mode": "draft", "max_candidates": self.config["max_candidates"]}
        validate_proposal = lambda value: validate_idea_proposal(
            value, context, problem, self.config['max_candidates'])
        calls_before = self.store.get('calls_used', 0)
        self.phase = 'ideation_draft'
        draft = self.task("propose", proposal_payload, validate_proposal, publish=False)
        self.store.set('idea_draft', draft)
        neighborhoods = read_neighborhoods(self, draft, selected_problem)
        self.phase = 'ideation'
        result = draft
        if neighborhoods:
            result = self.complete_ideas(context, selected_problem, draft, neighborhoods)
        self.activity('propose', result, self.store.get('calls_used', 0) == calls_before)
        return result

    def complete_ideas(self, context, problem, draft, neighborhoods=None):
        """Complete a saved draft using the normal task, checks and call budget.

        Pass raw results from read_neighborhoods to merge them into the initial
        context. With neighborhoods=None, context is an already merged snapshot,
        including its idea_neighborhoods metadata. This method does not discover,
        select or read sources, and leaves publication to its caller.
        """
        from .idea_neighborhood import with_neighborhoods
        from .problem_discovery import argument_handoff
        context = (with_neighborhoods(context, neighborhoods) if neighborhoods is not None
                   else deepcopy(context))
        chosen_ids = {item['opportunity_id'] for item in problem['selected_problems']}
        selected_problem = {**problem, 'opportunities': [item for item in problem['opportunities']
                                                       if item['id'] in chosen_ids]}
        self.phase = 'ideation'
        return self.task('propose', {**context, 'problem_model': selected_problem,
            'argument_handoff': argument_handoff(selected_problem),
            'problem_discussion': self.discussion_handoff(),
            'proposal_mode': 'complete', 'draft_proposals': draft['candidates'],
            'max_candidates': self.config['max_candidates']},
            lambda value: validate_idea_proposal(value, context, problem, self.config['max_candidates']),
            publish=False)

    def run_questions(self, *, interactive=False, continue_problem=False):
        from .question_workflow import run_questions
        return run_questions(self, interactive=interactive, continue_problem=continue_problem)

    def run(self, *, interactive=False, continue_problem=False):
        recovered = self.store.interrupt_running_tasks()
        if recovered:
            self.store.event('interrupted_tasks_recovered', {'count': recovered})
        from .problem_dialogue import WAITING, source_key, open_checkpoint
        checkpoint = self.store.get('problem_checkpoint')
        checkpoint_valid = bool(checkpoint and checkpoint.get('source_key') == source_key(self))
        if checkpoint_valid and checkpoint['state'] == 'discussing' and not continue_problem:
            self.store.set('status', WAITING)
            return
        if continue_problem:
            if not checkpoint or checkpoint['state'] != 'discussing':
                raise ValueError('当前没有待讨论的问题。使用 /run 开始或恢复研究。')
            if self.store.get('pending_chat_message'):
                raise ValueError('上一条讨论尚未成功处理，请重新发送或补充意见，再 /continue；原消息已保存。')
            if not checkpoint_valid:
                raise ValueError('论文或研究范围已变化，请 /run 更新问题后再讨论。原对话和要点已保留。')
            checkpoint.update(state='confirmed', confirmed_revision=checkpoint['revision'], confirmed_at=now(),
                              confirmed_by='/continue')
            from .conversation import after_continue
            self.store.set_many({'problem_checkpoint': checkpoint, 'problem_model': checkpoint['current'],
                                 'conversation_memory': after_continue(self.store)})
        # A confirmed checkpoint remains the starting point after interruption.
        using_checkpoint = checkpoint_valid and checkpoint['state'] == 'confirmed'
        if checkpoint and not checkpoint_valid:
            self.store.event('problem_checkpoint_invalidated', checkpoint)
            self.store.set_many({'problem_checkpoint': None, 'cohort': None})
        self.store.set("status", "running")
        try:
            self.phase = 'ideation'
            cohort = self.store.get("cohort")
            cohort_key = digest([PROMPT_VERSION, self.skill_key, self.reading_settings, self.store.get("topic"), self.user_notes(), self.config["constraints"], self.config["max_candidates"]])
            cohort_key = digest([cohort_key, config_scope(self.config), config_scope(self.config, 'novelty')])
            cohort_key = digest([cohort_key, {key: self.config.get(key) for key in (
                'max_papers', 'search_results_per_query', 'search_source', 'search_venues',
                'backend', 'model', 'api_provider', 'base_url', 'codex_bin', 'codex_profile')}])
            if self.config.get("reasoning_effort"):
                cohort_key = digest([cohort_key, self.config["reasoning_effort"]])
            if using_checkpoint:
                cohort_key = digest([cohort_key, checkpoint['current'], checkpoint['confirmed_revision']])
            continuing = bool(cohort and cohort.get('key') == cohort_key)
            if not continuing and not using_checkpoint:
                self.progress('[concept] 第一阶段 · 文献构思：理解背景与问题，比较已有动机和贡献，提出 idea。')
                self.initial_search()
            initial_ids = self.initial_paper_ids()
            if not self.store.rows("papers"):
                self.progress('[analysis] 先提出可检验的问题与基本思路，第二阶段围绕它提供技术参考。')
            if not using_checkpoint:
                self.retrieve_full_texts(initial_ids)
                self.read_papers(initial_ids)
                self.audit_papers(initial_ids)
            if cohort:
                try:
                    check_references(cohort["proposed"], {e["id"] for e in self.store.rows("evidence")}, {p["id"] for p in self.store.rows("papers")})
                except ValueError:
                    cohort = None
            cohort_created = False
            if not cohort or cohort.get("key") != cohort_key:
                if using_checkpoint:
                    proposed = self.propose_from_problems(checkpoint['current'])
                elif interactive or checkpoint:
                    problem = self.discover_problems()
                    open_checkpoint(self, problem)
                    return
                else:
                    proposed = self.form_ideas()
                if self.store.rows("candidates"):
                    # Older papers lack selection.phase. Preserve their design
                    # provenance before archiving the only records that know it.
                    design_ids = set(self.store.get('design_paper_ids', [])) | {
                        pid for candidate in self.store.rows('candidates')
                        for pid in candidate.get('retrieved_work_ids', [])}
                    self.store.set('design_paper_ids', sorted(design_ids))
                    self.store.event("cohort_archived", {"candidates": self.store.rows("candidates")})
                cohort = {"key": cohort_key, "proposed": proposed, "created_at": now(),
                          'initial_paper_ids': self.initial_paper_ids()}
                self.store.set("cohort", cohort)
                self.store.set("no_candidate_reason", proposed["no_candidate_reason"])
                cohort_created = True
            else:
                proposed = cohort["proposed"]
            old = {} if cohort_created else {c["id"]: c for c in self.store.rows("candidates")}
            directions = {item['id']: item for item in self.store.get('problem_model', {}).get('opportunities', [])}
            candidates = []
            for item in proposed["candidates"]:
                idea_id = "idea_" + digest(item)[:10]
                candidate = {"id": idea_id, "proposal": item, "versions": [], "execution_status": "pending", "research_status": "proposed", "empirical_status": "untested"}
                if idea_id in old:
                    candidate = old[idea_id]
                selected = directions.get(item['opportunity_id'])
                if selected and 'selected_opportunity' not in candidate:
                    candidate['selected_opportunity'] = {key: selected[key]
                        for key in ('id', 'question', 'problem_origin', 'basis', 'derivation',
                                    'prior_art_delta', 'why_it_matters', 'bottleneck_hypothesis', 'research_need', 'research_route_ids')
                        if key in selected}
                    decision = next((decision for decision in self.store.get('problem_model', {}).get('selected_problems', [])
                                     if decision['opportunity_id'] == item['opportunity_id']), None)
                    if decision:
                        candidate['selected_opportunity']['selection_reason'] = decision['selection_reason']
                candidates.append(candidate)
            self.store.replace_candidates(candidates)
            for candidate in candidates:
                self.develop_candidate(candidate)
            self.store.set("status", "completed")
            self.store.event("run_completed", {"candidate_count": len(candidates)})
        except KeyboardInterrupt:
            self.store.interrupt_running_tasks()
            self.store.set('status', 'interrupted')
            self.store.event('run_interrupted', {})
            raise
        except BudgetExhausted:
            self.store.set("status", "budget_exhausted")
            raise
        except Exception:
            self.store.set("status", "blocked")
            raise
        finally:
            self.store.set("elapsed_s", self.previous_elapsed + time.monotonic() - self.started)

    def develop_candidate(self, candidate):
        def revision_requested(review):
            # A positive assessment can still contain a concrete revision.
            # An empty review with a leftover action label should not loop.
            return (review.get('next_action', {}).get('kind') == 'revise'
                    and bool(review.get('issues') or review.get('revision_instructions', '').strip()))

        # Keep an immutable reference for the bounded revision task. This is a
        # record of the original proposal, not an automated semantic drift test.
        snapshot = lambda value: json.loads(json.dumps(value, ensure_ascii=False))
        candidate.setdefault("original_anchor", {
            field: candidate["proposal"].get(field, "")
            for field in ("problem", "hypothesis", "prediction")
        })
        original_anchor = snapshot(candidate["original_anchor"])
        anchored_proposal = {**candidate["proposal"], **original_anchor}
        substantive_sections = ("method", "motivation", "idea_core", "design_axes", "design_decisions", "prior_art", "novelty_claim", "feasibility", "validation")
        progress_limitation = (
            "Exact structured-content and evidence-ID comparison only; wording changes may be counted "
            "as changes, and changed text does not establish that an objection was resolved."
        )

        def changed_fields(before, after, path=""):
            if isinstance(before, dict) and isinstance(after, dict):
                changes = []
                for key in sorted(set(before) | set(after)):
                    changes.extend(changed_fields(before.get(key), after.get(key), f"{path}.{key}" if path else key))
                return changes
            return [] if before == after else [{"field": path, "previous": snapshot(before), "current": snapshot(after)}]

        development_key = digest([PROMPT_VERSION, self.skill_key, self.config["backend"], self.config.get("model"), self.config.get("api_provider"), self.config.get("base_url"), self.config.get("codex_bin"), self.config.get("codex_profile"), self.config["constraints"], self.config["max_rounds"], self.reading_settings])
        if self.config.get("reasoning_effort"):
            development_key = digest([development_key, self.config["reasoning_effort"]])
        if candidate.get("development_key") not in {None, development_key}:
            self.store.event("candidate_versions_archived", {"candidate_id": candidate["id"], "versions": candidate.get("versions", [])})
            candidate.update(versions=[], dialogue=[], development_complete=False)
            candidate.pop("spec", None)
            candidate.pop("review", None)
            candidate.pop('pending_round', None)
            candidate.pop('comparison_ready', None)
            candidate.pop('design_ready', None)
            candidate.pop('design_transfers', None)
            candidate.pop('design_search_plan', None)
            candidate.pop('design_search_complete', None)
            candidate.pop('design_followup_question', None)
        candidate["development_key"] = development_key
        versions = list(candidate.get("versions", []))
        # A spec may have been saved just before an interrupted review. Resume
        # from the last completed round so that the same task input hits cache.
        current = versions[-1]['spec'] if versions else None
        review = versions[-1]['review'] if versions else None
        pending_revision = (review is not None and revision_requested(review)
                            and len(versions) < self.config['max_rounds']
                            and versions[-1].get('revision_record', {}).get('progress_check', {}).get('outcome')
                            != 'no_detectable_progress')
        if candidate.get("development_complete") and not pending_revision:
            self.progress(f"cached candidate {candidate['id']}")
            return
        if candidate.get('development_complete'):
            candidate['development_complete'] = False
            self.progress('[review] 继续已保存的具体修订意见，复用已有文献与技术参考。')
            self.store.put('candidates', candidate)
        self.prepare_design(candidate)
        for round_index in range(len(versions), self.config["max_rounds"]):
            context = self.context()
            evidence_ids = {e["id"] for e in context["evidence"]}
            paper_ids = {p["id"] for p in context["papers"]}
            def spec_check(value):
                check_references(value, evidence_ids, paper_ids)
                motive = value["motivation"]
                from .idea_neighborhood import validate_information_path
                validate_information_path(value['idea_core'])
                if (not motive["evidence_ids"] and motive['basis'] == 'source_observation') or any(not str(v).strip() for k, v in motive.items() if k != "evidence_ids"):
                    raise ValueError("Method needs a complete, evidence-grounded motivation chain")
                validate_comparisons(value["prior_art"]["overlaps"])
                evidence_gate(value, context["evidence"])
                assess_feasibility(value, context["evidence"])
                if not value["method"]["changes"] or not value["method"]["summary"].strip():
                    raise ValueError("Missing concrete technical direction or changes")
                decisions = value['design_decisions']
                axes = normalize_design_axes(value['design_axes'])
                if {a['id'] for a in axes} != {a['id'] for a in candidate['design_search_plan']['design_axes']}:
                    raise ValueError('Keep technical choices connected to the planned technical angles')
                check_axis_links(decisions, axes, require_all=True)
                if not 1 <= len(decisions) <= 3 or any(
                        not text.strip() for item in decisions for key, text in item.items() if key not in {'evidence_ids', 'first_test', 'axis_ids'}):
                    raise ValueError('Explain one to three design choices with rationale, adaptation and a simple alternative')
                if round_index:
                    requested = {item['issue'] for item in (review or {}).get('issues', [])}
                    responses = value['review_responses']
                    answered = [item['issue'] for item in responses]
                    if set(answered) != requested or len(answered) != len(set(answered)):
                        raise ValueError('Respond once to each review issue; adopt, adapt, decline with reasons, or turn it into a test')
                    if any(not r['change'].strip() or not r['reason'].strip() for r in responses):
                        raise ValueError('Every review response needs a concrete design choice and reason')
            previous_spec, previous_review = current, review
            previous_record = versions[-1].get("revision_record", {}) if versions else {}
            previous_evidence_ids = previous_record.get("evidence_ids")
            payload = {**context, "candidate": anchored_proposal, "round": round_index + 1,
                       'selected_opportunity': candidate.get('selected_opportunity', {}),
                       'design_search_plan': candidate.get('design_search_plan', {}),
                       'design_transfers': candidate.get('design_transfers', [])}
            if current is not None:
                payload.update(previous_spec=current, review=review)
                if previous_record:
                    payload["previous_revision_record"] = previous_record
            pending = candidate.get('spec') if candidate.get('pending_round') == round_index else None
            if pending is not None:
                try:
                    validate(pending, SCHEMAS['develop'])
                    spec_check(pending)
                except ValueError:
                    pending = None
            current = pending if pending is not None else self.task(
                "develop" if round_index == 0 else "refine", payload, spec_check)
            candidate.update(spec=current, pending_round=round_index, empirical_status='untested', execution_status='running')
            self.store.put('candidates', candidate)
            novelty, warnings = evidence_gate(current, context["evidence"])
            comparison = assess_novelty(current, context["evidence"])
            feasibility = assess_feasibility(current, context["evidence"])
            warnings.extend(feasibility["warnings"])
            def review_check(value):
                check_references(value, evidence_ids, paper_ids)
                assess_motivation({**candidate["proposal"], "motivation": current["motivation"]}, value, context["evidence"])
            review_payload = {**context, "candidate": anchored_proposal, "method_spec": current,
                              'selected_opportunity': candidate.get('selected_opportunity', {}),
                              'design_transfers': candidate.get('design_transfers', [])}
            if previous_review is not None:
                review_payload.update(previous_review=previous_review, previous_revision_record=previous_record)
            review = self.task("review", review_payload, review_check)
            motivation = assess_motivation({**candidate["proposal"], "motivation": current["motivation"]}, review, context["evidence"])
            warnings.extend(motivation["warnings"])
            # A review verdict alone cannot prove novelty coverage or empirical success.
            if review["verdict"] == "covered" and novelty != "covered":
                warnings.append("Reviewer coverage opinion is unconfirmed; retain candidate for targeted checking.")
            critical = any(i["severity"] == "critical" for i in review["issues"])
            research_status = "prerequisites_unverified" if feasibility["status"] == "prerequisites_unverified" else "specified_for_test"
            if review["verdict"] == "blocked":
                research_status = "implementation_blocked"
            elif review["verdict"] == "refine" or critical or revision_requested(review):
                research_status = "needs_revision"
            if motivation["status"] == "needs_revision":
                research_status = "needs_revision"
            elif motivation["status"] == "motivation_unresolved" and research_status == "specified_for_test":
                research_status = "motivation_unresolved"
            if novelty == "covered":
                research_status = "overlap_requires_confirmation"
            if feasibility["status"] == "blocked":
                research_status = "implementation_blocked"
            candidate.update(spec=current, review=review, novelty_status=novelty, warnings=warnings,
                comparison_gaps=comparison["comparison_gaps"], feasibility_status=feasibility["status"], feasibility_assessment=feasibility,
                motivation_status=motivation["status"], motivation_assessment=motivation,
                empirical_status="untested", research_status=research_status, execution_status="completed",
                review_scope="separate task using configured backend; not empirical validation")
            pending = feasibility["blocking_checks"]
            if pending:
                item = pending[0]
                candidate["recommended_action"] = {"kind": "resolve_prerequisite",
                    "description": item.get("verification_plan") or item.get("acquisition_plan") or str(item),
                    "decision_impact": "Choose an available implementation path for this design."}
            else:
                candidate.pop("recommended_action", None)
            changes = [] if previous_spec is None else changed_fields(
                {key: previous_spec.get(key) for key in substantive_sections},
                {key: current.get(key) for key in substantive_sections})
            same_evidence = previous_evidence_ids is not None and evidence_ids == set(previous_evidence_ids)
            exact_repeat = previous_spec is not None and not changes and same_evidence
            revision_record = {
                "original_anchor": snapshot(original_anchor),
                "previous_objections": snapshot((previous_review or {}).get("issues", [])),
                "previous_revision_instructions": (previous_review or {}).get("revision_instructions", ""),
                "changed_fields": changes,
                "evidence_ids": sorted(evidence_ids),
                "new_evidence_ids": sorted(evidence_ids - set(previous_evidence_ids or [])),
                "designer_responses": snapshot(current.get('review_responses', [])),
                "pending_concerns": {
                    "issues": snapshot(review["issues"]),
                    "unresolved_questions": snapshot(review["unresolved_questions"]),
                    "revision_instructions": review["revision_instructions"],
                },
                "progress_check": {
                    "method": "exact_structured_content_and_evidence_ids",
                    "outcome": ("initial" if previous_spec is None else "unchanged" if exact_repeat
                        else "baseline_unavailable" if not changes and previous_evidence_ids is None else "changed"),
                    "limitation": progress_limitation,
                },
            }
            versions.append({"round": round_index + 1, "spec": current, "review": review, "novelty_status": novelty,
                "feasibility_status": feasibility["status"], "revision_record": revision_record})
            candidate.setdefault('dialogue', []).extend([
                {'round': round_index + 1, 'from': 'designer', 'to': 'reviewer',
                 'method': snapshot(current['method']['changes']), 'responses': snapshot(current.get('review_responses', []))},
                {'round': round_index + 1, 'from': 'reviewer', 'to': 'designer',
                 'issues': snapshot(review['issues']), 'revision': review['revision_instructions']}])
            candidate["versions"] = list(versions)
            candidate.pop('pending_round', None)
            self.store.put("candidates", candidate)
            self.store.event("candidate_updated", {"id": candidate["id"], "round": round_index + 1, "novelty_status": novelty, "review_verdict": review["verdict"]})
            action = review["next_action"]
            added_evidence = False
            if round_index + 1 < self.config["max_rounds"] and action["kind"] == "search":
                before = {p['id'] for p in self.store.rows('papers')}
                if self.search_once(action["description"], action["decision_impact"], purpose='design', candidate=candidate):
                    new = [p['id'] for p in self.store.rows('papers') if p['id'] not in before]
                    candidate['retrieved_work_ids'] = list(dict.fromkeys(new + candidate.get('retrieved_work_ids', [])))
                    candidate['design_followup_question'] = action['decision_impact']
                    candidate.pop('design_ready', None)
                    # The review supplied a specific design question. Read its
                    # selected sources without initiating another broad search.
                    self.prepare_design(candidate, search=False)
                    added_evidence = True
            # A search may still break an otherwise repeated revision. Compare
            # actual evidence IDs, not merely a successful retrieval response.
            after_action_ids = {e["id"] for e in self.store.rows("evidence")}
            revision_record["evidence_ids_after_action"] = sorted(after_action_ids)
            revision_record["new_evidence_ids_after_action"] = sorted(after_action_ids - evidence_ids)
            if exact_repeat and after_action_ids != evidence_ids:
                revision_record["progress_check"]["outcome"] = "evidence_changed_after_action"
            needs_more_revision = (review["verdict"] == 'refine' or revision_requested(review) or novelty == 'covered'
                                   or motivation["status"] == "needs_revision" or critical or feasibility['status'] == 'blocked')
            if exact_repeat and after_action_ids == evidence_ids and needs_more_revision:
                candidate["research_status"] = "no_detectable_progress"
                revision_record["progress_check"]["outcome"] = "no_detectable_progress"
                candidate["warnings"].append("Repeated refinement changed neither the tracked content nor the evidence; candidate retained. " + progress_limitation)
                concern = next((issue["issue"] for issue in review["issues"]), None)
                concern = concern or next(iter(review["unresolved_questions"]), None) or review["revision_instructions"]
                candidate["recommended_action"] = {
                    "kind": current['next_action']['kind'],
                    "description": current['next_action']['description'] or current['motivation']['necessity_test'],
                    "decision_impact": "Resolve the remaining research question: " + (concern or current['validation']['weakest_assumption']),
                }
                self.progress('[review] 本轮讨论已收束：保存 idea、技术参考和关键判断。')
                self.store.event("revision_stalled", {"candidate_id": candidate["id"], "round": round_index + 1,
                    "reason": "exact_repeat_without_new_evidence"})
                break
            # Code/experiment actions are proposed, never silently executed.
            if not needs_more_revision and not added_evidence:
                break
        if candidate.get("research_status") == "needs_revision" and len(versions) >= self.config["max_rounds"]:
            candidate["research_status"] = "round_limit_reached"
        candidate["development_complete"] = True
        self.store.put("candidates", candidate)
