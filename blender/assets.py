# Génère les modèles 3D de la vallée (assets.glb) avec Blender.
# Usage : python assets.py  (avec le module bpy installé : pip install bpy)
#   ou    blender -b -P assets.py
# Chaque modèle a son origine au pied (Z = 0), sauf la bûche (centrée), des couleurs par sommet
# et une occlusion ambiante calculée par Cycles et multipliée dans ces couleurs.
import bpy, bmesh, math, random, os
from mathutils import Vector, noise

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'assets.glb')
random.seed(11)

def reset():
    bpy.ops.wm.read_factory_settings(use_empty=True)

def srgb2lin(c):
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4

def hexcol(h, j=0.0):
    r, g, b = ((h >> 16) & 255) / 255, ((h >> 8) & 255) / 255, (h & 255) / 255
    k = 1 + (random.random() - .5) * j
    return (min(1, r * k), min(1, g * k), min(1, b * k))

def mix(a, b, t):
    return tuple(a[i] + (b[i] - a[i]) * t for i in range(3))

# ---------- géométrie ----------
def cone_tier(bm, z0, r, h, n, droop, star, twist):
    """Étage de sapin : jupe en étoile, pointes tombantes, dessous creux."""
    rim, mid, under = [], [], []
    for i in range(n):
        a = i / n * math.tau + twist
        tip = i % 2 == 0
        rr = r * (1 if tip else star) * (0.9 + random.random() * 0.2)
        zz = z0 - (droop if tip else 0) + (random.random() - .5) * 0.08
        rim.append(bm.verts.new((math.cos(a) * rr, math.sin(a) * rr, zz)))
        am = a + math.pi / n
        rm = r * 0.52 * (0.9 + random.random() * 0.2)
        mid.append(bm.verts.new((math.cos(am) * rm, math.sin(am) * rm, z0 + h * 0.5 + (random.random() - .5) * 0.1)))
        ru = r * 0.28
        under.append(bm.verts.new((math.cos(a) * ru, math.sin(a) * ru, z0 + 0.22)))
    top = bm.verts.new((random.random() * .05, random.random() * .05, z0 + h))
    for i in range(n):
        j = (i + 1) % n
        bm.faces.new((rim[i], rim[j], mid[i]))
        bm.faces.new((mid[i], rim[j], mid[j]))
        bm.faces.new((mid[i], mid[j], top))
        bm.faces.new((rim[j], rim[i], under[i], under[j]))

def blob(bm, center, radius, sub, amp, sq=1.0, freq=1.6):
    ret = bmesh.ops.create_icosphere(bm, subdivisions=sub, radius=radius)
    off = Vector((random.random() * 50, random.random() * 50, random.random() * 50))
    for v in ret['verts']:
        d = v.co.normalized()
        k = 1 + amp * noise.noise(d * freq + off)
        v.co = Vector((v.co.x * k, v.co.y * k, v.co.z * k * sq)) + Vector(center)
    return ret['verts']

def chisel(bm, cuts, keep):
    """Taille la forme par des plans aléatoires : faces planes de roche."""
    for _ in range(cuts):
        nrm = Vector((random.uniform(-1, 1), random.uniform(-1, 1), random.uniform(-.4, 1))).normalized()
        geom = bm.verts[:] + bm.edges[:] + bm.faces[:]
        far = max(v.co.dot(nrm) for v in bm.verts)
        co = nrm * far * keep
        bmesh.ops.bisect_plane(bm, geom=geom, plane_co=co, plane_no=nrm, clear_outer=True)
        edges = [e for e in bm.edges if e.is_boundary]
        if edges:
            bmesh.ops.edgeloop_fill(bm, edges=edges)

def finish(name, bm, color_fn):
    """Crée l'objet ; color_fn(face_center, normal, tag) -> couleur sRGB par face."""
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    ob = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(ob)
    base = me.color_attributes.new('Base', 'FLOAT_COLOR', 'CORNER')
    for p in me.polygons:
        c = color_fn(p.center, p.normal, p.material_index)
        for li in p.loop_indices:
            base.data[li].color = (*c, 1)
    return ob

