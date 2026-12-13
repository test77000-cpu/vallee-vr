# Calcule l'image du sol (ground.jpg) avec Blender/Cycles : couleurs du terrain (herbe, terre,
# sable, roche, sentiers), éclairage du soleil couchant, ombres des arbres, menhirs et rochers,
# lumière du ciel et lueur du feu. Le téléphone n'a plus qu'à afficher l'image.
# Prérequis : assets.glb à jour, puis `node blender/dump.js` (positions des objets).
# Usage : python blender/terrain.py [résolution]   (pip install bpy pillow)
import bpy, json, math, os, sys, time
import numpy as np
from mathutils import Matrix, Vector
from PIL import Image

D = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(D, '..')
RES = int(sys.argv[-1]) if sys.argv[-1].isdigit() else 2048
SIZE = 120.0  # côté du terrain en mètres (comme dans index.html)
rng = np.random.default_rng(5)

# ---------- relief : même fonction H que dans index.html ----------
LAKE, HILL, FIRE, MOUND = (14, -26, 9), (-24, -30), (0, -9), (9, -1, 3)

def sm(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)

def H(x, z):
    y = 1.6 + np.sin(x * .07) * np.cos(z * .06) * 1.1 + np.sin(x * .19 + z * .11) * .4 + np.cos(z * .23 - x * .05) * .25
    r = np.hypot(x, z)
    y = y + 11 * sm(38, 64, r)
    y = y + 4 * np.exp(-((x - HILL[0]) ** 2 + (z - HILL[1]) ** 2) / 160)
    y = y + MOUND[2] * (1 - sm(2.2, 9, np.hypot(x - MOUND[0], z - MOUND[1])))
    d = np.hypot(x - LAKE[0], z - LAKE[1])
    t = sm(LAKE[2] - 1, LAKE[2] + 3, d)
    return y * t - 3.6 * (1 - t)

def lin(c):  # couleur hexadécimale sRGB -> linéaire
    c = np.array([(c >> 16) & 255, (c >> 8) & 255, c & 255]) / 255
    return np.where(c <= .04045, c / 12.92, ((c + .055) / 1.055) ** 2.4)

def vnoise(cells):
    """Bruit lisse (valeur interpolée) sur RES x RES, `cells` cellules par côté."""
    g = rng.random((cells + 2, cells + 2))
    t = np.linspace(0, cells, RES, endpoint=False)
    i = t.astype(int); f = t - i; f = f * f * (3 - 2 * f)
    a = g[i][:, i]; b = g[i][:, i + 1]; c = g[i + 1][:, i]; d = g[i + 1][:, i + 1]
    fx, fy = f[None, :], f[:, None]
    return (a * (1 - fx) + b * fx) * (1 - fy) + (c * (1 - fx) + d * fx) * fy

def fbm(c0, oct=4):
    return sum(vnoise(c0 * 2 ** k) * .5 ** k for k in range(oct)) / sum(.5 ** k for k in range(oct))

