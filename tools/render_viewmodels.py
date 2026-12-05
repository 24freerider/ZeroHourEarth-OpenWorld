"""World Exploration: the first person's weapons, rendered in Blender (GXUnitView draws them).

    blender --background --factory-startup --disable-autoexec --python tools/render_viewmodels.py -- <smallarms dir> [names...]

<smallarms dir>: the .blend files of "Various Small Arms" by Tabasco (OpenGameArt, public domain since 2023-12-15:
ak47, m4, dragunov, mosin9130, m1911, g3a3, l85). Each picture: the weapon as its holder sees it, low on the right, its
muzzle near the sight in the middle, gloved hands and sleeves of the side's look, lit and shadowed, a transparent
background. The camera is the game's first person's (70 degrees across, 2:1); the picture is cropped to what is drawn
and written as a 32-bit TGA to gamedata/Data/ZeroHourEarth/Weapons, with weapons.txt: each picture's place in the
whole frame and its muzzle there (the flash goes there).

Weapons the pack lacks are built here from primitives: the RPG-7, the American and Chinese launchers, the minigun, the
QBZ-95, and a scope on the Mosin for the American sniper rifle.
"""
import bpy
import bmesh
import math
import os
import sys

import numpy as np
from mathutils import Matrix, Vector
from bpy_extras.object_utils import world_to_camera_view

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, 'gamedata', 'Data', 'ZeroHourEarth', 'Weapons')
FRAME_W, FRAME_H = 2048, 1024
HFOV = math.radians(70.0)

# the sides' hands: glove (or skin), sleeve
LOOKS = {
    'gla': ((0.30, 0.16, 0.10), (0.11, 0.085, 0.05)),       # bare hands, a dusty brown sleeve
    'usa': ((0.13, 0.09, 0.05), (0.12, 0.11, 0.07)),        # coyote gloves, a tan-green sleeve
    'china': ((0.018, 0.018, 0.018), (0.045, 0.07, 0.035)),  # black gloves, a green sleeve
}


# ------------------------------------------------------------------------------------------------ materials
def material(name, color, metallic=0.0, rough=0.5):
    m = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    m.use_nodes = True
    p = m.node_tree.nodes.get('Principled BSDF')
    p.inputs['Base Color'].default_value = (color[0], color[1], color[2], 1.0)
    p.inputs['Metallic'].default_value = metallic
    p.inputs['Roughness'].default_value = rough
    return m


def steel():
    return material('steel', (0.045, 0.045, 0.05), 0.75, 0.38)


def gray_steel():
    return material('graysteel', (0.12, 0.12, 0.125), 0.7, 0.45)


def wood():
    return material('wood', (0.13, 0.045, 0.018), 0.0, 0.45)


def polymer(color=(0.03, 0.03, 0.03)):
    return material('polymer%.2f%.2f%.2f' % color, color, 0.0, 0.62)


def remap_materials(obj, wood_as=None):
    """The pack's flat colours -> lit materials: brown is wood, light gray parkerized steel, the rest dark steel."""
    for i, slot in enumerate(obj.material_slots):
        old = slot.material
        c = old.diffuse_color if old is not None else (0.2, 0.2, 0.2, 1)
        r, g, b = c[0], c[1], c[2]
        if r > g * 1.15 and r > b * 1.4:
            slot.material = wood_as or wood()
        elif min(r, g, b) > 0.9:
            slot.material = gray_steel()
        elif max(r, g, b) > 0.5:
            slot.material = gray_steel()
        elif g > r * 1.1:
            slot.material = polymer((0.05, 0.07, 0.045))
        else:
            slot.material = steel()


# ------------------------------------------------------------------------------------------------ geometry helpers
def join(objs, name):
    bpy.ops.object.select_all(action='DESELECT')
    for o in objs:
        o.select_set(True)
    bpy.context.view_layer.objects.active = objs[0]
    bpy.ops.object.join()
    o = bpy.context.active_object
    o.name = name
    return o


