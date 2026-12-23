"""Audit native Meebit motion JSON without Blender."""
import argparse
import json
import math
import re
import sys
from dataclasses import asdict, dataclass, field
from pathlib import Path
from statistics import median

if __package__:
    from . import motion_geometry as geo
else:
    import motion_geometry as geo

CATEGORY_KEYS = {geo.category_key(c) for c in geo.CATEGORIES}
FRAME_FIELDS = set(geo.BONES) | {"pelvis_offset"}
TYPES = set(geo.BODY_TYPES)
TWIST_DEG = 50
KNEE_DEG = 20
GROUND_FLOAT_M = .075
GROUND_CLIP_M = .055
SEAT_DRIFT_M = .12
SEAM_DEG = 35
SEAM_M = .07
SEAM_FOOT_M = .07


@dataclass
class Report:
    name: str
    fps: int | None = None
    frames: int | None = None
    errors: list[str] = field(default_factory=list)
    flags: list[str] = field(default_factory=list)

    @property
    def status(self):
        return "FAIL" if self.errors or self.flags else "PASS"


def finite_number(value):
    return type(value) in (int, float) and abs(value) <= sys.float_info.max


def vector(value, length):
    return isinstance(value, list) and len(value) == length and all(finite_number(v) for v in value)


def integrity(clip):
    """Validate the native schema and return a report; official 30 fps motions are supported."""
    if not isinstance(clip, dict):
        return Report("?", errors=["motion must be a JSON object"])
    name = clip.get("name")
    report = Report(name if isinstance(name, str) else "?")
    if not isinstance(name, str) or not re.fullmatch(r"[a-z0-9]+(?:_[a-z0-9]+)*", name):
        report.errors.append("name must be non-empty snake_case")
    for key in ("category", "by"):
        if not isinstance(clip.get(key), str) or not clip[key].strip():
            report.errors.append(f"{key} must be a non-empty string")
    for key in ("loop", "travel"):
        if type(clip.get(key)) is not bool:
            report.errors.append(f"{key} must be a boolean")
    fps = clip.get("fps")
    category = clip.get("category")
    if type(fps) is not int or fps <= 0:
        report.errors.append("fps must be a positive integer")
    else:
        report.fps = fps
        if isinstance(category, str) and geo.category_key(category) in CATEGORY_KEYS and fps != 24:
            report.errors.append(f"Cascadeur category requires 24 fps, got {fps}")
    variants = clip.get("types")
    if not isinstance(variants, dict) or set(variants) != TYPES:
        report.errors.append("types must contain exactly male, female, and visitor")
        return report
    for body in geo.BODY_TYPES:
        data = variants[body]
        if not isinstance(data, dict):
            report.errors.append(f"{body}: variant must be an object")
            continue
        speed = data.get("speed")
        if not finite_number(speed) or speed < 0:
            report.errors.append(f"{body}: speed must be a finite non-negative number")
        rows = data.get("frames")
        if not isinstance(rows, list) or not rows:
            report.errors.append(f"{body}: frame count must be greater than zero")
            continue
        if report.frames is None:
            report.frames = len(rows)
        elif report.frames != len(rows):
            report.errors.append(f"{body}: frame count {len(rows)} does not match {report.frames}")
        for i, row in enumerate(rows):
            if not isinstance(row, dict) or set(row) != FRAME_FIELDS:
                report.errors.append(f"{body} frame {i}: expected 25 named bones and pelvis_offset")
                break
            if not vector(row["pelvis_offset"], 3):
                report.errors.append(f"{body} frame {i}: pelvis_offset must be three finite numbers")
                break
            for name in geo.BONES:
                q = row[name]
                if not vector(q, 4):
                    issue = "must contain four finite numbers"
                elif not math.isclose(math.hypot(*q), 1., abs_tol=.001):
                    issue = "must be a unit quaternion"
                else:
                    continue
                report.errors.append(f"{body} frame {i}: {name} {issue}")
                break
            else:
                continue
            break
    return report