# ---------- couleurs du sol ----------
def albedo():
    v = (np.arange(RES) + .5) / RES
    X = v[None, :] * SIZE - SIZE / 2           # x (three) par colonne
    Z = -(v[:, None] * SIZE - SIZE / 2)        # rangée 0 = bas de l'image = z = +60
    Y = H(X, Z)
    gy, gx = np.gradient(Y, SIZE / RES)
    slope = np.hypot(gx, gy)
    n1, n2, n3 = fbm(6), fbm(24), vnoise(160)
    c = (lin(0x456a2c)[None, None] * (1 - n1[..., None]) + lin(0x6a8c3e)[None, None] * n1[..., None])
    c = c * (.82 + .36 * n3[..., None])                                   # touffes
    dry = sm(.6, .78, n2)[..., None] * .55
    c = c * (1 - dry) + lin(0xa3a04e) * dry                               # herbe sèche
    flowers = (vnoise(420) > .955) & (n1 > .55)
    c[flowers] = c[flowers] * .6 + lin(0xe8c8d8) * .4                    # petites fleurs
    rock = (sm(.8, 1.1, slope) * .9 + sm(.45, .9, n2) * sm(.5, .8, slope) * .5)[..., None]  # roche sur les pentes raides
    c = c * (1 - rock) + (lin(0x8a8478) * (.85 + .3 * n2[..., None])) * rock
    sand = ((1 - sm(.15, .6, Y)) * (1 - sm(LAKE[2] + 3, LAKE[2] + 6, np.hypot(X - LAKE[0], Z - LAKE[1]))))[..., None]  # plage du lac
    c = c * (1 - sand) + (lin(0xcdb27a) * (.9 + .2 * n3[..., None])) * sand
    wet = (1 - sm(-1.2, -.1, Y))[..., None]
    c = c * (1 - wet) + lin(0x6f6248) * wet                               # fond du lac
    # sentiers de terre entre les lieux
    paths = [[(0, 2), (0, -6.6)], [(1.6, -11.2), (2.6, -17.5), (3.2, -25.8)],
             [(-2.1, -10.4), (-9.5, -16.5), (-18.8, -24.6)], [(2.2, -7.9), (4.8, -5.4), (6.4, -3.8)]]
    dist = np.full(Y.shape, 1e9)
    for pl in paths:
        for (ax, az), (bx, bz) in zip(pl, pl[1:]):
            dx, dz = bx - ax, bz - az
            t = np.clip(((X - ax) * dx + (Z - az) * dz) / (dx * dx + dz * dz), 0, 1)
            dist = np.minimum(dist, np.hypot(X - ax - t * dx, Z - az - t * dz))
    w = .55 + .35 * (n2 - .5) + .15 * (n3 - .5)
    p = (1 - sm(w - .25, w + .2, dist))[..., None]
    c = c * (1 - p) + (lin(0x6e5a44) * (.85 + .3 * n3[..., None])) * p
    # terre battue et cendres autour du feu
    fd = np.hypot(X - FIRE[0], Z - FIRE[1])
    bare = (1 - sm(2.0, 2.9 + .4 * n2, fd))[..., None]
    c = c * (1 - bare) + lin(0x7d6448) * bare
    ash = (1 - sm(.5, 1.1, fd))[..., None]
    c = c * (1 - ash) + lin(0x2e2a28) * ash
    # herbe rase à l'intérieur du cercle de pierres
    hd = (1 - sm(4.2, 5.2, np.hypot(X - HILL[0], Z - HILL[1])))[..., None] * .5
    c = c * (1 - hd) + lin(0x8fb35a) * hd
    return np.clip(c, 0, 1)

# ---------- scène Blender ----------
def C(m):  # matrice three.js (colonnes) -> Blender (Z vers le haut)
    M = Matrix([[m[0], m[4], m[8], m[12]], [m[1], m[5], m[9], m[13]], [m[2], m[6], m[10], m[14]], [0, 0, 0, 1]])
    S = Matrix(((1, 0, 0, 0), (0, 0, -1, 0), (0, 1, 0, 0), (0, 0, 0, 1)))
    return S @ M @ S.inverted()

