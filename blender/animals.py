# Modélise les animaux de la vallée (animals.glb) avec Blender : une girafe, un cheval et un diplodocus.
# Usage : python animals.py  (avec le module bpy installé : pip install bpy)
#   ou    blender -b -P animals.py
#
# Chaque animal est un squelette d'articulations (objets vides : hanches, genoux, cou, tête, queue)
# portant des pièces de corps. Une pièce est faite de formes simples qui se chevauchent (ellipsoïdes,
# capsules), fusionnées en une seule surface organique (remaillage par voxels), adoucie puis allégée.
# Couleurs par sommet (robe, taches, crinière, sabots…) et occlusion ambiante cuite par Cycles avec
# l'animal entier posé sur le sol. La page relit les articulations dans le fichier et les anime.
#
# Repère : on décrit tout dans celui de la page (x à gauche de l'animal, y en haut, z vers l'avant) ;
# Blender est en Z vers le haut : (x, y, z) page = (x, -z, y) Blender. L'export glTF fait la conversion inverse.
import bpy, bmesh, math, random, os
from mathutils import Vector, Matrix, noise

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'animals.glb')
random.seed(5)
C = Matrix(((1, 0, 0, 0), (0, 0, -1, 0), (0, 1, 0, 0), (0, 0, 0, 1)))  # page -> Blender
CI = C.inverted()
FACE_K = .45  # finesse générale (le téléphone dessine 9 animaux, deux fois pour la stéréo)

def srgb2lin(c):
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4

def hexcol(h):
    return (((h >> 16) & 255) / 255, ((h >> 8) & 255) / 255, (h & 255) / 255)

def mix(a, b, t):
    return tuple(a[i] + (b[i] - a[i]) * t for i in range(3))

def mul(a, k):
    return tuple(min(1, a[i] * k) for i in range(3))

def Rx(a):
    return Matrix.Rotation(a, 4, 'X')

# ---------- formes de base (dans le repère de la pièce, coordonnées page) ----------
class Ell:
    def __init__(s, tag, c, r, rx=0.0):
        s.tag, s.c, s.r, s.rx = tag, Vector(c), Vector(r), rx
    def build(s, bm):
        m = Matrix.Translation(s.c) @ Rx(s.rx) @ Matrix.Diagonal((*s.r, 1))
        bmesh.ops.create_uvsphere(bm, u_segments=20, v_segments=14, radius=1, matrix=C @ m)
    def dist(s, p):  # < 1 à l'intérieur
        q = Rx(-s.rx) @ (p - s.c)
        return Vector((q.x / s.r.x, q.y / s.r.y, q.z / s.r.z)).length
    def rmin(s):
        return min(s.r)

class Cap:  # capsule effilée de a (rayon ra) à b (rayon rb)
    def __init__(s, tag, a, b, ra, rb):
        s.tag, s.a, s.b, s.ra, s.rb = tag, Vector(a), Vector(b), ra, rb
    def build(s, bm):
        d = s.b - s.a
        rot = Vector((0, 0, 1)).rotation_difference(d.normalized()).to_matrix().to_4x4()
        m = Matrix.Translation((s.a + s.b) / 2) @ rot
        bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=16, radius1=s.ra, radius2=s.rb,
                              depth=d.length, matrix=C @ m)
        for c, r in ((s.a, s.ra), (s.b, s.rb)):
            bmesh.ops.create_uvsphere(bm, u_segments=16, v_segments=10, radius=r, matrix=C @ Matrix.Translation(c))
    def dist(s, p):
        d = s.b - s.a
        t = max(0, min(1, (p - s.a).dot(d) / d.length_squared))
        return (p - (s.a + d * t)).length / (s.ra + (s.rb - s.ra) * t)
    def rmin(s):
        return min(s.ra, s.rb)