def axis_flags(rows, locomotion):
    knees = {side: 0. for side in "lr"}
    twists = {}
    locked = mirrored = 0
    for row in rows:
        arms = {}
        for side, sign in (("l", 1), ("r", -1)):
            parent = "pelvis"
            for part in ("thigh", "calf", "foot"):
                bone = f"{part}_{side}"
                q = geo.relative(row[parent], row[bone])
                if locomotion:
                    twist = abs(geo.signed_twist(q, geo.leg_axis(part, side)))
                    twists[bone] = max(twists.get(bone, 0.), twist)
                if part == "calf":
                    knee = geo.signed_twist(q, (-1, 0, 0))
                    knees[side] = max(knees[side], knee)
                parent = bone
            arms[side] = geo.rotate(row[f"upperarm_{side}"], (sign, geo.ARM_FORWARD, 0))
        lx, ly, lz = arms["l"]
        rx, ry, rz = arms["r"]
        l_t = lx > .96 and abs(ly) < .25 and abs(lz) < .15
        r_t = rx < -.96 and abs(ry) < .25 and abs(rz) < .15
        locked += (l_t and (r_t or rz < -.35)) or (r_t and lz < -.35)
        mirrored += lz > .35 and rz < -.35 and abs(lz + rz) < .38 and abs(lx + rx) < .38
    for bone, degrees in twists.items():
        if degrees > TWIST_DEG:
            yield f"{bone} UE X twist {degrees:.1f}° (limit {TWIST_DEG}°)"
    for side, degrees in knees.items():
        if degrees > KNEE_DEG:
            yield f"calf_{side} knee hyperextension +{degrees:.1f}° on UE Y (limit {KNEE_DEG}°)"
    if mirrored / len(rows) >= .60:
        yield "mirrored left-arm-up/right-arm-down in at least 60% of frames"
    if locked / len(rows) >= .75:
        yield "upper arm T-pose lock in at least 75% of frames"


def is_seated(row, leg):
    rest = geo.sub(leg[2], leg[1])
    return all(geo.rotate(row[f"thigh_{side}"], rest)[2] > rest[2] * .68 for side in "lr")


def contact_flags(rows, leg, fps, seat_context, seat_height=None):
    floor = [geo.lowest_foot(geo.feet(row, leg)) for row in rows]
    low = min(floor)
    if low < -GROUND_CLIP_M:
        yield f"ground clipping: lowest heel/ball {low:+.3f} m (frame {floor.index(low)})"

    heights = []
    standing_run = longest_float = 0
    standing_lows = []
    for row, z in zip(rows, floor):
        if seat_context and is_seated(row, leg):
            heights.append(leg[0][2] + row["pelvis_offset"][2])
            standing_run = 0
        else:
            standing_lows.append(z)
            standing_run = standing_run + 1 if z > GROUND_FLOAT_M else 0
            longest_float = max(longest_float, standing_run)
    if standing_lows and (min(standing_lows) > GROUND_FLOAT_M or longest_float >= math.ceil(.35 * fps)):
        yield f"ground float: heels and balls above +{GROUND_FLOAT_M:.3f} m for {longest_float} consecutive frames"
    if heights:
        # Without a prop measurement, the reference is the clip's median seated hip elevation.
        baseline = median(heights) if seat_height is None else seat_height
        if min(heights) < -GROUND_CLIP_M:
            yield f"seat clipping: seated pelvis below floor ({min(heights):+.3f} m)"
        drift = max(abs(height - baseline) for height in heights)
        if drift > SEAT_DRIFT_M:
            yield f"seat contact drift: {drift:.3f} m from the {baseline:.3f} m seat reference"


