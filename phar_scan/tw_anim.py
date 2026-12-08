"""Minimal reader for Total War .anim files (versions 6-8), ported from TheAssetEditor's AnimationFile.cs.

Written by a separate AI (Claude), not the original author of phar_scan; used by the unit card renderer
(unit_card_render.py, card_render_blender.py) to pose a unit the way it stands in battle. 7 Dec 2026.
"""
import struct


class R:
    def __init__(self, d):
        self.d, self.o = d, 0

    def u32(self):
        v = struct.unpack_from("<I", self.d, self.o)[0]; self.o += 4; return v

    def i32(self):
        v = struct.unpack_from("<i", self.d, self.o)[0]; self.o += 4; return v

    def f32(self):
        v = struct.unpack_from("<f", self.d, self.o)[0]; self.o += 4; return v

    def i16(self):
        v = struct.unpack_from("<h", self.d, self.o)[0]; self.o += 2; return v

    def s8(self, n):
        v = struct.unpack_from(f"<{n}b", self.d, self.o); self.o += n; return v

    def u8(self):
        v = self.d[self.o]; self.o += 1; return v

    def string(self):
        n = self.i16(); s = self.d[self.o:self.o + n].decode(); self.o += n; return s


def _dec(b, scale, centre):
    return centre + b / 127.0 * scale


def read(path_or_bytes):
    """A .anim from a path or its bytes."""
    data = path_or_bytes if isinstance(path_or_bytes, (bytes, bytearray)) else open(path_or_bytes, "rb").read()
    r = R(bytes(data))
    ver, _one, fps = r.u32(), r.u32(), r.f32()
    skel = r.string()
    if ver > 6:
        for _ in range(r.u32()):
            r.string()
    dur = r.f32()
    nb = r.u32()
    bones = []
    for _ in range(nb):
        name = r.string(); parent = r.i32(); bones.append((name, parent))
    parts = []
    if ver == 8:
        r.u32()
        for _ in range(r.u32()):
            tb = [struct.unpack("b", bytes([r.u8()]))[0] for _ in range(nb)]
            rb = [struct.unpack("b", bytes([r.u8()]))[0] for _ in range(nb)]
            nt, nq = r.u32(), r.u32()
            rt = [((r.f32(), r.f32(), r.f32()), (r.f32(), r.f32(), r.f32())) for _ in range(nt)]
            rq = [((r.f32(), r.f32(), r.f32(), r.f32()), (r.f32(), r.f32(), r.f32(), r.f32())) for _ in range(nq)]

            def frame(dynamic):
                T, Q = {}, {}
                for i in range(nb):
                    b = tb[i] if dynamic else -tb[i]
                    if b == 12:
                        T[i] = (r.f32(), r.f32(), r.f32())
                    elif b == 3:
                        s, c = rt[i]; x = r.s8(3); T[i] = tuple(_dec(x[k], s[k], c[k]) for k in range(3))
                for i in range(nb):
                    b = rb[i] if dynamic else -rb[i]
                    if b == 8:
                        q = struct.unpack_from("<4h", r.d, r.o); r.o += 8; Q[i] = tuple(v / 32767.0 for v in q)
                    elif b == 4:
                        s, c = rq[i]; x = r.s8(4); Q[i] = tuple(_dec(x[k], s[k], c[k]) for k in range(4))
                return T, Q

            cs_t, cs_q = r.u32(), r.u32()
            static = frame(False) if (cs_t or cs_q) else ({}, {})
            ft, fq, fc = r.u32(), r.u32(), r.u32()
            dyn = [frame(True) for _ in range(fc)] if (ft or fq) else []
            parts.append((static, dyn))
    elif ver in (4, 5, 6, 7):   # Pharaoh/Troy/WH2 (4 and 5 read like 6, as AssetEditor reads them; added by the coordinator after the unit sweep): per-bone mappings (-1 none, >=10000 static index, else dynamic index)
        tm = [r.i32() for _ in range(nb)]
        qm = [r.i32() for _ in range(nb)]

        def frame(nt, nq, which):
            ts = [(r.f32(), r.f32(), r.f32()) for _ in range(nt)]
            qs = []
            for _ in range(nq):
                q = struct.unpack_from("<4h", r.d, r.o); r.o += 8; qs.append(tuple(v / 32767.0 for v in q))
            T = {i: ts[m - 10000 if which == "s" else m] for i, m in enumerate(tm)
                 if m >= 0 and ((m >= 10000) == (which == "s"))}
            Q = {i: qs[m - 10000 if which == "s" else m] for i, m in enumerate(qm)
                 if m >= 0 and ((m >= 10000) == (which == "s"))}
            return T, Q
        static = ({}, {})
        if ver == 7:
            sp, sr = r.u32(), r.u32()
            if sp or sr:
                static = frame(sp, sr, "s")
        ap, ar, fc = r.i32(), r.i32(), r.i32()
        dyn = [frame(ap, ar, "d") for _ in range(fc)] if (ap or ar) else []
        parts = [(static, dyn)]
    else:
        raise NotImplementedError(f"version {ver}")
    assert r.o == len(r.d), (r.o, len(r.d))
    return dict(version=ver, fps=fps, skeleton=skel, duration=dur, bones=bones, parts=parts)


def frames(anim, bind=None):
    """Yield per-frame {bone_index: (translation, quaternion xyzw)} with static/bind fill-in."""
    static, dyn = anim["parts"][0]
    n = len(anim["bones"])
    for T, Q in (dyn or [({}, {})]):
        out = {}
        for i in range(n):
            t = T.get(i) or static[0].get(i) or (bind[i][0] if bind else (0, 0, 0))
            q = Q.get(i) or static[1].get(i) or (bind[i][1] if bind else (0, 0, 0, 1))
            out[i] = (t, q)
        yield out