# ---------- squelette ----------
class Rig:
    def __init__(s, name):
        s.name, s.objs, s.parts = name, [], []
        s.root = s.empty(name, None, (0, 0, 0), 0)
        s.W = {s.root: Matrix.Identity(4)}  # matrice monde (repère page) de chaque articulation
    def empty(s, name, parent, pos, rx):
        o = bpy.data.objects.new(name, None)
        bpy.context.scene.collection.objects.link(o)
        if parent:
            o.parent = parent
        o.location = C.to_3x3() @ Vector(pos)
        o.rotation_euler = (rx, 0, 0)  # une rotation autour de x est la même dans les deux repères
        s.objs.append(o)
        if parent:
            s.W[o] = s.W[parent] @ Matrix.Translation(pos) @ Rx(rx)
        return o
    def joint(s, name, parent, pos, rx=0.0):
        return s.empty(s.name + '_' + name, parent, pos, rx)
    def part(s, name, joint, prims, voxel, faces, color):
        """Pièce de corps rattachée à une articulation : formes fusionnées, adoucies, allégées, colorées."""
        bm = bmesh.new()
        for p in prims:
            p.build(bm)
        tmp_me = bpy.data.meshes.new('tmp')
        bm.to_mesh(tmp_me)
        bm.free()
        tmp = bpy.data.objects.new('tmp', tmp_me)
        bpy.context.scene.collection.objects.link(tmp)
        rm = tmp.modifiers.new('r', 'REMESH')
        rm.mode, rm.voxel_size, rm.adaptivity = 'VOXEL', voxel, 0
        sm = tmp.modifiers.new('s', 'SMOOTH')
        sm.factor, sm.iterations = .5, 3
        dg = bpy.context.evaluated_depsgraph_get()
        n = len(tmp.evaluated_get(dg).data.polygons)
        dec = tmp.modifiers.new('d', 'DECIMATE')
        dec.ratio = min(1, faces * FACE_K / max(1, n))  # le décimateur compte en triangles
        dg = bpy.context.evaluated_depsgraph_get()
        me = bpy.data.meshes.new_from_object(tmp.evaluated_get(dg))
        bpy.data.objects.remove(tmp)
        bpy.data.meshes.remove(tmp_me)
        full = s.name + '_' + name
        me.name = full
        ob = bpy.data.objects.new(full, me)
        bpy.context.scene.collection.objects.link(ob)
        ob.parent = joint
        W = s.W[joint]
        base = me.color_attributes.new('Base', 'FLOAT_COLOR', 'CORNER')
        for poly in me.polygons:
            for li in poly.loop_indices:
                # couleur prise au sommet (dégradés doux) ou au centre de la face (taches nettes de la girafe)
                v = poly.center if getattr(s, 'per_face', False) else me.vertices[me.loops[li].vertex_index].co
                loc = (CI @ v.to_4d()).to_3d()          # repère de la pièce (page)
                tag = min(prims, key=lambda p: p.dist(loc)).tag
                base.data[li].color = (*color((W @ loc.to_4d()).to_3d(), tag, loc), 1)
        print(full, len(me.polygons), 'faces (', n, 'avant allègement )')
        s.objs.append(ob)
        s.parts.append(ob)
        return ob

def legs(R, spec, thigh, shin):
    """spec : [(nom, x, y, z, haut, bas)] ; thigh/shin(haut|bas, côté avant?) -> formes."""
    for nm, x, y, z, up, lo in spec:
        front = nm[0] == 'F'
        hip = R.joint('hip' + nm, R.root, (x, y, z))
        knee = R.joint('knee' + nm, hip, (0, -up, 0))
        R.part('thigh' + nm, hip, thigh(up, front, x), *R.legq[0], R.color)
        R.part('shin' + nm, knee, shin(lo, front, nm), *R.legq[1], R.color)

# ---------- motif de la girafe : cellules de Voronoï (taches brunes séparées de lignes crème) ----------
def hsh(a, b, c):
    h = math.sin(a * 127.1 + b * 311.7 + c * 74.7) * 43758.5453
    return h - math.floor(h)

def cell(x, y, z):
    f1, f2, cid = 9, 9, 0
    xi, yi, zi = math.floor(x), math.floor(y), math.floor(z)
    for i in (-1, 0, 1):
        for j in (-1, 0, 1):
            for k in (-1, 0, 1):
                a, b, c = xi + i, yi + j, zi + k
                d = math.dist((a + hsh(a, b, c), b + hsh(b, c, a), c + hsh(c, a, b)), (x, y, z))
                if d < f1:
                    f2, f1, cid = f1, d, hsh(a + .5, b + .3, c + .1)
                elif d < f2:
                    f2 = d
    return f2 - f1, cid

