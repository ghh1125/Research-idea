"""Interactive and one-line choices for the terminal, using the Web catalogue."""
from __future__ import annotations

import asyncio

from .agent_models import (PROVIDERS, ROLE_LABELS, GROUP_ROLES, MAX_GROUPS, grouped,
                           assignment_summary, effort_levels, model_label, role_update)
from .model_discovery import provider_catalog


async def choose_assignment(chat, value):
    """Return a settings patch only after a complete choice. Blank cancels any step."""
    labels = {**ROLE_LABELS, **GROUP_ROLES}
    args = value.split()
    if len(args) > 4:
        raise ValueError('用 /agent 选择，或输入 /agent 角色 连接方式 模型 [思考强度]。')
    if not args:
        options = dict(zip(assignment_summary(chat.cfg).splitlines(), ROLE_LABELS))
        if grouped(chat.cfg):
            teams = {'总课题组': 'main', **{f'第 {i} 组': f'g{i}' for i in range(1, MAX_GROUPS + 1)}}
            selected = await chat.pick('选择课题组', list(teams))
            if not selected:
                return
            team = teams.get(selected, selected)
            if team != 'main':
                options = {}
                for k, v in GROUP_ROLES.items():
                    if k.startswith(team + '-'):
                        model = chat.cfg.get('agent_models', {}).get(k)
                        default = '跟随主研究者' if k.endswith('-lead') else '跟随本组主研究者'
                        options[f'{v} ({k}) · {model_label(model) if model else default}'] = k
                if not options:
                    raise ValueError('请选择总课题组或已有的小组编号。')
        selected = await chat.pick('给哪个角色选模型？', list(options))
        if not selected:
            return
        args = [options.get(selected, selected)]
    role = args[0]
    if role not in labels:
        raise ValueError('可选角色为 ' + '、'.join(labels))
    if len(args) == 1:
        label = '跟随本组主研究者' if role in GROUP_ROLES and not role.endswith('-lead') else '跟随主研究者'
        options = {label: 'inherit'} if role != 'main' else {}
        options.update({label: key for key, label in PROVIDERS.items()})
        selected = await chat.pick(f'{labels[role]} · 该角色的研究材料会发往所选连接', list(options))
        if not selected:
            return
        args.append(options.get(selected, selected))
    backend = args[1]
    if backend == 'inherit' and len(args) == 2:
        return role_update(chat.cfg, role, None)
    if backend not in PROVIDERS:
        raise ValueError('可选连接方式为 ' + '、'.join(PROVIDERS))
    effort = args[3] if len(args) == 4 else ''
    if len(args) >= 3:
        model = args[2]
    else:
        catalog = await asyncio.to_thread(provider_catalog, chat.cfg, backend)
        chat.show('system', catalog['error'] or catalog['note'])
        options = [m['id'] for m in catalog['models']]
        if backend in {'codex', 'claude'}:
            options.append('default')
        model = await chat.pick(f'{PROVIDERS[backend]} · 选择模型或输入模型 ID', options)
        if not model:
            return
        levels = next((m['levels'] for m in catalog['models'] if m['id'] == model), None)
        if levels := levels or effort_levels(backend):
            effort = await chat.pick('思考强度 · inherit 沿用该模型默认值', ['inherit', *levels])
            if not effort:
                return
            if effort != 'inherit' and effort not in levels:
                raise ValueError('请选择该模型支持的思考强度。')
    return role_update(chat.cfg, role, dict(backend=backend, model='' if model == 'default' else model,
                                            reasoning_effort='' if effort == 'inherit' else effort))
