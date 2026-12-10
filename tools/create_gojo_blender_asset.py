"""Build the editable Shinjuku Gojo prototype and its VRM export.

Run with Blender in background mode:
  blender --background --python tools/create_gojo_blender_asset.py
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

import bpy
from mathutils import Vector


REPO_ROOT = Path(__file__).resolve().parents[1]
VRM_ADDON = "VRM_Addon_for_Blender-release"


def parse_args() -> argparse.Namespace:
    argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    parser = argparse.ArgumentParser()
    parser.add_argument("--blend", type=Path, default=REPO_ROOT / "assets/blender/gojo_shinjuku.blend")
    parser.add_argument("--vrm", type=Path, default=REPO_ROOT / "web/assets/models/gojo_shinjuku.vrm")
    return parser.parse_args(argv)


def reset_scene() -> None:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.context.scene.unit_settings.system = "METRIC"
    bpy.context.scene.render.fps = 30
    bpy.context.scene.frame_start = 1
    bpy.context.scene.frame_end = 32


def material(name: str, color, emission=0.0):
    mat = bpy.data.materials.new(name)
    mat.diffuse_color = color
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = color
    bsdf.inputs["Roughness"].default_value = 0.58
    if emission:
        bsdf.inputs["Emission Color"].default_value = color
        bsdf.inputs["Emission Strength"].default_value = emission
    return mat


def finish_part(obj, name: str, mat, bone: str, parts: list) -> None:
    obj.name = name
    obj.data.materials.append(mat)
    group = obj.vertex_groups.new(name=bone)
    group.add(range(len(obj.data.vertices)), 1.0, "REPLACE")
    parts.append(obj)


def ellipsoid(name, location, scale, mat, bone, parts, segments=20, rings=12):
    bpy.ops.mesh.primitive_uv_sphere_add(segments=segments, ring_count=rings, radius=1, location=location)
    obj = bpy.context.object
    obj.scale = scale
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    finish_part(obj, name, mat, bone, parts)


def box(name, location, scale, mat, bone, parts, rotation=(0, 0, 0)):
    bpy.ops.mesh.primitive_cube_add(size=1, location=location, rotation=rotation)
    obj = bpy.context.object
    obj.scale = scale
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    finish_part(obj, name, mat, bone, parts)


def cylinder_between(name, start, end, radius, mat, bone, parts, vertices=12):
    start, end = Vector(start), Vector(end)
    direction = end - start
    bpy.ops.mesh.primitive_cylinder_add(
        vertices=vertices, radius=radius, depth=direction.length, location=(start + end) * 0.5
    )
    obj = bpy.context.object
    obj.rotation_mode = "QUATERNION"
    obj.rotation_quaternion = Vector((0, 0, 1)).rotation_difference(direction.normalized())
    bpy.ops.object.transform_apply(location=False, rotation=True, scale=True)
    finish_part(obj, name, mat, bone, parts)


def cone_between(name, base, tip, radius, mat, bone, parts, vertices=8):
    base, tip = Vector(base), Vector(tip)
    direction = tip - base
    bpy.ops.mesh.primitive_cone_add(
        vertices=vertices,
        radius1=radius,
        radius2=0,
        depth=direction.length,
        location=(base + tip) * 0.5,
    )
    obj = bpy.context.object
    obj.rotation_mode = "QUATERNION"
    obj.rotation_quaternion = Vector((0, 0, 1)).rotation_difference(direction.normalized())
    bpy.ops.object.transform_apply(location=False, rotation=True, scale=True)
    finish_part(obj, name, mat, bone, parts)


def tapered_box(name, z0, z1, size0, size1, mat, bone, parts):
    bx, by = size0
    tx, ty = size1
    vertices = [
        (-bx / 2, -by / 2, z0), (bx / 2, -by / 2, z0),
        (bx / 2, by / 2, z0), (-bx / 2, by / 2, z0),
        (-tx / 2, -ty / 2, z1), (tx / 2, -ty / 2, z1),
        (tx / 2, ty / 2, z1), (-tx / 2, ty / 2, z1),
    ]
    faces = [(0, 1, 2, 3), (4, 7, 6, 5), (0, 4, 5, 1), (1, 5, 6, 2), (2, 6, 7, 3), (3, 7, 4, 0)]
    mesh = bpy.data.meshes.new(f"{name}Mesh")
    mesh.from_pydata(vertices, [], faces)
    mesh.update()
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.scene.collection.objects.link(obj)
    finish_part(obj, name, mat, bone, parts)


def create_armature() -> bpy.types.Object:
    data = bpy.data.armatures.new("GojoHumanoid")
    armature = bpy.data.objects.new("GojoHumanoid", data)
    bpy.context.scene.collection.objects.link(armature)
    bpy.context.view_layer.objects.active = armature
    armature.select_set(True)
    bpy.ops.object.mode_set(mode="EDIT")
    specs = {
        "hips": ((0, 0, 0.92), (0, 0, 1.08), None),
        "spine": ((0, 0, 1.08), (0, 0, 1.28), "hips"),
        "chest": ((0, 0, 1.28), (0, 0, 1.50), "spine"),
        "neck": ((0, 0, 1.50), (0, 0, 1.62), "chest"),
        "head": ((0, 0, 1.62), (0, 0, 1.84), "neck"),
        "leftUpperArm": ((0.18, 0, 1.45), (0.48, 0, 1.45), "chest"),
        "leftLowerArm": ((0.48, 0, 1.45), (0.72, 0, 1.45), "leftUpperArm"),
        "leftHand": ((0.72, 0, 1.45), (0.90, 0, 1.45), "leftLowerArm"),
        "rightUpperArm": ((-0.18, 0, 1.45), (-0.48, 0, 1.45), "chest"),
        "rightLowerArm": ((-0.48, 0, 1.45), (-0.72, 0, 1.45), "rightUpperArm"),
        "rightHand": ((-0.72, 0, 1.45), (-0.90, 0, 1.45), "rightLowerArm"),
        "leftUpperLeg": ((0.12, 0, 0.94), (0.12, 0, 0.57), "hips"),
        "leftLowerLeg": ((0.12, 0, 0.57), (0.12, 0, 0.19), "leftUpperLeg"),
        "leftFoot": ((0.12, 0, 0.19), (0.12, -0.25, 0.10), "leftLowerLeg"),
        "rightUpperLeg": ((-0.12, 0, 0.94), (-0.12, 0, 0.57), "hips"),
        "rightLowerLeg": ((-0.12, 0, 0.57), (-0.12, 0, 0.19), "rightUpperLeg"),
        "rightFoot": ((-0.12, 0, 0.19), (-0.12, -0.25, 0.10), "rightLowerLeg"),
    }
    bones = {}
    for name, (head, tail, parent) in specs.items():
        bone = data.edit_bones.new(name)
        bone.head, bone.tail = head, tail
        if parent:
            bone.parent = bones[parent]
        bones[name] = bone
    bpy.ops.object.mode_set(mode="OBJECT")
    extension = data.vrm_addon_extension
    extension.spec_version = "1.0"
    humanoid = extension.vrm1.humanoid.human_bones
    for bone_name in specs:
        property_name = "".join(
            f"_{character.lower()}" if character.isupper() else character
            for character in bone_name
        )
        getattr(humanoid, property_name).node.bone_name = bone_name
    return armature


def create_character(armature: bpy.types.Object):
    navy = material("Uniform navy", (0.035, 0.055, 0.095, 1))
    navy_high = material("Uniform navy highlight", (0.08, 0.13, 0.20, 1))
    black = material("Black cloth", (0.009, 0.012, 0.018, 1))
    skin = material("Skin", (0.78, 0.58, 0.48, 1))
    hair = material("White hair", (0.90, 0.94, 0.96, 1))
    cyan = material("Limitless cyan", (0.08, 0.78, 0.92, 1), emission=2.8)
    mouth = material("Mouth", (0.22, 0.06, 0.07, 1))
    parts = []

    tapered_box("jacket", 1.04, 1.52, (0.46, 0.28), (0.43, 0.26), navy, "chest", parts)
    tapered_box("jacket_lower", 0.88, 1.08, (0.38, 0.25), (0.45, 0.28), navy_high, "spine", parts)
    box("left_lapel", (-0.15, -0.151, 1.39), (0.13, 0.025, 0.24), navy_high, "chest", parts, (0, 0.30, 0))
    box("right_lapel", (0.15, -0.151, 1.39), (0.13, 0.025, 0.24), navy_high, "chest", parts, (0, -0.30, 0))
    box("belt", (0, 0, 1.02), (0.39, 0.29, 0.055), cyan, "hips", parts)
    box("neck", (0, 0, 1.535), (0.115, 0.11, 0.10), skin, "neck", parts)
    box("high_collar_left", (-0.16, 0.01, 1.55), (0.11, 0.18, 0.17), navy_high, "chest", parts, (0, 0.16, 0))
    box("high_collar_right", (0.16, 0.01, 1.55), (0.11, 0.18, 0.17), navy_high, "chest", parts, (0, -0.16, 0))

    ellipsoid("head", (0, -0.01, 1.72), (0.17, 0.155, 0.205), skin, "head", parts)
    ellipsoid("jaw", (0, -0.045, 1.635), (0.13, 0.135, 0.105), skin, "head", parts)
    ellipsoid("nose", (0, -0.173, 1.705), (0.035, 0.040, 0.060), skin, "head", parts, 12, 8)
    box("blindfold", (0, -0.168, 1.765), (0.34, 0.026, 0.077), black, "head", parts, (0.08, 0, 0))
    for side, x in (("left", -0.065), ("right", 0.065)):
        ellipsoid(f"{side}_eye_glow", (x, -0.196, 1.765), (0.035, 0.008, 0.010), cyan, "head", parts, 10, 6)
    box("mouth_line", (0, -0.182, 1.635), (0.055, 0.008, 0.007), mouth, "head", parts)

    ellipsoid("hair_cap", (0, 0.005, 1.82), (0.195, 0.175, 0.145), hair, "head", parts)
    hair_directions = [
        ((-0.14, -0.01, 1.83), (-0.24, -0.03, 2.01)),
        ((0.14, -0.01, 1.83), (0.25, -0.03, 2.00)),
        ((-0.08, 0.03, 1.88), (-0.10, 0.02, 2.08)),
        ((0.08, 0.03, 1.88), (0.12, 0.01, 2.07)),
        ((-0.17, 0.04, 1.78), (-0.30, 0.08, 1.90)),
        ((0.17, 0.04, 1.78), (0.30, 0.08, 1.90)),
        ((-0.15, -0.08, 1.78), (-0.22, -0.17, 1.91)),
        ((0.15, -0.08, 1.78), (0.22, -0.17, 1.91)),
        ((0, -0.13, 1.86), (0, -0.22, 2.01)),
        ((-0.05, 0.12, 1.83), (-0.10, 0.22, 1.97)),
        ((0.06, 0.12, 1.83), (0.11, 0.20, 1.96)),
    ]
    for index, (base, tip) in enumerate(hair_directions):
        cone_between(f"hair_spike_{index:02d}", base, tip, 0.047, hair, "head", parts)

    for side, sx in (("left", 1), ("right", -1)):
        cylinder_between(f"{side}_shoulder", (sx * 0.19, 0, 1.44), (sx * 0.48, 0, 1.44), 0.115, navy, f"{side}UpperArm", parts)
        cylinder_between(f"{side}_forearm", (sx * 0.48, 0, 1.44), (sx * 0.72, 0, 1.44), 0.085, navy, f"{side}LowerArm", parts)
        ellipsoid(f"{side}_fist", (sx * 0.79, -0.015, 1.44), (0.115, 0.085, 0.100), skin, f"{side}Hand", parts, 14, 10)
        box(f"{side}_knuckle_guard", (sx * 0.84, -0.035, 1.45), (0.060, 0.11, 0.070), navy_high, f"{side}Hand", parts)

    for side, sx in (("left", 1), ("right", -1)):
        cylinder_between(f"{side}_thigh", (sx * 0.12, 0, 0.90), (sx * 0.12, 0, 0.57), 0.125, black, f"{side}UpperLeg", parts)
        cylinder_between(f"{side}_shin", (sx * 0.12, 0, 0.57), (sx * 0.12, 0, 0.20), 0.095, black, f"{side}LowerLeg", parts)
        box(f"{side}_boot", (sx * 0.12, -0.08, 0.11), (0.16, 0.34, 0.13), black, f"{side}Foot", parts)

    for index, (x, y, rot) in enumerate([
        (-0.20, 0.12, 0.08), (-0.10, 0.15, 0.02), (0.10, 0.15, -0.02), (0.20, 0.12, -0.08),
    ]):
        box(f"coat_tail_{index}", (x, y, 0.82), (0.12, 0.045, 0.34), navy, "spine", parts, (0.10, 0, rot))

    for obj in parts:
        obj.select_set(True)
    bpy.context.view_layer.objects.active = parts[0]
    bpy.ops.object.join()
    character = bpy.context.object
    character.name = "GojoShinjuku_Mesh"
    character.parent = armature
    character.matrix_parent_inverse = armature.matrix_world.inverted()
    modifier = character.modifiers.new("Humanoid skin", "ARMATURE")
    modifier.object = armature
    return character


def create_heavy_punch_action(armature: bpy.types.Object):
    armature.animation_data_create()
    action = bpy.data.actions.new("heavy_punch")
    armature.animation_data.action = action
    poses = {
        1: {},
        5: {
            "hips": (0.04, -0.16, 0.04), "spine": (0.10, -0.20, -0.02),
            "chest": (0.12, -0.38, 0), "rightUpperArm": (-0.56, 0.18, 0.36),
            "rightLowerArm": (0.42, 0, 0), "leftUpperArm": (0.28, 0, -0.20),
            "rightUpperLeg": (-0.18, 0, 0), "rightLowerLeg": (0.32, 0, 0),
        },
        9: {
            "hips": (0.02, 0.14, -0.01), "spine": (0.18, 0.26, 0),
            "chest": (0.20, 0.50, 0), "rightUpperArm": (-0.92, -0.16, 0.36),
            "rightLowerArm": (0.04, 0, 0), "leftUpperArm": (0.48, 0, -0.38),
            "rightUpperLeg": (-0.28, 0, 0), "rightLowerLeg": (0.45, 0, 0),
            "leftUpperLeg": (0.14, 0, 0), "leftLowerLeg": (0.18, 0, 0),
        },
        12: {
            "hips": (0, 0.20, 0), "spine": (0.24, 0.34, 0),
            "chest": (0.28, 0.62, 0), "rightUpperArm": (-1.10, -0.20, 0.40),
            "rightLowerArm": (0.01, 0, 0), "leftUpperArm": (0.60, 0, -0.46),
            "rightUpperLeg": (-0.32, 0, 0), "rightLowerLeg": (0.50, 0, 0),
            "leftUpperLeg": (0.18, 0, 0), "leftLowerLeg": (0.22, 0, 0),
        },
        18: {
            "hips": (0, 0.08, 0), "spine": (0.14, 0.10, 0),
            "chest": (0.12, 0.22, 0), "rightUpperArm": (-0.62, -0.08, 0.34),
            "rightLowerArm": (0.30, 0, 0), "leftUpperArm": (0.22, 0, -0.26),
        },
        26: {},
    }
    for frame, rotations in poses.items():
        for bone in armature.pose.bones:
            bone.rotation_mode = "XYZ"
            bone.rotation_euler = rotations.get(bone.name, (0, 0, 0))
            bone.keyframe_insert("rotation_euler", frame=frame, group=bone.name)
    for fcurve in action.fcurves:
        for keyframe in fcurve.keyframe_points:
            keyframe.interpolation = "BEZIER"
    action.use_fake_user = True
    return action


def configure_scene(armature: bpy.types.Object, action) -> None:
    extension = armature.data.vrm_addon_extension
    meta = extension.vrm1.meta
    meta.vrm_name = "Shinjuku Gojo Prototype"
    meta.version = "0.1.0"
    meta.authors.add().value = "Vector World prototype"
    meta.copyright_information = "Original prototype, not an official character model"
    meta.avatar_permission = "onlyAuthor"
    bpy.context.scene["asset_role"] = "gojo_satoru only"
    bpy.context.scene["action_clip"] = action.name
    bpy.context.scene["contact_frame"] = 12
    bpy.context.scene.frame_set(1)


def export_files(args: argparse.Namespace) -> None:
    args.blend.parent.mkdir(parents=True, exist_ok=True)
    args.vrm.parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=str(args.blend.resolve()))
    result = bpy.ops.export_scene.vrm(
        filepath=str(args.vrm.resolve()),
        enable_advanced_preferences=True,
        export_gltf_animations=True,
    )
    if result != {"FINISHED"}:
        raise RuntimeError(f"VRM export failed: {result}")


def write_manifest(args: argparse.Namespace, armature, action) -> None:
    files = {}
    for path in (args.blend, args.vrm):
        data = path.read_bytes()
        files[path.name] = {"bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()}
    manifest = {
        "asset": "Shinjuku Gojo prototype",
        "role": "gojo_satoru",
        "blender_file": str(args.blend),
        "vrm_file": str(args.vrm),
        "humanoid_bones": list(armature.pose.bones.keys()),
        "action": action.name,
        "contact_frame": 12,
        "files": files,
    }
    args.vrm.with_suffix(".manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )


def main() -> None:
    args = parse_args()
    reset_scene()
    if VRM_ADDON not in bpy.context.preferences.addons:
        bpy.ops.preferences.addon_enable(module=VRM_ADDON)
    armature = create_armature()
    create_character(armature)
    action = create_heavy_punch_action(armature)
    configure_scene(armature, action)
    export_files(args)
    write_manifest(args, armature, action)
    print(f"WROTE {args.blend.resolve()}")
    print(f"WROTE {args.vrm.resolve()}")


if __name__ == "__main__":
    main()
