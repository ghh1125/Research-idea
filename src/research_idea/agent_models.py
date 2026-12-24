"""Route a small, explicit set of research roles to project-local model choices."""
from __future__ import annotations

import os
from pathlib import Path
import re
import shutil

from .problem_reviews import REVIEW_ROLES
from .method_protocol import ROLES as METHOD_ROLES
from .store import digest


PROVIDERS = {
    'codex': 'Codex CLI', 'claude': 'Claude Code', 'antigravity': 'Antigravity CLI',
    'openai': 'OpenAI API', 'anthropic': 'Anthropic API',
    'deepseek': 'DeepSeek API', 'api': '项目 API',
}
CLI_BINARIES = {'codex': 'codex', 'claude': 'claude', 'antigravity': 'agy'}
API_PRESETS = {
    'openai': ('openai-compatible', 'https://api.openai.com/v1', 'OPENAI_API_KEY', 'max_completion_tokens'),
    'anthropic': ('anthropic', 'https://api.anthropic.com/v1', 'ANTHROPIC_API_KEY', 'max_tokens'),
    'deepseek': ('openai-compatible', 'https://api.deepseek.com/chat/completions', 'DEEPSEEK_API_KEY', 'max_tokens'),
}
ROLE_STAGES = {
    'brainstorm': 'brainstorm_ideas',
    'prior': 'review_prior_work', 'evidence': 'review_tractability',
    'value': 'review_significance', 'alternative': 'review_alternatives', 'score': 'score_idea',
}
ROLE_LABELS = {'main': '主研究者', 'brainstorm': '独立构思', **{
    role: REVIEW_ROLES[stage].label for role, stage in ROLE_STAGES.items() if stage in REVIEW_ROLES},
    'score': 'Idea 评分'}
STAGE_ROLES = {stage: role for role, stage in ROLE_STAGES.items()}
STAGE_ROLES['compare_ideas'] = 'score'
STAGE_ROLES.update(METHOD_ROLES)
MAX_GROUPS = 5
# Local roles mirror the seven central roles. The original slot names
# 'reader' and 'critic' still resolve to the same model overrides.
GROUP_ROSTER = {
    'lead': ('主研究者', 'group_argument'),
    'brainstorm': ('独立构思', 'group_brainstorm'),
    'reader': ('已有工作与查证', 'review_prior_work'),
    'evidence': ('可行性', 'review_tractability'),
    'value': ('研究价值', 'review_significance'),
    'critic': ('其他解释', 'review_alternatives'),
    'score': ('独立评分', 'score_idea'),
}
GROUP_LABELS = {role: label for role, (label, _) in GROUP_ROSTER.items()}
GROUP_STAGES = {stage: role for role, (_, stage) in GROUP_ROSTER.items()}
GROUP_STAGES.update(group_revision='lead', group_exchange='lead', group_defense='lead', group_contribution='lead',
                    plan_problem_reading='reader', read_problem_source='reader', screen_papers='reader')
STAGE_ROLES['panel_brainstorm'] = STAGE_ROLES['panel_synthesis'] = 'brainstorm'
OPENING_ROLES = ('prior', 'evidence', 'value', 'alternative', 'score')
STAGE_ROLES.update({'opening_' + role: role for role in OPENING_ROLES})
GROUP_ROLES = {f'g{i}-{role}': f'第 {i} 组 · {label}'
               for i in range(1, MAX_GROUPS + 1) for role, label in GROUP_LABELS.items()}
ASSIGNABLE = {**ROLE_STAGES, **GROUP_ROLES}
TEAM_LABELS = {'single': '单课题组', 'groups': '多课题组'}
GROUPS_PAUSED = '多课题组模式已暂停。请使用单课题组，或关闭多 Agent 协作。'


def grouped(config):
    return config.get('multi_agent', True) and config.get('team_mode') == 'groups'


def stage_role(stage, group=0):
    if group and stage in GROUP_STAGES:
        return f'g{group}-{GROUP_STAGES[stage]}'
    return STAGE_ROLES.get(stage)


def active_role(config, role):
    if role == 'main':
        return True
    return grouped(config) if role in GROUP_ROLES else bool(config.get('multi_agent'))


MODEL_ID = re.compile(r'[A-Za-z0-9][A-Za-z0-9_./:@+-]{0,199}')
MODEL_FIELDS = ('backend', 'model', 'reasoning_effort')
REASONING_EFFORTS = ('none', 'minimal', 'low', 'medium', 'high', 'xhigh', 'max', 'ultra')
DEEPSEEK_EFFORTS = ('none', 'low', 'high', 'max')


def effort_levels(provider):
    return {'codex': REASONING_EFFORTS, 'deepseek': DEEPSEEK_EFFORTS,
            'antigravity': ('low', 'medium', 'high', 'xhigh', 'max')}.get(provider, ())


def api_settings(config):
    """Choose API credentials together with their destination, never individually."""
    preset = API_PRESETS.get(config['backend'])
    if not preset:
        return config
    provider, url, env, field = preset
    return {**config, 'api_provider': provider, 'base_url': url,
            'api_key_env': env, 'api_max_tokens_field': field}


