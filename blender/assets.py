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

def finish(name, bm, color_fn, recalc=True):
    """Crée l'objet ; color_fn(face_center, normal, tag) -> couleur sRGB par face."""
    if recalc:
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
# ---------- arbres : vraie structure de branches ----------
def orient(f, inside):
    """Tourne la face vers l'extérieur (loin du point `inside`)."""
    f.normal_update()
    if (f.calc_center_median() - inside).dot(f.normal) < 0:
        f.normal_flip()

def frame(d, prev=None):
    if prev is None:
        up = Vector((0, 0, 1)) if abs(d.z) < .9 else Vector((1, 0, 0))
        n = d.cross(up).normalized()
    else:
        n = (prev - d * prev.dot(d))
        n = n.normalized() if n.length > 1e-6 else d.cross(Vector((1, 0, 0))).normalized()
    return n, d.cross(n)

def tube(bm, pts, radii, sides, tag=1):
    """Tube effilé le long d'une ligne brisée (tronc, branche), pointe fermée."""
    rings, n = [], None
    for i, p in enumerate(pts):
        d = (pts[min(i + 1, len(pts) - 1)] - pts[max(i - 1, 0)]).normalized()
        n, b = frame(d, n)
        rings.append([bm.verts.new(p + (n * math.cos(k / sides * math.tau) + b * math.sin(k / sides * math.tau)) * radii[i]) for k in range(sides)])
    for i in range(len(rings) - 1):
        c = (pts[i] + pts[i + 1]) / 2
        for k in range(sides):
            f = bm.faces.new((rings[i][k], rings[i][(k + 1) % sides], rings[i + 1][(k + 1) % sides], rings[i + 1][k]))
            f.material_index = tag
            orient(f, c)
    tip = bm.verts.new(pts[-1] + d * radii[-1] * 2.5)
    for k in range(sides):
        f = bm.faces.new((rings[-1][k], rings[-1][(k + 1) % sides], tip))
        f.material_index = tag
        orient(f, pts[-1])

def rvec(a=1.0):
    return Vector((random.uniform(-a, a), random.uniform(-a, a), random.uniform(-a, a)))

def path(start, d, length, segs, wander, lift, droop=0.0):
    pts, p = [start.copy()], start.copy()
    for i in range(segs):
        d = (d + rvec(wander) + Vector((0, 0, lift - droop * (i + 1) / segs))).normalized()
        p = p + d * length / segs
        pts.append(p.copy())
    return pts, d

def spread(d, angle):
    """Direction écartée de `d` d'un angle donné, dans un azimut aléatoire."""
    n, b = frame(d)
    a = random.random() * math.tau
    return (d * math.cos(angle) + (n * math.cos(a) + b * math.sin(a)) * math.sin(angle)).normalized()

def leaf_clump(bm, c, r, sq, tag):
    before = set(bm.faces)
    blob(bm, c, r, 2, .4, sq, 1.4)
    for f in bm.faces:
        if f not in before:
            f.material_index = tag

def deciduous(name, seed, height, trunk_r, kids, angle, clump_r, sq, palette, bark_fn, slender=False):
    """Feuillu : tronc qui se divise, branches qui montent, touffes de feuilles irrégulières."""
    random.seed(seed)
    bm = bmesh.new()
    pts, d = path(Vector((0, 0, 0)), Vector((0, 0, 1)), height, 4, .12, .05)
    tube(bm, pts, [trunk_r * (1 - i * .16) for i in range(len(pts))], 7)
    ends = []
    def grow(start, d, length, radius, depth):
        pts, d = path(start, d, length, 3, .25, .12)
        tube(bm, pts, [radius * (1 - i * .22) for i in range(len(pts))], 5 if depth == 0 else 4)
        if depth == 1:
            ends.append((pts[-1], d)); return
        ends.append((pts[2], d)) if random.random() < .5 else None
        for _ in range(2 + (random.random() < .4)):
            grow(pts[-1] - d * .1, spread(d, math.radians(random.uniform(25, 45))), length * .62, radius * .55, depth + 1)
    # départs de branches : au sommet et un peu plus bas sur le tronc
    for i in range(kids):
        base = pts[-1] if i == 0 else pts[random.choice([2, 3])]
        grow(base, spread(Vector((0, 0, 1)), math.radians(angle + random.uniform(-10, 10))),
             height * (.42 if slender else .5) * random.uniform(.8, 1.1), trunk_r * .6, 0)
    tags = []
    for k, (p, d) in enumerate(ends):
        r = clump_r * random.uniform(.75, 1.15)
        leaf_clump(bm, p + d * r * .35 + Vector((0, 0, r * .25)), r, sq, 10 + k % 5)
    top = max(v.co.z for v in bm.verts)
    dark, light, warm = palette
    shade = [random.uniform(-.08, .08) for _ in range(5)]
    def col(c, n, t):
        if t == 1: return bark_fn(c, n)
        k = max(0, min(1, .12 + (c.z / top) * .5 + max(0, n.z) * .35 + shade[t - 10] + random.random() * .1))
        cc = mix(dark, light, k)
        return mix(cc, warm, max(0, n.x * .6 - n.y * .5) * .18)
    return finish(name, bm, col, recalc=False)

def oak_bark(c, n):
    return mix(hexcol(0x4a3526), hexcol(0x6e5440), random.random())

def birch_bark(c, n):
    if noise.noise(Vector((c.x * 3, c.y * 3, c.z * 9))) > .35: return hexcol(0x2b2622)
    return mix(hexcol(0xd9d4c8), hexcol(0xf2efe6), random.random())

