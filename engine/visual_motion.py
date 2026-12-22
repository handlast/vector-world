"""Offline, two-endpoint geometry from the published player draw exports.

The probes join history and measured draws inside withRenderedFrame. V2 and
one legacy control format persist the join keys and observer. Never reconstruct a receipt from
the row it would need to corroborate. Inputs must be the original, trusted
exports: these checks detect inconsistent records, not coordinated rewrites.
"""
import hashlib
import json
import math
import struct
from typing import NamedTuple

import numpy as np
from scipy.spatial.transform import Rotation

# Producer contracts, not motion labels. Neither verdicts nor selection hints
# (moved_submitted_meshes, control_verdict, input, phase, ...) are evidence.
ORIGINAL_V2 = "vw.original_draw_pair.v2"
HAS_RECEIPTS = {"vw.original_draw_pair.v1": False, "vw.camera_only_control_pair.v1": True}
EPS_M = 1e-6
EPS_DEG = 1e-5
EPS_MATRIX = 1e-6
STAMP = ("epoch", "state_seq", "render_frame_id", "rendered_terrain_version")


class Pose(NamedTuple):
    position: np.ndarray
    rotation: Rotation
    scale: np.ndarray


class Camera(NamedTuple):
    pose: Pose
    projection: np.ndarray
    viewport: list
    world_to_clip: np.ndarray


class InvalidPair(ValueError):
    pass


def _require(condition, reason):
    if not condition:
        raise InvalidPair(reason)


def _identifier(value):
    return isinstance(value, str) and bool(value.strip())


def _positive(value):
    return type(value) is int and 0 < value < 2**53


def _finite(value):
    return type(value) in (int, float) and math.isfinite(value)


def _vector(values, size):
    _require(isinstance(values, list) and len(values) == size and all(map(_finite, values)),
             "invalid_numeric_data")
    return np.array(values, dtype=float)


def _matrix(values):
    return _vector(values, 16).reshape(4, 4, order="F")


def _pose(matrix, *, camera=False):
    _require(np.array_equal(matrix[3], [0, 0, 0, 1]), "non_affine_pose")
    basis = matrix[:3, :3]
    scale = np.linalg.norm(basis, axis=0)
    _require(np.all(scale > 1e-12), "degenerate_pose")
    rotation = basis / scale
    _require(np.allclose(rotation.T @ rotation, np.eye(3), atol=EPS_MATRIX, rtol=0)
             and np.linalg.det(rotation) > 0, "sheared_or_reflected_pose")
    if camera:
        _require(np.allclose(scale, 1, atol=EPS_MATRIX, rtol=0), "non_rigid_camera")
    return Pose(matrix[:3, 3], Rotation.from_matrix(rotation), scale)


def _camera(camera):
    viewport = camera["viewport_px"]
    _require(camera["mode"] == "player" and isinstance(viewport, list)
             and len(viewport) == 2 and all(map(_positive, viewport)), "invalid_camera")
    p = _matrix(camera["projection"])
    # Three.js WebGL perspective, including an off-axis frustum.
    _require(p[0, 0] > 0 and p[1, 1] > 0 and p[2, 2] <= -1 and p[2, 3] < 0
             and np.array_equal(p[3], [0, 0, -1, 0])
             and not p[0, 1] and not p[1, 0] and not p[:2, 3].any() and not p[2, :2].any(),
             "unsupported_projection")
    world = _matrix(camera["world"])
    return Camera(_pose(world, camera=True), p, viewport, p @ np.linalg.inv(world))


