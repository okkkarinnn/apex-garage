"""Точка входа: собирает болид APEX/GARAGE из блоков scripts/modeling и экспортирует GLB.

Запуск из корня проекта:
    blender -b --factory-startup -P scripts/build_car.py
    blender -b --factory-startup -P scripts/build_car.py -- --no-livery   (быстрая проверка формы)
"""
import argparse
import json
import struct
import sys
import time
import traceback
from pathlib import Path

import bpy
from mathutils import Vector

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

from modeling import (common, details, livery, materials, monocoque, nose, rear,  # noqa: E402
                      suspension, wheels)

OUTPUT = ROOT / "assets" / "models" / "concept.glb"
TEXTURES = ROOT / "assets" / "textures"
SIZE_LIMIT = 8 * 1024 * 1024

REQUIRED = """Monocoque Cockpit Seat Steering Halo SidePod_L SidePod_R NoseCone Nose_Wing_L Nose_Wing_R
FrontWing FrontWing_Main FrontWing_Flap1 FrontWing_Flap2 EndPlate_L EndPlate_R RearWing RearWing_Main
RearWing_Flap RearEndPlate_L RearEndPlate_R Pylon Diffuser Gearbox EngineCover Exhaust_L Exhaust_R
Mirror_L Mirror_R Wheel_FL Wheel_FR Wheel_RL Wheel_RR""".split()
for _tag in ("FL", "FR", "RL", "RR"):
    REQUIRED += [f"{part}_{_tag}" for part in ("Tyre", "Rim", "Hub", "Disc")]
    REQUIRED += [f"Wishbone_{_tag}_Up", f"Wishbone_{_tag}_Low"]


def clear_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    try:
        bpy.context.preferences.addons["cycles"].preferences.compute_device_type = "OPTIX"
        bpy.context.preferences.addons["cycles"].preferences.get_devices()
        for device in bpy.context.preferences.addons["cycles"].preferences.devices:
            device.use = device.type == "OPTIX"
        gpu = True
    except (KeyError, TypeError):
        gpu = False
    bpy.context.scene.render.engine = "CYCLES"
    bpy.context.scene.cycles.device = "GPU" if gpu else "CPU"


def validate(objects):
    """Проверяет имена, точки вращения и габариты до экспорта."""
    names = {obj.name for obj in objects}
    missing = [name for name in REQUIRED if name not in names]
    if missing:
        raise RuntimeError(f"Нет объектов: {missing}")
    bpy.context.view_layer.update()
    for name, pivot in (("FrontWing", nose.FRONT_WING_PIVOT), ("RearWing", rear.REAR_WING_PIVOT)):
        if (bpy.data.objects[name].matrix_world.translation - Vector(pivot)).length > 1e-5:
            raise RuntimeError(f"{name}: точка вращения смещена")
    low, high = Vector((9, 9, 9)), Vector((-9, -9, -9))
    for obj in objects:
        if obj.type != "MESH":
            continue
        for vertex in obj.data.vertices:
            p = obj.matrix_world @ vertex.co
            low = Vector(map(min, low, p))
            high = Vector(map(max, high, p))
    size = high - low
    print(f"Габариты, м: ширина {size.x:.3f}, длина {size.y:.3f}, высота {high.z:.3f}, "
          f"низ {low.z:.3f}")
    return size


def export():
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.export_scene.gltf(
        filepath=str(OUTPUT), export_format="GLB", export_apply=True, export_yup=True,
        export_cameras=False, export_lights=False, export_animations=False,
        export_materials="EXPORT", export_texcoords=True, export_normals=True,
        export_image_format="AUTO", export_draco_mesh_compression_enable=True,
        export_draco_mesh_compression_level=7, export_draco_position_quantization=14,
        export_draco_normal_quantization=10, export_draco_texcoord_quantization=14)


def inspect_glb():
    """Читает готовый файл отдельно от Blender: проверяет то, что получит three.js."""
    raw = OUTPUT.read_bytes()
    length = struct.unpack_from("<I", raw, 12)[0]
    data = json.loads(raw[20:20 + length])
    names = {node.get("name") for node in data["nodes"]}
    missing = [name for name in REQUIRED if name not in names]
    if missing:
        raise RuntimeError(f"В GLB нет узлов: {missing}")
    if data.get("cameras") or "KHR_lights_punctual" in data.get("extensionsUsed", []):
        raise RuntimeError("В GLB попали камеры или свет")
    print("Материалы GLB:", ", ".join(m["name"] for m in data["materials"]))
    print("Расширения GLB:", ", ".join(data.get("extensionsUsed", [])))
    return data


def main():
    options = argparse.ArgumentParser()
    options.add_argument("--no-livery", action="store_true")
    args = options.parse_args(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else [])
    started = time.time()
    TEXTURES.mkdir(parents=True, exist_ok=True)
    clear_scene()
    materials.build(TEXTURES)

    objects = []
    for block in (monocoque, nose, rear, wheels, suspension):
        objects += block.build()
        print(f"Блок {block.__name__.split('.')[-1]}: {time.time() - started:.1f} с")
    objects += details.build({obj.name: obj for obj in objects})

    root = common.empty(common.ROOT_NAME)
    for obj in objects:
        if obj.parent is None:
            obj.parent = root
    validate(objects)

    painted = [o for o in objects if o.type == "MESH"
               and o.data.materials[0].name == "Livery_Primary"]
    for obj in objects:
        if obj.type == "MESH" and obj not in painted:
            materials.box_uv(obj)
    if args.no_livery:
        shader = materials.principled(bpy.data.materials["Livery_Primary"])
        shader.inputs["Base Color"].default_value = (*materials.srgb("#B8BCC4"), 1)
    else:
        livery.build(painted, TEXTURES)
        print(f"Ливрея: {time.time() - started:.1f} с")
    export()
    inspect_glb()

    total = 0
    print("\nОбъекты:")
    for obj in sorted(objects, key=lambda o: o.name):
        if obj.type != "MESH":
            print(f"  {obj.name:<28} узел")
            continue
        obj.data.calc_loop_triangles()
        count = len(obj.data.loop_triangles)
        total += count
        print(f"  {obj.name:<28} {count:>7}")
    size = OUTPUT.stat().st_size
    print(f"\nОбъектов: {len(objects)}. Треугольников: {total}. "
          f"GLB: {size / 1024 / 1024:.2f} МБ. Время: {time.time() - started:.0f} с")
    if size > SIZE_LIMIT:
        raise RuntimeError("GLB больше 8 МБ")


if __name__ == "__main__":
    try:
        main()
    except Exception:
        traceback.print_exc()
        sys.exit(1)