# ---------- cheval ----------
def horse():
    R = Rig('Horse')
    coat, dark, white = hexcol(0x8a4a26), hexcol(0x2a1810), hexcol(0xeee6d6)
    def color(p, tag, loc):
        if tag == 'mane': return dark
        if tag == 'hoof': return hexcol(0x2e2620)
        if tag == 'eye': return hexcol(0x0e0808)
        if tag == 'muzzle': return hexcol(0x4a2e22)
        if tag == 'sock': return white
        if tag == 'blaze' : return white
        k = .88 + .14 * max(0, min(1, (p.y - 1.0) / .5)) + .05 * noise.noise(p * 3)
        return mul(coat, k)
    R.color = color
    R.legq = ((.018, 260), (.012, 240))
    R.part('body', R.root, [
        Ell('coat', (0, 1.28, 0), (.34, .38, .62)), Ell('coat', (0, 1.3, .52), (.3, .37, .36)),
        Ell('coat', (0, 1.36, -.52), (.34, .36, .42)), Ell('coat', (0, 1.5, .42), (.15, .16, .32)),
        Ell('coat', (.15, 1.24, .58), (.14, .3, .2)), Ell('coat', (-.15, 1.24, .58), (.14, .3, .2)),
        Ell('coat', (.17, 1.27, -.6), (.17, .3, .3)), Ell('coat', (-.17, 1.27, -.6), (.17, .3, .3)),
        Ell('coat', (0, 1.13, 0), (.3, .25, .5))], .035, 1100, color)
    def thigh(up, front, x):
        if front:
            return [Cap('coat', (0, 0, 0), (0, -up, 0), .12, .065), Ell('coat', (0, -.14, .01), (.1, .22, .12))]
        return [Cap('coat', (0, 0, -.02), (0, -up, 0), .14, .065), Ell('coat', (0, -.1, -.04), (.13, .24, .16))]
    def shin(lo, front, nm):
        t = 'sock' if nm in ('FL', 'BL') else 'coat'
        return [Cap(t, (0, 0, 0), (0, -lo + .04, 0), .055, .045), Ell(t, (0, -lo + .05, .01), (.055, .06, .06)),
                Cap(t, (0, -lo + .05, .01), (0, -lo + .1, .03), .045, .045),
                Cap('hoof', (0, -lo + .1, .03), (0, -lo - .095, .04), .055, .072)]
    legs(R, [('FL', .19, 1.15, .58, .55, .5), ('FR', -.19, 1.15, .58, .55, .5),
             ('BL', .2, 1.15, -.6, .55, .5), ('BR', -.2, 1.15, -.6, .55, .5)], thigh, shin)
    neck = R.joint('neck', R.root, (0, 1.48, .72), .62)
    R.part('neck', neck, [Ell('coat', (0, .1, 0), (.17, .26, .25)), Cap('coat', (0, .1, 0), (0, .8, 0), .2, .12),
                          Ell('mane', (0, .42, -.18), (.035, .46, .06), .1)], .016, 600, color)
    head = R.joint('head', neck, (0, .84, 0), .25)
    R.part('head', head, [
        Ell('coat', (0, .02, .1), (.1, .12, .16)), Ell('coat', (0, -.02, .3), (.075, .09, .2)),
        Ell('muzzle', (0, -.04, .5), (.078, .085, .09)), Ell('coat', (0, -.08, .13), (.09, .08, .12)),
        Ell('blaze', (0, .06, .3), (.02, .05, .17)),
        Cap('coat', (.06, .12, .02), (.08, .27, -.01), .032, .01), Cap('coat', (-.06, .12, .02), (-.08, .27, -.01), .032, .01),
        Ell('eye', (.092, .05, .17), (.024, .024, .024)), Ell('eye', (-.092, .05, .17), (.024, .024, .024)),
        Ell('mane', (0, .13, .1), (.04, .03, .09))], .008, 700, color)
    tail = R.joint('tail', R.root, (0, 1.5, -.92), .35)
    R.part('tail', tail, [Ell('mane', (0, -.08, 0), (.06, .12, .06)), Cap('mane', (0, -.12, 0), (0, -.75, -.02), .07, .035),
                          Ell('mane', (0, -.45, 0), (.075, .3, .055))], .014, 220, color)
    return R

