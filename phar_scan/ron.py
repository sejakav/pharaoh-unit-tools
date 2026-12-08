"""Minimal RON (Rusty Object Notation) parser, enough for RPFM schema files."""
import re
_tok = re.compile(r'\s*(?:(//[^\n]*)|("(?:[^"\\]|\\.)*")|(-?\d+(?:\.\d+)?(?:[eE][-+]?\d+)?)|([A-Za-z_][A-Za-z0-9_]*)|(.))', re.S)
def tokens(s):
    for m in _tok.finditer(s):
        if m.group(1): continue
        if m.group(2) is not None: yield ('str', re.sub(r'\\(["\\])', r'\1', m.group(2)[1:-1]))
        elif m.group(3) is not None: yield ('num', m.group(3))
        elif m.group(4) is not None: yield ('id', m.group(4))
        elif m.group(5) and not m.group(5).isspace(): yield ('p', m.group(5))
class P:
    def __init__(s, text): s.t=list(tokens(text)); s.i=0
    def peek(s): return s.t[s.i] if s.i<len(s.t) else (None,None)
    def nxt(s): v=s.t[s.i]; s.i+=1; return v
    def expect(s,c):
        k,v=s.nxt(); assert (k,v)==('p',c),(k,v,c,s.i)
    def value(s):
        k,v=s.nxt()
        if k=='str': return v
        if k=='num': return float(v) if ('.' in v or 'e' in v.lower()) else int(v)
        if k=='p' and v=='[': return s.seq(']')
        if k=='p' and v=='{': return s.mapping()
        if k=='p' and v=='(': return s.tup()
        if k=='id':
            if v=='true': return True
            if v=='false': return False
            if v=='None': return None
            if s.peek()==('p','('):
                s.nxt(); inner=s.tup()
                if v=='Some': return inner[0] if isinstance(inner,list) and len(inner)==1 else inner
                return {'__variant__':v,'args':inner}
            return v
        raise ValueError((k,v,s.i))
    def seq(s,end):
        out=[]
        while s.peek()!=('p',end):
            out.append(s.value())
            if s.peek()==('p',','): s.nxt()
        s.nxt(); return out
    def mapping(s):
        out={}
        while s.peek()!=('p','}'):
            k=s.value(); s.expect(':'); out[k]=s.value()
            if s.peek()==('p',','): s.nxt()
        s.nxt(); return out
    def tup(s):
        # struct-like (name: val, ...) or positional (a, b)
        if s.peek()[0]=='id' and s.t[s.i+1]==('p',':'):
            out={}
            while s.peek()!=('p',')'):
                k=s.nxt()[1]; s.expect(':'); out[k]=s.value()
                if s.peek()==('p',','): s.nxt()
            s.nxt(); return out
        return s.seq(')')
def load(path): return P(open(path,encoding='utf-8').read()).value()