def cyl(r, length, at, axis='Y', mat=None, r2=None, verts=24):
    """A cylinder (a cone with r2) along the axis, its middle at `at`."""
    if r2 is None:
        bpy.ops.mesh.primitive_cylinder_add(vertices=verts, radius=r, depth=length, location=at)
    else:
        bpy.ops.mesh.primitive_cone_add(vertices=verts, radius1=r, radius2=r2, depth=length, location=at)
    o = bpy.context.active_object
    if axis == 'Y':
        o.rotation_euler = (math.radians(-90), 0, 0)
    elif axis == 'X':
        o.rotation_euler = (0, math.radians(90), 0)
    if mat:
        o.data.materials.append(mat)
    bpy.ops.object.transform_apply(rotation=True)
    return o


def box(size, at, mat=None, rot=(0, 0, 0), bevel=0.0):
    bpy.ops.mesh.primitive_cube_add(size=1, location=at)
    o = bpy.context.active_object
    o.scale = size
    o.rotation_euler = rot
    bpy.ops.object.transform_apply(scale=True, rotation=True)
    if bevel > 0:
        mod = o.modifiers.new('b', 'BEVEL')
        mod.width = bevel
        mod.segments = 2
        bpy.ops.object.modifier_apply(modifier='b')
    if mat:
        o.data.materials.append(mat)
    return o


def ellipsoid(size, at, mat=None, rot=(0, 0, 0)):
    bpy.ops.mesh.primitive_uv_sphere_add(segments=24, ring_count=12, radius=1, location=at)
    o = bpy.context.active_object
    o.scale = size
    o.rotation_euler = rot
    bpy.ops.object.transform_apply(scale=True, rotation=True)
    bpy.ops.object.shade_smooth()
    if mat:
        o.data.materials.append(mat)
    return o


def capsule(a, b, r, mat=None, r2=None):
    """A rounded rod from a to b (a finger, a forearm)."""
    a, b = Vector(a), Vector(b)
    r2 = r if r2 is None else r2
    d = b - a
    bpy.ops.mesh.primitive_cone_add(vertices=20, radius1=r, radius2=r2, depth=d.length, location=(a + b) / 2)
    o = bpy.context.active_object
    o.rotation_euler = d.to_track_quat('Z', 'Y').to_euler()
    bpy.ops.object.transform_apply(rotation=True)
    bpy.ops.object.shade_smooth()
    parts = [o, ellipsoid((r, r, r), a), ellipsoid((r2, r2, r2), b)]
    o = join(parts, 'capsule')
    if mat:
        o.data.materials.clear()
        o.data.materials.append(mat)
    return o


# ------------------------------------------------------------------------------------------------ the pack's guns
def load_gun(path, length_m):
    """The pack's gun, turned muzzle to +Y, up +Z, its real length; FALSE-free: the mesh with the most vertices."""
    with bpy.data.libraries.load(path, link=False) as (src, dst):
        dst.objects = list(src.objects)
    meshes = [o for o in dst.objects if o is not None and o.type == 'MESH']
    gun = max(meshes, key=lambda o: len(o.data.vertices))
    bpy.context.scene.collection.objects.link(gun)
    gun.parent = None
    gun.animation_data_clear()
    for m in list(gun.modifiers):
        if m.type == 'ARMATURE':
            gun.modifiers.remove(m)
    bpy.context.view_layer.objects.active = gun
    gun.select_set(True)
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    vs = np.array([v.co[:] for v in gun.data.vertices])
    ext = vs.max(0) - vs.min(0)
    long_axis = 0 if ext[0] > ext[1] else 1
    # the length along +Y
    if long_axis == 0:
        gun.data.transform(Matrix.Rotation(math.radians(90), 4, 'Z'))
    vs = np.array([v.co[:] for v in gun.data.vertices])
    y0, y1 = vs[:, 1].min(), vs[:, 1].max()
    L = y1 - y0

    def zext(lo, hi):
        sel = vs[(vs[:, 1] >= lo) & (vs[:, 1] <= hi)]
        return (sel[:, 2].max() - sel[:, 2].min()) if len(sel) else 0

    # the muzzle is the thinner end: to +Y
    if zext(y0, y0 + 0.06 * L) < zext(y1 - 0.06 * L, y1):
        gun.data.transform(Matrix.Rotation(math.radians(180), 4, 'Z'))
    vs = np.array([v.co[:] for v in gun.data.vertices])
    y1 = vs[:, 1].max()
    bore = np.median(vs[vs[:, 1] > y1 - 0.04 * L][:, 2])
    # down is where the most hangs from the bore (the magazine, the grip, the stock's drop)
    if (vs[:, 2].max() - bore) > (bore - vs[:, 2].min()):
        gun.data.transform(Matrix.Rotation(math.radians(180), 4, 'Y'))
    vs = np.array([v.co[:] for v in gun.data.vertices])
    s = length_m / L
    gun.data.transform(Matrix.Scale(s, 4))
    vs = np.array([v.co[:] for v in gun.data.vertices])
    y1 = vs[:, 1].max()
    bore = float(np.median(vs[vs[:, 1] > y1 - 0.04 * length_m][:, 2]))
    gun.data.transform(Matrix.Translation((-(vs[:, 0].max() + vs[:, 0].min()) / 2, -y1, -bore)))  # muzzle at y=0, bore z=0
    smooth_by_angle(gun)
    return gun