# ---------- girafe ----------
def giraffe():
    R = Rig('Giraffe')
    R.per_face = True
    cream, leg = hexcol(0xf0dcb0), hexcol(0xe8d4a8)
    def color(p, tag, loc):
        if tag == 'coat':
            e, cid = cell(p.x * 2.5, p.y * 2.5, p.z * 2.5)
            if e < .07: return cream
            return mul(hexcol(0x9a5420), .8 + cid * .35)
        return {'leg': leg, 'mane': hexcol(0x3a2416), 'hoof': hexcol(0x2a2420), 'muzzle': hexcol(0xd8c098),
                'ossi': hexcol(0xc8a070), 'knob': hexcol(0x2a1a10), 'eye': hexcol(0x100808)}[tag]
    R.color = color
    R.legq = ((.02, 420), (.014, 260))
    R.part('body', R.root, [
        Ell('coat', (0, 2.25, 0), (.48, .52, .92), -.14), Ell('coat', (0, 2.48, .5), (.38, .42, .45)),
        Ell('coat', (0, 2.15, -.6), (.4, .4, .42)), Ell('coat', (0, 2.2, .72), (.34, .4, .3)),
        Ell('coat', (.2, 2.15, .6), (.16, .4, .25)), Ell('coat', (-.2, 2.15, .6), (.16, .4, .25)),
        Ell('coat', (.22, 2.1, -.62), (.18, .38, .3)), Ell('coat', (-.22, 2.1, -.62), (.18, .38, .3))], .03, 2600, color)
    def thigh(up, front, x):
        if front:
            return [Cap('coat', (0, 0, 0), (0, -up, 0), .13, .065), Ell('coat', (0, -.15, 0), (.12, .32, .15))]
        return [Cap('coat', (0, 0, -.02), (0, -up, 0), .15, .065), Ell('coat', (0, -.15, -.04), (.14, .36, .18))]
    def shin(lo, front, nm):
        return [Cap('leg', (0, 0, 0), (0, -lo + .06, 0), .058, .045), Ell('leg', (0, -lo + .05, .01), (.055, .06, .06)),
                Cap('hoof', (0, -lo + .04, .015), (0, -lo - .075, .03), .055, .07)]
    legs(R, [('FL', .24, 2.1, .55, 1.05, .97), ('FR', -.24, 2.1, .55, 1.05, .97),
             ('BL', .25, 2, -.62, 1, .92), ('BR', -.25, 2, -.62, 1, .92)], thigh, shin)
    neck = R.joint('neck', R.root, (0, 2.5, .72), .42)
    R.part('neck', neck, [Ell('coat', (0, .15, 0), (.24, .38, .3)), Cap('coat', (0, .3, 0), (0, 1.95, 0), .22, .12),
                          Ell('mane', (0, 1.1, -.18), (.03, .9, .05), .06)], .022, 1500, color)
    head = R.joint('head', neck, (0, 1.95, 0), .5)
    R.part('head', head, [
        Ell('coat', (0, .03, .08), (.1, .11, .15)), Ell('coat', (0, -.01, .32), (.07, .08, .22)),
        Ell('muzzle', (0, -.03, .52), (.075, .07, .08)),
        Cap('ossi', (.06, .1, .02), (.07, .28, -.04), .03, .024), Cap('ossi', (-.06, .1, .02), (-.07, .28, -.04), .03, .024),
        Ell('knob', (.07, .29, -.045), (.04, .04, .04)), Ell('knob', (-.07, .29, -.045), (.04, .04, .04)),
        Cap('leg', (.09, .07, 0), (.22, .1, -.03), .035, .014), Cap('leg', (-.09, .07, 0), (-.22, .1, -.03), .035, .014),
        Ell('eye', (.1, .05, .15), (.025, .025, .025)), Ell('eye', (-.1, .05, .15), (.025, .025, .025))], .008, 800, color)
    tail = R.joint('tail', R.root, (0, 2.45, -.9), .2)
    R.part('tail', tail, [Cap('leg', (0, 0, 0), (0, -.9, 0), .045, .022), Ell('mane', (0, -.95, 0), (.06, .14, .06))],
           .01, 200, color)
    return R

