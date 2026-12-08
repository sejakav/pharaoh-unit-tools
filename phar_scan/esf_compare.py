"""Compare two ESF files node by node, with string references resolved. Prints the differences."""
import re, struct, sys, collections
from esf_read import Esf, strings

def flat(data):
    e = Esf(data); t = e.tree(); u, a = strings(e); out = []
    for x in t:
        k = x[1]
        if k in ('v0e',):
            v = u.get(struct.unpack_from('<i', data, x[4])[0])
        elif k == 'v0f':
            v = a.get(struct.unpack_from('<i', data, x[4])[0])
        elif k.startswith('v'):
            v = data[x[4]:x[3]]
        elif k.startswith('array'):
            p, sz = x[4]; v = data[p:p + sz]
        else:
            v = x[4] if k == 'block' else None
        out.append((x[0], k, v))
    return out

def compare(a, b, limit=15):
    fa, fb = flat(a), flat(b)
    diffs = collections.Counter(); ex = {}
    if len(fa) != len(fb): print('node counts differ', len(fa), len(fb))
    for x, y in zip(fa, fb):
        if x != y:
            g = re.sub(r'\[\d+\]', '[]', x[0]); diffs[g] += 1
            ex.setdefault(g, (x, y))
    for g, n in diffs.most_common():
        x, y = ex[g]
        print(n, g, '\n   ', str(x[2])[:90], '\n   ', str(y[2])[:90])
    return not diffs and len(fa) == len(fb)

if __name__ == '__main__':
    same = compare(open(sys.argv[1], 'rb').read(), open(sys.argv[2], 'rb').read())
    print('IDENTICAL in content' if same else 'DIFFERENT')
