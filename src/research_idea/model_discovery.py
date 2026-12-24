"""Read model metadata without exposing credentials or starting turns."""
from __future__ import annotations

import json
import os
from pathlib import Path
import queue
import re
import shutil
import subprocess
import threading
import time

from . import __version__
from .config import REASONING_EFFORTS
from .agent_models import API_PRESETS, MODEL_ID, PROVIDERS, api_settings, effort_levels
from .backend_types import BackendError


def normalize_models(items):
    models, seen = [], set()
    if not isinstance(items, list):
        return models
    for item in items:
        if not isinstance(item, dict) or item.get('hidden') or item.get('visibility', 'list') != 'list':
            continue
        ident = item.get('model') or item.get('slug') or item.get('id')
        if not isinstance(ident, str) or not ident or any(c.isspace() for c in ident) or ident in seen:
            continue
        levels = item.get('supportedReasoningEfforts', item.get('supported_reasoning_levels', []))
        levels = levels if isinstance(levels, list) else []
        efforts = list(dict.fromkeys(r.get('reasoningEffort', r.get('effort')) for r in levels
                      if isinstance(r, dict) and r.get('reasoningEffort', r.get('effort')) in REASONING_EFFORTS))
        name = item.get('displayName', item.get('display_name', ident))
        default = item.get('defaultReasoningEffort', item.get('default_reasoning_level', ''))
        models.append({'id': ident, 'name': name if isinstance(name, str) else ident,
                       'levels': efforts, 'default_effort': default if default in efforts else ''})
        seen.add(ident)
    return models


def cached_catalog():
    path = Path(os.environ.get('CODEX_HOME', '~/.codex')).expanduser() / 'models_cache.json'
    try:
        if path.stat().st_size > 8 * 1024 * 1024:
            raise ValueError('cache size')
        data = json.loads(path.read_text(encoding='utf-8'))
        models = normalize_models(data.get('models'))
        fetched = data.get('fetched_at')
        return {'models': models, 'source': 'cache', 'updated_at': fetched if isinstance(fetched, str) else '',
                'note': '本地 Codex 缓存；可刷新读取 CLI 目录', 'error': ''}
    except (OSError, ValueError, TypeError, AttributeError):
        return {'models': [], 'source': 'unavailable', 'updated_at': '',
                'note': '没有可读的 Codex 模型缓存，请刷新', 'error': ''}


def read_codex_models(codex_bin='codex', profile=None, timeout=20):
    command = [codex_bin]
    if profile:
        command += ['--profile', profile]
    command += ['app-server', '--listen', 'stdio://']
    process = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                               stderr=subprocess.DEVNULL, text=True, encoding='utf-8', errors='replace')
    messages = queue.Queue()
    deadline = time.monotonic() + timeout

    def read():
        try:
            for line in iter(lambda: process.stdout.readline(2 * 1024 * 1024), ''):
                if len(line) >= 2 * 1024 * 1024:
                    break
                try:
                    message = json.loads(line)
                    # Ignore notifications; never forward raw diagnostics/account fields.
                    if isinstance(message, dict) and 'id' in message:
                        messages.put(message)
                except ValueError:
                    continue
        finally:
            messages.put(None)

    reader = threading.Thread(target=read, daemon=True)
    reader.start()

    def send(message):
        process.stdin.write(json.dumps(message) + '\n')
        process.stdin.flush()

    def request(ident, method, params):
        send({'id': ident, 'method': method, 'params': params})
        while True:
            try:
                message = messages.get(timeout=max(0, deadline - time.monotonic()))
            except queue.Empty:
                raise TimeoutError('Codex model list timed out') from None
            if message is None:
                raise RuntimeError('Codex model list closed')
            if message.get('id') == ident and 'method' not in message:
                if 'error' in message or not isinstance(message.get('result'), dict):
                    raise RuntimeError('Codex model list request failed')
                return message['result']

    try:
        request(1, 'initialize', {'clientInfo': {'name': 'research_idea', 'version': __version__}})
        send({'method': 'initialized', 'params': {}})
        items, cursor, cursors = [], None, set()
        for page in range(50):
            params = {'limit': 100, 'includeHidden': False}
            if cursor:
                params['cursor'] = cursor
            result = request(page + 2, 'model/list', params)
            if not isinstance(result.get('data'), list):
                raise RuntimeError('Invalid Codex model list')
            items.extend(result['data'])
            cursor = result.get('nextCursor')
            if not cursor:
                return normalize_models(items)
            if not isinstance(cursor, str) or cursor in cursors:
                raise RuntimeError('Invalid Codex model cursor')
            cursors.add(cursor)
        raise RuntimeError('Codex model pagination did not finish')
    finally:
        if process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=3)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=3)
        reader.join(timeout=1)
        process.stdin.close()
        process.stdout.close()


