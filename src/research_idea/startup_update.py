"""Fast-forward the official editable checkout before opening an interactive session."""
from __future__ import annotations

from http.client import HTTPException
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tomllib
from urllib.request import Request, urlopen

from .locking import project_lock


OFFICIAL = re.compile(
    r'(?:https://github\.com/|git@github\.com:|ssh://git@(?:github\.com|ssh\.github\.com:443)/)'
    r'ghh1125/Research-idea(?:\.git)?/?', re.IGNORECASE)
MAIN = 'refs/heads/main'
TRACKING = 'refs/remotes/origin/main'
PUBLIC_REF = 'https://api.github.com/repos/ghh1125/Research-idea/git/ref/heads/main'
CHECK_TIMEOUT = 5


def _git(root, *arguments, timeout=CHECK_TIMEOUT):
    # A terminal launched from another project must not update that project.
    env = {k: v for k, v in os.environ.items() if k not in {
        'GIT_DIR', 'GIT_WORK_TREE', 'GIT_INDEX_FILE', 'GIT_COMMON_DIR', 'GIT_OBJECT_DIRECTORY',
        'GIT_ALTERNATE_OBJECT_DIRECTORIES', 'GIT_NAMESPACE', 'GIT_PREFIX'}}
    env.update(GIT_TERMINAL_PROMPT='0', GCM_INTERACTIVE='never',
               GIT_SSH_COMMAND='ssh -o BatchMode=yes -o StrictHostKeyChecking=yes -o ConnectTimeout=4')
    return subprocess.run(
        ['git', '-c', 'credential.interactive=false', '-c', 'merge.autoStash=false', *arguments],
        cwd=root, env=env, stdin=subprocess.DEVNULL, stderr=subprocess.DEVNULL, stdout=subprocess.PIPE,
        check=True, encoding='utf-8', errors='replace', timeout=timeout).stdout.strip()


def _clean(root, git_dir):
    return (_git(root, 'branch', '--show-current') == 'main'
            and not any((git_dir / part).exists() for part in (
                'MERGE_HEAD', 'REVERT_HEAD', 'CHERRY_PICK_HEAD', 'rebase-apply', 'rebase-merge', 'sequencer'))
            and not _git(root, 'status', '--porcelain', '--untracked-files=normal'))


def _requirements(text):
    project = tomllib.loads(text)['project']
    return tuple(project.get(k) for k in ('name', 'requires-python', 'dependencies', 'scripts'))


def _remote_commit(root):
    # Git and the public REST endpoint can have quite different reachability.
    # Split the normal check budget between them. Only Git can supply code.
    try:
        line = _git(root, 'ls-remote', '--exit-code', 'origin', MAIN, timeout=2)
    except (subprocess.TimeoutExpired, subprocess.CalledProcessError):
        request = Request(PUBLIC_REF, headers={'Accept': 'application/vnd.github+json',
                                              'User-Agent': 'Research-idea'})
        with urlopen(request, timeout=CHECK_TIMEOUT - 2) as response:
            data = json.loads(response.read(8192))
        obj = data.get('object') if isinstance(data, dict) else None
        if not isinstance(obj, dict) or obj.get('type') != 'commit':
            raise ValueError('Expected a branch pointing to a commit')
        commit, ref = obj.get('sha'), data.get('ref')
    else:
        commit, _, ref = line.partition('\t')
    if ref != MAIN or not isinstance(commit, str) or not re.fullmatch('[0-9a-f]{40}', commit):
        raise ValueError('Unexpected remote response')
    return commit


def _advance(root, git_dir, notify):
    if not OFFICIAL.fullmatch(_git(root, 'remote', 'get-url', 'origin')):
        return False
    head = _git(root, 'rev-parse', 'HEAD')
    # Cheap check on every launch, even when two commits have the same version number.
    commit = _remote_commit(root)
    if commit == head:
        return False
    if not _clean(root, git_dir):
        notify('本地有改动或当前不在 main，已保留本地版本。')
        return False
    notify(f'正在同步 GitHub main · {head[:8]} → {commit[:8]}')
    _git(root, 'fetch', '--quiet', '--no-tags', '--no-recurse-submodules', '--no-write-fetch-head',
         'origin', MAIN + ':' + TRACKING, timeout=90)
    if _git(root, 'rev-parse', TRACKING) != commit:
        notify('检查期间远端有新的提交，下次启动再同步。')
        return False
    try:
        _git(root, 'merge-base', '--is-ancestor', head, commit)
    except subprocess.CalledProcessError:
        notify('本地有独立提交或历史不完整，已保留本地版本。')
        return False
    # Never run an installer in the user's environment at startup.
    if _requirements(_git(root, 'show', commit + ':pyproject.toml')) != _requirements(
            (root / 'pyproject.toml').read_text(encoding='utf-8')):
        notify('新版安装要求有变化。请按 README 升级，本次继续使用本地版本。')
        return False
    if _git(root, 'rev-parse', 'HEAD') != head or not _clean(root, git_dir):
        notify('下载期间本地代码有变化，已取消更新。')
        return False
    _git(root, 'merge', '--ff-only', '--no-overwrite-ignore', '--quiet', commit, timeout=30)
    notify(f'已更新至 {commit[:8]}，正在启动新版。')
    return True


def check_checkout(root, notify):
    if not (root / '.git').exists() or not (root / 'pyproject.toml').is_file():
        return False
    try:
        git_dir = Path(_git(root, 'rev-parse', '--absolute-git-dir'))
        with project_lock(git_dir / 'research-idea-update'):
            return _advance(root, git_dir, notify)
    except (subprocess.TimeoutExpired, TimeoutError):
        notify('GitHub 同步超时，继续使用本地版本。')
    except RuntimeError:
        notify('另一个窗口正在检查更新，跳过本次检查。')
    except (OSError, HTTPException, subprocess.CalledProcessError, ValueError, KeyError):
        notify('暂时无法同步 GitHub main，继续使用本地版本。')
    return False


def on_start(argv):
    if os.environ.get('RESEARCH_IDEA_AUTO_UPDATE', '').lower() in {'0', 'off', 'no', 'false'}:
        return
    root = Path(__file__).resolve().parents[2]
    if not check_checkout(root, lambda msg: print('[更新] ' + msg, file=sys.stderr, flush=True)):
        return
    # All modules already imported in this process belong to the old commit.
    # Re-enter exactly once, before creating a project, a worker or a socket.
    cmd = [sys.executable, '-P', '-m', 'research_idea', '--no-update', *argv]
    env = os.environ.copy()
    env['PYTHONPATH'] = os.pathsep.join(filter(None, [str(root / 'src'), env.get('PYTHONPATH')]))
    if os.name == 'nt':
        # Python's Windows exec family may split paths containing spaces.
        raise SystemExit(subprocess.call(cmd, env=env))
    os.execve(sys.executable, cmd, env)
