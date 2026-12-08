"""Automatic bone matching for any humanoid rig (Unreal, Character Creator / ActorCore, VRoid, HumanIK, 3ds Max
Biped, Rigify, CMU / BVH mocap, or bones with meaningless names).

Written by a separate AI (roadmap item D7, "Other animation sources").

The add-on's built-in map speaks Mixamo bone names. This module finds which bone of another rig plays each Mixamo
part ("slot": Hips, LeftArm, LeftHandIndex2 ...) and rewrites the built-in profile onto the rig's own bone names, so
Auto-Align, Move Mesh Skin, Retarget and Batch Retarget work unchanged. Mixamo rigs keep the built-in map untouched.

Two passes:
1. shape: feet, head, hips, chest, spine, arms, legs, hands and fingers are found from the hierarchy and rest
   positions alone (after dropping control / IK / helper bones and re-hanging loose bones of deform-only exports);
2. names: tokens read through a table of known naming families (thigh/upleg, calf/shin, clavicle/shoulder ...).
A slot both agree on is certain; a name that fits its place wins; when a name contradicts the shape, the shape wins
and the user is asked, in plain words, to check (see `MatchResult.ask_user` / `MatchResult.doubts`).

The geometry part needs no bpy: `match_rig()` takes plain bone dicts {name, parent, head, tail, deform} in world space
(z up). `match_armature()` reads a Blender armature object and caches the result.
"""
from __future__ import annotations

import copy
import hashlib
import math
import re
from dataclasses import dataclass, field

# ---------------------------------------------------------------- small vector helpers (no bpy needed)


def _sub(a, b): return (a[0] - b[0], a[1] - b[1], a[2] - b[2])
def _add(a, b): return (a[0] + b[0], a[1] + b[1], a[2] + b[2])
def _mul(a, k): return (a[0] * k, a[1] * k, a[2] * k)
def _dot(a, b): return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]
def _cross(a, b): return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])
def _norm(a): return math.sqrt(_dot(a, a))


def _unit(a):
    n = _norm(a)
    return (0.0, 0.0, 0.0) if n < 1e-12 else _mul(a, 1.0 / n)


# ---------------------------------------------------------------- slots (Mixamo part names without the prefix)
SIDE_SLOTS = ["Shoulder", "Arm", "ForeArm", "Hand", "UpLeg", "Leg", "Foot", "ToeBase"]
FINGERS = ["Thumb", "Index", "Middle", "Ring", "Pinky"]
CENTRE_SLOTS = ["Hips", "Spine", "Spine1", "Spine2", "Neck", "Head"]
CORE = CENTRE_SLOTS + [f"{s}{p}" for s in ("Left", "Right") for p in SIDE_SLOTS if p != "ToeBase"]
ALL_SLOTS = CORE + [f"{s}ToeBase" for s in ("Left", "Right")] + [
    f"{s}Hand{f}{i}" for s in ("Left", "Right") for f in FINGERS for i in (1, 2, 3)]
OPTIONAL_CORE = {"Spine1", "Neck", "LeftShoulder", "RightShoulder"}  # may be missing; the game bone follows its parent
ASK_BELOW = 0.75   # overall confidence under this asks the user to check

_PLAIN = {"Hips": "hips", "Spine": "lower back", "Spine1": "middle of the back", "Spine2": "chest", "Neck": "neck",
          "Head": "head", "Shoulder": "collarbone", "Arm": "upper arm", "ForeArm": "forearm", "Hand": "hand",
          "UpLeg": "thigh", "Leg": "shin", "Foot": "foot", "ToeBase": "toes"}


def plain_slot(slot: str) -> str:
    """'LeftForeArm' -> 'left forearm', 'RightHandIndex2' -> 'right index finger (joint 2)'."""
    side = ""
    for s in ("Left", "Right"):
        if slot.startswith(s):
            side, slot = s.lower() + " ", slot[len(s):]
    m = re.match(r"Hand(Thumb|Index|Middle|Ring|Pinky)(\d)$", slot)
    if m:
        f = {"Thumb": "thumb", "Index": "index finger", "Middle": "middle finger", "Ring": "ring finger",
             "Pinky": "little finger"}[m.group(1)]
        return f"{side}{f} (joint {m.group(2)})"
    return side + _PLAIN.get(slot, slot)


# ---------------------------------------------------------------- name reading
AUX_TOKENS = {"twist", "roll", "share", "ik", "pole", "target", "ctrl", "control", "mch", "org", "helper", "nub",
              "end", "tip", "adj", "sec", "bust", "breast", "hair", "skirt", "eye", "eyes", "jaw", "facial", "face",
              "tongue", "teeth", "footsteps", "reference", "prop", "weapon", "attach", "socket", "corrective", "bend",
              "metacarpal", "palm", "fingerbase", "hipjoint", "heel", "ribs", "ribstwist", "gun", "slot",
              "twist01", "twist02", "lid", "brow", "lip", "cheek", "nose", "chin", "ear", "temple", "forehead", "dummy",
              "null", "goal", "pv", "fk", "mid"}
