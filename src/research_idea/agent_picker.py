"""Interactive and one-line choices for the terminal, using the Web catalogue."""
from __future__ import annotations

import asyncio

from .agent_models import (CLI_BINARIES, GROUPS_PAUSED, GROUP_ROLES, PROVIDERS, ROLE_LABELS,
                           assignment_summary, effort_levels, role_update)
from .model_discovery import provider_catalog


async def choose_assignment(chat, value):
    """Return a settings patch only after a complete choice. Blank cancels any step."""
    labels = ROLE_LABELS
    args = value.split()
    if len(args) > 4:
        raise ValueError('用 /agent 选择，或输入 /agent 角色 连接方式 模型 [思考强度]。')
    if not args:
        options = dict(zip(assignment_summary(chat.cfg).splitlines(), ROLE_LABELS))
        selected = await chat.pick('给哪个角色选模型？', list(options))
        if not selected:
            return
        args = [options.get(selected, selected)]
    role = args[0]
    if role in GROUP_ROLES:
        raise ValueError(GROUPS_PAUSED)
    if role not in labels:
        raise ValueError('可选角色为 ' + '、'.join(labels))
    if len(args) == 1:
        options = {'跟随主研究者': 'inherit'} if role != 'main' else {}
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
        if backend in CLI_BINARIES:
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