# ---------- modèles ----------
def pine(name, tiers, seed):
    random.seed(seed)
    bm = bmesh.new()
    # tronc
    bmesh.ops.create_cone(bm, cap_ends=True, segments=6, radius1=0.2, radius2=0.08, depth=1.8,
                          matrix=__import__('mathutils').Matrix.Translation((0, 0, 0.9)))
    for f in bm.faces: f.material_index = 1
    z, r = 0.75, 1.45
    for i in range(tiers):
        h = 1.35 - i * 0.12
        cone_tier(bm, z, r, h, 10, 0.28 - i * 0.04, 0.68, random.random())
        z += h * 0.58
        r *= 0.74
    for f in bm.faces:
        if f.material_index != 1: f.material_index = 0
    dark, light = hexcol(0x2a5e35), hexcol(0x62a052)
    bark = hexcol(0x5b3d2a)
    top = z + 0.8
    def col(c, n, t):
        if t == 1: return hexcol(0x5b3d2a, .2)
        k = max(0, min(1, c.z / top)) * .6 + max(0, n.z) * .3 + random.random() * .12
        return mix(dark, light, k)
    return finish(name, bm, col)

def broadleaf(name, seed):
    random.seed(seed)
    import mathutils
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, segments=6, radius1=0.22, radius2=0.12, depth=2.2,
                          matrix=mathutils.Matrix.Translation((0, 0, 1.1)))
    for ang, tilt in ((0.4, .6), (2.6, .5), (4.4, .55)):
        m = mathutils.Matrix.Translation((0, 0, 1.6)) @ mathutils.Matrix.Rotation(ang, 4, 'Z') @ mathutils.Matrix.Rotation(tilt, 4, 'Y') @ mathutils.Matrix.Translation((0, 0, .5))
        bmesh.ops.create_cone(bm, cap_ends=False, segments=5, radius1=0.09, radius2=0.04, depth=1.0, matrix=m)
    for f in bm.faces: f.material_index = 1
    for c, rad in (((0, 0, 3.2), 1.35), ((.75, .3, 2.6), 1.0), ((-.7, .4, 2.7), 1.0), ((.1, -.75, 2.8), 1.05), ((0, .2, 3.9), .9)):
        before = set(bm.faces)
        blob(bm, c, rad, 2, .35, .85)
        for f in bm.faces:
            if f not in before: f.material_index = 0
    dark, light, warm = hexcol(0x2f6a2c), hexcol(0x8cc052), hexcol(0xc8b050)
    def col(c, n, t):
        if t == 1: return hexcol(0x6a4b35, .2)
        k = max(0, n.z) * .5 + (c.z - 2) * .18 + random.random() * .15
        k = max(0, min(1, k))
        cc = mix(dark, light, k)
        # reflets dorés côté soleil couchant (+X, -Y)
        s = max(0, n.x * .6 - n.y * .5)
        return mix(cc, warm, s * .2)
    return finish(name, bm, col)

def rock(name, seed, sq=.7):
    random.seed(seed)
    bm = bmesh.new()
    blob(bm, (0, 0, 0), 1.0, 3, .3, sq, 1.2)
    chisel(bm, 7, .78)
    bmesh.ops.bisect_plane(bm, geom=bm.verts[:] + bm.edges[:] + bm.faces[:], plane_co=(0, 0, -.25 * sq), plane_no=(0, 0, -1), clear_outer=True)
    bmesh.ops.edgeloop_fill(bm, edges=[e for e in bm.edges if e.is_boundary])
    bmesh.ops.translate(bm, verts=bm.verts, vec=(0, 0, .25 * sq))
    bmesh.ops.dissolve_limit(bm, angle_limit=math.radians(4), verts=bm.verts, edges=bm.edges)
    bmesh.ops.triangulate(bm, faces=bm.faces)
    for f in bm.faces: f.material_index = 0
    g1, g2, moss = hexcol(0x8f8880), hexcol(0xb3aba0), hexcol(0x5f7a3a)
    def col(c, n, t):
        cc = mix(g1, g2, random.random())
        if n.z > .55 and c.z > .25: cc = mix(cc, moss, .55 + random.random() * .3)
        return cc
    return finish(name, bm, col)

