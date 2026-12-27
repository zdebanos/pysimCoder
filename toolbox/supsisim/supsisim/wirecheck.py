"""
Qt-free wiring check of a loaded diagram: every wire must start on an output
port and end on an input port, and every input of a block that generates
code must be fed by exactly one wire.

A level is {'name': str,
            'wires': [{'start': (x, y), 'end': (x, y),
                       'from_ok': bool, 'to_ok': bool}],
            'inputs': [{'block': str, 'k': int, 'pos': (x, y), 'n': int}]}
as collected from the editor by Scene.wireTree.
"""


def validate_level(level):
    name, msgs = level['name'], []
    for w in level['wires']:
        if not w['from_ok']:
            msgs.append("%s: wire from (%g, %g) does not start on an output port"
                        % (name, *w['start']))
        if not w['to_ok']:
            msgs.append("%s: wire to (%g, %g) does not end on an input port"
                        % (name, *w['end']))
    for i in level['inputs']:
        if i['n'] == 0:
            msgs.append("%s: input %d of block '%s' at (%g, %g) is not connected"
                        % (name, i['k'], i['block'], *i['pos']))
        elif i['n'] > 1:
            msgs.append("%s: input %d of block '%s' at (%g, %g) has %d wires"
                        % (name, i['k'], i['block'], *i['pos'], i['n']))
    return msgs


def validate_tree(levels):
    return [m for level in levels for m in validate_level(level)]
