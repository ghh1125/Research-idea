"""Non-interactive entry point for the same optional workflow used by chat."""
from __future__ import annotations

import sys

from .backends import make_backend
from .citations import Citations
from .config import load_config, write_config
from .controller import Controller
from .idea_archive import confirm_idea
from .literature import deduplicate, normalize_paper
from .locking import project_lock
from .method_view import method_markdown
from .method_workflow import develop_method, keep_completed_steps, prepare_input
from .report import export_report
from .store import Store


def add_method_materials(store, records):
    """Track explicit additions separately from papers found during discovery."""
    papers = store.rows('papers')
    known = {key: p for p in papers for key in (p['id'], *p.get('aliases', []))}
    supplied = store.get('method_materials', [])
    changed = []
    for record in records:
        paper = normalize_paper(record)
        aliases = [paper['id'], *paper.get('aliases', [])]
        existing = next((known[a] for a in aliases if a in known), None)
        if existing:
            # A downloaded or supplied original can now answer a question that
            # title/abstract screening could not. Keep all existing citation IDs.
            upgrade = (paper['content_kind'] == 'full_text' and (paper.get('text') or '').strip()
                       and not (existing.get('content_kind') == 'full_text'
                                and (existing.get('text') or '').strip()))
            if not upgrade:
                if existing['id'] not in supplied:
                    changed.append(existing['id'])
                continue
            merged = deduplicate([existing, paper])[0]
            paper = {**existing, **merged, 'id': existing['id']}
            if existing.get('selection'):
                paper['selection'] = existing['selection']
        else:
            paper['selection'] = {**paper.get('selection', {}), 'phase': 'design'}
        store.put('papers', paper)
        known.update({a: paper for a in [paper['id'], *paper.get('aliases', [])]})
        changed.append(paper['id'])
    if changed:
        store.set_many({
            'method_materials': list(dict.fromkeys([*changed, *supplied])),
            'method_material_revision': store.get('method_material_revision', 0) + 1,
            'method_new_materials': list(dict.fromkeys([*changed, *store.get('method_new_materials', [])])),
        })


def run_method(args, project):
    from .cli import collect_paper_files, emit, execution_config, read_paper_records
    if args.save_only and args.feedback is not None:
        raise ValueError('用 --feedback 修订方法时请移除 --save-only。')
    if args.idea is not None and not args.idea.strip():
        raise ValueError('请在 --idea 后写下研究主张。')
    if args.idea is None and not (project / 'research.sqlite3').is_file():
        raise ValueError('新项目请用 --idea 提供研究主张。')
    records = read_paper_records(collect_paper_files(args.papers)) if args.papers else []
    message = 'new ' + args.idea if args.idea is not None else (args.feedback or '')
    with project_lock(project):
        cfg, _ = execution_config(args, project)
        store = Store(project)
        try:
            prepare_input(store, message)
            if getattr(args, 'keep_completed', False):
                keep_completed_steps(store, load_config(project))
            write_config(project, cfg)
            prepare_input(store, message, initialize=True)
            if records:
                add_method_materials(store, records)
            snapshot, path = confirm_idea(store, cfg)
            if args.save_only:
                emit({'idea': str(path), 'version': snapshot['version'], 'model_invoked': False})
                return 0
            if args.no_search:
                cfg['auto_search'] = False
            store.interrupt_running_tasks()
            controller = Controller(store, make_backend(cfg, project), cfg,
                                    progress=lambda msg: print(msg, file=sys.stderr, flush=True))
            try:
                result = develop_method(controller, message)
            finally:
                controller.checkpoint_time()
            report, machine = export_report(store)
            print(method_markdown(result, Citations.from_store(store), detail=args.detail), file=sys.stderr)
            emit({'project': str(project), 'idea': str(path), 'revision': result['revision'],
                  'report': str(report), 'json': str(machine)})
            return 0
        finally:
            store.close()
