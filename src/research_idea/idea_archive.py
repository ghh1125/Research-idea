"""Versioned Idea snapshots shared by CLI, Web and optional method design."""
from __future__ import annotations

import json
from pathlib import Path
from tempfile import NamedTemporaryFile

from .citations import Citations
from .conversation import research_notes
from .output_paths import output_directory
from .presentation import research_brief_markdown
from .store import digest, now


def method_key(store):
    """Never attach a design to an edited, unconfirmed or replaced question."""
    if store.get('pending_chat_message') or (store.get('problem_checkpoint') or {}).get('state') == 'discussing':
        return None
    brief = store.get('research_brief')
    if brief:
        if store.get('status') != 'completed' or not brief.get('research_claim'):
            return None
        return digest(['claim', store.get('topic'), (store.get('question_brief_provenance') or {}).get('key'),
                       brief, store.get('source_revision', 0)])
    if (store.get('method_seed') and store.get('method_seed') == store.get('topic')
            and not store.get('question_cycle')):
        return digest(['direct', store.get('method_seed'), store.get('source_revision', 0)])
    return None


def confirmed_idea(store):
    key = method_key(store)
    return store.get('confirmed_ideas', {}).get(key) if key else None


def _write(path, text):
    """Replace a complete file atomically, including when recovering a stopped export."""
    if path.is_file() and path.read_text(encoding='utf-8') == text:
        return
    with NamedTemporaryFile(mode='w', dir=path.parent, delete=False, encoding='utf-8') as handle:
        temp = Path(handle.name)
        try:
            handle.write(text)
            handle.close()
            temp.replace(path)
        finally:
            handle.close()
            temp.unlink(missing_ok=True)


def export_idea(snapshot, target):
    target.mkdir(parents=True, exist_ok=True)
    stem = f"idea-v{snapshot['version']:03d}"
    markdown = target / (stem + '.md')
    _write(markdown, snapshot['markdown'])
    _write(target / (stem + '.json'), json.dumps(snapshot, ensure_ascii=False, indent=2) + '\n')
    return markdown


def confirm_idea(store, config):
    """Save the exact accepted claim before a model call, even if that call fails."""
    key = method_key(store)
    if not key or store.get('demo'):
        raise ValueError('请完成研究主张后再确认。')
    snapshots = store.get('confirmed_ideas', {})
    if key not in snapshots:
        brief = store.get('research_brief') or {
            'title': '已有 Idea', 'research_claim': store.get('method_seed')}
        citations = Citations.from_store(store)
        version = len(snapshots) + 1
        fields = ('title', 'background', 'existing_methods', 'problem', 'motivation',
                  'research_claim', 'why_priority', 'why_tractable', 'closest_work_ids')
        anchor = {**{k: brief[k] for k in fields if brief.get(k)}, 'topic': store.get('topic'),
                  'requirements': research_notes(store), 'constraints': config.get('constraints', ''),
                  'idea_version': version}
        text = f'# Idea · 第 {version} 版\n\n' + research_brief_markdown(brief, citations)
        if anchor['constraints']:
            text += '\n\n**约束**\n\n' + str(anchor['constraints'])
        snapshots[key] = {'key': key, 'version': version, 'confirmed_at': now(), 'brief': brief,
                          'anchor': anchor, 'markdown': text + '\n',
                          'source_revision': store.get('source_revision', 0),
                          'evidence': [citations.evidence[eid] for eid in brief.get('evidence_ids', [])
                                       if eid in citations.evidence]}
        store.set('confirmed_ideas', snapshots)
        store.event('idea_confirmed', {'key': key, 'version': version})
    return snapshots[key], export_idea(snapshots[key], output_directory(store))