def _draw(sample, expected):
    f, obj = sample["frame"], sample["object"]
    terrain = f["terrain_provenance"]
    _require(all(_positive(f[k]) for k in STAMP) and _identifier(f["segment"])
             and _finite(f["page_ms"]) and f["page_ms"] >= 0, "invalid_draw_stamp")
    _require(terrain["status"] == f["terrain_alignment"] == "matched"
             and terrain["reason"] is None and _identifier(terrain["scene_id"])
             and _positive(f["state_terrain_version"])
             and f["rendered_terrain_version"] == f["state_terrain_version"]
             and _positive(terrain["applied_state_seq"])
             and terrain["applied_state_seq"] <= f["state_seq"], "invalid_terrain_receipt")
    _require(_identifier(obj["id"]) and _identifier(obj["event_id"])
             and obj["event_id"] == obj["source_event_id"]
             and obj["render_state"] == "submitted_isolated", "invalid_source")
    observer = None
    if expected is not None:
        r = sample.get("draw_receipt")
        _require(isinstance(r, dict), "missing_draw_receipt")
        _require(all(_positive(r[k]) and r[k] == f[k] for k in STAMP)
                 and r["scene_id"] == terrain["scene_id"]
                 and _positive(r["applied_state_seq"])
                 and r["applied_state_seq"] == terrain["applied_state_seq"]
                 and _identifier(r["observer_actor_id"]), "draw_receipt_mismatch")
        _require(r["instance_id"] == obj["id"] == expected["id"]
                 and r["source_event_id"] == obj["event_id"] == expected["event_id"]
                 and obj["cast_id"] is None, "target_mismatch")
        observer = r["observer_actor_id"]
    else:
        _require("draw_receipt" not in sample, "unexpected_draw_receipt")

    rows = obj["submitted_mesh_world_poses"]
    _require(isinstance(rows, list) and 0 < len(rows) <= 64, "missing_or_invalid_meshes")
    meshes = {}
    for index, row in enumerate(rows):
        key = row["id"]
        _require(_identifier(key) and key not in meshes, "missing_or_duplicate_mesh_id")
        pose = _pose(_matrix(row["world_matrix"]))
        _require(np.array_equal(pose.position, _vector(row["world_xyz"], 3)), "inconsistent_mesh_position")
        meshes[key] = (index, pose)
    identity = (f["segment"], f["epoch"], terrain["scene_id"], obj["id"], obj["event_id"])
    return identity, observer, _camera(f["camera"]), meshes


def _clocks(a, b):
    draw = b["render_frame_id"] - a["render_frame_id"]
    state = b["state_seq"] - a["state_seq"]
    elapsed = b["page_ms"] - a["page_ms"]
    _require(draw > 0 and elapsed > 0 and state >= 0, "unordered_draws")
    # One state can be rendered multiple times. Terrain may also lag a newer
    # state, but a single applied sequence cannot denote different versions.
    applied = b["terrain_provenance"]["applied_state_seq"]
    previous = a["terrain_provenance"]["applied_state_seq"]
    version = b["rendered_terrain_version"] - a["rendered_terrain_version"]
    _require(version >= 0 and (applied == previous and version == 0 or applied > a["state_seq"]),
             "inconsistent_terrain_history")
    return dict(render_frame_delta=draw, state_seq_delta=state, page_ms_delta=elapsed)


def _project(camera, point):
    clip = camera.world_to_clip @ np.append(point, 1)
    if clip[3] <= 1e-9:
        return {"status": "UNKNOWN", "reason": "at_or_behind_camera"}
    ndc = clip[:3] / clip[3]
    px = (ndc[:2] * [1, -1] + 1) * camera.viewport / 2
    return dict(status="PREDICTED", xy_px=px.tolist(), ndc=ndc.tolist(),
                inside_clip=bool(np.all(np.abs(ndc) <= 1)))


def _screen(a, b):
    delta = None
    if "xy_px" in a and "xy_px" in b:
        delta = (np.array(b["xy_px"]) - a["xy_px"]).tolist()
    return dict(endpoints=[a, b], delta_px=delta)


def _delta(a, b):
    displacement = b.position - a.position
    rotation = b.rotation * a.rotation.inv()
    distance = float(np.linalg.norm(displacement))
    angle = math.degrees(rotation.magnitude())
    return dict(delta_m=displacement.tolist(), distance_m=distance, translated=distance > EPS_M,
                rotation_vector_deg=rotation.as_rotvec(degrees=True).tolist(),
                rotation_deg=angle, rotated=angle > EPS_DEG,
                scale_changed=not np.allclose(a.scale, b.scale, atol=1e-8, rtol=EPS_MATRIX))


def _pattern(count, total, common):
    if not count:
        return "none"
    if count < total:
        return "partial"
    return "common" if common else "different"