# ---------- diplodocus ----------
def diplodocus():
    R = Rig('Diplo')
    def color(p, tag, loc):
        if tag == 'eye': return hexcol(0x101008)
        if tag == 'nail': return hexcol(0xd8d0b8)
        belly = max(0, min(1, (2.8 - p.y) / 1.2))
        stripe = .8 if (math.sin(p.z * 2.6) > .55 and p.y > 3.3) else 1
        c = mix(hexcol(0x6f8058), hexcol(0xc8bf96), belly * .7)
        return mul(c, stripe * (.92 + .16 * noise.noise(p * 1.7)))
    R.color = color
    R.legq = ((.05, 360), (.04, 300))
    R.part('body', R.root, [
        Ell('skin', (0, 3, 0), (1.1, 1.15, 2.2)), Ell('skin', (0, 3.35, -.8), (.9, .9, 1.25)),
        Ell('skin', (0, 3.2, 1.2), (.9, .95, 1.0)), Ell('skin', (0, 2.6, 0), (.95, .7, 1.6)),
        Ell('skin', (.55, 2.9, -1.2), (.5, .8, .7)), Ell('skin', (-.55, 2.9, -1.2), (.5, .8, .7)),
        Ell('skin', (.5, 2.9, 1.3), (.45, .7, .55)), Ell('skin', (-.5, 2.9, 1.3), (.45, .7, .55))], .07, 1500, color)
    def thigh(up, front, x):
        if front:
            return [Cap('skin', (0, 0, 0), (0, -up, 0), .46, .32), Ell('skin', (0, -.3, 0), (.38, .65, .45))]
        return [Cap('skin', (0, 0, 0), (0, -up, 0), .5, .34), Ell('skin', (0, -.3, -.05), (.45, .75, .52))]
    def shin(lo, front, nm):
        return [Cap('skin', (0, 0, 0), (0, -lo + .15, 0), .31, .29), Ell('skin', (0, -lo + .02, .06), (.35, .16, .42)),
                Ell('nail', (.16, -lo - .05, .38), (.07, .06, .06)), Ell('nail', (0, -lo - .05, .44), (.07, .06, .06)),
                Ell('nail', (-.16, -lo - .05, .38), (.07, .06, .06))]
    legs(R, [('FL', .68, 2.8, 1.3, 1.4, 1.25), ('FR', -.68, 2.8, 1.3, 1.4, 1.25),
             ('BL', .7, 2.8, -1.2, 1.4, 1.25), ('BR', -.7, 2.8, -1.2, 1.4, 1.25)], thigh, shin)
    p = R.joint('neck0', R.root, (0, 3.3, 1.8), 1.25)
    for i in range(6):
        r0, r1 = .62 - i * .08, .62 - (i + 1) * .08
        R.part('neckseg%d' % i, p, [Cap('skin', (0, -.06, 0), (0, 1.08, 0), r0, r1)], max(.02, r1 / 6), 260, color)
        p = R.joint('neck%d' % (i + 1) if i < 5 else 'head', p, (0, 1.02, 0), -.05 if i < 5 else .25)
    R.part('head', p, [Ell('skin', (0, .05, .2), (.2, .18, .3)), Ell('skin', (0, 0, .45), (.15, .12, .2)),
                       Ell('eye', (.15, .12, .28), (.03, .03, .03)), Ell('eye', (-.15, .12, .28), (.03, .03, .03))],
           .012, 500, color)
    p = R.joint('tail0', R.root, (0, 3.25, -2), -1.72)
    for i in range(9):
        r0, r1 = .6 * .72 ** i, .6 * .72 ** (i + 1)
        R.part('tailseg%d' % i, p, [Cap('skin', (0, -.05, 0), (0, 1.05, 0), r0, r1)], max(.006, r1 / 5), 200, color)
        if i < 8:
            p = R.joint('tail%d' % (i + 1), p, (0, 1, 0), .04)
    return R

# ---------- occlusion ambiante ----------
def bake_ao(ob, lo=.55):
    me = ob.data
    ao = me.color_attributes.new('AO', 'FLOAT_COLOR', 'CORNER')
    me.color_attributes.active_color = ao
    mat = bpy.data.materials.new(ob.name + '_m')
    me.materials.append(mat)
    for o in bpy.context.scene.objects: o.select_set(False)
    ob.select_set(True)
    bpy.context.view_layer.objects.active = ob
    bpy.ops.object.bake(type='AO', target='VERTEX_COLORS')
    base = me.color_attributes['Base']
    out = me.color_attributes.new('Col', 'FLOAT_COLOR', 'CORNER')
    for i in range(len(me.loops)):
        a = lo + (1 - lo) * ao.data[i].color[0]
        b = base.data[i].color
        out.data[i].color = (srgb2lin(b[0] * a), srgb2lin(b[1] * a), srgb2lin(b[2] * a), 1)
    me.color_attributes.remove(me.color_attributes['AO'])
    me.color_attributes.remove(me.color_attributes['Base'])
    me.color_attributes.active_color = me.color_attributes['Col']
    me.color_attributes.render_color_index = 0
    me.materials.clear()

def main():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene
    sc.render.engine = 'CYCLES'
    sc.cycles.samples = 48
    sc.cycles.device = 'CPU'
    sc.render.bake.use_selected_to_active = False
    sc.world = bpy.data.worlds.new('W')
    bpy.ops.mesh.primitive_plane_add(size=60)
    ground = bpy.context.active_object
    rigs = [giraffe(), horse(), diplodocus()]
    for R in rigs:
        for other in rigs:  # chaque animal cuit seul, entier, sur le sol
            for o in other.parts: o.hide_render = other is not R
        for o in R.parts:
            bake_ao(o)
        print('cuit', R.name, sum(len(o.data.polygons) for o in R.parts), 'faces')
    bpy.data.objects.remove(ground)
    for R in rigs:
        for o in R.parts: o.hide_render = False
    bpy.ops.export_scene.gltf(filepath=OUT, export_format='GLB', use_selection=False,
                              export_vertex_color='ACTIVE', export_normals=False,
                              export_texcoords=False, export_materials='NONE', export_apply=True)
    print('exporté', os.path.abspath(OUT))

main()