def smooth_by_angle(obj, deg=35.0):
    bpy.ops.object.select_all(action='DESELECT')
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj
    try:
        bpy.ops.object.shade_smooth_by_angle(angle=math.radians(deg))
    except Exception:
        for p in obj.data.polygons:
            p.use_smooth = False


def section(obj, frac_from_muzzle, length_m, half=0.025):
    """(min z, max z) of the gun at that fraction of its length back from the muzzle."""
    y = -frac_from_muzzle * length_m
    zs = [v.co.z for v in obj.data.vertices if abs(v.co.y - y) < half]
    return (min(zs), max(zs)) if zs else (-0.05, 0.02)


# ------------------------------------------------------------------------------------------------ guns built here
def build_rpg7():
    st, wd = material('rpgsteel', (0.07, 0.075, 0.06), 0.6, 0.45), wood()
    green = material('warhead', (0.12, 0.16, 0.08), 0.2, 0.5)
    parts = [cyl(0.021, 0.95, (0, -0.55, 0), mat=st),                       # the tube
             cyl(0.021, 0.14, (0, -1.07, 0), mat=st, r2=0.045),            # the rear venturi flare
             cyl(0.032, 0.26, (0, -0.42, 0), mat=wd),                       # the wooden heat guard
             cyl(0.025, 0.06, (0, -0.10, 0), mat=st),                       # the muzzle ring
             cyl(0.042, 0.10, (0, 0.03, 0), mat=green),                     # the warhead's bulb
             cyl(0.042, 0.16, (0, 0.16, 0), mat=green, r2=0.006),           # its nose
             cyl(0.016, 0.12, (0, -0.03, 0), mat=green),                    # its stem into the tube
             box((0.022, 0.05, 0.10), (0, -0.48, -0.065), wd, rot=(math.radians(-15), 0, 0), bevel=0.006),   # rear grip
             box((0.022, 0.05, 0.09), (0, -0.30, -0.06), wd, rot=(math.radians(-10), 0, 0), bevel=0.006),    # fore grip
             box((0.03, 0.10, 0.045), (-0.045, -0.46, 0.03), st, bevel=0.005),                              # the optic
             cyl(0.011, 0.05, (-0.045, -0.395, 0.035), mat=st)]
    return join(parts, 'rpg7'), 1.25, (0.48, 0.30)       # length, (grip, fore) as fractions back from the muzzle


def build_launcher(color, name):
    """The American / Chinese anti-tank launcher: a fat tube with its sight unit on the left and a grip under it."""
    body = material(name + 'body', color, 0.1, 0.55)
    dark = material(name + 'dark', (0.03, 0.03, 0.03), 0.3, 0.5)
    parts = [cyl(0.06, 1.05, (0, -0.525, 0), mat=body),
             cyl(0.066, 0.08, (0, -0.04, 0), mat=dark),
             cyl(0.066, 0.08, (0, -1.01, 0), mat=dark),
             box((0.07, 0.22, 0.10), (-0.10, -0.52, 0.02), dark, bevel=0.01),         # the sight unit
             cyl(0.03, 0.05, (-0.10, -0.39, 0.04), mat=dark),
             box((0.03, 0.05, 0.11), (0, -0.55, -0.11), dark, rot=(math.radians(-14), 0, 0), bevel=0.008),
             box((0.03, 0.05, 0.10), (0, -0.33, -0.10), dark, rot=(math.radians(-8), 0, 0), bevel=0.008)]
    return join(parts, name), 1.05, (0.53, 0.32)


