# Aperçu : rend les arbres de assets.glb côte à côte (Cycles) dans blender/preview.png
import bpy, os, math
D = os.path.dirname(os.path.abspath(__file__))
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=os.path.join(D, '..', 'assets.glb'))
names = ['Spruce1', 'Spruce2', 'ScotsPine', 'Oak1', 'Oak2', 'Birch']
mat = bpy.data.materials.new('vc')
nt = mat.node_tree
ca = nt.nodes.new('ShaderNodeVertexColor')
nt.links.new(ca.outputs['Color'], nt.nodes['Principled BSDF'].inputs['Base Color'])
nt.nodes['Principled BSDF'].inputs['Roughness'].default_value = 1
for o in bpy.data.objects:
    if o.type != 'MESH': continue
    if o.name in names:
        o.location = (names.index(o.name) * 4.2 - 10.5, 0, 0)
        o.data.materials.clear(); o.data.materials.append(mat)
        ca.layer_name = o.data.color_attributes[0].name
    else:
        o.hide_render = True
bpy.ops.mesh.primitive_plane_add(size=60)
g = bpy.context.active_object
gm = bpy.data.materials.new('g'); g.data.materials.append(gm)
gm.node_tree.nodes['Principled BSDF'].inputs['Base Color'].default_value = (.12, .2, .06, 1)
bpy.ops.object.light_add(type='SUN', rotation=(math.radians(60), 0, math.radians(-40)))
bpy.context.active_object.data.energy = 3
bpy.context.active_object.data.color = (1, .8, .6)
w = bpy.data.worlds.new('w'); bpy.context.scene.world = w
w.node_tree.nodes['Background'].inputs['Color'].default_value = (.5, .55, .8, 1)
bpy.ops.object.camera_add(location=(0, -17, 3.2), rotation=(math.radians(86), 0, 0))
cam = bpy.context.active_object; cam.data.lens = 24
sc = bpy.context.scene; sc.camera = cam
sc.render.engine = 'CYCLES'; sc.cycles.samples = 24; sc.cycles.device = 'CPU'
sc.render.resolution_x, sc.render.resolution_y = 1400, 560
sc.render.filepath = os.path.join(D, 'preview.png')
bpy.ops.render.render(write_still=True)
