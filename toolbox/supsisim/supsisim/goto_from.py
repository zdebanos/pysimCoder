"""
Goto/From tag rules, Qt-free.

A level is one diagram scene (the top diagram or one subsystem's inside):
  {'name': str,
   'gotos': [(block name, tag)], 'froms': [(block name, tag)],
   'feeds': {goto tag: tag of the From feeding that Goto, or None},
   'unfed': [(name, tag) of Gotos with no input wire]}   ('unfed' optional)
"""


def parse_tag(params: str) -> str:
    """'fromBlk|Tag: we: str' -> 'we' ('' if missing)."""
    fields = params.split('|')
    if len(fields) < 2:
        return ''
    parts = fields[1].split(':')
    if len(parts) < 2:
        return ''
    return parts[1].strip().strip('\'"')


def _loops(feeds):
    """Tag cycles in feeds (goto tag -> tag of the From feeding it), each
    once, as sorted tuples."""
    seen, out = set(), []
    for start in sorted(feeds):
        path, t = [], start
        while t is not None and t in feeds and t not in path:
            path.append(t)
            t = feeds[t]
        if t is not None and t in path:
            cyc = tuple(sorted(path[path.index(t):]))
            if cyc not in seen:
                seen.add(cyc)
                out.append(cyc)
    return out


def validate_level(level: dict) -> list:
    """Messages for everything that blocks code generation in one level."""
    name = level['name']
    gotos, froms = level['gotos'], level['froms']
    msgs = []
    for kind, blocks in (('Goto', gotos), ('From', froms)):
        for blk, tag in blocks:
            if not tag:
                msgs.append(f"{name}: {kind} block {blk} has an empty tag")
    by_tag = {}
    for blk, tag in gotos:
        if tag:
            by_tag.setdefault(tag, []).append(blk)
    for tag, blks in by_tag.items():
        if len(blks) > 1:
            msgs.append(f"{name}: Goto blocks {', '.join(blks)} share the tag '{tag}'")
    for blk, tag in froms:
        if tag and tag not in by_tag:
            msgs.append(f"{name}: From block {blk} has no Goto with the tag '{tag}'")
    used = {tag for _, tag in froms}
    for blk, tag in level.get('unfed', []):
        # the drawn equivalent (unconnected inputs) is rejected by codegen too
        if tag and tag in used:
            msgs.append(f"{name}: Goto block {blk} has no input, but From blocks use the tag '{tag}'")
    for cyc in _loops(level['feeds']):
        msgs.append(f"{name}: the tags {', '.join(cyc)} feed each other in a loop")
    return msgs


def validate_tree(levels: list) -> list:
    """Messages of all levels."""
    return [m for lvl in levels for m in validate_level(lvl)]