def build_minigun():
    black = material('minigunblack', (0.03, 0.03, 0.03), 0.7, 0.35)
    gray = gray_steel()
    parts = []
    for k in range(6):
        a = 2 * math.pi * k / 6
        parts.append(cyl(0.008, 0.55, (0.022 * math.cos(a), -0.28, 0.022 * math.sin(a)), mat=gray, verts=12))
    parts += [cyl(0.035, 0.03, (0, -0.06, 0), mat=black),
              cyl(0.035, 0.03, (0, -0.30, 0), mat=black),
              cyl(0.06, 0.28, (0, -0.68, 0), mat=black),                  # the motor housing
              box((0.03, 0.30, 0.03), (0, -0.66, 0.10), black, bevel=0.006),   # the carry handle
              box((0.03, 0.03, 0.08), (0, -0.54, 0.065), black),
              box((0.03, 0.03, 0.08), (0, -0.78, 0.065), black),
              box((0.03, 0.05, 0.12), (0, -0.74, -0.11), black, rot=(math.radians(-12), 0, 0), bevel=0.008),  # the grip
              box((0.03, 0.04, 0.10), (0, -0.52, -0.10), black, bevel=0.008),
              box((0.14, 0.10, 0.06), (0.10, -0.70, -0.02), material('feedchute', (0.15, 0.13, 0.08), 0.3, 0.6), bevel=0.01)]
    return join(parts, 'minigun'), 0.85, (0.88, 0.62)


def build_qbz95():
    olive = material('qbzolive', (0.07, 0.085, 0.055), 0.0, 0.6)
    st = steel()
    parts = [cyl(0.009, 0.16, (0, -0.08, 0), mat=st),                          # the barrel
             cyl(0.013, 0.05, (0, -0.02, 0), mat=st),                          # the flash hider
             box((0.05, 0.58, 0.08), (0, -0.45, -0.012), olive, bevel=0.012),  # the body
             box((0.05, 0.12, 0.05), (0, -0.18, -0.02), olive, bevel=0.012),   # the handguard nose
             box((0.018, 0.34, 0.016), (0, -0.44, 0.058), olive, bevel=0.005),  # the carry handle's bar
             box((0.018, 0.025, 0.04), (0, -0.29, 0.04), olive),
             box((0.018, 0.025, 0.04), (0, -0.60, 0.04), olive),
             box((0.028, 0.045, 0.11), (0, -0.33, -0.10), olive, rot=(math.radians(-14), 0, 0), bevel=0.008),  # pistol grip
             box((0.028, 0.06, 0.14), (0, -0.52, -0.11), material('qbzmag', (0.03, 0.035, 0.03), 0.1, 0.5),
                 rot=(math.radians(10), 0, 0), bevel=0.006),                   # the magazine (behind the grip)
             box((0.05, 0.03, 0.12), (0, -0.74, -0.02), material('qbzpad', (0.02, 0.02, 0.02), 0, 0.8), bevel=0.01)]
    return join(parts, 'qbz95'), 0.76, (0.43, 0.24)


def add_scope(obj, at_y, z, length=0.30, r=0.021):
    dark = material('scope', (0.02, 0.02, 0.02), 0.5, 0.35)
    parts = [obj, cyl(r, length, (0, at_y, z), mat=dark),
             cyl(r * 1.45, 0.07, (0, at_y + length * 0.45, z), mat=dark, r2=r),
             cyl(r * 1.3, 0.06, (0, at_y - length * 0.45, z), mat=dark, r2=r),
             box((0.012, 0.03, z - 0.02), (0, at_y + 0.06, z / 2 + 0.005), dark),
             box((0.012, 0.03, z - 0.02), (0, at_y - 0.06, z / 2 + 0.005), dark)]
    return join(parts, obj.name)


