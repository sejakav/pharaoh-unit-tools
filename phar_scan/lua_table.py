"""Read Lua table literals out of CA's campaign scripts (strings, numbers, booleans, nil, nested tables).

    find_table(src, 'deities.config')       -> the table assigned there, as python dicts/lists
    find_table(src, 'x', comments=out)      -> also fills out[path] = the comment written above or beside each field
Tables with only positional values come back as lists; others as dicts (positional values under 1, 2, ...).
Values the reader doesn't evaluate come back as markers: {'__fn__': True} for a function,
{'__ref__': 'name'} for a name, {'__expr__': 'text'} for any other expression.
"""
import re


class LuaError(Exception):
    pass


_BLOCK = re.compile(r'--\[(=*)\[.*?\]\1\]|--[^\n]*|"(?:\\.|[^"\\\n])*"|\'(?:\\.|[^\'\\\n])*\'|\[(=*)\[.*?\]\2\]'
                    r'|\b(function|do|if|repeat|end|until)\b', re.S)


class _P:
    def __init__(self, s, i=0, comments=None):
        self.s, self.i = s, i
        self.comments = comments
        self.pending = []      # comment lines read since the last value

    def ws(self):
        s = self.s
        while self.i < len(s):
            c = s[self.i]
            if c in ' \t\r\n':
                self.i += 1
            elif s.startswith('--', self.i):
                m = re.match(r'--\[(=*)\[', s[self.i:])
                if m:   # long comment: switched-off code, not a description
                    end = s.find(']' + m.group(1) + ']', self.i)
                    self.i = len(s) if end < 0 else end + len(m.group(1)) + 2
                else:
                    end = s.find('\n', self.i)
                    end = len(s) if end < 0 else end
                    self.pending.append(s[self.i + 2:end].strip())
                    self.i = end
            else:
                break

    def take_comment(self):
        txt = ' '.join(x for x in self.pending if x and not re.fullmatch(r'[-=#\s]*', x))
        self.pending = []
        return txt

    def peek(self):
        self.ws()
        return self.s[self.i] if self.i < len(self.s) else ''

    def expect(self, c):
        if self.peek() != c:
            raise LuaError(f'expected {c!r} at {self.where()}')
        self.i += 1

    def where(self):
        return f'line {self.s.count(chr(10), 0, self.i) + 1}'

    def skip_function(self):
        depth = 0
        for m in _BLOCK.finditer(self.s, self.i):
            w = m.group(3)
            if not w:
                continue
            if w in ('function', 'do', 'if', 'repeat'):
                depth += 1
            else:
                depth -= 1
                if depth == 0:
                    self.i = m.end()
                    return
        raise LuaError(f'unbalanced function at {self.where()}')

    def rest_of_expression(self, start):
        """Move to the end of an expression we don't evaluate (up to , ; or the table's closing brace)."""
        self.i = start
        depth = 0
        while self.i < len(self.s):
            self.ws()
            if self.i >= len(self.s):
                break
            c = self.s[self.i]
            if c in '({[':
                depth += 1
                self.i += 1
            elif c in ')}]':
                if depth == 0:
                    break
                depth -= 1
                self.i += 1
            elif c in ',;' and depth == 0:
                break
            elif c in '"\'':
                self.string()
            elif re.match(r'function\b', self.s[self.i:]):
                self.skip_function()
            else:
                self.i += 1
        self.pending = []
        return {'__expr__': self.s[start:self.i].strip()}

    def value(self, path=(), top=False, stop=',;}'):
        c = self.peek()
        s = self.s
        start = self.i
        if c == '{':
            v = self.table(path)
        elif c in '"\'':
            v = self.string()
        elif re.match(r'\[=*\[', s[self.i:]):
            m = re.match(r'\[(=*)\[', s[self.i:])
            end = s.find(']' + m.group(1) + ']', self.i)
            v = s[self.i + len(m.group(0)):end]
            self.i = end + len(m.group(1)) + 2
        elif re.match(r'function\b', s[self.i:]):
            self.skip_function()
            v = {'__fn__': True}
        else:
            m = re.match(r'-?(0x[0-9a-fA-F]+|\d+\.?\d*(?:[eE][+-]?\d+)?|\.\d+)', s[self.i:])
            if m:
                self.i += len(m.group(0))
                t = m.group(0)
                v = int(t, 16) if 'x' in t.lower() else (float(t) if any(ch in t for ch in '.eE') else int(t))
            else:
                m = re.match(r'[A-Za-z_][\w.:]*', s[self.i:])
                if not m:
                    raise LuaError(f'unexpected {c!r} at {self.where()}')
                w = m.group(0)
                self.i += len(w)
                v = {'true': True, 'false': False, 'nil': None}.get(w, {'__ref__': w})
        if top:
            return v
        j = self.i
        nxt = self.peek()
        if nxt and nxt not in stop:        # an expression such as  a .. b,  x * 2,  f(y)
            return self.rest_of_expression(start)
        self.i = j     # leave comments after the value for the caller (same-line notes)
        return v

    def string(self):
        q = self.s[self.i]
        self.i += 1
        out = []
        while True:
            if self.i >= len(self.s):
                raise LuaError('unfinished string')
            c = self.s[self.i]
            if c == '\\':
                n = self.s[self.i + 1]
                out.append({'n': '\n', 't': '\t', '"': '"', "'": "'", '\\': '\\'}.get(n, n))
                self.i += 2
            elif c == q:
                self.i += 1
                return ''.join(out)
            else:
                out.append(c)
                self.i += 1

    def _same_line_note(self):
        j = self.i
        while j < len(self.s) and self.s[j] in ' \t':
            j += 1
        if self.s.startswith('--', j) and not re.match(r'--\[=*\[', self.s[j:]):
            end = self.s.find('\n', j)
            end = len(self.s) if end < 0 else end
            self.i = end
            return self.s[j + 2:end].strip()
        return ''

    def table(self, path=()):
        self.expect('{')
        self.pending = []
        d, pos = {}, 1
        while True:
            c = self.peek()
            if c == '}':
                self.i += 1
                break
            note = self.take_comment()
            if c == '[' and not re.match(r'\[=*\[', self.s[self.i:]):
                self.i += 1
                k = self.value(stop=']')
                if isinstance(k, dict):     # [some.name] = ...: keep the name as the key
                    k = '[' + str(k.get('__ref__') or k.get('__expr__') or '?') + ']'
                self.expect(']')
                self.expect('=')
            else:
                m = re.match(r'([A-Za-z_]\w*)\s*=(?!=)', self.s[self.i:])
                if m:
                    self.i += len(m.group(0))
                    k = m.group(1)
                else:
                    k = pos
                    pos += 1
            v = self.value(path + (k,))
            d[k] = v
            after = self._same_line_note()
            c = self.peek()
            if c in ',;':
                self.i += 1
                after = (after + ' ' + self._same_line_note()).strip()
            note = (note + ' ' + after).strip()
            if self.comments is not None and note:
                self.comments[path + (k,)] = note
            if c not in ',;' and self.peek() != '}':
                raise LuaError(f'expected , or }} at {self.where()}')
        if d and all(isinstance(k, int) for k in d) and sorted(d) == list(range(1, len(d) + 1)):
            return [d[k] for k in range(1, len(d) + 1)]
        return d if d else []


