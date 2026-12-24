"""Non-interactive entry point for the same optional workflow used by chat."""
from __future__ import annotations

import sys

from .backends import make_backend
from .citations import Citations
from .config import write_config
from .controller import Controller
from .idea_archive import confirm_idea
from .literature import normalize_paper
from .locking import project_lock
from .method_memory import clarify_concept, concept_markdown
from .method_view import method_markdown
from .method_workflow import develop_method, prepare_input
from .report import export_report
from .store import Store


def add_method_materials(store, records):
    """Attach additional methods, keeping the discovery corpus and quote IDs intact."""
    papers = store.rows('papers')
    known = {key: p for p in papers for key in (p['id'], *p.get('aliases', []))}
    ids = []
    for record in records:
        paper = normalize_paper(record)
        aliases = [paper['id'], *paper.get('aliases', [])]
        existing = next((known[a] for a in aliases if a in known), None)
        if existing:
            paper = existing
        else:
            paper['selection'] = {**paper.get('selection', {}), 'phase': 'design'}
            store.put('papers', paper)
            known.update({a: paper for a in aliases})
        ids.append(paper['id'])
    store.set('method_materials', list(dict.fromkeys([*ids, *store.get('method_materials', [])])))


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
                if args.clarify_only:
                    concept = clarify_concept(controller, message)
                    print(concept_markdown(concept), file=sys.stderr)
                    report, machine = export_report(store)
                    emit({'project': str(project), 'idea': str(path), 'concept_version': concept['version'],
                          'report': str(report), 'json': str(machine)})
                    return 0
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