# ------------------------------------------------------------------------------------------------ hands
def hands(grip, fore, glove_c, sleeve_c, one_hand=False):
    """The right hand round the pistol grip at `grip` (x, y, z, gun-local), the left under the fore end at `fore`."""
    glove = material('glove%.2f' % glove_c[0], glove_c, 0.0, 0.75)
    sleeve = material('sleeve%.2f' % sleeve_c[0], sleeve_c, 0.0, 0.9)
    gx, gy, gz = grip
    parts = []
    # the right hand: the palm on the grip's right, the fingers round its front onto its left, the trigger finger
    parts.append(ellipsoid((0.034, 0.048, 0.055), (gx + 0.024, gy - 0.008, gz), glove, rot=(math.radians(-14), 0, 0)))
    for k in range(4):
        z = gz + 0.027 - k * 0.019
        y = gy + 0.028 - k * 0.004
        parts.append(capsule((gx + 0.03, y - 0.01, z), (gx - 0.018, y + 0.012, z - 0.004), 0.0095, glove))
        parts.append(capsule((gx - 0.018, y + 0.012, z - 0.004), (gx - 0.03, y - 0.012, z - 0.006), 0.009, glove))
    parts.append(capsule((gx - 0.022, gy + 0.02, gz + 0.026), (gx - 0.026, gy + 0.07, gz + 0.03), 0.0085, glove))   # trigger finger, along the guard
    parts.append(capsule((gx + 0.03, gy - 0.02, gz + 0.02), (gx + 0.028, gy + 0.03, gz + 0.03), 0.01, glove))     # the thumb, on the far side
    parts.append(capsule((gx + 0.03, gy - 0.05, gz - 0.06), (gx + 0.16, gy - 0.40, gz - 0.30), 0.036, sleeve, 0.06))  # forearm
    parts.append(capsule((gx + 0.026, gy - 0.035, gz - 0.035), (gx + 0.04, gy - 0.07, gz - 0.08), 0.034, glove, 0.036))  # wrist
    if not one_hand:
        fx, fy, fz = fore
        parts.append(ellipsoid((0.04, 0.06, 0.026), (fx + 0.004, fy, fz - 0.018), glove))
        for k in range(4):
            y = fy + 0.036 - k * 0.022
            parts.append(capsule((fx - 0.02, y, fz - 0.02), (fx - 0.032, y + 0.004, fz + 0.022), 0.0092, glove))
            parts.append(capsule((fx - 0.032, y + 0.004, fz + 0.022), (fx - 0.022, y + 0.006, fz + 0.042), 0.0085, glove))
        parts.append(capsule((fx + 0.03, fy + 0.01, fz - 0.01), (fx + 0.036, fy + 0.05, fz + 0.02), 0.01, glove))  # thumb
        parts.append(capsule((fx + 0.01, fy - 0.03, fz - 0.04), (fx - 0.22, fy - 0.36, fz - 0.42), 0.034, sleeve, 0.058))
        parts.append(capsule((fx + 0.008, fy - 0.02, fz - 0.03), (fx - 0.01, fy - 0.06, fz - 0.07), 0.031, glove, 0.033))
    return join(parts, 'hands')


# ------------------------------------------------------------------------------------------------ the scene
def reset():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.render.engine = 'BLENDER_EEVEE'
    scene.render.resolution_x, scene.render.resolution_y = FRAME_W, FRAME_H
    scene.render.film_transparent = True
    scene.render.image_settings.file_format = 'PNG'
    scene.render.image_settings.color_mode = 'RGBA'
    world = bpy.data.worlds.new('w')
    world.use_nodes = True
    world.node_tree.nodes['Background'].inputs[0].default_value = (0.42, 0.45, 0.5, 1)
    world.node_tree.nodes['Background'].inputs[1].default_value = 0.45
    scene.world = world
    cam_data = bpy.data.cameras.new('eye')
    cam_data.sensor_fit = 'HORIZONTAL'
    cam_data.angle = HFOV
    cam_data.clip_start = 0.01
    cam = bpy.data.objects.new('eye', cam_data)
    cam.rotation_euler = (math.radians(90), 0, 0)    # looking along +Y, up +Z
    scene.collection.objects.link(cam)
    scene.camera = cam
    sun = bpy.data.objects.new('sun', bpy.data.lights.new('sun', 'SUN'))
    sun.data.energy = 2.4
    sun.data.angle = math.radians(8)
    sun.rotation_euler = (math.radians(50), math.radians(-25), math.radians(-30))
    scene.collection.objects.link(sun)
    fill = bpy.data.objects.new('fill', bpy.data.lights.new('fill', 'AREA'))
    fill.data.energy = 8
    fill.data.size = 1.0
    fill.location = (-0.6, 0.2, -0.3)
    fill.rotation_euler = (math.radians(100), math.radians(-60), 0)
    scene.collection.objects.link(fill)
    return scene, cam