def main():
    t0 = time.time()
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene
    place = json.load(open(os.path.join(D, 'placement.json')))
    # terrain : grille fine, UV = position (comme la PlaneGeometry de three.js)
    N = 240
    me = bpy.data.meshes.new('Terrain')
    xs = np.linspace(-SIZE / 2, SIZE / 2, N + 1)
    verts = [(x, y, float(H(x, -y))) for y in xs for x in xs]
    faces = [(j * (N + 1) + i, j * (N + 1) + i + 1, (j + 1) * (N + 1) + i + 1, (j + 1) * (N + 1) + i) for j in range(N) for i in range(N)]
    me.from_pydata(verts, [], faces)
    uv = me.uv_layers.new(name='UV')
    for l in me.loops:
        co = me.vertices[l.vertex_index].co
        uv.data[l.index].uv = ((co.x + SIZE / 2) / SIZE, (co.y + SIZE / 2) / SIZE)
    terrain = bpy.data.objects.new('Terrain', me)
    sc.collection.objects.link(terrain)
    # couleurs
    alb = albedo()
    img = bpy.data.images.new('Albedo', RES, RES, float_buffer=True)
    img.colorspace_settings.name = 'Linear Rec.709'
    img.pixels.foreach_set(np.concatenate([alb, np.ones((RES, RES, 1))], 2).astype(np.float32).ravel())
    out = bpy.data.images.new('Bake', RES, RES, float_buffer=True)
    out.colorspace_settings.name = 'Linear Rec.709'
    mat = bpy.data.materials.new('Sol')
    nt = mat.node_tree
    bsdf = nt.nodes['Principled BSDF']
    bsdf.inputs['Roughness'].default_value = 1
    ti = nt.nodes.new('ShaderNodeTexImage'); ti.image = img
    nt.links.new(ti.outputs['Color'], bsdf.inputs['Base Color'])
    to = nt.nodes.new('ShaderNodeTexImage'); to.image = out
    nt.nodes.active = to
    me.materials.append(mat)
    # objets qui portent ombre (l'herbe est trop fine pour compter)
    bpy.ops.import_scene.gltf(filepath=os.path.join(ROOT, 'assets.glb'))
    meshes = {o.name: o.data for o in bpy.data.objects if o.type == 'MESH' and o.name != 'Terrain'}
    for o in [o for o in bpy.data.objects if o.name in meshes]:
        bpy.data.objects.remove(o)
    grey = bpy.data.materials.new('Objets')
    grey.node_tree.nodes['Principled BSDF'].inputs['Base Color'].default_value = (.18, .2, .12, 1)
    n = 0
    for name, mats in place['objects'].items():
        if name in ('Grass', 'Reed') or name not in meshes:
            continue
        meshes[name].materials.clear(); meshes[name].materials.append(grey)
        for m in mats:
            o = bpy.data.objects.new(name, meshes[name]); o.matrix_world = C(m)
            sc.collection.objects.link(o); n += 1
    print(n, 'objets portent ombre')
    # soleil couchant (un peu plus haut que dans la page, pour des ombres longues mais pas infinies)
    sun = bpy.data.lights.new('Soleil', 'SUN')
    sun.energy, sun.color, sun.angle = 4.5, (1, .72, .5), math.radians(2.5)
    so = bpy.data.objects.new('Soleil', sun); sc.collection.objects.link(so)
    toward = Vector((.55, 1, .24)).normalized()  # vers le soleil, en coordonnées Blender
    so.rotation_euler = (-toward).to_track_quat('-Z', 'Y').to_euler()
    # ciel : lumière lilas venue d'en haut
    w = bpy.data.worlds.new('Ciel'); sc.world = w
    w.node_tree.nodes['Background'].inputs['Color'].default_value = (.5, .46, .75, 1)
    w.node_tree.nodes['Background'].inputs['Strength'].default_value = .8
    # lueur du feu de camp
    fx, fy, fz = place['fire']
    fire = bpy.data.lights.new('Feu', 'POINT')
    fire.energy, fire.color, fire.shadow_soft_size = 260, (1, .45, .15), .3
    fo = bpy.data.objects.new('Feu', fire); fo.location = (fx, -fz, fy + .7); sc.collection.objects.link(fo)
    # calcul
    sc.render.engine = 'CYCLES'
    sc.cycles.device = 'CPU'
    sc.cycles.samples = 48 if RES >= 2048 else 24
    sc.render.bake.use_pass_direct = sc.render.bake.use_pass_indirect = sc.render.bake.use_pass_color = True
    sc.render.bake.margin = 8
    for o in sc.objects: o.select_set(False)
    terrain.select_set(True); bpy.context.view_layer.objects.active = terrain
    bpy.ops.object.bake(type='DIFFUSE')
    px = np.empty(RES * RES * 4, np.float32); out.pixels.foreach_get(px)
    lit = px.reshape(RES, RES, 4)[..., :3]
    # exposition : même luminosité moyenne que la couleur de base, en gardant les contrastes
    lum = lambda a: (a * [.2126, .7152, .0722]).sum(-1)
    lit = lit * (np.median(lum(alb)) * .8 / np.median(lum(lit)))
    lit = lit / (1 + np.maximum(0, lit - .8) * .6)   # adoucit les zones trop claires (feu)
    s = np.where(lit <= .0031308, lit * 12.92, 1.055 * np.power(np.maximum(lit, 0), 1 / 2.4) - .055)
    Image.fromarray((np.clip(s, 0, 1)[::-1] * 255 + .5).astype(np.uint8)).save(os.path.join(ROOT, 'ground.jpg'), quality=88, optimize=True)
    print('ground.jpg', RES, 'px en', round(time.time() - t0), 's')

main()