def pine_bark(c, n):
    return mix(hexcol(0x5a3a28), hexcol(0xa8643a), min(1, c.z / 4.5))

def spruce(name, seed, height, maxlen):
    """Épicéa : tronc droit, étages de branches tombantes en rameaux plats et dentelés."""
    random.seed(seed)
    bm = bmesh.new()
    tube(bm, [Vector((0, 0, 0)), Vector((0, 0, height * .5)), Vector((0, 0, height))], [.2, .12, .03], 6)
    z, z0, w = .9, .9, 0
    while z < height - .35:
        t = (z - z0) / (height - z0)
        n = random.choice((6, 7, 7, 8))
        off = random.random() * math.tau
        for i in range(n):
            a = off + i / n * math.tau + random.uniform(-.3, .3)
            L = maxlen * (1 - t) ** .85 * random.uniform(.75, 1.2) + .25
            d = Vector((math.cos(a), math.sin(a), 0))
            frond(bm, Vector((0, 0, z + random.uniform(-.08, .08))), d, L, random.uniform(.25, .45), 10 + w % 5)
            w += 1
        z += random.uniform(.26, .36)
    # flèche au sommet
    before = set(bm.faces)
    tube(bm, [Vector((0, 0, height - .7)), Vector((0, 0, height - .1))], [.09, .03], 5, tag=10)
    dark, light = hexcol(0x1d4630), hexcol(0x4c8a4c)
    shade = [random.uniform(-.1, .1) for _ in range(5)]
    def col(c, nn, t):
        if t == 1: return hexcol(0x4a3a30, .2)
        r = math.hypot(c.x, c.y)
        k = max(0, min(1, .25 + r * .25 + nn.z * .25 + c.z / height * .2 + shade[t - 10] + random.random() * .1))
        return mix(dark, light, k)
    return finish(name, bm, col, recalc=False)

def frond(bm, base, d, L, droop, tag, up=False):
    """Rameau plat en losange : arête sur le dessus, bords qui tombent, pointe relevée."""
    side = Vector((-d.y, d.x, 0)).normalized() if not up else Vector((1, 0, 0))
    upv = Vector((0, 0, 1)) if not up else Vector((0, -1, 0))
    st = []
    for u, wf in ((0, .15), (.33, .5), (.68, .38)):
        dz = -droop * L * (u * 1.6 - u * u) if not up else 0
        c = base + d * L * u + upv * dz + rvec(.04)
        w = L * wf * random.uniform(.85, 1.15)
        st.append((c, [c + upv * w * .4, c + side * w - upv * w * .35, c - upv * w * .2, c - side * w - upv * w * .35]))
    tipc = base + d * L + upv * (-droop * L * .45 if not up else 0)
    vs = [[bm.verts.new(p) for p in ring] for _, ring in st]
    tip = bm.verts.new(tipc)
    for i in range(len(vs) - 1):
        c = (st[i][0] + st[i + 1][0]) / 2
        for k in range(4):
            f = bm.faces.new((vs[i][k], vs[i][(k + 1) % 4], vs[i + 1][(k + 1) % 4], vs[i + 1][k]))
            f.material_index = tag
            orient(f, c)
    for k in range(4):
        f = bm.faces.new((vs[-1][k], vs[-1][(k + 1) % 4], tip))
        f.material_index = tag
        orient(f, st[-1][0])

def scots_pine(name, seed, height):
    """Pin sylvestre : long tronc nu un peu penché, couronne aplatie en parasol."""
    random.seed(seed)
    bm = bmesh.new()
    pts, d = path(Vector((0, 0, 0)), Vector((.08, 0, 1)), height, 5, .07, .02)
    tube(bm, pts, [.2, .17, .14, .12, .09, .06], 7)
    ends = []
    for i in range(5):
        start = pts[-1 - (i % 3)]
        bp, bd = path(start, spread(Vector((0, 0, 1)), math.radians(random.uniform(45, 70))), random.uniform(1.0, 1.6), 3, .2, .2)
        tube(bm, bp, [.08, .06, .04, .03], 4)
        ends.append(bp[-1])
    ends.append(pts[-1])
    for k, p in enumerate(ends):
        leaf_clump(bm, p + Vector((0, 0, .2)), random.uniform(.75, 1.05), .45, 10 + k % 5)
    dark, light = hexcol(0x22493a), hexcol(0x4f7f52)
    def col(c, n, t):
        if t == 1: return pine_bark(c, n)
        return mix(dark, light, max(0, min(1, .3 + n.z * .4 + random.random() * .15)))
    return finish(name, bm, col, recalc=False)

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
AO_MIN = {'Grass': .7, 'Reed': .6, 'Oak1': .6, 'Oak2': .6, 'Birch': .6, 'ScotsPine': .55}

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
        spruce('Spruce1', 1, 5.6, 1.45), spruce('Spruce2', 2, 4.6, 1.25), scots_pine('ScotsPine', 12, 4.6),
        deciduous('Oak1', 3, 2.2, .24, 3, 38, .95, .8, (hexcol(0x2f6a2c), hexcol(0x8cc052), hexcol(0xc8b050)), oak_bark),
        deciduous('Oak2', 13, 2.6, .22, 4, 32, .85, .85, (hexcol(0x36702e), hexcol(0x9ac85a), hexcol(0xd0a848)), oak_bark),
        deciduous('Birch', 21, 3.4, .13, 6, 28, .42, .95, (hexcol(0x5a8a32), hexcol(0xb8d870), hexcol(0xe0c860)), birch_bark, True),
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