def _aggregate(parts, pairs):
    # Compare signed vectors and full relative rotations, not centroids or
    # angle magnitudes. A rotation about a pivot can move each origin differently.
    first, last = pairs[0]
    rotation = last.rotation * first.rotation.inv()
    offset = last.position - rotation.apply(first.position)
    common_delta = all(p["translated"] == parts[0]["translated"]
                       and math.dist(p["delta_m"], parts[0]["delta_m"]) <= EPS_M for p in parts)
    common_rotation = all(
        p["rotated"] == parts[0]["rotated"]
        and math.degrees((b.rotation * a.rotation.inv() * rotation.inv()).magnitude()) <= EPS_DEG
        for p, (a, b) in zip(parts, pairs))
    scaled = any(p["scale_changed"] for p in parts)
    rigid = common_rotation and not scaled and all(
        math.dist(rotation.apply(a.position) + offset, b.position) <= EPS_M for a, b in pairs)
    moved = sum(p["translated"] for p in parts)
    turned = sum(p["rotated"] for p in parts)
    return dict(scope="submitted_meshes_only", count=len(parts), translated_count=moved,
                rotated_count=turned, scale_changed=scaled,
                translation=_pattern(moved, len(parts), common_delta),
                rotation=_pattern(turned, len(parts), common_rotation),
                common_delta_m=parts[0]["delta_m"] if common_delta else None,
                common_rotation_deg=parts[0]["rotation_deg"] if common_rotation else None,
                max_distance_m=max(p["distance_m"] for p in parts),
                max_rotation_deg=max(p["rotation_deg"] for p in parts),
                rigid_transform=dict(rotation_vector_deg=parts[0]["rotation_vector_deg"],
                                     offset_m=offset.tolist()) if rigid else None)


def _measure(camera_a, camera_b, meshes_a, meshes_b):
    _require(meshes_a.keys() == meshes_b.keys(), "mesh_set_changed")
    parts, pairs = [], []
    for key, (i, a) in meshes_a.items():
        j, b = meshes_b[key]
        pairs.append((a, b))
        parts.append(dict(indices=[i, j], **_delta(a, b), predicted_screen=_screen(
            _project(camera_a, a.position), _project(camera_b, b.position))))
    camera = _delta(camera_a.pose, camera_b.pose)
    # A camera can roll without changing the direction of its optical axis.
    u, v = (c.pose.rotation.apply([0, 0, -1]) for c in (camera_a, camera_b))
    camera["forward_angle_deg"] = math.degrees(math.atan2(np.linalg.norm(np.cross(u, v)), u @ v))
    diff = float(np.max(np.abs(camera_b.projection - camera_a.projection)))
    return dict(camera=camera,
                projection=dict(max_abs_diff=diff, changed=diff > EPS_MATRIX,
                                viewport_changed=camera_a.viewport != camera_b.viewport),
                submitted=_aggregate(parts, pairs), parts=parts)


def _verify_original(sample):
    # Reuse the engine's frame, terrain, source and mesh checks independently
    # of the v1 static fixture, whose receipt requires a null cast.
    f, obj, r = sample["frame"], sample["object"], sample["draw_receipt"]
    identity, _, camera, meshes = _draw({"frame": f, "object": obj}, None)
    terrain = f["terrain_provenance"]
    _require(all(_positive(r[k]) and r[k] == f[k] for k in STAMP)
                    and r["segment"] == f["segment"] and r["scene_id"] == terrain["scene_id"]
                    and _positive(r["applied_state_seq"])
                    and r["applied_state_seq"] == terrain["applied_state_seq"]
                    and _identifier(r["observer_actor_id"])
                    and r["viewport_px"] == f["camera"]["viewport_px"], "draw_receipt_mismatch")
    _require(r["instance_id"] == obj["id"] and r["source_event_id"] == obj["event_id"]
                    and _identifier(r["cast_id"]) and r["cast_id"] == obj["cast_id"]
                    and r["part_ids"] == list(meshes), "target_or_parts_mismatch")

    # Same serialization as the held browser callback. Check the original
    # digest, never create a missing one or import a verdict from the file.
    header = {k: v for k, v in r.items() if k != "geometry_sha256"}
    digest = hashlib.sha256(json.dumps(header, sort_keys=True, ensure_ascii=False,
                                       separators=(",", ":")).encode())
    values = [f["page_ms"], *f["camera"]["world"], *f["camera"]["projection"]]
    for part in obj["submitted_mesh_world_poses"]:
        values.extend(part["world_matrix"])
    digest.update(struct.pack(f"<{len(values)}d", *(v or 0 for v in values)))
    _require(digest.hexdigest() == r["geometry_sha256"], "geometry_receipt_mismatch")
    return (*identity, r["observer_actor_id"], r["cast_id"]), camera, meshes


