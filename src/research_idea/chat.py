"""Persistent terminal conversation, with interruptible research in a subprocess."""
from __future__ import annotations

import asyncio
from datetime import datetime
import json
import os
from pathlib import Path
import re
import shlex
import signal
import shutil
import sqlite3
import sys
import time

from .config import load_config, write_config, single_team_settings, budget_key, limit_text, REASONING_EFFORTS, RESEARCH_TIMEOUT_S
from .interactive import read_topic_file
from .locking import project_lock
from .store import Store
from .presentation import STATUS_LABELS, DISCUSSION_LABELS, activity_preview
from .problem_dialogue import problem_text
from .conversation import memory_text, history_text
from .citations import Citations, EVIDENCE_ID
from .output_paths import output_parent, saved_report
from .command_help import BUDGET_LABELS, COMMANDS, COMMAND_SUMMARIES, help_text
from .agent_models import (API_PRESETS, CLI_BINARIES, GROUPS_PAUSED, GROUP_ROLES, TEAM_LABELS, ROLE_LABELS, assignment_summary, connection_checks, effort_levels,
                           model_label, validate_choice)
from .model_discovery import provider_catalog

INTRO = '''1. 输入你的研究方向，与模型讨论；第一条输入默认成为正式研究主题。
2. /model 选择主模型，/reasoning 选择思考强度。/agent 给各角色选厂商和模型，/agents 查看分工，/agents off 仅用主研究者。
3. 对话中的补充会带入下一轮研究；/topic 查看主题，/constraints 保存资源条件。
4. /scope ai-recent 使用各会议最新公开一届 + 近期 CS arXiv；/date 调整范围，/papers 路径 导入论文。
5. /budget 查看预算，准备好后输入 /run。讨论与研究共用本项目累计预算。
6. 调研会先停下来讨论方向，再深入比较重要问题并再次暂停。
   每次可直接输入意见，直到输入 /continue 才进入下一步；底部会提示接下来做什么。
   /problems 看当前讨论，/problems detail 看完整论证；/memory 看保留的要点和出处。
   /history 看原始对话，/history 关键词 找较早的讨论。纠正会带入后续构思。
   同一个问题可以反复讨论：直接指出哪里不清楚、哪里需要改，等回复后继续追问。
   每轮 [update] 显示实际保存的改动；/memory 可看完整改动，没有修改会明确说明。
   不用每轮都输入 /run；用 /problems 看当前版本，满意后再 /continue。
   方向讨论后 /continue 深入问题；问题讨论后 /continue 整理动机与研究主张。
7. [idea] 展示短版 Idea。/report 查看详细论证和报告链接，/evidence 查看原文。
   交付后仍可直接提出修改，系统回到问题讨论。讨论满意后 /continue 更新主张。
   /confirm 只保存当前 Idea，/method 确认并构思技术方案，/method 加意见只改方法。
   在空白对话输入 /method new 和已有想法可直接开始。
8. /details 展开上一步的完整分析；/details on 显示完整过程，off 恢复易读视图。
9. /new 开始空白研究，沿用设置，调用和时间从 0 开始；/open 路径 恢复旧项目。
10. /output 查看保存位置，/output 路径 修改父目录；文件夹固定为 idea-时间戳。
运行中隐藏输入框；底部显示预算，Ctrl+C 停止，结束后可用 /run 继续。
接口、网络、模型权限或额度出错时，每隔 30 秒重试，最多 10 次；Ctrl+C 可停止。
/account 看登录方式，/models 看本地模型目录，/help 查看全部命令，/help date 等可看单项说明与示例，/exit 退出。
Enter 发送 · Esc 然后 Enter 换行 · Tab 补全 · ↑↓ 历史 · Ctrl+C 停止任务/清空输入'''

HELP = help_text()
COLORS = {'system': 'ansicyan', 'assistant': 'ansigreen', 'skill': 'ansimagenta',
          'search': 'ansicyan', 'paper': 'ansiblue', 'read': 'ansiblue',
          'evidence': 'ansigreen', 'analysis': 'ansiyellow', 'thinking': 'ansiyellow',
          'review': 'ansimagenta', 'idea': 'ansigreen', 'method': 'ansigreen', 'error': 'ansired',
          'gap': 'ansired', 'stopped': 'ansiyellow', 'saved': 'ansicyan'}
COLORS.update(strategy='ansicyan', novelty='ansimagenta', budget='ansicyan', detail='ansicyan', gap='ansiyellow',
              concept='ansimagenta', design='ansicyan', retry='ansiyellow', recovered='ansigreen', context='ansicyan', problem='ansicyan', direction='ansicyan', history='ansicyan', update='ansicyan')
TAG_LABELS = {'update': '本轮修改', 'direction': '方向讨论', 'problem': '问题讨论', 'history': '原始对话', 'system': '使用与设置', 'assistant': '研究讨论', 'skill': '分析方法',
    'search': '检索文献', 'strategy': '寻找方法', 'novelty': '对比研究动机',
    'paper': '论文', 'read': '阅读', 'analysis': '分析', 'thinking': '正在思考',
    'review': '研究讨论', 'idea': '研究主张', 'method': '技术方案', 'concept': '研究构思', 'design': '技术参考', 'evidence': '原文依据', 'saved': '已保存',
    'error': '这一步未完成', 'retry': '等待重试', 'recovered': '调用已恢复', 'context': '本步材料',
    'gap': '检索与阅读进展', 'budget': '预算', 'stopped': '已停止', 'detail': '完整分析'}
BUDGET_KEYS = tuple(BUDGET_LABELS)
BRAND = r'''             R E S E A R C H

       ___ ____  _____    _
      |_ _|  _ \| ____|  / \
       | || | | |  _|   / _ \
       | || |_| | |___ / ___ \
      |___|____/|_____/_/   \_\

       IDEAS ONLY
       From papers to meaningful research questions'''
