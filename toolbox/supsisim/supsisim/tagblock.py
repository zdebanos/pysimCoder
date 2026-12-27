"""
Goto/From blocks: tags visible in one diagram level.

They generate no code. The output port of a From is a LinkedOutPort whose
node ID is the one of the source feeding the Goto with the same tag in the
same scene, so code generation sees the same node numbers as for a drawn
wire. The diagram itself is never rewired.
"""

from supsisim.qtvers import *

from supsisim import blockkinds
from supsisim.block import Block
from supsisim.port import OutPort
from supsisim.ioblock import LinkedOutPort, real_scene, is_subsystem
from supsisim.goto_from import parse_tag


class TagBlock(Block):
    """Common part of Goto and From: the tag is the 'Tag' parameter."""
    generatesCode = False

    @property
    def params(self):
        return self._params

    @params.setter
    def params(self, value):
        self._params = value
        self.update()              # the tag drawn in the block follows the dialog

    @property
    def tag(self):
        return parse_tag(self.params)

    def setFlip(self, flip=None):
        super().setFlip(flip)
        # no icon in the diagram: the tag is drawn instead (see paint)
        self.renderer = QtSvg.QSvgRenderer()

    def paint(self, painter, option, widget):
        super().paint(painter, option, widget)
        r = self.boundingRect()
        painter.save()
        if self.flip:
            # the item is mirrored (see Block.setFlip): mirror the text back
            c = r.center().x()
            painter.translate(c, 0)
            painter.scale(-1, 1)
            painter.translate(-c, 0)
        painter.drawText(r, int(Qt.AlignmentFlag.AlignCenter), '[%s]' % self.tag)
        painter.restore()

    def clone(self, pt):
        b = type(self)(None, self.scene, self.name, self.inp, self.outp,
                       self.insetble, self.outsetble, self.icon, self.params,
                       self.helpTxt, self.dims, self.flip)
        b.setPos(self.scenePos().__add__(pt))
        return b


class GotoBlock(TagBlock):
    """One input; feeds every From with the same tag in its scene."""


class FromBlock(TagBlock):
    """One output: the signal feeding the Goto with the same tag."""

    def add_outPort(self, n):
        dExt, dSpc = self.getPPos(self.outp)
        port = TagOutPort(self, self.scene)
        port.block = self
        port.setPos(self.w/2, -self.h/2 + dExt + dSpc*n)
        return port


class TagOutPort(LinkedOutPort):
    """Output port of a From, linked to the input of the Goto with its tag."""

    def linked(self):
        return True

    def inner_port(self):
        g = matching_goto(real_scene(self.parent), self.parent.tag)
        return g.getPorts()[0][0] if g is not None else None


def tag_blocks(scene, cls=TagBlock):
    """Goto/From blocks (of class cls) in one scene."""
    return [b for b in scene.items() if isinstance(b, cls)]


def matching_goto(scene, tag):
    """The Goto with this tag in this scene, or None."""
    for b in tag_blocks(scene, GotoBlock):
        if b.tag == tag:
            return b
    return None


def _feeding_from(goto):
    """Tag of the From feeding a Goto (followed as code generation does), or
    None if a normal block (or nothing) feeds it."""
    p = goto.getPorts()[0][0]
    if not p.connections:
        return None
    c = p.connections[0]
    while not isinstance(c.port1, OutPort):
        c = c.port1.parent.port_in.connections[0]
    src = c.port1
    return src.parent.tag if isinstance(src, TagOutPort) else None


def tag_tree(scene, name=None):
    """Levels (goto_from shape) of a scene and of every subsystem scene below it."""
    if name is None:
        name = scene.mainw.filename
    gotos = tag_blocks(scene, GotoBlock)
    levels = [{'name': name,
               'gotos': [(b.name, b.tag) for b in gotos],
               'froms': [(b.name, b.tag) for b in tag_blocks(scene, FromBlock)],
               'feeds': {b.tag: _feeding_from(b) for b in gotos if b.tag},
               'unfed': [(b.name, b.tag) for b in gotos if not b.getPorts()[0][0].connections]}]
    for b in scene.items():
        if is_subsystem(b):
            levels += tag_tree(b.sceneSubs, name + '/' + b.name)
    return levels


blockkinds.register('gotoBlk', lambda scene, item: blockkinds.plain_block(scene, item, GotoBlock))
blockkinds.register('fromBlk', lambda scene, item: blockkinds.plain_block(scene, item, FromBlock))