_NOT_BODY = {"ik", "pole", "target", "ctrl", "footsteps", "reference", "gun"}   # never part of the body tree
PART_WORDS = {
    "hips": "Hips", "hip": "Hips", "pelvis": "Hips", "cog": "Hips", "com": "Hips",
    "spine": "SPINE", "waist": "SPINE", "chest": "SPINE", "upperchest": "SPINE", "lowerback": "SPINE", "back": "SPINE",
    "torso": "SPINE", "abdomen": "SPINE", "abdomen2": "SPINE", "ribcage": "SPINE", "belly": "SPINE",
    "neck": "NECK", "necktwist": "NECK",
    "head": "Head", "skull": "Head",
    "shoulder": "Shoulder", "clavicle": "Shoulder", "clav": "Shoulder", "collar": "Shoulder", "collarbone": "Shoulder",
    "arm": "Arm", "upperarm": "Arm", "uparm": "Arm", "bicep": "Arm", "humerus": "Arm",
    "forearm": "ForeArm", "lowerarm": "ForeArm", "loarm": "ForeArm", "elbow": "ForeArm", "ulna": "ForeArm",
    "hand": "Hand", "wrist": "Hand",
    "upleg": "UpLeg", "thigh": "UpLeg", "upperleg": "UpLeg", "femur": "UpLeg",
    "leg": "Leg", "calf": "Leg", "shin": "Leg", "lowerleg": "Leg", "loleg": "Leg", "knee": "Leg", "tibia": "Leg",
    "foot": "Foot", "ankle": "Foot",
    "toe": "ToeBase", "toes": "ToeBase", "toebase": "ToeBase", "ball": "ToeBase",
    "thumb": "Thumb", "index": "Index", "pointer": "Index", "middle": "Middle", "mid": "Middle",
    "ring": "Ring", "pinky": "Pinky", "pinkie": "Pinky", "little": "Pinky",
}
LEFT, RIGHT = {"l", "left", "lf", "lft"}, {"r", "right", "rt", "rgt"}
_CAMEL = re.compile(r"[A-Z]+(?=[A-Z][a-z])|[A-Z]?[a-z]+|[A-Z]+|\d+")


def tokens(name: str) -> list[str]:
    """'mixamorig:LeftForeArm' -> ['left', 'fore', 'arm']; 'CC_Base_L_Calf' -> ['cc', 'base', 'l', 'calf']."""
    name = name.split(":")[-1].split("|")[-1]
    out = []
    for chunk in re.split(r"[\s_.\-]+", name):
        out += [t.lower() for t in _CAMEL.findall(chunk)]
    return out


def common_prefix_tokens(names: list[str]) -> set:
    """Leading tokens shared by most bones (mixamorig, cc/base, j/bip, character1, bip01, def ...)."""
    first: dict = {}
    for n in names:
        t = tokens(n)
        for k in range(1, min(3, len(t))):
            first[tuple(t[:k])] = first.get(tuple(t[:k]), 0) + 1
    return {pre for pre, c in first.items()
            if c >= 0.5 * len(names) and not any(w in PART_WORDS or w in LEFT | RIGHT for w in pre)}


@dataclass
class NameInfo:
    part: str | None = None      # Hips, SPINE, NECK, Head, Arm ..., Thumb ...
    side: str | None = None      # Left / Right / None
    number: int | None = None    # trailing segment number
    aux: bool = False            # twist / roll / IK / end / face ... bone


def read_name(name: str, strip: set) -> NameInfo:
    t = tokens(name)
    for pre in sorted(strip, key=len, reverse=True):
        if tuple(t[:len(pre)]) == pre:
            t = t[len(pre):]
            break
    info = NameInfo()
    rest = []
    for w in t:
        if w in LEFT and info.side is None:
            info.side = "Left"
        elif w in RIGHT and info.side is None:
            info.side = "Right"
        else:
            rest.append(w)
    nums = [w for w in rest if w.isdigit()]
    words = [w for w in rest if not w.isdigit()]
    joined = "".join(words)
    if (joined not in PART_WORDS and (any(w in AUX_TOKENS and w != "mid" for w in words) or joined in AUX_TOKENS)) \
            or re.search(r"[._][LRlr]\.\d{3}$", name):
        info.aux = True        # twist/roll/IK/helper/end bones, Rigify's second segments (upper_arm.L.001)
    if "finger" in words and nums:   # 3ds Max Biped: Finger0 = thumb ... Finger4 = little; Finger01 = thumb joint 2
        d = nums[0]
        info.part = FINGERS[int(d[0])] if d[0] in "01234" else None
        info.number = (int(d[1:]) + 1) if len(d) > 1 else 1
        info.aux = info.aux or "nub" in words
        return info
    # 'fore'+'arm' -> forearm, 'up'+'leg' -> upleg, 'upper'+'arm' -> upperarm, 'f'+'index' -> index
    for cand in (joined, "".join(w for w in words if w not in ("f", "base", "c", "joint")), words[-1] if words else ""):
        if cand in PART_WORDS:
            info.part = PART_WORDS[cand]
            break
    else:
        info.part = next((PART_WORDS[w] for w in words if w in PART_WORDS), None)
    if "toe" in joined and "base" in words:
        info.part = "ToeBase"
    if nums:
        info.number = int(nums[-1])
    return info