def discover_models(*, refresh=False, codex_bin='codex', profile=None):
    cached = cached_catalog()
    if not refresh and cached['models'] and not profile and codex_bin == 'codex':
        return cached
    try:
        models = read_codex_models(codex_bin, profile)
        return {'models': models, 'source': 'codex', 'updated_at': '', 'error': '',
                'note': '刚从 Codex CLI 读取模型目录（CLI 可能使用自身缓存）'}
    except (OSError, RuntimeError, TimeoutError):
        if profile or codex_bin != 'codex':
            cached = {'models': [], 'source': 'unavailable', 'updated_at': '', 'note': '', 'error': ''}
        cached['error'] = '读取 CLI 目录失败，请检查 Codex 安装与登录后重试。'
        cached['note'] = '刷新失败，显示本地缓存' if cached['models'] else '暂时无法读取模型列表'
        return cached


def _api_choices(backend, rows):
    """Expose only valid IDs and supported effort controls to the UI."""
    models = {}
    for row in rows:
        name = row.get('id')
        if not isinstance(name, str) or not MODEL_ID.fullmatch(name) or name in models:
            continue
        levels, default = list(effort_levels(backend)), ''
        effort = row.get('effort')
        if backend == 'deepseek' and isinstance(effort, dict):
            supported = effort.get('supported_levels')
            if isinstance(supported, list):
                levels = ['none', *dict.fromkeys(x for x in supported if x in levels and x != 'none')]
                if effort.get('default_level') in levels:
                    default = effort['default_level']
        models[name] = {'id': name, 'name': name, 'levels': levels, 'default_effort': default}
    return sorted(models.values(), key=lambda m: (m['id'].casefold(), m['id']))


def antigravity_status():
    """Keep identity, tokens and diagnostics in the CLI, return only its exit status."""
    if not shutil.which('agy'):
        return '未找到 agy，请安装 Antigravity CLI 并检查 PATH。'
    try:
        status = subprocess.run(['agy', 'login', '--status'], stdin=subprocess.DEVNULL,
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=10)
    except (OSError, subprocess.TimeoutExpired):
        return '未能检查登录状态，可在终端运行 agy login --status。'
    if status.returncode == 0:
        return '本机已登录'
    return '未检测到有效登录，请在终端运行 agy login。'


def antigravity_catalog():
    """Parse agy models' slug / display-name columns, without a billable prompt."""
    error = '无法读取模型，请检查 agy models 和 agy login --status。'
    if not shutil.which('agy'):
        return [], '未找到 agy，请安装 Antigravity CLI 并检查 PATH。'
    try:
        from .backends.common import cli_workspace, run_cli
        with cli_workspace(prefix='research-agy-models-') as directory:
            data = run_cli(['agy', 'models'], '', Path(directory), 20)
    except (BackendError, OSError):
        return [], error
    models = {}
    for line in data.splitlines():
        row = re.sub(r'\x1b\[[0-9;]*m', '', line).strip()
        pair = re.split(r'\s{2,}|\t', row, maxsplit=1)
        slug = pair[0]
        if (not MODEL_ID.fullmatch(slug) or slug.casefold() in {'slug', 'id', 'model', 'name'}
                or (len(pair) == 1 and '-' not in slug)):
            continue
        label = pair[1].strip() if len(pair) > 1 else slug
        # An explicit effort suffix is part of the actual selectable model ID.
        level = slug.rsplit('-', 1)[-1]
        levels = list(effort_levels('antigravity'))
        pinned = level if level in levels else ''
        models[slug] = dict(id=slug, name=label, default_effort=pinned,
                            levels=[pinned] if pinned else levels)
    return list(models.values()), '' if models else error


def provider_catalog(config, backend, *, refresh=False):
    """Fetch only the selected provider. No prompts, project text or secrets in the response."""
    if not isinstance(backend, str) or backend not in PROVIDERS:
        raise ValueError('请选择有效的模型连接方式。')
    if backend == 'codex':
        return discover_models(refresh=refresh, codex_bin=config.get('codex_bin') or 'codex',
                               profile=config.get('codex_profile') or None)
    source, error, models = backend, '', []
    if backend == 'antigravity':
        models, error = antigravity_catalog()
        note = '从本机 agy models 读取。模型 ID 自带思考档位时，可直接选择对应版本。'
        if error:
            source, note = 'unavailable', ''
    elif backend == 'claude':
        models = [{'id': name, 'name': name, 'levels': [], 'default_effort': ''}
                  for name in ('sonnet', 'opus', 'haiku')]
        note = 'Claude Code 常用别名，实际可用性取决于本机登录与权限。'
        if not shutil.which('claude'):
            note += ' 当前环境未找到 claude 命令，使用前请先安装并登录。'
    else:
        from .backends.api import APIBackend
        api = api_settings({**config, 'backend': backend})
        note = PROVIDERS[backend] + ' 返回的模型。请选择支持文本对话和所需 JSON 输出的模型。'
        if backend in API_PRESETS and not os.environ.get(api['api_key_env']):
            error = f"请在启动前设置 {api['api_key_env']}，重启后刷新模型。"
        else:
            try:
                models = _api_choices(backend, APIBackend(api, Path('.')).list_models())
            except (BackendError, OSError, ValueError):
                error = '读取模型列表失败，请检查认证、网络和 API 的模型列表接口。'
        if not models:
            source, note = 'unavailable', ''
            error = error or '接口没有返回可选模型，请检查账号权限。'
    return dict(models=models, source=source, updated_at='', error=error, note=note)