def validate_choice(choice):
    if not isinstance(choice, dict) or set(choice) - set(MODEL_FIELDS):
        raise ValueError('每个角色只能设置连接方式、模型和思考强度。')
    provider = choice.get('backend')
    if not isinstance(provider, str) or provider not in PROVIDERS:
        raise ValueError('请选择有效的模型连接方式。')
    model, effort = choice.get('model', ''), choice.get('reasoning_effort', '')
    if not isinstance(model, str) or (model and not MODEL_ID.fullmatch(model)):
        raise ValueError('无效的模型名称。')
    if provider not in CLI_BINARIES and not model:
        raise ValueError('使用 API 需要指定模型。')
    if effort not in ('', *effort_levels(provider)):
        raise ValueError('所选连接方式不支持该思考强度。')
    return {'backend': provider, 'model': model, 'reasoning_effort': effort}


def validated_assignments(values):
    if not isinstance(values, dict) or set(values) - set(ASSIGNABLE):
        raise ValueError('无效的 Agent 设置。可选角色为 ' + '、'.join(ASSIGNABLE))
    return {role: validate_choice(choice) for role, choice in values.items()}


def role_update(config, role, choice):
    """Return a settings patch. Clearing an override restores live inheritance."""
    if role == 'main' and choice is not None:
        return validate_choice(choice)
    if role not in ASSIGNABLE:
        raise ValueError('请选择有效的 Agent。用 /agent 查看全部角色。')
    assignments = dict(config.get('agent_models', {}))
    if choice is None:
        assignments.pop(role, None)
    else:
        assignments[role] = validate_choice(choice)
    return {'agent_models': assignments}


def parse_assignment(config, spec):
    """Batch syntax: score=claude:sonnet or value=codex:model@high."""
    role, sep, raw = spec.partition('=')
    if role in GROUP_ROLES and not grouped(config):
        raise ValueError(GROUPS_PAUSED)
    if sep and raw == 'inherit':
        return role_update(config, role, None)
    provider, colon, model = raw.partition(':')
    if not sep or not colon or not model:
        raise ValueError('用 ROLE=BACKEND:MODEL 指定，例如 score=claude:sonnet。')
    effort = ''
    if effort_levels(provider) and '@' in model:
        model, effort = model.rsplit('@', 1)
    return role_update(config, role, dict(backend=provider, model='' if model == 'default' else model,
                                          reasoning_effort=effort))


def for_stage(config, stage, group=0):
    """Keep the original backend object for all unassigned tasks, including chat."""
    if config['backend'] == 'demo' or (stage in METHOD_ROLES and not config.get('multi_agent', True)):
        return config
    role = stage_role(stage, group)
    assignments = config.get('agent_models', {})
    override = assignments.get(role)
    if override is None and role in GROUP_ROLES:
        override = assignments.get(f'g{group}-lead')
    if override is None:
        return config
    choice = validate_choice(override)
    if all(config.get(k, '') == v for k, v in choice.items()):
        return config
    return {**config, **choice}


def model_info(config):
    """Public model identity. Never include credentials, endpoint paths or profile names."""
    return {k: config.get(k, '') for k in MODEL_FIELDS}


def method_model_info(config):
    """Identify the requested model and speed separately from provider billing."""
    info = model_info(config)
    if info.get('backend') == 'codex' and config.get('codex_fast'):
        info['requested_service_tier'] = 'fast'
    return info


def model_label(info):
    if not info:
        return ''
    backend = info.get('backend')
    fast = backend == 'codex' and (info.get('codex_fast') or info.get('requested_service_tier') == 'fast')
    return ' · '.join(filter(None, (PROVIDERS.get(backend, backend),
                                    info.get('model') or '默认模型', info.get('reasoning_effort'),
                                    'Fast' if fast else '')))


def model_key(config):
    """Cache the actual connection, independent of unrelated agents' settings."""
    info = model_info(config)
    if config['backend'] == 'codex':
        info.update({k: config.get(k) for k in ('codex_bin', 'codex_profile')})
    elif config['backend'] in (*API_PRESETS, 'api'):
        api = api_settings(config)
        info.update({k: api.get(k) for k in ('api_provider', 'base_url', 'api_key_env',
                                              'api_max_tokens_field', 'max_output_tokens')})
    return digest(info)


def assignment_summary(config):
    lines = []
    for role, label in ROLE_LABELS.items():
        choice = config if role == 'main' else config.get('agent_models', {}).get(role)
        lines.append(f'{label} ({role}) · {model_label(choice) if choice else "跟随主研究者"}')
    return '\n'.join(lines)


def connection_checks(config):
    """Summarize prerequisites for explicitly chosen connections without authenticating."""
    checks = {}
    for role, choice in {'main': model_info(config), **config.get('agent_models', {})}.items():
        if role in GROUP_ROLES and not grouped(config):
            continue
        backend = choice['backend']
        if backend == 'demo':
            continue
        row = {**model_info(choice), 'ready': True}
        if backend in CLI_BINARIES:
            binary = os.path.expanduser(config['codex_bin']) if backend == 'codex' else CLI_BINARIES[backend]
            row.update(requirement=CLI_BINARIES[backend], ready=bool(shutil.which(binary)))
        else:
            from .backends.api import APIBackend
            from .backend_types import BackendError
            try:
                key = APIBackend(api_settings({**config, **choice}), Path('.')).credential_env()
                row.update(requirement=key, ready=not key or bool(os.environ.get(key)))
            except BackendError:
                row.update(requirement='base_url / api_key_env', ready=False, invalid=True)
        checks[role] = row
    return checks
