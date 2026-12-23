"""Shared native motion conventions and contact geometry (standard Python only)."""
import re
from math import atan2, degrees, hypot

BODY_TYPES = ("male", "female", "visitor")
BONES = (
    "pelvis", "spine_01", "spine_02", "spine_03", "spine_04", "spine_05",
    "neck_01", "neck_02", "head",
) + tuple(f"{part}_{side}" for side in "lr" for part in ("clavicle", "upperarm", "lowerarm", "hand")) + tuple(
    f"{part}_{side}" for side in "lr" for part in ("thigh", "calf", "foot", "ball")
)
OFFICIAL = frozenset(
    f"{kind}{i}" for kind, count in (("chat", 3), ("greet", 4), ("idle", 5), ("present", 3), ("run", 3), ("walk", 5))
    for i in range(1, count + 1)
)
CATEGORIES = (
    "01_Idles_Standing", "02_Idles_Sitting", "03_Transitions", "04_Locomotion",
    "05_Gestures_Reactions", "06_Conversation", "07_Classroom", "08_Computer_Coding", "09_Props",
)

# Rest heads in metres from the CDN T-pose rigs #17600, #0041 and #0776.
# Left legs are mirrored across X. The Visitor shares the male leg geometry.
# The arm vector is upperarm -> lowerarm, not Blender's displayed bone axis.
MALE_LEG = (
    (0, .025, .498001), (.125, .012826, .584870), (.125, .010340, .299960),
    (.125, .012084, .099979), (.125, -.100000, 0),
)
FEMALE_LEG = (
    (0, 0, .500000), (.112499, 0, .560845), (.112499, -.002089, .321549),
    (.112499, -.000155, .099782), (.112499, -.087502, -.000197),
)
REST_LEG = dict(zip(BODY_TYPES, (MALE_LEG, FEMALE_LEG, MALE_LEG)))
ARM_FORWARD = .017453
# Ankle-to-heel rest proxy: in the T-pose the ankle is about 10 cm above the sole.
HEEL_BACK = .040


def category_key(category):
    return re.sub(r"[^a-z0-9]+", "_", category.lower()).strip("_")


def locomotion_cycle(name, category):
    return category_key(category) == "04_locomotion" and bool(
        {"walk", "run", "jog", "sprint"} & set(category_key(name).split("_"))
    )


def seated_context(name, category):
    return category_key(category) in {"02_idles_sitting", "07_classroom", "08_computer_coding"} or bool(
        {"sit", "sitting", "seated", "chair", "desk", "bench"} & set(category_key(name).split("_"))
    )


def add(a, b):
    return tuple(x + y for x, y in zip(a, b))


def sub(a, b):
    return tuple(x - y for x, y in zip(a, b))


def dot(a, b):
    return sum(x * y for x, y in zip(a, b))


def cross(a, b):
    x, y, z = a
    u, v, w = b
    return (y * w - z * v, z * u - x * w, x * v - y * u)


def rotate(q, v):
    w, *xyz = q
    first = cross(xyz, v)
    second = cross(xyz, first)
    scale = 2 / dot(q, q)
    return tuple(x + scale * (w * y + z) for x, y, z in zip(v, first, second))


def relative(parent, child):
    """conjugate(parent) * child; both deltas use world-oriented rest axes."""
    w, *v = parent
    s, *u = child
    k = cross(v, u)
    return (w * s + dot(v, u), *(w * a - s * b - c for a, b, c in zip(u, v, k)))


def signed_twist(q, axis):
    w, *v = q
    angle = degrees(2 * atan2(dot(v, axis), w))
    return (angle + 180) % 360 - 180


def leg_axis(part, side):
    """UE local X in world-oriented T-pose axes; UE local Y points toward -X on both legs."""
    sign = 1 if side == "l" else -1
    y = {"thigh": .008727, "calf": -.008727, "foot": 0}[part]
    return (0, sign * y, sign / hypot(1, y))


def feet(row, leg):
    """FK heel and ball points, in metres; the ankle joint itself is not on the floor."""
    out = {}
    for side, sign in (("l", 1), ("r", -1)):
        rest = [(sign * x, y, z) for x, y, z in leg]
        names = ["pelvis", *(f"{part}_{side}" for part in ("thigh", "calf", "foot", "ball"))]
        pos = add(rest[0], row["pelvis_offset"])
        for i in range(1, len(rest)):
            pos = add(pos, rotate(row[names[i - 1]], sub(rest[i], rest[i - 1])))
            if i == 3:
                heel = add(pos, rotate(row[names[i]], (0, HEEL_BACK, rest[4][2] - rest[3][2])))
        out[side] = (heel, pos)
    return out


def lowest_foot(points):
    return min(point[2] for pair in points.values() for point in pair)