def menhir(name, seed):
    random.seed(seed)
    import mathutils
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1)
    bmesh.ops.subdivide_edges(bm, edges=bm.edges[:], cuts=3, use_grid_fill=True)
    for v in bm.verts:
        z = v.co.z + .5
        w = 1 - z * .35
        n = noise.noise(v.co * 3 + Vector((seed, 0, 0))) * .12
        v.co = Vector((v.co.x * .9 * w + n, v.co.y * .6 * w + n * .5, z * 3.2))
    bmesh.ops.bisect_plane(bm, geom=bm.verts[:] + bm.edges[:] + bm.faces[:], plane_co=(0, 0, 3.0),
                           plane_no=Vector((random.uniform(-.5, .5), random.uniform(-.3, .3), 1)).normalized(), clear_outer=True)
    bmesh.ops.edgeloop_fill(bm, edges=[e for e in bm.edges if e.is_boundary])
    for _ in range(3):
        nrm = Vector((random.uniform(-1, 1), random.uniform(-1, 1), random.uniform(0, .6))).normalized()
        far = max(v.co.dot(nrm) for v in bm.verts)
        bmesh.ops.bisect_plane(bm, geom=bm.verts[:] + bm.edges[:] + bm.faces[:], plane_co=nrm * far * .85, plane_no=nrm, clear_outer=True)
        bmesh.ops.edgeloop_fill(bm, edges=[e for e in bm.edges if e.is_boundary])
    bmesh.ops.triangulate(bm, faces=bm.faces)
    for f in bm.faces: f.material_index = 0
    g1, g2, moss, lichen = hexcol(0x9d968c), hexcol(0xc2bab0), hexcol(0x56703a), hexcol(0xd8c27a)
    def col(c, n, t):
        cc = mix(g1, g2, random.random())
        if c.z < .5: cc = mix(cc, moss, .6 * (1 - c.z / .5) + random.random() * .2)
        elif noise.noise(c * 2.5) > .35: cc = mix(cc, lichen, .5)
        return cc
    return finish(name, bm, col)

def bush(name, seed):
    random.seed(seed)
    bm = bmesh.new()
    for c, r in (((0, 0, .45), .6), ((.45, .1, .35), .45), ((-.4, .2, .35), .45), ((0, -.4, .32), .4)):
        blob(bm, c, r, 2, .3, .85)
    for f in bm.faces: f.material_index = 0
    dark, light = hexcol(0x355e2c), hexcol(0x6f9a42)
    flower = hexcol(0xe58a9a)
    def col(c, n, t):
        cc = mix(dark, light, max(0, min(1, n.z * .5 + c.z * .5 + random.random() * .2)))
        if n.z > .3 and random.random() < .08: cc = flower
        return cc
    return finish(name, bm, col)

def grass(name, seed, blades=9, hgt=.55):
    random.seed(seed)
    bm = bmesh.new()
    for i in range(blades):
        a = random.random() * math.tau
        d = Vector((math.cos(a), math.sin(a), 0))
        side = Vector((-d.y, d.x, 0)) * (.035 + random.random() * .02)
        base = d * random.random() * .12
        h = hgt * (.6 + random.random() * .6)
        lean = .15 + random.random() * .25
        p0a, p0b = bm.verts.new(base - side), bm.verts.new(base + side)
        m = base + d * lean * .4 * h + Vector((0, 0, h * .55))
        p1a, p1b = bm.verts.new(m - side * .6), bm.verts.new(m + side * .6)
        tip = bm.verts.new(base + d * lean * h + Vector((0, 0, h)))
        bm.faces.new((p0a, p0b, p1b, p1a))
        bm.faces.new((p1a, p1b, tip))
    for f in bm.faces: f.material_index = 0
    dark, light, dry = hexcol(0x4a7a30), hexcol(0xa2cc62), hexcol(0xc9b26a)
    def col(c, n, t):
        k = max(0, min(1, c.z / hgt))
        cc = mix(dark, light, k)
        return mix(cc, dry, .12 * random.random())
    return finish(name, bm, col)