def seam_flags(rows, leg):
    first, last = rows[0], rows[-1]
    angles = {}
    for name in geo.BONES:
        a, b = first[name], last[name]
        cosine = abs(geo.dot(a, b)) / (math.hypot(*a) * math.hypot(*b))
        angles[name] = math.degrees(2 * math.acos(min(1., cosine)))
    name = max(angles, key=angles.get)
    if angles[name] > SEAM_DEG:
        yield f"loop seam: {name} changes {angles[name]:.1f}° (limit {SEAM_DEG}°)"
    offset = math.dist(first["pelvis_offset"], last["pelvis_offset"])
    if offset > SEAM_M:
        yield f"loop seam: pelvis_offset changes {offset:.3f} m (limit {SEAM_M:.3f} m)"
    first_feet, last_feet = (geo.feet(row, leg) for row in (first, last))
    distance, point, side = max(
        (math.dist(a, b), point, side)
        for side in "lr"
        for point, a, b in zip(("heel", "forefoot"), first_feet[side], last_feet[side])
    )
    if distance > SEAM_FOOT_M:
        yield f"loop seam: {side} {point} FK jumps {distance:.3f} m (limit {SEAM_FOOT_M:.3f} m)"


def audit(clip, *, seat_height=None):
    """Return integrity errors and motion flags; seat_height is an optional expected pelvis Z in metres."""
    report = integrity(clip)
    if report.errors:
        return report
    name, category = clip["name"], clip["category"]
    locomotion = geo.category_key(category) in {"04_locomotion", "walk", "run"} or clip["travel"]
    seat = geo.seated_context(name, category)
    for body in geo.BODY_TYPES:
        rows = clip["types"][body]["frames"]
        leg = geo.REST_LEG[body]
        flags = list(axis_flags(rows, locomotion))
        flags.extend(contact_flags(rows, leg, report.fps, seat, seat_height))
        # Both default category looping and explicit --no-loop are recorded in this native field.
        if clip["loop"]:
            flags.extend(seam_flags(rows, leg))
        report.flags.extend(f"{body}: {flag}" for flag in flags)
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("paths", nargs="+", type=Path, help="motion JSON files or directories")
    parser.add_argument("--json-out", type=Path, help="write a machine-readable report")
    parser.add_argument("--strict", action="store_true", help="fail on motion flags as well as integrity errors")
    args = parser.parse_args(argv)
    output = args.json_out.resolve() if args.json_out else None
    reports = {}
    for path in args.paths:
        if path.is_dir():
            entries = sorted(path.rglob("*.json"))
            if output is not None:
                matches = {entry for entry in entries if entry.resolve() == output}
                if matches:
                    try:
                        previous = json.loads(output.read_text())
                    except (OSError, ValueError):
                        previous = None
                    if not isinstance(previous, list) or not previous or not all(
                        isinstance(row, dict) and {"path", "status", "errors", "flags"} <= row.keys()
                        for row in previous
                    ):
                        parser.error(f"--json-out would overwrite an input motion: {output}")
                    entries = [entry for entry in entries if entry not in matches]
        else:
            if output is not None and path.resolve() == output:
                parser.error(f"--json-out would overwrite an input motion: {output}")
            entries = [path]
        if not entries:
            reports[path] = Report(path.name, errors=["no motion JSON files found"])
        for entry in entries:
            if entry in reports:
                continue
            try:
                reports[entry] = audit(json.loads(entry.read_text()))
            except (OSError, ValueError) as exc:
                reports[entry] = Report(entry.name, errors=[str(exc)])
    print(f"{'Clip':<49} {'Frames':>7} {'FPS':>4} {'QA':>5}  Details")
    for path, report in reports.items():
        details = "; ".join(report.errors + report.flags) or "-"
        name = path.stem if report.name == "?" else report.name
        print(f"{name:<49} {report.frames or '-':>7} {report.fps or '-':>4} {report.status:>5}  {details}")
    if args.json_out:
        with args.json_out.open("w") as out:
            json.dump([{"path": str(path), **asdict(report), "status": report.status}
                       for path, report in reports.items()], out, indent=2)
            out.write("\n")
    failed = sum(report.status == "FAIL" for report in reports.values())
    print(f"{len(reports)} clip(s): {len(reports) - failed} PASS, {failed} FAIL")
    return int(any(r.errors or (args.strict and r.flags) for r in reports.values()))


if __name__ == "__main__":
    sys.exit(main())
