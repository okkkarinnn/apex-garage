"""PBR-материалы. Имена важны: по ним сайт находит ливрею и стекло."""
import bpy
import numpy as np


def srgb(hex_color):
    raw = [int(hex_color[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    return [c / 12.92 if c <= .04045 else ((c + .055) / 1.055) ** 2.4 for c in raw]


def principled(material):
    return next(n for n in material.node_tree.nodes if n.type == "BSDF_PRINCIPLED")


def create(name, color, metallic, roughness, coat=0.0, alpha=1.0, emission=0.0):
    material = bpy.data.materials.new(name)
    if material.node_tree is None:
        material.use_nodes = True
    shader = principled(material)
    shader.inputs["Base Color"].default_value = (*srgb(color), 1)
    shader.inputs["Metallic"].default_value = metallic
    shader.inputs["Roughness"].default_value = roughness
    shader.inputs["Coat Weight"].default_value = coat
    if coat:
        shader.inputs["Coat Roughness"].default_value = .06
    shader.inputs["Alpha"].default_value = alpha
    if emission:
        shader.inputs["Emission Color"].default_value = (*srgb(color), 1)
        shader.inputs["Emission Strength"].default_value = emission
    material.use_backface_culling = False
    if alpha < 1:
        material.surface_render_method = "BLENDED"
    return material


def save_image(name, pixels, path, colorspace):
    """pixels: массив (высота, ширина, 3) в 0..1, строка 0 внизу."""
    height, width = pixels.shape[:2]
    image = bpy.data.images.new(name, width, height, alpha=False)
    image.colorspace_settings.name = colorspace
    rgba = np.ones((height, width, 4), np.float32)
    rgba[..., :3] = pixels
    image.pixels.foreach_set(rgba.ravel())
    image.filepath_raw = str(path)
    image.file_format = "PNG"
    image.save()
    return image


def carbon_normal(path, size=512, tows=8):
    """Карта нормалей саржевого плетения 2x2, бесшовная."""
    axis = (np.arange(size) + .5) / size * tows
    u, v = np.meshgrid(axis, axis)
    warp = ((np.floor(u) + np.floor(v)) % 4) < 2
    fu, fv = u % 1 - .5, v % 1 - .5
    # Каждая нить выпуклая поперёк, а вдоль неё идут тонкие волокна
    across = np.where(warp, fu, fv)
    fibre = np.sin(across * 2 * np.pi * 7) * .10
    slope = across * 1.25 + fibre
    nx = np.where(warp, slope, 0)
    ny = np.where(warp, 0, slope)
    normal = np.stack([nx, ny, np.ones_like(nx)], axis=-1)
    normal /= np.linalg.norm(normal, axis=-1, keepdims=True)
    return save_image("carbon_normal", normal * .5 + .5, path, "Non-Color")


def build(textures):
    create("Livery_Primary", "#FFFFFF", .45, .28, coat=.6)
    carbon = create("Carbon", "#17181B", .25, .45, coat=.25)
    create("Rubber", "#1A1A1C", 0, .9)
    create("Rim_Metal", "#C9CCD2", 1, .25)
    create("Glass", "#1B2430", 0, .05, alpha=.25)
    create("Steel", "#8D9096", 1, .35)
    create("Accent", "#FF5A1F", .1, .4, emission=.08)
    tree = carbon.node_tree
    image = tree.nodes.new("ShaderNodeTexImage")
    image.image = carbon_normal(textures / "carbon_normal.png")
    normal = tree.nodes.new("ShaderNodeNormalMap")
    normal.inputs["Strength"].default_value = .55
    tree.links.new(image.outputs["Color"], normal.inputs["Color"])
    tree.links.new(normal.outputs["Normal"], principled(carbon).inputs["Normal"])


def box_uv(obj, tile=.030):
    """Кубическая проекция в реальном масштабе: нить карбона везде одного размера."""
    mesh = obj.data
    layer = mesh.uv_layers.get("UVMap") or mesh.uv_layers.new(name="UVMap")
    count = len(mesh.loops)
    co = np.empty(len(mesh.vertices) * 3, np.float32)
    mesh.vertices.foreach_get("co", co)
    index = np.empty(count, np.int32)
    mesh.loops.foreach_get("vertex_index", index)
    points = co.reshape(-1, 3)[index]
    normals = np.empty(len(mesh.polygons) * 3, np.float32)
    mesh.polygons.foreach_get("normal", normals)
    totals = np.empty(len(mesh.polygons), np.int32)
    mesh.polygons.foreach_get("loop_total", totals)
    axis = np.repeat(np.abs(normals.reshape(-1, 3)).argmax(axis=1), totals)
    pick_u = np.where(axis == 0, 1, 0)
    pick_v = np.where(axis == 2, 1, 2)
    rows = np.arange(count)
    uv = np.stack([points[rows, pick_u], points[rows, pick_v]], axis=1) / tile
    layer.data.foreach_set("uv", uv.astype(np.float32).ravel())