# ---------------------------------------------------------------- the rig as a tree
class Rig:
    """The body tree used for matching: control / IK / helper bones dropped, loose roots hung back on the body."""

    def __init__(self, bones):
        names = [b["name"] for b in bones]
        # Rigify control rigs: keep the deform bones only (a deform-only export gives the same tree)
        if any(n.startswith("DEF-") for n in names) and any(n.startswith(("ORG-", "MCH-")) for n in names):
            keep = {b["name"] for b in bones if b["name"].startswith("DEF-")}
        elif any(not b.get("deform", True) for b in bones) and sum(b.get("deform", True) for b in bones) > 15:
            keep = {b["name"] for b in bones if b.get("deform", True)}
        else:
            keep = set(names)
        strip = common_prefix_tokens(names)
        self.info = {n: read_name(n, strip) for n in names}
        keep = {n for n in keep if not (self.info[n].aux and set(tokens(n)) & _NOT_BODY)}
        by = {b["name"]: b for b in bones}
        self.b = {}
        for n in names:
            if n not in keep:
                continue
            p = by[n]["parent"]
            while p is not None and p not in keep:
                p = by[p]["parent"]
            self.b[n] = dict(name=n, parent=p, head=tuple(by[n]["head"]), tail=tuple(by[n]["tail"]), kids=[])
        for n, b in self.b.items():
            if b["parent"]:
                self.b[b["parent"]]["kids"].append(n)
        zs = [b["head"][2] for b in self.b.values()] + [b["tail"][2] for b in self.b.values()]
        self.floor, self.H = (min(zs), max(zs) - min(zs)) if zs else (0.0, 1.0)
        self.H = self.H or 1.0
        self.repaired = self._repair_forest()

    def _repair_forest(self) -> int:
        """Deform-only exports (Rigify, some game rips) can leave limbs as separate roots. Hang each loose root on
        the bone of the main tree it starts at (a bone's end first, then a bone's start), nearest first."""
        roots = [n for n, b in self.b.items() if b["parent"] is None]
        if len(roots) < 2:
            return 0
        size = {r: len(self.subtree(r)) for r in roots}
        chains = [r for r in roots if size[r] >= 5] or roots
        main = max(chains, key=lambda r: max(self.b[n]["head"][2] for n in self.subtree(r)))   # spine up to the head
        fixed = 0
        # 1) a loose root that starts where another bone ends joins that bone (upper arm on the shoulder's end)
        for r in sorted((r for r in roots if r != main), key=lambda r: self._nearest_tail(r)[0]):
            d, t = self._nearest_tail(r)
            if t is not None and d < 0.01 * self.H:
                self._hang(r, t)
                fixed += 1
        # 2) the rest on the nearest bone of the body, biggest first (limbs before face bones)
        roots = [n for n, b in self.b.items() if b["parent"] is None]
        size = {r: len(self.subtree(r)) for r in roots}
        attached = set(self.subtree(main))
        loose = sorted((r for r in roots if r != main), key=lambda r: -size[r])
        progress = True
        while loose and progress:
            progress = False
            for r in list(loose):
                h = self.b[r]["head"]
                best = min(((min(_norm(_sub(h, self.b[t]["tail"])), _norm(_sub(h, self.b[t]["head"])) + 0.02 * self.H), t)
                            for t in attached), default=None)
                if best is None or best[0] > 0.2 * self.H:
                    continue
                self._hang(r, best[1])
                attached |= set(self.subtree(r))
                loose.remove(r)
                fixed += 1
                progress = True
        return fixed

    def _hang(self, r, t):
        self.b[r]["parent"] = t
        self.b[t]["kids"].append(r)

    def _nearest_tail(self, r):
        own = set(self.subtree(r))
        h = self.b[r]["head"]
        return min(((_norm(_sub(h, b["tail"])), n) for n, b in self.b.items() if n not in own), default=(1e9, None))

    def head(self, n): return self.b[n]["head"]
    def kids(self, n): return self.b[n]["kids"]
    def parent(self, n): return self.b[n]["parent"]

    def ancestors(self, n):
        out = []
        p = self.parent(n)
        while p is not None:
            out.append(p)
            p = self.parent(p)
        return out

    def path(self, top, bottom):
        """Bones from just below `top` down to `bottom` (inclusive), or None if bottom isn't below top."""
        out = [bottom]
        p = self.parent(bottom)
        while p is not None and p != top:
            out.append(p)
            p = self.parent(p)
        return list(reversed(out)) if p == top else None

    def leaves(self, under=None):
        nodes = self.subtree(under) if under else list(self.b)
        return [n for n in nodes if not self.kids(n)]

    def subtree(self, n):
        out, st = [], [n]
        while st:
            c = st.pop()
            out.append(c)
            st.extend(self.kids(c))
        return out

    def lca(self, names):
        chains = [[n] + self.ancestors(n) for n in names]
        common = set(chains[0]).intersection(*map(set, chains[1:]))
        return next((n for n in chains[0] if n in common), None)

    def branches(self, n):
        """Children that start at this bone's far end (fingers off a hand), not part-way along it (twist bones)."""
        ks = self.kids(n)
        if not ks:
            return []
        d = {k: _norm(_sub(self.head(k), self.head(n))) for k in ks}
        far = max(d.values())
        return [k for k in ks if d[k] >= 0.6 * far and far > 1e-6]

    def zrel(self, n):
        return (self.head(n)[2] - self.floor) / self.H


@dataclass
class MatchResult:
    slots: dict = field(default_factory=dict)       # slot -> source bone
    confidence: dict = field(default_factory=dict)  # slot -> 0..1
    notes: list = field(default_factory=list)       # technical notes (kept in the profile for experts)
    doubts: list = field(default_factory=list)      # plain-language sentences shown when the user is asked
    ask_user: bool = False
    overall: float = 1.0
    facing: tuple = (0.0, -1.0, 0.0)
    up: str = "+Z"                                  # which axis of the rig is up ("+Z" = standing)
    shape_ok: bool = False
    repaired: int = 0
    by_names: int = 0                               # core slots whose bone the names chose
    by_user: bool = False                           # the user's own choice (Swap / the list) replaced the matcher's
    confirmed: bool = False                         # the user pressed Looks right
    # filled by the shape pass
    left: tuple = (1.0, 0.0, 0.0)
    side_of: object = None
    hips: str | None = None