def place(objs, at, yaw_deg, pitch_deg, roll_deg=0.0):
    """The gun and the hands (gun-local: muzzle along +Y, the grip hand at the origin) into the eye's view."""
    rig = bpy.data.objects.new('rig', None)
    bpy.context.scene.collection.objects.link(rig)
    for o in objs:
        o.parent = rig
    rig.location = at
    rig.rotation_euler = (math.radians(pitch_deg), math.radians(roll_deg), math.radians(yaw_deg))
    return rig


def write_tga(path, rgba, w, h):
    """rgba: h x w x 4 floats, row 0 the picture's bottom (Blender's order): written bottom-up (TGA's default)."""
    px = (np.clip(rgba, 0, 1) * 255 + 0.5).astype(np.uint8)
    bgra = px[:, :, [2, 1, 0, 3]]
    header = bytes([0, 0, 2, 0, 0, 0, 0, 0, 0, 0, 0, 0, w & 255, w >> 8, h & 255, h >> 8, 32, 8])
    with open(path, 'wb') as f:
        f.write(header)
        f.write(bgra.tobytes())


def render(name, scene, cam, muzzle_world):
    tmp = os.path.join(OUT, '_' + name + '.png')
    scene.render.filepath = tmp
    bpy.ops.render.render(write_still=True)
    img = bpy.data.images.load(tmp)
    w, h = img.size
    px = np.array(img.pixels[:], dtype=np.float32).reshape(h, w, 4)
    # Blender's pixels are straight (not premultiplied) in the saved PNG
    ys, xs = np.nonzero(px[:, :, 3] > 0.004)
    x0, x1, y0, y1 = xs.min(), xs.max() + 1, ys.min(), ys.max() + 1
    crop = px[y0:y1, x0:x1]
    write_tga(os.path.join(OUT, name + '.tga'), crop, x1 - x0, y1 - y0)
    os.remove(tmp)
    bpy.data.images.remove(img)
    m = world_to_camera_view(scene, cam, muzzle_world)
    mx, my = m.x * FRAME_W, (1.0 - m.y) * FRAME_H
    top = FRAME_H - y1                         # the crop's top row, counted from the frame's top
    print('RENDERED', name, 'crop', x0, top, x1 - x0, y1 - y0, 'muzzle', round(mx), round(my))
    return '%s %d %d %d %d %d %d %d %d' % (name, x0, top, x1 - x0, y1 - y0, FRAME_W, FRAME_H, round(mx), round(my))


# ------------------------------------------------------------------------------------------------ the weapons
# name: (source (.blend name or builder), length m, (grip, fore) fractions back from the muzzle or None, look, extra)
SPECS = {
    'ak47_gla':      ('ak47', 0.88, (0.70, 0.40), 'gla', {}),
    'ak47_china':    ('ak47', 0.88, (0.70, 0.40), 'china', {}),
    'm4_usa':        ('m4', 0.84, (0.69, 0.38), 'usa', {}),
    'qbz95_china':   ('build_qbz95', None, None, 'china', {'at': ((0.18, 0.74, -0.22), 4.0, 3.0)}),
    'svd_gla':       ('dragunov', 1.22, (0.66, 0.42), 'gla', {}),
    'sniper_usa':    ('mosin9130', 1.20, (0.70, 0.44), 'usa', {'scope': True, 'stock': (0.08, 0.10, 0.07)}),
    'pistol_gla':    ('m1911', 0.22, None, 'gla', {'pistol': True}),
    'pistol_usa':    ('m1911', 0.22, None, 'usa', {'pistol': True}),
    'rpg7_gla':      ('build_rpg7', None, None, 'gla', {'at': ((0.24, 0.66, -0.17), 4.0, 2.0)}),
    'launcher_usa':  ('build_launcher_usa', None, None, 'usa', {'at': ((0.30, 0.80, -0.20), 4.0, 2.0)}),
    'launcher_china': ('build_launcher_china', None, None, 'china', {'at': ((0.30, 0.80, -0.20), 4.0, 2.0)}),
    'minigun_china': ('build_minigun', None, None, 'china', {'at': ((0.24, 0.80, -0.32), 6.0, 4.0)}),
}


