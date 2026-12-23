"""Готовит модель для сайта: assets/models/concept-web.glb из concept.glb.

    blender -b --factory-startup -P scripts/build_web_model.py

Сотня деталей объединяется в несколько сеток (узел крыла или кузов, материал), чтобы браузер
не делал этого при загрузке. Текстура ливреи в файл не входит: сайт грузит её отдельно,
в размере под устройство. Точки подписей записаны пустышками Anchor_<глава>_<номер>.
"""
import sys
import traceback
from pathlib import Path

import bpy
from mathutils import Matrix, Vector

ROOT = Path(__file__).resolve().parent.parent
SOURCE = ROOT / "assets" / "models" / "concept.glb"
OUTPUT = ROOT / "assets" / "models" / "concept-web.glb"
PIVOTS = ("RearWing", "FrontWing")
# Положение точки внутри габаритов детали, 0..1 по осям сайта: x вправо, y вверх, z назад.
# Порядок совпадает с CALLOUTS в viewer.js
ANCHORS = {
    "chassis": [("Halo", (.5, 1, .05)), ("NoseCone", (.5, .62, .45)),
                ("Wishbone_FL_Up", (.45, .6, .4))],
    "aero": [("RearWing_Flap", (.55, 1, .7)), ("BeamWing", (.72, .6, .9)),
             ("Diffuser", (.3, .45, 1))],
    "power": [("EngineCover", (.42, .86, .45)), ("SidePod_L", (.02, .62, .38)),
              ("Rim_RL", (0, .2, .5))],
}


def owner_of(obj):
    while obj:
        if obj.name in PIVOTS:
            return obj.name
        obj = obj.parent
    return "Body"


def world_box(obj):
    """Габариты вместе с потомками в осях сайта."""
    points = []
    for item in (obj, *obj.children_recursive):
        if item.type == "MESH":
            points += [item.matrix_world @ v.co for v in item.data.vertices]
    if not points:
        raise RuntimeError(f"у {obj.name} нет геометрии")
    site = [(p.x, p.z, -p.y) for p in points]
    return [min(c) for c in zip(*site)], [max(c) for c in zip(*site)]


def empty(name, location):
    obj = bpy.data.objects.new(name, None)
    obj.location = location
    bpy.context.scene.collection.objects.link(obj)
    return obj


def drop_livery_texture():
    material = bpy.data.materials["Livery_Primary"]
    tree = material.node_tree
    shader = next(n for n in tree.nodes if n.type == "BSDF_PRINCIPLED")
    socket = shader.inputs["Base Color"]
    for link in list(socket.links):
        tree.links.remove(link)
    socket.default_value = (1, 1, 1, 1)


def main():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=str(SOURCE))
    bpy.context.view_layer.update()
    anchors = {}
    for chapter, items in ANCHORS.items():
        for index, (name, at) in enumerate(items):
            low, high = world_box(bpy.data.objects[name])
            x, y, z = (a + (b - a) * t for a, b, t in zip(low, high, at))
            anchors[f"Anchor_{chapter}_{index}"] = Vector((x, -z, y))

    pivots = {name: bpy.data.objects[name].matrix_world.to_translation() for name in PIVOTS}
    meshes = [obj for obj in bpy.data.objects if obj.type == "MESH"]
    groups = {}
    for obj in meshes:
        groups.setdefault(owner_of(obj), []).append(obj)
    for owner, objects in groups.items():
        origin = pivots.get(owner, Vector())
        for obj in objects:
            matrix = Matrix.Translation(-origin) @ obj.matrix_world
            obj.data = obj.data.copy()
            obj.parent = None
            obj.data.transform(matrix)
            obj.matrix_world = Matrix.Identity(4)
            if len(obj.data.uv_layers):
                obj.data.uv_layers[0].name = "UVMap"
    # Старые узлы больше не нужны, их имена освобождаются для новых
    for obj in [o for o in bpy.data.objects if o.type != "MESH"]:
        bpy.data.objects.remove(obj)
    parents = {name: empty(name, location) for name, location in pivots.items()}
    for owner, objects in groups.items():
        bpy.ops.object.select_all(action="DESELECT")
        for obj in objects:
            obj.select_set(True)
        bpy.context.view_layer.objects.active = objects[0]
        bpy.ops.object.join()
        # После объединения делим обратно, но уже только по материалам
        bpy.ops.object.mode_set(mode="EDIT")
        bpy.ops.mesh.select_all(action="SELECT")
        bpy.ops.mesh.separate(type="MATERIAL")
        bpy.ops.object.mode_set(mode="OBJECT")
        for obj in list(bpy.context.selected_objects):
            material = obj.data.materials[obj.data.polygons[0].material_index]
            obj.data.materials.clear()
            obj.data.materials.append(material)
            obj.data.polygons.foreach_set("material_index", [0] * len(obj.data.polygons))
            obj.name = obj.data.name = f"{owner}_{material.name}"
            if owner in parents:
                obj.parent = parents[owner]
    for name, location in anchors.items():
        empty(name, location)
    drop_livery_texture()

    bpy.ops.export_scene.gltf(
        filepath=str(OUTPUT), export_format="GLB", export_apply=False, export_yup=True,
        export_animations=False, export_cameras=False, export_lights=False,
        export_draco_mesh_compression_enable=True, export_draco_mesh_compression_level=6,
        export_draco_position_quantization=14, export_draco_normal_quantization=10,
        export_draco_texcoord_quantization=12)
    count = sum(o.type == "MESH" for o in bpy.data.objects)
    triangles = sum(len(p.vertices) - 2 for o in bpy.data.objects if o.type == "MESH"
                    for p in o.data.polygons)
    print(f"Готово: {OUTPUT.name}, {OUTPUT.stat().st_size / 1e6:.2f} МБ, сеток {count}, "
          f"треугольников {triangles}")


if __name__ == "__main__":
    try:
        main()
    except Exception:
        traceback.print_exc()
        sys.exit(1)