def _compile_original_v2(payload):
    result = dict(v="vw-visual-motion/v1", status="UNKNOWN", motion=None,
                  pixel_contribution="UNKNOWN", occlusion="UNKNOWN", trajectory="UNKNOWN")
    try:
        frames = payload["frames"]
        _require(payload["fixture"] == "visual_fixture" and isinstance(frames, list)
                        and len(frames) == 2, "invalid_export")
        with np.errstate(over="raise", invalid="raise", divide="raise"):
            a, b = frames
            source_a, camera_a, meshes_a = _verify_original(a)
            source_b, camera_b, meshes_b = _verify_original(b)
            _require(source_a == source_b, "mixed_source_or_observer")
            clocks = _clocks(a["frame"], b["frame"])
            measures = _measure(camera_a, camera_b, meshes_a, meshes_b)
        result.update(status="CONFIRMED", motion=measures, clocks=clocks,
                      evidence=dict(frame_history="matched", draw_receipts="matched",
                                    same_observer=True, geometry_sha256="matched"),
                      tolerances=dict(translation_m=EPS_M, rotation_deg=EPS_DEG,
                                      matrix=EPS_MATRIX))
    except InvalidPair as exc:
        result["reason"] = str(exc)
    except (KeyError, TypeError, ValueError, ArithmeticError, np.linalg.LinAlgError):
        result["reason"] = "invalid_or_missing_field"
    return result


def compile_visual_motion(payload):
    """Compile one trusted draw-pair export. Only motion has verified geometry."""
    if isinstance(payload, dict) and payload.get("schema") == ORIGINAL_V2:
        return _compile_original_v2(payload)
    result = dict(v="vw-visual-motion/v1", status="UNKNOWN", motion=None,
                  pixel_contribution="UNKNOWN", occlusion="UNKNOWN", trajectory="UNKNOWN")
    try:
        schema = payload["schema"]
        _require(schema in HAS_RECEIPTS and payload["fixture"] == "visual_fixture",
                 "unsupported_export")
        frames = payload["frames"]
        _require(isinstance(frames, list) and len(frames) == 2, "need_two_draws")
        expected = payload.get("requested_fixture")
        _require(isinstance(expected, dict) if HAS_RECEIPTS[schema] else "requested_fixture" not in payload,
                 "invalid_target_contract")
        with np.errstate(over="raise", invalid="raise", divide="raise"):
            id_a, observer_a, cam_a, meshes_a = _draw(frames[0], expected)
            id_b, observer_b, cam_b, meshes_b = _draw(frames[1], expected)
            _require(id_a == id_b and observer_a == observer_b, "mixed_source_or_observer")
            clocks = _clocks(frames[0]["frame"], frames[1]["frame"])
            measures = _measure(cam_a, cam_b, meshes_a, meshes_b)
        result["clocks"] = clocks
        result["tolerances"] = dict(translation_m=EPS_M, rotation_deg=EPS_DEG, matrix=EPS_MATRIX)
        result["evidence"] = dict(frame_history="matched", draw_receipts="matched" if observer_a else "absent",
                                  same_observer=True if observer_a else None)
        if observer_a is not None:
            result.update(status="CONFIRMED", motion=measures)
        else:
            result.update(reason="draw_receipt_and_observer_not_exported", matrix_diagnostics=measures)
    except InvalidPair as exc:
        result["reason"] = str(exc)
    except (KeyError, TypeError, ValueError, ArithmeticError, np.linalg.LinAlgError):
        result["reason"] = "invalid_or_missing_field"
    return result
