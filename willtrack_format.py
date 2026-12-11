"""Audacity binary XML reader/writer; retains typed fields and opaque blobs."""
from dataclasses import dataclass, field
import struct


@dataclass
class Attr:
    kind: int
    value: object
    digits: int = 8


@dataclass
class Node:
    tag: str
    attrs: dict = field(default_factory=dict)
    children: list = field(default_factory=list)

    def get(self, name, default=None):
        return self.attrs[name].value if name in self.attrs else default

    def set(self, name, value):
        kind = self.attrs[name].kind if name in self.attrs else (3 if isinstance(value, str) else 10 if isinstance(value, float) else 7)
        self.attrs[name] = Attr(kind, value)

    def find(self, tag):
        return [n for n in self.children if isinstance(n, Node) and n.tag == tag]


def decode(dictionary, document):
    data = memoryview(dictionary + document)
    pos, charsize = 0, 0
    names, scopes, stack, roots = {}, [], [], []

    def take(n):
        nonlocal pos
        if n < 0 or pos + n > len(data):
            raise ValueError("Truncated project metadata")
        result = data[pos:pos+n].tobytes()
        pos += n
        return result

    def number(fmt):
        return struct.unpack('<'+fmt, take(struct.calcsize('<'+fmt)))[0]

    def string(n):
        return take(n).decode({1:'utf-8',2:'utf-16-le',4:'utf-32-le'}[charsize])

    while pos < len(data):
        kind = number('B')
        if kind == 0:
            charsize = number('B')
        elif kind == 15:
            ident = number('H')
            names[ident] = string(number('H'))
        elif kind == 13:
            scopes.append(names)
            names = {}
        elif kind == 14:
            names = scopes.pop()
        elif kind == 1:
            node = Node(names[number('H')])
            (stack[-1].children if stack else roots).append(node)
            stack.append(node)
        elif kind == 2:
            tag = names[number('H')]
            if not stack or stack.pop().tag != tag:
                raise ValueError('Unbalanced project metadata')
        elif kind in (11,12):
            value = string(number('i'))
            if stack:
                stack[-1].children.append((kind, value))
        elif kind in (3,4,5,6,7,8,9,10,16):
            name = names[number('H')]
            if kind == 3:
                value = string(number('i'))
            elif kind == 16:
                value = take(number('i'))
            else:
                value = number({4:'i',5:'B',6:'i',7:'q',8:'I',9:'f',10:'d'}[kind])
            digits = number('i') if kind in (9,10) else 8
            if kind == 16:
                stack[-1].children.append((kind, name, value))
            else:
                stack[-1].attrs[name] = Attr(kind, value, digits)
        else:
            raise ValueError(f'Unsupported project token {kind}')
    if stack or scopes or len(roots) != 1:
        raise ValueError('Invalid project document')
    return roots[0]


def encode(root):
    names = {}
    dictionary, document = bytearray(b'\x00\x02'), bytearray()

    def num(fmt, value):
        return struct.pack('<'+fmt, value)

    def name(value):
        if value not in names:
            ident = len(names)
            names[value] = ident
            raw = value.encode('utf-16-le')
            dictionary.extend(b'\x0f'+num('H',ident)+num('H',len(raw))+raw)
        return num('H',names[value])

    def text(value):
        raw = value.encode('utf-16-le')
        return num('i',len(raw))+raw

    def visit(node):
        document.extend(b'\x01'+name(node.tag))
        for key, attr in node.attrs.items():
            document.extend(bytes([attr.kind])+name(key))
            if attr.kind == 3:
                document.extend(text(attr.value))
            else:
                document.extend(num({4:'i',5:'B',6:'i',7:'q',8:'I',9:'f',10:'d'}[attr.kind],attr.value))
                if attr.kind in (9,10):
                    document.extend(num('i',attr.digits))
        for child in node.children:
            if isinstance(child,Node):
                visit(child)
            elif child[0] == 16:
                document.extend(b'\x10'+name(child[1])+num('i',len(child[2]))+child[2])
            else:
                document.extend(bytes([child[0]])+text(child[1]))
        document.extend(b'\x02'+name(node.tag))
    visit(root)
    return bytes(dictionary), bytes(document)
