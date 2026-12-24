"""Question-directed excerpts with room for the actual operation and its limits."""
from __future__ import annotations

import re

from .focused_reading import _merge, _render, select_focused_excerpt
from .paper_reading import inventory


def method_excerpt(paper, limit, terms, question):
    """Keep exact offsets. Quote verification must use the original PDF text."""
    text = paper['text']
    if len(text) <= limit:
        return {'excerpt': text, 'spans': [{'start': 0, 'end': len(text)}],
                'selection_note': 'Complete extracted text', 'reading_question': question}
    if limit < 1024:
        return select_focused_excerpt(text, limit, terms, question)
    catalog = inventory(paper)
    sections = [s for s in catalog['sections'] if s['family'] != 'references']
    operations = [s for s in sections if s['family'] == 'method'
                  or re.search(r'algorithm|inference|objective|implementation|训练|推断', s['title'], re.I)]
    checks = [s for s in sections if s['family'] in ('results', 'experiments', 'limitations')
              or re.search(r'assumption|ablation|failure|约束|局限', s['title'], re.I)]
    # Preserve a targeted numbered section/question. If both kinds of headings
    # exist, spend the remaining space on mechanism plus conditions of use.
    focused = select_focused_excerpt(text, limit // 2 if operations or checks else limit,
                                     terms, question)
    spans = [(s['start'], s['end']) for s in (focused or {}).get('spans', [])]
    def relevance(section):
        body = text[section['start']:section['end']].casefold()
        return sum(term.casefold() in body for term in terms)
    def add(section, allotment):
        start = section['start']
        end = min(len(text), section['end'], start + allotment)
        if end <= start:
            return
        updated = _merge(spans + [(start, end)])
        if len(_render(text, updated)) <= limit:
            spans[:] = updated

    room = max(0, limit - len(_render(text, spans)) - 120)
    if operations:
        add(max(operations, key=relevance), room * 2 // 3 if checks else room)
    if checks:
        add(max(checks, key=relevance), max(0, limit - len(_render(text, spans)) - 64))
    for section in sorted(operations + checks, key=relevance, reverse=True):
        remaining = limit - len(_render(text, spans)) - 64
        if remaining < 200:
            break
        add(section, remaining)
    if not spans:
        return None
    coverage = [s['title'] for s in sections if any(
        max(s['start'], a) < min(s['end'], b) for a, b in spans)]
    return {'excerpt': _render(text, spans),
            'spans': [{'start': a, 'end': b} for a, b in spans],
            'sections': coverage[:20], 'reading_question': question,
            'selection_note': 'Partial text. Targeted matches, algorithm and operating conditions. '
                              'Do not infer absence from omitted sections.'}