WELCOME_NOTES = '''从一个研究方向，到一个有意义、讲得清楚的研究问题。

1. 输入方向和补充想法，直接与模型讨论。
2. 输入 /run 调研文献。在方向和问题两处暂停，可以直接讨论和纠正。
   每次讨论到满意后输入 /continue；底部会说明下一步。
3. 最后得到背景、现有方法、问题、动机与研究主张，以及为什么值得研究。

/model 选择模型 · /reasoning 思考强度 · /date 时间 · /budget 预算
/problems 当前讨论 · /memory 用户要点 · /history 原始对话
/output 保存位置 · /intro 使用介绍 · /new 新研究 · /help 全部命令
不确定怎么用：/help date、/help budget；Tab 补全时也会显示用途。

专注有意义的研究问题与想法。运行中显示进展，Ctrl+C 停止，/run 继续。'''


def safe_text(text):
    # Papers and model text must not inject terminal escape/OSC sequences.
    return ''.join(c for c in str(text) if c in '\n\t' or (ord(c) >= 32 and not 127 <= ord(c) < 160))


def resource_text(value):
    return '尚未设置。可用 /constraints 补充设备、时间或 API 预算。' if value.startswith('Resources unspecified;') else value


def discussion_kind(checkpoint, status=''):
    """Keep the visible next step consistent across resume and legacy projects."""
    if checkpoint.get('state') != 'discussing':
        return ''
    kind = checkpoint.get('kind')
    if kind in DISCUSSION_LABELS:
        return kind
    return {'awaiting_direction_discussion': 'direction', 'awaiting_idea_discussion': 'idea'}.get(status, 'problem')


def discussion_hint(kind):
    label, next_step = DISCUSSION_LABELS[kind]
    return f'当前：{label}。直接输入意见继续讨论。\n/continue {next_step} · /problems 查看当前内容 · /history 查看原始对话'


def fragments(tag, text):
    if tag == 'brand':
        return [('ansigreen bold', '\n' + safe_text(text) + '\n')]
    color = COLORS.get(tag, 'ansicyan')
    from prompt_toolkit.utils import get_cwidth
    width = shutil.get_terminal_size((88, 24)).columns
    heading = f'── [{safe_text(tag)}] {TAG_LABELS.get(tag, "")} '
    result = [(color + ' bold', '\n' + heading + '─' * max(0, min(width, 88) - get_cwidth(heading)) + '\n')]
    pattern = r'(ev_[a-zA-Z0-9_]+|https?://[^\s]+|arxiv:[^\s]+|doi:[^\s]+)'
    for line in safe_text(text).splitlines():
        title = line.startswith('#')
        line = re.sub(r'^#{1,6}\s+', '', line)
        line = re.sub(r'\[([^\]\n]+)\]\((https?://[^)]+)\)', r'\1 · \2', line)
        base = color + ' bold' if title else 'ansigreen' if line.replace('**', '').startswith(('原文：', '原文位置：')) else ''
        for span in re.split(r'(\*\*[^*\n]+\*\*)', line):
            emphasis = span.startswith('**') and span.endswith('**')
            if emphasis:
                span = span[2:-2]
            for part in re.split(pattern, span):
                style = 'ansigreen bold' if part.startswith('ev_') else 'ansiblue underline' if part.startswith(('http', 'arxiv:', 'doi:')) else color + ' bold' if emphasis else base
                result.append((style, part))
        result.append(('', '\n'))
    return result


def model_catalog():
    """Read only allowlisted public fields, never auth.json or cache identity."""
    path = Path(os.environ.get('CODEX_HOME', '~/.codex')).expanduser() / 'models_cache.json'
    try:
        if path.stat().st_size > 8 * 1024 * 1024:
            return [], '本地模型缓存过大，未读取'
        data = json.loads(path.read_text(encoding='utf-8'))
        models = [{'id': m['slug'], 'levels': [r['effort'] for r in m.get('supported_reasoning_levels', [])
                   if isinstance(r, dict) and r.get('effort') in REASONING_EFFORTS]}
                  for m in data.get('models', []) if isinstance(m, dict) and isinstance(m.get('slug'), str)
                  and m.get('visibility', 'list') == 'list']
        return models, f"来自本地 Codex 模型目录 · 更新于 {data.get('fetched_at', '未知')}"
    except (OSError, ValueError, TypeError, KeyError):
        return [], '未找到可读的本地模型缓存；可手动输入模型 ID'


def initialize(args):
    from .cli import execution_config
    project = (args.project or Path('research-projects') / ('chat-' + datetime.now().strftime('%Y%m%d-%H%M%S-%f'))).expanduser().resolve()
    fresh = not (project / 'research.toml').exists()
    if fresh:
        if args.backend in {None, 'codex'}:
            if args.model is None:
                args.model = 'gpt-6.1-sol'
            if args.reasoning_effort is None:
                args.reasoning_effort = 'medium'
        if args.literature_preset is None and args.search_source is None and args.venues is None:
            args.literature_preset = 'ai-recent'
        for key, value in {'max_papers': 6, 'max_candidates': 1, 'max_rounds': 2, 'timeout_s': RESEARCH_TIMEOUT_S}.items():
            if getattr(args, key) is None:
                setattr(args, key, value)
    with project_lock(project):
        cfg, _ = execution_config(args, project)
        write_config(project, cfg)
        store = Store(project)
        store.close()
    return project


