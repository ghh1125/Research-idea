"""Shuffle finished Research-idea reports for a local, two-pass comparison."""
import argparse
import json
import re
from pathlib import Path
from secrets import SystemRandom
from string import ascii_uppercase


COMMON = (
    ('title', 'Title / 标题'), ('background', 'Background / 背景'),
    ('existing_methods', 'Prior approaches / 现有方法'), ('problem', 'Problem / 问题'),
    ('motivation', 'Motivation / 动机'), ('research_claim', 'Claim / 研究主张'),
    ('why_priority', 'Priority / 为什么优先'),
)
INLINE_ID = re.compile(r'(?<![A-Za-z0-9_])ev_[A-Za-z0-9_]+(?![A-Za-z0-9_])')


def read_brief(path):
    report = json.loads((path / 'report.json' if path.is_dir() else path).read_text(encoding='utf-8'))
    if not isinstance(report, dict):
        raise ValueError(f'Expected a report object in {path}')
    brief = report.get('research_brief') or {}
    topic = report.get('topic')
    if not (isinstance(topic, str) and topic.strip() and isinstance(brief, dict)
            and all(isinstance(brief.get(key), str) for key, _ in COMMON)):
        raise ValueError(f'Expected a finished research brief in {path}')
    papers = {p['id']: (p['title'], p.get('url') or '') for p in report.get('papers', [])}
    evidence = {e['id']: e for e in report.get('evidence', [])}
    locations = {pid: [] for pid in brief.get('closest_work_ids', [])}
    # Resolve in-text keys even if an early report omitted them from the array.
    fields = [field for field, _ in COMMON] + ['why_tractable']
    inline = [eid for k in fields for eid in INLINE_ID.findall(brief.get(k) or '')]
    for eid in dict.fromkeys([*brief.get('evidence_ids', []), *inline]):
        e = evidence.get(eid)
        if not e:
            raise ValueError(f'Unresolved evidence in {path}')
        points = [f'{k} {e[k]}' for k in ('page', 'line') if e.get(k)]
        locations.setdefault(e['paper_id'], []).append(', '.join(points))
    refs = []
    numbering = {}
    for index, (pid, points) in enumerate(locations.items(), 1):
        if pid not in papers:
            raise ValueError(f'Unresolved paper in {path}')
        numbering[pid] = f'R{index}'
        refs.append(' · '.join(filter(None, (numbering[pid], *papers[pid], *dict.fromkeys(points)))))
    for k in fields:
        if brief.get(k):
            brief[k] = INLINE_ID.sub(lambda m: numbering[evidence[m[0]]['paper_id']], brief[k])
    # Compare stable content, since IDs can differ across saved projects.
    sources = (set(papers.values()), {(papers.get(e['paper_id']), e.get('quote')) for e in evidence.values()})
    return topic.strip(), brief, refs, sources


def compare(paths, out):
    if not 2 <= len(paths) <= len(ascii_uppercase):
        raise ValueError('Supply between 2 and 26 finished reports')
    rows = [(i, *read_brief(p)) for i, p in enumerate(paths, 1)]
    if len({row[1] for row in rows}) != 1:
        raise ValueError('Use the same topic for all reports')
    topic, sources = rows[0][1], rows[0][-1]
    SystemRandom().shuffle(rows)
    questions, checks, key = [topic], [], {}
    if any(row[-1] != sources for row in rows):
        checks.append('Different paper or quote sets. / 各份报告的论文或引文集合不同。')
    for label, (index, _, brief, refs, _) in zip(ascii_uppercase, rows):
        key[label] = index
        questions.append(f'===== {label} =====')
        questions.extend(f'{heading}\n{brief[field]}' for field, heading in COMMON)
        checks.append(f'===== {label} =====')
        if brief.get('why_tractable'):
            checks.append(brief['why_tractable'])
        checks.extend(refs)
    out.mkdir(parents=True, exist_ok=False)
    for filename, lines in [('questions.txt', questions), ('checks.txt', checks)]:
        (out / filename).write_text('\n\n'.join(lines) + '\n', encoding='utf-8')
    (out / 'key.json').write_text(json.dumps(key, indent=2) + '\n', encoding='utf-8')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('reports', nargs='+', type=Path, help='report.json files or project directories')
    parser.add_argument('--out', required=True, type=Path, help='New directory for the reading packet')
    args = parser.parse_args()
    try:
        compare(args.reports, args.out)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        parser.error(str(exc))
    print(f'Read questions.txt, then checks.txt, then key.json in {args.out}')