def parse(src, i=0, comments=None):
    """The table literal starting at src[i] (the '{')."""
    p = _P(src, i, comments)
    return p.value(top=True), p.i


def find_table(src, path, comments=None):
    """The table literal at 'a.b.c' in the script: assigned as `[local] a.b.c = {`, or nested as `b = {` inside `a = {`."""
    parts = path.split('.')
    m = re.search(r'(?m)^\s*(?:local\s+)?' + re.escape(path) + r'\s*=\s*\{', src)
    if m:
        return parse(src, m.end() - 1, comments)[0]
    m = re.search(r'(?m)^\s*(?:local\s+)?' + re.escape(parts[0]) + r'\s*=\s*\{', src)
    if not m:
        raise LuaError(f'{parts[0]} not found')
    p = _P(src, m.end() - 1, comments)
    for key in parts[1:]:
        p.expect('{')
        while True:
            c = p.peek()
            if c == '}':
                raise LuaError(f'{key} not found in {path}')
            km = re.match(r'([A-Za-z_]\w*)\s*=(?!=)', src[p.i:])
            if km:
                p.i += len(km.group(0))
                if km.group(1) == key:
                    break
                p.value()
            elif c == '[':
                p.i += 1
                p.value()
                p.expect(']')
                p.expect('=')
                p.value()
            else:
                p.value()
            if p.peek() in ',;':
                p.i += 1
        p.pending = []
    return p.value(top=True)