# ---------------------------------------------------------------- pass 1: shape
def _split_limb(rig, chain, ratio):
    """chain = bones from the body down to the end joint's bone. Choose upper and lower bones so that the two
    segments are in the given length ratio, preferring a bend at the middle joint. Returns (i, j, cost)."""
    best = None
    for i in range(len(chain) - 2):
        for j in range(i + 1, len(chain) - 1):
            S, E, W = rig.head(chain[i]), rig.head(chain[j]), rig.head(chain[-1])
            a, b = _norm(_sub(E, S)), _norm(_sub(W, E))
            if a < 1e-6 or b < 1e-6:
                continue
            cost = abs(math.log((a / b) / ratio))
            cost -= 0.3 * (1 - abs(_dot(_unit(_sub(E, S)), _unit(_sub(W, E)))))   # a bend at the joint
            cost += 0.02 * (j - i - 1)          # prefer no skipped bones between them (skips = twist bones)
            if best is None or cost < best[2]:
                best = (i, j, cost)
    return best


def _shape_pass(rig: Rig, res: MatchResult):
    st, sure = {}, {}
    leaves = rig.leaves()
    low = sorted(leaves, key=lambda n: rig.head(n)[2])
    cand = [n for n in low if rig.zrel(n) < 0.15]
    # lateral axis: the horizontal principal direction of all joints (hands and feet spread along it)
    xs = [rig.head(n) for n in rig.b]
    cx, cy = sum(p[0] for p in xs) / len(xs), sum(p[1] for p in xs) / len(xs)
    sxx = sum((p[0] - cx) ** 2 for p in xs)
    syy = sum((p[1] - cy) ** 2 for p in xs)
    sxy = sum((p[0] - cx) * (p[1] - cy) for p in xs)
    ang = 0.5 * math.atan2(2 * sxy, sxx - syy)
    lat = (math.cos(ang), math.sin(ang), 0.0)
    # feet: the lowest leaves on two sides
    feet = None
    for a in cand:
        for b in cand:
            if a < b and abs(_dot(_sub(rig.head(a), rig.head(b)), lat)) > 0.05 * rig.H:
                feet = (a, b)
                break
        if feet:
            break
    if feet is None:
        res.notes.append("could not find two feet")
        return st, sure
    top = max(leaves, key=lambda n: rig.head(n)[2])
    hips = rig.lca([feet[0], feet[1], top])
    if hips is None:
        res.notes.append("the feet and the head are not in one skeleton")
        return st, sure
    # forward = toes ahead of ankles; left = up x forward
    fwd = (0.0, 0.0, 0.0)
    for f in feet:
        p = rig.path(hips, f) or [f]
        lowpart = [n for n in p if rig.zrel(n) < 0.12]
        if lowpart:
            ank = rig.head(lowpart[0])
            tip = max((rig.head(x) for x in rig.subtree(lowpart[0])), key=lambda q: math.hypot(q[0] - ank[0], q[1] - ank[1]))
            d = _sub(tip, ank)
            fwd = _add(fwd, (d[0], d[1], 0.0))
    fwd = _unit(fwd) if _norm(fwd) > 1e-6 else (0.0, -1.0, 0.0)
    left = _cross((0.0, 0.0, 1.0), fwd)
    res.facing, res.left, res.hips = fwd, left, hips

    def side(n):
        return "Left" if _dot(_sub(rig.head(n), rig.head(hips)), left) > 0 else "Right"
    res.side_of = side

    # hands: the two leaves farthest out sideways, among bones above the hips
    up = [n for n in leaves if rig.zrel(n) > 0.4 and n != top]
    hand_leaves = {}
    for s_ in ("Left", "Right"):
        sgn = 1 if s_ == "Left" else -1
        c = max(up, key=lambda n: sgn * _dot(_sub(rig.head(n), rig.head(hips)), left), default=None)
        if c is not None and side(c) == s_:
            hand_leaves[s_] = c
    if len(hand_leaves) < 2:
        res.notes.append("could not find two hands")
        return st, sure
    chest = rig.lca(list(hand_leaves.values()))
    st["Hips"] = hips
    spine = rig.path(hips, chest) or []
    st["Spine2"] = chest
    if len(spine) >= 3:
        st["Spine"], st["Spine1"] = spine[0], spine[len(spine) // 2] if len(spine) > 3 else spine[1]
    elif len(spine) == 2:
        st["Spine"] = spine[0]
    neckhead = rig.path(chest, top) or []
    if neckhead:
        # the skull starts clearly above the shoulder joints (> 7.5% of height); the neck sits between
        branchy = [n for n in neckhead[1:] if len(rig.kids(n)) >= 3]   # face / eyes / jaw hang off the head
        others = [n for n in rig.kids(chest) if n not in neckhead]
        sh = (sum(rig.head(n)[2] for n in others) / len(others)) if others else \
            max(rig.head(n)[2] for n in rig.kids(chest))
        h = branchy[0] if branchy else \
            next((n for n in neckhead[1:] if rig.head(n)[2] > sh + 0.075 * rig.H), neckhead[min(1, len(neckhead) - 1)])
        st["Head"] = h
        sure["Head"] = len(neckhead) <= 3
        if neckhead.index(h) >= 1:
            st["Neck"] = neckhead[0]
    for s_, leaf in hand_leaves.items():
        arm = rig.path(chest, leaf)
        # hand: first bone on the path with 2+ branches (fingers); else the bone about 45% from chest to leaf
        hand = next((n for n in arm[2:] if len(rig.branches(n)) >= 2), None)
        if hand is None:
            hand = arm[-1] if len(arm) <= 4 else arm[3]
        k = arm.index(hand)
        best = _split_limb(rig, arm[:k + 1], 1.0)
        if best:
            i, j, cost = best
            st[s_ + "Arm"], st[s_ + "ForeArm"] = arm[i], arm[j]
            if i >= 1:
                st[s_ + "Shoulder"] = arm[0]
            sure[s_ + "Arm"] = sure[s_ + "ForeArm"] = cost < 0.25
        st[s_ + "Hand"] = hand
        _fingers(rig, hand, s_, st)
    for f in feet:
        s_ = side(f)
        leg = rig.path(hips, f)
        foot = next((n for n in leg if rig.zrel(n) < 0.12), leg[-1])
        k = leg.index(foot)
        # thighs start off the centre line (Biped hangs them on the spine; pelvis bones sit between)
        off = [n for n in leg[:k + 1] if abs(_dot(_sub(rig.head(n), rig.head(hips)), left)) > 0.025 * rig.H or n == foot]
        best = _split_limb(rig, off, 1.05)
        leg = off + leg[k + 1:]
        k = leg.index(foot)
        if best:
            i, j, cost = best
            st[s_ + "UpLeg"], st[s_ + "Leg"] = leg[i], leg[j]
            sure[s_ + "UpLeg"] = sure[s_ + "Leg"] = cost < 0.25
        st[s_ + "Foot"] = foot
        if k + 1 < len(leg) and (rig.kids(leg[k + 1]) or rig.kids(foot) == [leg[k + 1]]):
            st[s_ + "ToeBase"] = leg[k + 1]
    return st, sure


def _fingers(rig, hand, s_, st):
    """Finger chains below the hand: from each leaf, the bones after the last branch point. Thumb = chain that
    starts nearest the wrist; the rest ordered by distance from the thumb (index nearest, little farthest)."""
    chains = {}
    for leaf in rig.leaves(hand):
        p = rig.path(hand, leaf)
        start = 0
        for i, n in enumerate(p[:-1]):
            if len(rig.kids(n)) >= 2:
                start = i + 1
        ch = p[start:]
        if len(ch) >= 4 and _norm(_sub(rig.head(ch[0]), rig.head(hand))) < 0.25 * _norm(_sub(rig.head(ch[1]), rig.head(hand))):
            ch = ch[1:]              # a palm / metacarpal bone starting at the wrist
        if ch:
            chains[ch[0]] = ch
    chains = list(chains.values())
    if not chains:
        return
    W = rig.head(hand)
    thumb = min(chains, key=lambda c: _norm(_sub(rig.head(c[0]), W)))
    others = sorted((c for c in chains if c is not thumb), key=lambda c: _norm(_sub(rig.head(c[0]), rig.head(thumb[0]))))
    names = ["Thumb"] + ["Index", "Middle", "Ring", "Pinky"][:len(others)]
    for nm, ch in zip(names, [thumb] + others):
        segs = [n for n in ch if rig.kids(n) or len(ch) <= 3]   # a 4th leaf bone is a tip / end bone
        for i, n in enumerate(segs[:3]):
            st[f"{s_}Hand{nm}{i + 1}"] = n


# ---------------------------------------------------------------- pass 2: names
def _name_pass(rig: Rig):
    nm = {}
    groups: dict = {}
    for n in rig.b:
        info = rig.info[n]
        if info.aux or info.part is None:
            continue
        groups.setdefault((info.part, info.side), []).append(n)
    depth = {n: len(rig.ancestors(n)) for n in rig.b}
    for (part, sd), ns in groups.items():
        ns.sort(key=lambda n: (depth[n], rig.info[n].number or 0))
        if part in FINGERS and sd:
            for i, n in enumerate(ns[:3]):
                nm[f"{sd}Hand{part}{i + 1}"] = n
        elif part == "SPINE":
            nm["_spine"] = ns
        elif part == "NECK":
            nm["Neck"] = ns[0]
        elif part in ("Hips", "Head") and sd is None:
            nm[part] = ns  # resolved against the shape
        elif part in SIDE_SLOTS and sd:
            nm[sd + part] = ns[0]
    # Rigify family: spine = hips, spine.001-.003 torso, spine.004/.005 neck, spine.006 head
    rig_sp = {}
    for n in rig.b:
        m = re.search(r"(?:^|[-_:])spine(?:\.(\d{3}))?$", n)
        if m:
            rig_sp[int(m.group(1) or 0)] = n
    if 6 in rig_sp and 4 in rig_sp:
        nm["Neck"], nm["Head"] = rig_sp[4], [rig_sp[6]]
        nm["Hips"] = [rig_sp[0]] if 0 in rig_sp else nm.get("Hips", [])
    return nm


def _fits(rig, slot, n, st, side):
    """Is the bone `n`, named for `slot`, in a sensible place for that slot?"""
    if side is None:
        return True
    if slot.startswith(("Left", "Right")):
        sd = "Left" if slot.startswith("Left") else "Right"
        if side(n) != sd:
            return False
        if "Hand" in slot and slot not in ("LeftHand", "RightHand"):
            hand = st.get(sd + "Hand")
            return hand is None or hand in rig.ancestors(n)
        limb = "Arm" if any(k in slot for k in ("Shoulder", "Arm", "Hand")) else "Leg"
        end = st.get(sd + ("Hand" if limb == "Arm" else "Foot"))
        if end and slot not in (sd + "Hand", sd + "Foot", sd + "ToeBase", sd + "Shoulder"):
            return n in rig.ancestors(end)
        return True
    if slot in ("Spine", "Spine1", "Spine2", "Neck"):
        head = st.get("Head")
        return head is None or n in rig.ancestors(head)
    return True


# ---------------------------------------------------------------- combine
# How to stand a rig up whose up axis is not +Z (point -> point with that axis turned to +Z)
UPS = {"+Z": lambda p: p, "+Y": lambda p: (p[0], -p[2], p[1]), "-Y": lambda p: (p[0], p[2], -p[1]),
       "+X": lambda p: (-p[2], p[1], p[0]), "-X": lambda p: (p[2], p[1], -p[0]), "-Z": lambda p: (p[0], -p[1], -p[2])}


def stand_up_matrix(up: str):
    """3x3 rows (nested tuples) of the rotation that turns the rig's `up` axis onto +Z."""
    f = UPS[up]
    cols = [f(e) for e in ((1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0))]
    return tuple(tuple(cols[c][r] for c in range(3)) for r in range(3))


def match_rig(bones) -> MatchResult:
    """Match a rig given as bone dicts. Tried standing on Z first; if it doesn't read as a person, lying on each
    other axis."""
    first = None
    for up, f in UPS.items():
        res = _match([dict(b, head=f(b["head"]), tail=f(b["tail"])) for b in bones])
        res.up = up
        if first is None:
            first = res
        if res.shape_ok:
            if up != "+Z":
                res.notes.append(f"the rig was lying down (its up is {up}); Auto-Align stands it up")
            return res
    return first


def _match(bones) -> MatchResult:
    rig = Rig(bones)
    res = MatchResult(repaired=rig.repaired)
    if rig.repaired:
        res.notes.append(f"{rig.repaired} loose bones were hung back on the body by position (deform-only export)")
    if not rig.b:
        res.notes.append("no bones")
        return res
    st, sure = _shape_pass(rig, res)
    res.shape_ok = bool(st.get("Hips")) and bool(st.get("Spine2")) \
        and rig.head(st["Spine2"])[2] > rig.head(st["Hips"])[2] \
        and all(st.get(s + p) for s in ("Left", "Right") for p in ("Hand", "Foot"))
    nm = _name_pass(rig)
    hips_s = st.get("Hips")
    # Hips: a bone named hips/pelvis that is the shape's hips or one of its near ancestors wins
    if "Hips" in nm and hips_s:
        ok = [n for n in nm.pop("Hips") if n == hips_s or n in rig.ancestors(hips_s)]
        if ok:
            nm["Hips"] = max(ok, key=lambda n: len(rig.ancestors(n)))
    elif "Hips" in nm:
        nm["Hips"] = nm["Hips"][0] if nm["Hips"] else None
    if "Head" in nm:
        nm["Head"] = nm["Head"][0] if nm["Head"] else None
    hips = nm.get("Hips") or hips_s
    # spine: the bones between hips and the shape's chest, spread first / middle / last
    if "_spine" in nm:
        chest = st.get("Spine2")
        sp = [n for n in nm.pop("_spine") if hips and (chest is None or n == chest or n in rig.ancestors(chest)) and n != hips]
        if chest and hips and rig.path(hips, chest):
            sp = [n for n in rig.path(hips, chest) if n != hips]
        if len(sp) >= 3:
            nm["Spine"], nm["Spine1"], nm["Spine2"] = sp[0], sp[len(sp) // 2] if len(sp) > 3 else sp[1], sp[-1]
        elif len(sp) == 2:
            nm["Spine"], nm["Spine2"] = sp
        elif len(sp) == 1:
            nm["Spine2"] = sp[0]
    side = res.side_of
    for slot in ALL_SLOTS:
        s, n = st.get(slot), nm.get(slot)
        fits = n is not None and _fits(rig, slot, n, st, side)
        if s and n and s == n:
            res.slots[slot], res.confidence[slot] = n, 1.0
        elif n and fits:
            res.slots[slot], res.confidence[slot] = n, 0.9 if s else 0.85
        elif s:
            c = 0.8 if sure.get(slot, True) else 0.6
            if n and not fits:
                c = 0.5
                res.notes.append(f"{slot}: name says '{n}' but its place in the skeleton says '{s}'")
                _doubt_contradiction(res, rig, slot, n, s, side)
            elif c < 0.75 and slot in CORE:
                res.doubts.append(f"It was hard to tell where the {plain_slot(slot)} starts; please check it.")
            res.slots[slot], res.confidence[slot] = s, c
        elif n:
            res.slots[slot], res.confidence[slot] = n, 0.6
    # a bone used twice keeps its better slot
    seen = {}
    for slot, n in sorted(res.slots.items(), key=lambda kv: -res.confidence[kv[0]]):
        if n in seen:
            del res.slots[slot]
            res.confidence.pop(slot)
            res.notes.append(f"{slot}: '{n}' already used for {seen[n]}")
        else:
            seen[n] = slot
    missing = [s for s in CORE if s not in res.slots and s not in OPTIONAL_CORE]
    core_conf = [res.confidence.get(s, 0.0) for s in CORE if s not in OPTIONAL_CORE]
    res.overall = min(core_conf) if core_conf else 0.0
    res.by_names = sum(1 for s in CORE if nm.get(s) is not None and nm.get(s) == res.slots.get(s))
    if res.by_names < len(CORE) // 2:
        res.notes.append("bone names could not be read; matched by the skeleton's shape")
        res.doubts.insert(0, "The bone names don't say which bone is which, so the bones were matched by the "
                             "skeleton's shape.")
    res.ask_user = bool(missing) or res.overall < ASK_BELOW or res.by_names < len(CORE) // 2
    if missing:
        res.notes.append("not found: " + ", ".join(missing))
        res.doubts.append("We couldn't find the character's " + ", ".join(plain_slot(s) for s in missing) + ".")
    return res


def _doubt_contradiction(res, rig, slot, named, shaped, side):
    """One plain sentence for a name that contradicts the skeleton's shape (the shape was used)."""
    if side is not None and slot.startswith(("Left", "Right")):
        want = "Left" if slot.startswith("Left") else "Right"
        if side(named) != want:
            body = plain_slot(slot)[len(want) + 1:]
            if not any(body in d for d in res.doubts):   # one sentence per body part, not per bone
                res.doubts.append(
                    f"The bone names say '{named}' is the {want.lower()} {body}, but it is on the character's "
                    f"{'right' if want == 'Left' else 'left'} side. We used the side it is on.")
            return
    res.doubts.append(f"'{named}' is named like the {plain_slot(slot)}, but '{shaped}' sits where the "
                      f"{plain_slot(slot)} should be. We went by where it sits.")


# ---------------------------------------------------------------- Blender side
def bones_from_armature(arm) -> list[dict]:
    """Rest bones of a Blender armature object in world space."""
    mw = arm.matrix_world
    return [dict(name=b.name, parent=b.parent.name if b.parent else None, head=tuple(mw @ b.head_local),
                 tail=tuple(mw @ b.tail_local), deform=b.use_deform) for b in arm.data.bones]


def fingerprint(arm_or_names) -> str:
    """Identifies a rig by its bone names (the same rig in every clip of a download has the same one)."""
    names = arm_or_names if isinstance(arm_or_names, (list, tuple, set)) else [b.name for b in arm_or_names.data.bones]
    return hashlib.md5("\n".join(sorted(names)).encode("utf-8")).hexdigest()[:16]


_CACHE: dict = {}


def match_armature(arm) -> MatchResult:
    """match_rig() on a Blender armature, cached on its bones' rest positions in the world."""
    bones = bones_from_armature(arm)
    key = tuple((b["name"], b["parent"], tuple(round(x, 5) for x in b["head"]), tuple(round(x, 5) for x in b["tail"]),
                 b["deform"]) for b in bones)
    hit = _CACHE.get(key)
    if hit is None:
        if len(_CACHE) > 32:
            _CACHE.clear()
        hit = _CACHE[key] = match_rig(bones)
    return copy.deepcopy(hit)


def apply_user_slots(res: MatchResult, user: dict, names: set, confirmed: bool) -> MatchResult:
    """The user's own choices (Swap left and right, Show me the list) replace the matcher's."""
    res = copy.deepcopy(res)
    if user:
        res.slots = {k: v for k, v in user.items() if v in names}
        res.confidence = {k: 1.0 for k in res.slots}
        res.by_user = True
    if confirmed:
        res.ask_user = False
        res.overall = 1.0
        res.confirmed = True
    return res


def swap_sides(slots: dict) -> dict:
    out = {}
    for k, v in slots.items():
        if k.startswith("Left"):
            k = "Right" + k[4:]
        elif k.startswith("Right"):
            k = "Left" + k[5:]
        out[k] = v
    return out


def rig_family(names) -> str:
    """A friendly guess at where the rig comes from, for the status line ('' if unknown)."""
    s = set(names)
    low = " ".join(names).lower()
    if any(n.startswith(("DEF-", "ORG-")) for n in s) or "spine.006" in s or "upper_arm.L" in s:
        return "Rigify"
    if "cc_base" in low:
        return "Character Creator"
    if "j_bip" in low:
        return "VRoid"
    if re.search(r"\bbip0*1", low):
        return "3ds Max Biped"
    if "character1_" in low:
        return "HumanIK"
    if {"pelvis", "thigh_l", "clavicle_l"} <= s or {"pelvis", "thigh_l", "upperarm_l"} <= s:
        return "Unreal"
    if "mixamorig" in low:
        return "Mixamo"
    return ""


# ---------------------------------------------------------------- profiles
_MIXAMO_KEY = re.compile(r"^mixamorig\d*[:_]")


class AutoProfile(dict):
    """A profile rewritten onto one rig's bone names. `.base` is the profile it came from, `.match` the
    MatchResult and `.fingerprint` the rig's fingerprint (so another rig in a batch is matched afresh)."""
    base: dict = None
    match: MatchResult = None
    fingerprint: str = ""
    method: str = "auto"


def is_mixamo_keyed(profile: dict) -> bool:
    """The built-in map (and maps saved from it) name the source bones the Mixamo way; a hand-written map for
    another rig does not, and is used as it is."""
    keys = list(profile.get("direct_map", {}))
    return bool(keys) and sum(1 for k in keys if _MIXAMO_KEY.match(k)) >= 0.8 * len(keys)


def make_profile(base_profile: dict, res: MatchResult, source_name: str) -> dict:
    """The Mixamo profile with every 'mixamorig:X' key replaced by this rig's bone for slot X."""
    def conv(key):
        return res.slots.get(_MIXAMO_KEY.sub("", key))
    p = copy.deepcopy(dict(base_profile))
    p["name"] = f"Auto map: {source_name} -> humanoid01"
    p["direct_map"] = {conv(k): v for k, v in base_profile.get("direct_map", {}).items() if conv(k)}
    p["required"] = [conv(k) for k in base_profile.get("required", []) if conv(k)]
    p["merge_weights"] = {conv(k): v for k, v in base_profile.get("merge_weights", {}).items()
                          if conv(k) and conv(k) not in p["direct_map"]}
    p.pop("collapse_weights_into", None)
    p.pop("_bone_match_user", None)
    p["root_motion"] = dict(base_profile.get("root_motion", {}), source_hips=res.slots.get("Hips", "Hips"))
    p["_auto_match"] = {"written_by": "a separate AI's bone matcher (D7)", "confidence": round(res.overall, 2),
                        "asked": res.ask_user, "up": res.up, "notes": list(res.notes),
                        "slots": {k: [v, round(res.confidence.get(k, 1.0), 2)] for k, v in res.slots.items()}}
    return p


def joint_numbers(profile: dict) -> dict:
    """source bone -> finger joint number (1..3) from an auto map's slots (Rigify's 'f_middle.02.L' has no trailing
    number for calibration's shared-joint rule to read)."""
    out = {}
    for slot, (bone, _c) in profile.get("_auto_match", {}).get("slots", {}).items():
        m = re.search(r"Hand(?:Thumb|Index|Middle|Ring|Pinky)(\d)$", slot)
        if m:
            out[bone] = int(m.group(1))
    return out


def _builtin_core(names: list[str], profile: dict) -> dict:
    """slot -> source bone for the built-in map's required bones, found by name (Mixamo names, any prefix)."""
    from .profile_loader import normalize_bone_name
    by_norm = {normalize_bone_name(b): b for b in names}
    out = {}
    for key in profile.get("required", []):
        hit = by_norm.get(normalize_bone_name(key))
        if hit:
            out[_MIXAMO_KEY.sub("", key)] = hit
    return out


def profile_for_source(source_arm, profile: dict, user: dict | None = None) -> dict:
    """The profile to use for this source rig.

    - a map that doesn't use Mixamo names (written for another rig by hand) is used as it is;
    - a real Mixamo rig (mixamorig prefix, every core bone found by name) keeps the built-in map unchanged;
    - a rig whose names look like Mixamo's (CMU/BVH 'Hips', 'Spine', 'LeftArm') keeps it only if the skeleton's
      shape agrees (CMU puts 'Spine' on another bone);
    - anything else gets the built-in map rewritten onto its own bones (an AutoProfile).
    `user` = {"fingerprint", "slots", "confirmed"} from the panel (Looks right / Swap / the list) for this rig;
    the add-on also passes it inside the profile as "_bone_match_user" (so Batch Retarget gets it too).
    """
    if isinstance(profile, AutoProfile):
        if profile.fingerprint == fingerprint(source_arm):
            return profile
        base = profile.base
    else:
        base = profile
    if not is_mixamo_keyed(base):
        return base
    user = user or base.get("_bone_match_user")
    names = [b.name for b in source_arm.data.bones]
    fp = fingerprint(names)
    user = user if user and user.get("fingerprint") == fp else None
    required = [_MIXAMO_KEY.sub("", k) for k in base.get("required", [])]
    by_name = _builtin_core(names, base)
    all_named = all(s in by_name for s in required)
    mixamo_prefixed = sum(1 for n in names if _MIXAMO_KEY.match(n)) >= 0.5 * len(names)
    if all_named and mixamo_prefixed and not (user and user.get("slots")):
        return base
    res = match_armature(source_arm)
    if user:
        res = apply_user_slots(res, user.get("slots") or {}, set(names), bool(user.get("confirmed")))
    elif all_named and (not res.shape_ok or all(res.slots.get(s) in (None, by_name[s]) for s in required)):
        return base
    if not res.shape_ok and not (user and user.get("slots")):
        from .profile_loader import BoneMapError
        raise BoneMapError(
            f"Couldn't recognise the bones of '{source_arm.name}' ({'; '.join(res.notes) or 'not a standing person'}). "
            f"Load a Skeleton Map JSON written for this rig.")
    out = AutoProfile(make_profile(base, res, source_arm.name))
    out.base, out.match, out.fingerprint = base, res, fp
    return out


def describe(source_arm, profile: dict) -> tuple[str, str]:
    """(status line, icon) for the panel: how the bones of this source rig are matched."""
    if isinstance(profile, AutoProfile):
        fam = rig_family([b.name for b in source_arm.data.bones])
        n = len(profile.get("direct_map", {}))
        if profile.match is not None and profile.match.ask_user:
            return f"Matched by shape - please check ({n} bones)", "ERROR"
        if profile.match is not None and (profile.match.by_user or profile.match.confirmed):
            return f"Bones matched, checked by you ({n} bones)", "CHECKMARK"
        what = f"{fam}, {n} bones" if fam else f"{n} bones"
        return f"Bones matched automatically ({what})", "CHECKMARK"
    if is_mixamo_keyed(profile):
        return "Mixamo bone names: built-in map", "CHECKMARK"
    return f"Your own map: {profile.get('name', 'custom')}", "FILE"