def make(name, smallarms):
    src, length, fracs, look, extra = SPECS[name]
    scene, cam = reset()
    if src.startswith('build_'):
        if src == 'build_rpg7':
            gun, length, fracs = build_rpg7()
        elif src == 'build_launcher_usa':
            gun, length, fracs = build_launcher((0.16, 0.17, 0.10), 'launcherusa')
        elif src == 'build_launcher_china':
            gun, length, fracs = build_launcher((0.10, 0.15, 0.09), 'launcherchina')
        elif src == 'build_minigun':
            gun, length, fracs = build_minigun()
        else:
            gun, length, fracs = build_qbz95()
        bpy.ops.object.select_all(action='DESELECT')
    else:
        gun = load_gun(os.path.join(smallarms, src + '.blend'), length)
        stock = extra.get('stock')
        remap_materials(gun, material('synthstock', stock, 0, 0.7) if stock else None)
        if extra.get('scope'):
            gun = add_scope(gun, -0.66 * length, 0.046, 0.26, 0.014)
    pistol = extra.get('pistol', False)
    if pistol:
        lo, hi = section(gun, 0.80, length, 0.02)
        grip = (0.0, -0.80 * length, (lo + 0.0) / 2)
        fore = grip
    else:
        g, f = fracs
        lo, _ = section(gun, g, length)
        flo, _ = section(gun, f, length)
        grip = (0.0, -g * length, lo * 0.55)
        fore = (0.0, -f * length, flo - 0.004)
    glove_c, sleeve_c = LOOKS[look]
    h = hands(grip, fore, glove_c, sleeve_c, one_hand=pistol)
    # gun-local: the grip hand at the origin
    for o in (gun, h):
        o.data.transform(Matrix.Translation((-grip[0], -grip[1], -grip[2])))
    muzzle_local = Vector((0.0, -grip[1], -grip[2]))
    if 'at' in extra:
        at, yaw, pitch = extra['at']
    elif pistol:
        at, yaw, pitch = (0.11, 0.60, -0.17), 4.0, 1.5
    elif extra.get('launcher'):
        at, yaw, pitch = (0.20, 0.50, -0.12), 4.0, 2.0     # on the shoulder: high, the tube past the eye
    elif extra.get('heavy'):
        at, yaw, pitch = (0.20, 0.55, -0.24), 7.0, 4.0
    else:
        at, yaw, pitch = (0.17, 0.70, -0.235), 4.0, 3.5
    rig = place([gun, h], at, yaw, pitch)
    bpy.context.view_layer.update()
    muzzle_world = rig.matrix_world @ muzzle_local
    return render(name, scene, cam, muzzle_world)


def main():
    argv = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else []
    if not argv:
        print('usage: blender --background --factory-startup --python tools/render_viewmodels.py -- <smallarms dir> [names]')
        return 1
    smallarms = argv[0]
    names = argv[1:] or list(SPECS.keys())
    os.makedirs(OUT, exist_ok=True)
    listing = os.path.join(OUT, 'weapons.txt')
    lines = {}
    if os.path.exists(listing):
        for ln in open(listing):
            if ln.strip() and not ln.startswith('#'):
                lines[ln.split()[0]] = ln.strip()
    for n in names:
        lines[n] = make(n, smallarms)
    with open(listing, 'w') as f:
        f.write('# name  crop_x crop_y crop_w crop_h  frame_w frame_h  muzzle_x muzzle_y   (tools/render_viewmodels.py; the frame is\n')
        f.write('# the first person\'s whole view, 70 degrees across; the picture is the crop at crop_x, crop_y in it)\n')
        for n in sorted(lines):
            f.write(lines[n] + '\n')
    return 0


if __name__ == '__main__':
    main()