class Chat:
    def __init__(self, project, output=None):
        self.project = project
        self.cfg = load_config(project)
        self.job = None
        self.process = None
        self.started = 0
        self.step_started = 0
        self.base_elapsed = 0
        self.state = '就绪'
        self.output = output
        self.session = None
        self.details_full = False

    @property
    def busy(self):
        return self.job is not None and not self.job.done()

    def show(self, tag, text, *, full=False):
        if tag == 'detail' and not self.details_full:
            return
        if tag != 'history' and EVIDENCE_ID.search(str(text)):
            try:
                store = Store(self.project, readonly=True)
                try:
                    text = Citations.from_store(store).text(text, compact=tag not in {'evidence', 'detail'} and not full)
                finally:
                    store.close()
            except (OSError, RuntimeError, sqlite3.Error):
                pass
        if not full and not self.details_full and tag in {'analysis', 'search', 'review', 'concept', 'design'}:
            text = activity_preview(text)
        if self.output:
            self.output(tag, safe_text(text))
        else:
            from prompt_toolkit import print_formatted_text
            from prompt_toolkit.formatted_text import FormattedText
            print_formatted_text(FormattedText(fragments(tag, text)))

    def toolbar(self):
        calls, elapsed, status, checkpoint = '?', 0, 'initialized', {}
        try:
            store = Store(self.project, readonly=True)
            try:
                calls, elapsed = store.get('calls_used', 0), store.get('elapsed_s', 0)
                status = store.get('status', 'initialized')
                checkpoint = store.get('problem_checkpoint') or {}
            finally:
                store.close()
        except (OSError, RuntimeError):
            pass
        if self.busy:
            elapsed = max(elapsed, self.base_elapsed + time.monotonic() - self.started)
        from prompt_toolkit.utils import get_cwidth
        width = shutil.get_terminal_size((88, 24)).columns
        def fit(value):
            value = safe_text(value)
            if get_cwidth(value) <= width:
                return value
            while value and get_cwidth(value + '…') > width:
                value = value[:-1]
            return value + '…'
        state = self.state if self.busy else STATUS_LABELS.get(status, '就绪')
        spinner = ''
        if self.busy:
            tick = time.monotonic()
            spinner = '⠋⠙⠹⠸⠼⠴⠦⠧⠇⠏'[int(tick * 5) % 10] + ' '
            seconds = max(0, int(tick - (self.step_started or self.started)))
            state += f' · 本步 {seconds // 60}:{seconds % 60:02d}'
        if not self.busy and status == 'running':
            state = '已有进度'
        kind = discussion_kind(checkpoint, status)
        footer = (' /intro 使用介绍 · Ctrl+C 停止 · 暂停或完成后恢复输入' if self.busy else
                  ' /intro 使用介绍 · ' + ('/continue ' + DISCUSSION_LABELS[kind][1] + ' · 直接输入可讨论' if kind else
                  '/new 新研究 · ' + ('/report 看研究主张' if status == 'completed' else '/run 开始研究')))
        context = '' if self.busy else ' · ' + self.project.name
        return [('noreverse bg:#edf3f8 #36485e', fit(f" {spinner}{self.cfg['model'] or '继承模型'} · {self.cfg['reasoning_effort'] or '继承强度'} · {state}{context}") + '\n'),
                ('noreverse bg:#f3f5f7 #5b6470', fit(f" 本项目累计 · 调用 {calls}/{limit_text(self.cfg, 'max_calls')} · 时间 {elapsed / 60:.1f}/{limit_text(self.cfg, 'max_seconds', 60)} 分") + '\n'),
                ('noreverse bg:#f3f5f7 #526e7a', fit(footer))]

    def idle_required(self):
        if self.busy:
            raise ValueError('当前任务正在运行。可用 /status、/evidence、/stop；停止后再修改配置或发送消息。')

    def agents_status(self):
        return (('单课题组已开启 · 先独立构思，再由四位评审复核，最后独立评分。' if self.cfg['multi_agent'] else '多 Agent 已关闭。')
                + f"\n总预算 · {limit_text(self.cfg, 'max_calls')} 次调用 / {limit_text(self.cfg, 'max_seconds', 60)} 分钟。设置不会重跑已完成的步骤。\n"
                + assignment_summary(self.cfg)
                + '\n/agent 分配模型 · /agents on 开启协作 · /agents off 仅用主研究者')

    def settings(self, **updates):
        self.idle_required()
        with project_lock(self.project):
            cfg = load_config(self.project)
            cfg.update(updates)
            write_config(self.project, cfg)
        self.cfg = load_config(self.project)
        if 'multi_agent' in updates or 'agent_models' in updates or 'backend' in updates:
            self.show('system', self.agents_status())
            return
        labels = {**BUDGET_LABELS, 'model': '模型', 'reasoning_effort': '思考强度', 'constraints': '资源条件',
                  'search_venues': '会议', 'search_date_mode': '日期模式', 'strategy_months': '背景与已有方法窗口（月）',
                  'novelty_months': '第一阶段动机对照窗口（月）', 'search_source': '文献来源', 'auto_search': '自动检索',
                  'conference_policy': '会议时间范围',
                  'search_since': '起始日期', 'search_until': '截止日期'}
        values = lambda value: '、'.join(value) if isinstance(value, list) else {'rolling': '动态', 'fixed': '固定', 'hybrid': '会议 + arXiv', 'latest': '各会议最新公开的一届', 'window': '按日期窗口'}.get(str(value), str(value))
        self.show('system', '已保存，下次运行生效。\n' + '\n'.join(f'{labels.get(k, k)}：{values(v) or "沿用后端配置"}' for k, v in updates.items()))

    def topic(self, text=''):
        self.idle_required()
        with project_lock(self.project):
            store = Store(self.project)
            try:
                if text:
                    if store.get('cohort') or store.db.execute('SELECT COUNT(*) FROM tasks').fetchone()[0]:
                        raise ValueError('已有研究任务的主题不能替换；使用 /new 新方向 开始新研究。')
                    store.set('topic', text)
                    store.set('status', 'initialized')
                return store.get('topic', '')
            finally:
                store.close()

    def new_project(self, topic=''):
        self.idle_required()
        if len(topic) > 128 * 1024 or '\x00' in topic:
            raise ValueError('输入过长或包含空字符')
        previous = self.project
        cfg = single_team_settings(load_config(previous))
        project = previous.parent / ('chat-' + datetime.now().strftime('%Y%m%d-%H%M%S-%f'))
        project.mkdir(exist_ok=False)
        with project_lock(project):
            write_config(project, cfg)
            store = Store(project)
            try:
                store.set('status', 'initialized')
                if topic:
                    store.set('topic', topic)
            finally:
                store.close()
        self.project, self.cfg = project, cfg
        self.started, self.base_elapsed, self.state = 0, 0, '就绪'
        if self.session:
            from prompt_toolkit.history import InMemoryHistory
            self.session.history = InMemoryHistory()
            self.session.default_buffer.history = self.session.history
            self.session.default_buffer.reset()
            self.session.app.invalidate()
        self.show('system', f'已开始空白研究 · 调用 0 · 时间 0 分\n沿用模型、思考强度、检索和预算设置。\n项目：{project}\n上次研究：{previous}\n' +
                  (f'主题：{topic}\n输入 /run 开始研究。' if topic else '直接输入新方向，或 /topic 设置主题。'))

    async def pick(self, title, choices):
        self.show('system', title + '\n' + '\n'.join(f'{i}. {v}' for i, v in enumerate(choices, 1)) + '\n输入编号或值；空行取消。')
        value = (await self.session.prompt_async('选择 › ')).strip()
        if value.isdecimal() and 1 <= int(value) <= len(choices):
            return choices[int(value) - 1]
        return value

    async def start(self, mode, message=''):
        self.idle_required()
        self.cfg = load_config(self.project)
        store = Store(self.project, readonly=True)
        try:
            self.base_elapsed = store.get('elapsed_s', 0)
        finally:
            store.close()
        self.started, self.state = time.monotonic(), {
            'chat': '答复中', 'method': '构思技术方案', 'score': '评分中', 'compare': '匿名比较中'}.get(mode, '研究中')
        self.step_started = self.started
        self.job = asyncio.create_task(self.work(mode, message))
        # Let process creation begin before the next prompt or /stop.
        await asyncio.sleep(0)

    async def work(self, mode, message):
        log = self.project / 'terminal-events.jsonl'
        reported_error = False
        try:
            self.process = await asyncio.create_subprocess_exec(
                sys.executable, '-u', '-m', 'research_idea.chat_worker',
                stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.DEVNULL, limit=32 * 1024 * 1024,
                start_new_session=(os.name == 'posix'))
            # The child may inherit GBK/another Windows stdio encoding. JSON
            # escapes preserve all Unicode while keeping the wire bytes ASCII.
            request = json.dumps({'project': str(self.project), 'mode': mode, 'message': message}, ensure_ascii=True)
            self.process.stdin.write(request.encode('ascii'))
            await self.process.stdin.drain()
            self.process.stdin.close()
            while line := await self.process.stdout.readline():
                event = json.loads(line)
                if event['tag'] in {'error', 'budget'}:
                    reported_error = True
                if event['tag'] in {'search', 'read', 'analysis', 'review', 'idea', 'thinking', 'concept', 'design', 'retry', 'recovered', 'direction', 'problem'}:
                    heading = event['text'].split('\n', 1)[0]
                    state = (re.sub(r'\s*·\s*模型调用.*$', '', heading) if re.match(r'(?:\d/4|第[一二](?:轮|阶段)(?:完成)?) · ', heading)
                             else TAG_LABELS[event['tag']])
                    if state != self.state or '模型调用' in heading or event['tag'] == 'thinking':
                        self.step_started = time.monotonic()
                    self.state = state
                with log.open('a', encoding='utf-8') as stream:
                    stream.write(json.dumps(event, ensure_ascii=False) + '\n')
                self.show(event['tag'], event['text'])
            code = await self.process.wait()
            if code not in {0, 130, -signal.SIGINT} and not reported_error:
                self.show('error', f'任务中断（退出码 {code}）。已保存的进度可以用 /run 继续。')
        except (OSError, ValueError, KeyError) as exc:
            self.show('error', str(exc))
        finally:
            if self.process and self.process.returncode is None:
                await self.interrupt_process()
            self.process = None
            self.state = '就绪'
            if self.session:
                self.session.app.invalidate()

    async def interrupt_process(self):
        process = self.process
        if process and process.returncode is None:
            try:
                process.send_signal(signal.SIGINT)
            except ProcessLookupError:
                return
            # Worker handles KeyboardInterrupt and reaps its model process group.
            await process.wait()

    async def stop(self):
        if not self.busy:
            return
        self.show('stopped', '正在停止当前任务并保存检查点…')
        while self.process is None and self.busy:
            await asyncio.sleep(0.02)
        await self.interrupt_process()
        await self.job

    async def account(self):
        from .backends.cli import _codex_command
        cfg = self.cfg
        checks = connection_checks(cfg)
        details = '主研究者 · ' + model_label(cfg)
        if cfg['backend'] == 'codex':
            details += '\n配置档：' + (cfg['codex_profile'] or '默认')
            if not shutil.which(os.path.expanduser(cfg['codex_bin'])):
                details += '\n未找到 Codex CLI，请检查安装位置。'
            else:
                details += '\n登录方式：' + await self.codex_login(_codex_command(cfg))
                details += '\nCodex 路径：' + cfg['codex_bin']
        elif cfg['backend'] == 'antigravity':
            from .model_discovery import antigravity_status
            details += '\nAntigravity · ' + await asyncio.to_thread(antigravity_status)
        elif cfg['backend'] in (*API_PRESETS, 'api'):
            check = checks['main']
            if check.get('invalid'):
                details += '\n请检查项目 API 地址和认证变量名。只有本机回环地址允许留空。'
            elif key := check['requirement']:
                details += f"\n认证变量 {key} · {'已设置' if check['ready'] else '未设置'}"
            else:
                details += '\n本机 API · 未指定认证变量'
        else:
            details += '\n登录方式由 Claude Code 管理。'
        if cfg.get('agent_models'):
            details += '\n\n单独分配的 Agent · 本地检查'
            for role, check in checks.items():
                if role == 'main':
                    continue
                if check['backend'] in CLI_BINARIES:
                    note = '已找到命令，请确认本机登录' if check['ready'] else '未找到命令'
                elif check.get('invalid'):
                    note = '请检查项目 API 地址和认证变量名'
                else:
                    note = (check['requirement'] + (' 已设置' if check['ready'] else ' 未设置')
                            if check['requirement'] else '未指定认证变量')
                details += f"\n{GROUP_ROLES.get(role) or ROLE_LABELS[role]} · {model_label(check)} · {note}"
        self.show('account', details)

    @staticmethod
    async def codex_login(command):
        try:
            proc = await asyncio.create_subprocess_exec(*command, 'login', 'status',
                stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT)
        except OSError:
            return '无法运行 Codex CLI，请检查安装位置'
        try:
            raw, _ = await asyncio.wait_for(proc.communicate(), timeout=10)
        except asyncio.TimeoutError:
            proc.kill()
            await proc.wait()
            return '登录状态检查超时'
        value = raw.decode(errors='replace').lower()
        return ('ChatGPT 登录' if proc.returncode == 0 and 'chatgpt' in value else
                'API key 登录' if proc.returncode == 0 and 'api key' in value else
                '未登录' if 'not logged in' in value else '无法确定，请直接运行 codex login status')

    async def send(self, text):
        self.idle_required()
        if len(text) > 128 * 1024 or '\x00' in text:
            raise ValueError('输入过长或包含空字符')
        if not self.topic():
            self.topic(text)
            self.show('system', '已将第一条输入设为研究主题。可用 /topic 修改，/run 启动研究。')
        await self.start('chat', text)
        return True

    async def handle(self, text):
        if not text.startswith('/'):
            return await self.send(text)
        command, _, value = text.partition(' ')
        value = value.strip()
        if value in {'--help', '-h'}:
            self.show('system', help_text(command), full=True)
            return True
        if command in {'/exit', '/quit'}:
            await self.stop()
            return False
        if command == '/stop':
            await self.stop()
        elif command == '/help':
            self.show('system', help_text(value), full=True)
        elif command == '/intro':
            self.show('system', INTRO)
        elif command == '/details':
            if value in {'on', 'off'}:
                self.details_full = value == 'on'
                self.show('system', '过程输出：' + ('完整分析' if self.details_full else '易读视图（每步结论和新引用）'))
            elif value:
                raise ValueError('/details 查看上一步；/details on 或 off 切换过程输出。')
            else:
                store = Store(self.project, readonly=True)
                try:
                    last = store.get('last_activity', {})
                    citations = Citations.from_store(store)
                finally:
                    store.close()
                if last:
                    from .chat_worker import outline
                    self.show('analysis', '\n'.join(outline(last['result'], citations=citations)), full=True)
                else:
                    self.show('system', '还没有研究分析。输入 /run 开始。')
        elif command == '/agent':
            from .agent_picker import choose_assignment
            self.idle_required()
            updates = await choose_assignment(self, value)
            if updates:
                self.settings(**updates)
        elif command in {'/model', '/reasoning'}:
            self.idle_required()
            backend = self.cfg['backend']
            if command == '/reasoning' and not value and not effort_levels(backend):
                self.show('system', '当前连接沿用后端的思考强度。用 /agent main 可以更换主研究者连接。')
                return True
            if not value:
                catalog = await asyncio.to_thread(provider_catalog, self.cfg, backend)
                models, note = catalog['models'], catalog['error'] or catalog['note']
            else:
                models, note = model_catalog() if backend == 'codex' else ([], '')
            if command == '/model':
                if not value:
                    self.show('system', note)
                    items = [self.cfg['model']] + [m['id'] for m in models]
                    if backend in CLI_BINARIES:
                        items.append('inherit')
                    value = await self.pick('选择模型（也可以直接输入 ID）', list(dict.fromkeys(filter(None, items))))
                if value:
                    model = validate_choice(dict(backend=backend, model='' if value == 'inherit' else value))['model']
                    levels = next((m['levels'] for m in models if m['id'] == model), [])
                    self.settings(model=model, **({'reasoning_effort': ''} if levels and
                                  self.cfg['reasoning_effort'] not in levels else {}))
            else:
                levels = next((m['levels'] for m in models if m['id'] == self.cfg['model']), None) or effort_levels(backend)
                value = value or await self.pick('思考强度（依赖模型与客户端支持）', ['inherit', *levels])
                if value:
                    if value != 'inherit' and value not in levels:
                        raise ValueError('该模型的本地目录未列出此强度；可用：' + ', '.join(levels))
                    self.settings(reasoning_effort='' if value == 'inherit' else value)
        elif command == '/models':
            catalog = await asyncio.to_thread(provider_catalog, self.cfg, value or self.cfg['backend'])
            self.show('system', (catalog['error'] or catalog['note']) + '\n' + '\n'.join(
                m['id'] + (' · ' + ', '.join(m['levels']) if m['levels'] else '') for m in catalog['models']), full=True)
        elif command == '/account':
            await self.account()
        elif command == '/topic':
            self.show('system', self.topic(value) or '尚未设置研究主题')
        elif command == '/input':
            return await self.send(read_topic_file(value))
        elif command == '/continue':
            self.idle_required()
            if value:
                raise ValueError('请先直接发送要补充的意见，再单独输入 /continue。')
            store = Store(self.project, readonly=True)
            try:
                checkpoint = store.get('problem_checkpoint') or {}
                if checkpoint.get('state') != 'discussing':
                    raise ValueError('当前没有暂停的讨论。使用 /run 开始或恢复研究。')
            finally:
                store.close()
            await self.start('continue')
        elif command == '/why':
            from .judgments import why_text
            store = Store(self.project, readonly=True)
            try:
                self.show('review', why_text(store, value or 'main'), full=True)
            finally:
                store.close()
        elif command in {'/problems', '/memory'}:
            if command == '/problems' and value not in {'', 'detail'}:
                raise ValueError('/problems 查看当前讨论；/problems detail 展开完整论证。')
            if command == '/memory' and value:
                raise ValueError('/memory 查看保留的要点；/history 关键词 查找原始对话。')
            store = Store(self.project, readonly=True)
            try:
                if command == '/problems':
                    kind = discussion_kind(store.get('problem_checkpoint') or {}, store.get('status', ''))
                    self.show('direction' if kind == 'direction' else 'problem',
                              problem_text(store, detail=value == 'detail'), full=value == 'detail')
                else:
                    self.show('system', memory_text(store))
            finally:
                store.close()
        elif command == '/run':
            if value:
                self.topic(value)
            if not self.topic():
                raise ValueError('请先输入研究方向，或 /run 研究方向')
            await self.start('run')
        elif command in {'/status', '/papers', '/evidence', '/history'} and not (command == '/papers' and value):
            store = Store(self.project, readonly=True)
            try:
                if command == '/status':
                    status = store.get('status', 'initialized')
                    kind = discussion_kind(store.get('problem_checkpoint') or {}, status)
                    hint = '\n\n' + discussion_hint(kind) if kind else ''
                    self.show('system', f"项目：{self.project}\n主题：{store.get('topic', '未设置')}\n进展：{STATUS_LABELS.get(status, status)}\n模型：{self.cfg['model'] or '继承配置'} · {self.cfg['reasoning_effort'] or '继承强度'}\n调用：{store.get('calls_used', 0)}/{limit_text(self.cfg, 'max_calls')}（本项目累计，讨论与研究合计）\n时间：{store.get('elapsed_s', 0) / 60:.1f}/{limit_text(self.cfg, 'max_seconds', 60)} 分\n论文：{len(Citations.from_store(store).papers)}；原文依据：{len(store.rows('evidence'))}" + hint)
                elif command == '/papers':
                    kinds = {'full_text': '已获取正文', 'abstract': '摘要与元数据', 'notes': '导入的笔记'}
                    citations = Citations.from_store(store)
                    self.show('paper', '\n\n'.join(f"{i}. {citations.paper(p['id'])} ({p.get('year') or '年份未标注'})\n   {p.get('venue') or '预印本 / 导入资料'} · {kinds.get(p.get('content_kind'), '论文资料')}" for i, p in enumerate(citations.papers.values(), 1)) or '暂无论文；/run 自动检索，或 /papers 路径 导入。')
                elif command == '/evidence':
                    citations = Citations.from_store(store)
                    entries = list(citations.evidence.values())
                    if not value:
                        self.show('evidence', '\n\n'.join(f"{i}. {citations.reference(e['id'])}\n   {e.get('statement', '')}" for i, e in enumerate(entries, 1)) +
                                  '\n\n输入 /evidence 序号 查看对应原文。' if entries else '还没有原文依据；/run 阅读论文后会在这里显示。')
                    else:
                        ev = (entries[int(value) - 1] if value.isascii() and value.isdecimal() and 1 <= int(value) <= len(entries)
                              else citations.evidence.get(value))
                        if not ev:
                            raise ValueError('未找到这条原文；输入 /evidence 查看列表，再选择序号。')
                        self.show('evidence', citations.block(ev))
                else:
                    self.show('history', history_text(store, query=value))
            finally:
                store.close()
        elif command == '/papers':
            self.idle_required()
            from .cli import collect_paper_files, read_paper_records, import_papers
            records = read_paper_records(collect_paper_files(shlex.split(value)))
            with project_lock(self.project):
                store = Store(self.project)
                try:
                    import_papers(store, records)
                finally:
                    store.close()
            self.show('paper', f'已导入 {len(records)} 条论文记录')
        elif command == '/confirm':
            from .idea_archive import confirm_idea
            from .method_workflow import prepare_input
            if value and value.split(maxsplit=1)[0] != 'new':
                raise ValueError('用 /confirm 保存当前 Idea。空白对话用 /confirm new 后接已有想法。')
            with project_lock(self.project):
                store = Store(self.project)
                try:
                    prepare_input(store, value, initialize=True)
                    snapshot, saved = confirm_idea(store, self.cfg)
                finally:
                    store.close()
            self.show('saved', f"已保存 Idea 第 {snapshot['version']} 版 · {saved}\n用 /method 继续构思技术方案。")
        elif command == '/method':
            from .method_memory import request_parts, current_concept, concept_markdown
            from .method_view import history_text as method_history_text, method_markdown
            from .method_workflow import current_method, pending_method, prepare_input
            store = Store(self.project, readonly=True)
            try:
                row = current_method(store)
                citations = Citations.from_store(store)
                if value == 'history':
                    self.show('system', citations.text(method_history_text(store), compact=True), full=True)
                    return True
                if value == 'detail' or (not value and row and not pending_method(store)):
                    self.show('method', method_markdown(row, citations, detail=value == 'detail')
                              if row else '还没有本版方案。完成 Idea 后用 /method 继续构思。', full=True)
                    return True
                clarify, raw = request_parts(value)
                if clarify and not raw and (note := current_concept(store)):
                    self.show('method', concept_markdown(note), full=True)
                    return True
                prepare_input(store, raw)
            finally:
                store.close()
            await self.start('method', value)
        elif command == '/score':
            from .idea_score import current_score, score_markdown
            from .score_comparison import current_comparison, comparison_markdown, score_cases
            if value not in {'', 'run', 'compare'}:
                raise ValueError('用 /score 查看评分，/score run 补评，/score compare 匿名比较各组原案。')
            store = Store(self.project, readonly=True)
            try:
                if value == 'compare':
                    if not score_cases(store):
                        raise ValueError('完成多组研究后，才能比较至少两组答辩前的原案。')
                    if saved := current_comparison(store, self.cfg):
                        self.show('review', comparison_markdown(saved, Citations.from_store(store)))
                        return True
                result = current_score(store, self.cfg if value == 'run' else None) if value != 'compare' else None
                if result:
                    scorer = model_label(store.get('idea_score').get('model_choice'))
                    message = score_markdown(result, Citations.from_store(store), model=scorer)
                    if not current_score(store, self.cfg):
                        message += '\n\n评分标准或模型已有更新，用 /score run 可按新设置重新评分。'
                    if score_cases(store):
                        message += '\n\n/score compare 匿名比较各组原案，同一设置下首次通常调用 1 次。'
                    self.show('review', message)
                    return True
                ready = store.get('status') == 'completed' and store.get('research_brief')
            finally:
                store.close()
            if not ready:
                self.show('system', '完成研究主张后可查看 Idea 评分。')
            elif value in {'run', 'compare'}:
                await self.start('compare' if value == 'compare' else 'score')
            else:
                self.show('system', '这版主张还没有评分。用 /score run 单独评阅，通常调用 1 次模型。')
        elif command == '/report':
            from .chat_worker import idea_text
            text = idea_text(self.project)
            store = Store(self.project, readonly=True)
            try:
                path = saved_report(store)
                if store.get('research_brief') and path.is_file():
                    text += '\n\n完整报告  ' + path.resolve().as_uri()
            finally:
                store.close()
            self.show('idea', text)
        elif command == '/output':
            if value:
                self.idle_required()
                # Preserve spaces and Windows backslashes; optional enclosing
                # quotes are convenience only, this value is never a shell command.
                if len(value) >= 2 and value[0] == value[-1] and value[0] in {'\"', "'"}:
                    value = value[1:-1]
                if not value or '\x00' in value:
                    raise ValueError('/output 需要一个有效的保存目录。')
                with project_lock(self.project):
                    cfg = load_config(self.project)
                    cfg['output_dir'] = '' if value == 'default' else str(Path(value).expanduser().resolve())
                    root = output_parent(self.project, cfg)
                    root.mkdir(parents=True, exist_ok=True)
                    store = Store(self.project)
                    try:
                        if saved_report(store).is_file():
                            from .report import export_report
                            export_report(store, root)
                        write_config(self.project, cfg)
                    finally:
                        store.close()
                    self.cfg = cfg
            store = Store(self.project, readonly=True)
            try:
                root = output_parent(self.project, self.cfg)
                destination = root / (store.get('output_folder') or 'idea-时间戳')
                report = saved_report(store)
                self.show('saved', f'输出目录：{destination}\n文件夹名自动生成并保持不变；/output 只修改父目录。'
                          + ('\n当前结果已导出到这里，原目录中的文件保留。' if value and report.is_file() else '')
                          + '\n/output 路径 修改位置 · /output default 恢复默认')
            finally:
                store.close()
        elif command == '/config':
            from .search_scope import config_scope
            cfg = load_config(self.project)
            strategy, novelty = config_scope(cfg), config_scope(cfg, 'novelty')
            self.show('system', '\n'.join([
                '项目：' + str(self.project), f"模型：{cfg['model'] or '继承配置'} · 思考强度 {cfg['reasoning_effort'] or '继承配置'} · 后端 {cfg['backend']}",
                f"arXiv 背景与已有方法：{strategy['since']} → {strategy['until']}", f"arXiv 动机与贡献对照：{novelty['since']} → {novelty['until']}",
                '会议时间：' + ('各会议最新公开的一届；本届未公开则选上一届' if cfg['conference_policy'] == 'latest' else '按上述日期窗口'),
                '参考顺序：围绕同一问题，优先较新会议届次；较早论文补足关键方法与脉络',
                '会议：' + ('、'.join(cfg['search_venues']) or '按主题检索'),
                f"选文：每次查询 {cfg['search_results_per_query']} 篇元数据 → 首批摘要泛读最多40篇 → 背景正文选读上限 {cfg['max_papers']} 篇；问题补读共用总预算",
                '产出：背景、现有方法、问题、动机与研究主张；方向与问题两处可交互讨论',
                '研究模式：' + (TEAM_LABELS[cfg['team_mode']] if cfg['multi_agent'] else '多 Agent 关闭') + '（/agents）',
                assignment_summary(cfg),
                f"预算：{limit_text(cfg, 'max_calls')} 次调用 / {limit_text(cfg, 'max_seconds', 60)} 分钟",
                '输出父目录：' + str(output_parent(self.project, cfg)) + '（文件夹自动命名 idea-时间戳）',
                '调用失败：每隔 30 秒重试，最多 10 次；每次尝试和等待均计入本项目预算。',
                '资源条件：' + resource_text(cfg['constraints']),
                '用 /model、/reasoning、/date、/venues、/budget、/output 修改设置。']))
        elif command == '/agents':
            if value.lower() == 'groups':
                raise ValueError(GROUPS_PAUSED)
            if value.lower() in {'single', 'on', 'off'}:
                self.settings(multi_agent=value.lower() != 'off')
            elif value:
                raise ValueError('用 /agents on 开启协作，/agents off 仅用主研究者。')
            else:
                self.show('system', self.agents_status())
        elif command == '/constraints':
            if value:
                self.settings(constraints=value)
            else:
                self.show('system', resource_text(self.cfg['constraints']))
        elif command == '/budget':
            if value:
                key, number = shlex.split(value)
                if key not in BUDGET_KEYS:
                    raise ValueError('允许设置：' + ', '.join(BUDGET_KEYS))
                self.settings(**{budget_key(self.cfg, key): int(number)})
            else:
                self.show('budget', '\n'.join(f'{BUDGET_LABELS[k]}：{limit_text(self.cfg, k) if k in ("max_calls", "max_seconds") else self.cfg[k]}  ·  {k}' for k in BUDGET_KEYS)
                          + '\n\n“调用”包含讨论、分析、格式修复和失败重试；等待重试计入累计时间。上限不必用满。\n例如 /budget max_calls 200 · /budget max_seconds 18000')
        elif command == '/venues':
            from .venues import normalize_venues, supported_venues
            if value:
                self.idle_required()
                self.settings(search_venues=normalize_venues(value.split()), search_source='hybrid')
            else:
                selected = set(self.cfg['search_venues'])
                rows = [row for row in supported_venues() if row['code'] in selected]
                self.show('search', '\n'.join(f"{r['code']}: CCF2026 {r.get('ccf_2026_ai_grade') or '—'} · CORE2026 {r.get('core_2026_grade') or '—'} · THCPL2019 {r.get('tsinghua_2019_ai_grade') or '—'}" for r in rows)
                          + '\n预设：ai-recommended / ccf-a-ai-2026 / tsinghua-a-ai-2019 / core-astar-ai-2026；也可 /venues ACL COLM ICLR')
        elif command == '/date':
            self.idle_required()
            from .search_scope import config_scope
            strategy, novelty = config_scope(self.cfg), config_scope(self.cfg, 'novelty')
            mode = '动态，每次运行按当天计算' if self.cfg['search_date_mode'] == 'rolling' else '固定日期'
            conference = ('各会议最新公开的一届；本届未公开则选上一届，不按月数截断'
                          if self.cfg['conference_policy'] == 'latest' else '按所设日期窗口筛选')
            self.show('system', f"arXiv 日期模式：{mode}\narXiv 背景与已有方法：{strategy['since']} → {strategy['until']}\narXiv 动机与贡献对照：{novelty['since']} → {novelty['until']}\n会议论文：{conference}\n参考顺序：围绕同一问题，优先较新会议届次；较早论文补足关键方法与脉络\n截止日期：{strategy['until'] or '运行当天'}\n已知的更早相关论文也会参与对比。")
            if not value:
                choice = await self.pick('修改时间设置', ['返回', '动态窗口', '固定日期', '会议按最新公开一届', '会议按日期窗口'])
                if choice == '动态窗口':
                    months = await self.session.prompt_async('背景与方法月数 动机对照月数 [12 6] › ')
                    value = 'rolling ' + (months.strip() or '12 6')
                elif choice == '固定日期':
                    dates = await self.session.prompt_async('起始日期 截止日期 YYYY-MM-DD › ')
                    value = 'fixed ' + dates.strip()
                elif choice == '会议按最新公开一届':
                    value = 'conference latest'
                elif choice == '会议按日期窗口':
                    value = 'conference window'
                elif choice not in {'', '返回'}:
                    raise ValueError('请选择编号，或 /date rolling 12 6、/date fixed 起始日期 截止日期、/date conference latest')
            if value:
                fields = shlex.split(value)
                if fields[0] == 'rolling' and len(fields) in {1, 3}:
                    strategy_months, novelty_months = map(int, fields[1:] or [12, 6])
                    self.settings(search_date_mode='rolling', strategy_months=strategy_months, novelty_months=novelty_months)
                elif fields[0] == 'fixed' and len(fields) == 3:
                    self.settings(search_date_mode='fixed', search_since=fields[1], search_until=fields[2], conference_policy='window')
                elif fields[0] == 'conference' and len(fields) == 2 and fields[1] in {'latest', 'window'}:
                    self.settings(conference_policy=fields[1])
                else:
                    raise ValueError('/date rolling 12 6、/date fixed YYYY-MM-DD YYYY-MM-DD 或 /date conference latest|window')
        elif command == '/scope':
            from .search_scope import recent_defaults, AI_VENUES, config_scope
            if value == 'ai-recent':
                self.settings(**recent_defaults(), search_source='hybrid', search_venues=list(AI_VENUES), auto_search=True, search_date_mode='rolling', conference_policy='latest')
            elif value == 'local':
                self.settings(auto_search=False)
            elif value:
                since, until = shlex.split(value)
                self.settings(search_since=since, search_until=until, search_date_mode='fixed', conference_policy='window')
            else:
                self.show('search', f"{config_scope(self.cfg)['since']} → {config_scope(self.cfg)['until']} · {self.cfg['search_source']} · 自动检索 {self.cfg['auto_search']}\n/scope ai-recent | local | YYYY-MM-DD YYYY-MM-DD")
        elif command == '/new':
            self.new_project(value)
        elif command == '/open':
            self.idle_required()
            if not value:
                raise ValueError('/open 项目路径')
            from .cli import build_parser
            project = initialize(build_parser().parse_args(['chat', '--project', value]))
            self.project, self.cfg = project, load_config(project)
            self.started = self.step_started = self.base_elapsed = 0
            self.state = '就绪'
            if self.session:
                from prompt_toolkit.history import InMemoryHistory
                self.session.history = InMemoryHistory()
                self.session.default_buffer.history = self.session.history
                self.session.default_buffer.reset()
                self.session.app.invalidate()
            self.show('system', '已打开：' + str(project))
            self.show_resume()
        else:
            raise ValueError('未知命令；输入 /help 查看可用命令')
        return True

    def show_resume(self):
        store = Store(self.project, readonly=True)
        try:
            kind = discussion_kind(store.get('problem_checkpoint') or {}, store.get('status', ''))
            if kind:
                self.show('direction' if kind == 'direction' else 'problem', discussion_hint(kind))
        finally:
            store.close()

    async def loop(self):
        from prompt_toolkit import PromptSession
        from prompt_toolkit.completion import WordCompleter
        from prompt_toolkit.key_binding import KeyBindings
        from prompt_toolkit.patch_stdout import patch_stdout
        from prompt_toolkit.styles import Style
        bindings = KeyBindings()
        @bindings.add('escape', 'enter')
        def newline(event):
            event.current_buffer.insert_text('\n')
        self.session = PromptSession(completer=WordCompleter(sorted(COMMANDS), meta_dict=COMMAND_SUMMARIES),
                                     complete_while_typing=True, key_bindings=bindings,
                                     style=Style.from_dict({'bottom-toolbar': 'noreverse bg:#f3f5f7 #526e7a'}),
                                     bottom_toolbar=self.toolbar, refresh_interval=1)
        with patch_stdout():
            self.show('brand', BRAND)
            self.show('system', WELCOME_NOTES + f'\n\n项目：{self.project}')
            self.show_resume()
            try:
                while True:
                    try:
                        text = (await self.session.prompt_async('› ')).strip()
                        if text and not await self.handle(text):
                            break
                        if self.busy:
                            await self.wait_running()
                    except KeyboardInterrupt:
                        if self.busy:
                            await self.stop()
                        else:
                            self.show('system', '已清空输入框；底部是本项目累计用量。\n/new 开始空白研究（计数从 0 开始）；/exit 或 Ctrl+D 退出。')
                    except EOFError:
                        break
                    except (ValueError, RuntimeError, OSError) as exc:
                        self.show('error', str(exc))
            finally:
                await self.stop()
        return 0

    async def wait_running(self):
        """Show live status only. No editable prompt is present during work."""
        from prompt_toolkit.application import Application
        from prompt_toolkit.key_binding import KeyBindings
        from prompt_toolkit.layout import Layout, Window
        from prompt_toolkit.layout.controls import FormattedTextControl
        keys = KeyBindings()
        @keys.add('c-c')
        @keys.add('c-d')
        def stop(event):
            event.app.exit(result='stop')
        app = Application(layout=Layout(Window(FormattedTextControl(self.toolbar), height=3,
                                              style='noreverse bg:#f3f5f7 #526e7a')),
                          key_bindings=keys, full_screen=False, refresh_interval=0.2)
        async def finish():
            await asyncio.shield(self.job)
            if app.is_running:
                app.exit(result='done')
        waiter = None
        def ready():
            nonlocal waiter
            waiter = asyncio.create_task(finish())
        try:
            result = await app.run_async(pre_run=ready)
            if result == 'stop':
                await self.stop()
        finally:
            if waiter and not waiter.done():
                waiter.cancel()
                await asyncio.gather(waiter, return_exceptions=True)


def launch_chat(args):
    if not sys.stdin.isatty():
        raise ValueError('chat 需要交互终端；脚本请使用 start/run/resume。')
    return asyncio.run(Chat(initialize(args)).loop())