def log(name, seed):
    random.seed(seed)
    import mathutils
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, segments=9, radius1=.5, radius2=.5, depth=1,
                          matrix=mathutils.Matrix.Rotation(math.pi / 2, 4, 'Y'))
    for v in bm.verts:
        r = Vector((0, v.co.y, v.co.z))
        k = 1 + noise.noise(v.co * 4) * .08
        v.co.y *= k; v.co.z *= k
    for f in bm.faces: f.material_index = 0
    bark, bark2, wood = hexcol(0x4e3423), hexcol(0x6b4a32), hexcol(0xd2a46c)
    def col(c, n, t):
        if abs(n.x) > .8: return wood
        return mix(bark, bark2, random.random())
    return finish(name, bm, col)  # bûche centrée sur l'origine, axe X

# ---------- occlusion ambiante ----------
AO_MIN = {'Grass': .7, 'Reed': .6}

def bake_ao(ob):
    me = ob.data
    ao = me.color_attributes.new('AO', 'FLOAT_COLOR', 'CORNER')
    me.color_attributes.active_color = ao
    mat = bpy.data.materials.new(ob.name + '_m')
    me.materials.append(mat)
    for o in bpy.context.scene.objects: o.select_set(False)
    ob.select_set(True)
    bpy.context.view_layer.objects.active = ob
    bpy.ops.object.bake(type='AO', target='VERTEX_COLORS')
    vals = [d.color[0] for d in ao.data]
    print(ob.name, 'AO', round(min(vals), 2), round(sum(vals) / len(vals), 2), round(max(vals), 2))
    base = me.color_attributes['Base']
    out = me.color_attributes.new('Col', 'FLOAT_COLOR', 'CORNER')
    for i in range(len(me.loops)):
        a = ao.data[i].color[0]
        lo = AO_MIN.get(ob.name, .45)  # garde de la lumière dans les creux
        a = lo + (1 - lo) * a
        b = base.data[i].color
        # stocké en linéaire, comme le veut glTF
        out.data[i].color = (srgb2lin(b[0] * a), srgb2lin(b[1] * a), srgb2lin(b[2] * a), 1)
    me.color_attributes.remove(me.color_attributes['AO'])
    me.color_attributes.remove(me.color_attributes['Base'])
    me.color_attributes.active_color = me.color_attributes['Col']
    me.color_attributes.render_color_index = 0
    # matériau : couleur des sommets
    nt = mat.node_tree
    bsdf = nt.nodes.get('Principled BSDF')
    ca = nt.nodes.new('ShaderNodeVertexColor')
    ca.layer_name = 'Col'
    nt.links.new(ca.outputs['Color'], bsdf.inputs['Base Color'])
    bsdf.inputs['Roughness'].default_value = 1

def main():
    reset()
    sc = bpy.context.scene
    sc.render.engine = 'CYCLES'
    sc.cycles.samples = 64
    sc.cycles.device = 'CPU'
    sc.render.bake.use_selected_to_active = False
    sc.world = bpy.data.worlds.new('W')
    # sol pour l'occlusion au pied des objets
    bpy.ops.mesh.primitive_plane_add(size=20)
    ground = bpy.context.active_object
    ground.name = 'GroundAO'
    objs = [
        pine('Pine1', 4, 1), pine('Pine2', 5, 2), broadleaf('Oak', 3),
        rock('Rock1', 4), rock('Rock2', 5, .55), menhir('Menhir', 6),
        bush('Bush', 7), grass('Grass', 8), grass('Reed', 9, 7, 1.3), log('Log', 10),
    ]
    for o in objs:
        # chaque modèle cuit seul sur le sol
        for p in objs: p.hide_render = p is not o
        bake_ao(o)
        print('cuit', o.name, len(o.data.polygons), 'faces')
    bpy.data.objects.remove(ground)
    for o in objs: o.hide_render = False
    bpy.ops.export_scene.gltf(filepath=OUT, export_format='GLB', use_selection=False,
                              export_vertex_color='ACTIVE', export_normals=False,
                              export_texcoords=False, export_materials='NONE', export_apply=True)
    print('exporté', os.path.abspath(OUT))

main()
