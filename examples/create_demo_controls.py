"""Run in Blender's Text Editor with an armature selected.

Adds a separate Demo interface to RigsData. Does not create bones/constraints
or overwrite an existing Demo definition. Apply controls and drivers in the UI.
"""
import bpy

arm = bpy.context.object
if arm is None or arm.type != 'ARMATURE':
    raise RuntimeError('Select an armature first.')
data = bpy.context.scene.objects.get('RigsData')
if data is None:
    data = bpy.data.objects.new('RigsData', None)
    bpy.context.scene.collection.objects.link(data)
    data.empty_display_type = 'PLAIN_AXES'
    data.hide_render = True
elif data.type != 'EMPTY':
    raise RuntimeError('RigsData exists but is not an Empty.')
if any(key == 'Rig.Demo' or key.startswith('Rig.Demo.') for key in data.keys()):
    raise RuntimeError('Rig.Demo already exists. Choose another ID or use the builder.')

data['Rig.Demo'] = arm
tab = 'Rig.Demo.Tab.Main'
data[tab] = 'Example controls. Edit these definitions in Rig Control Building.'
data[tab + '.Label'] = 'Main'

amount = tab + '.Config.Amount'
data[amount] = '@Object::DemoAmount'
for key, value in {'Label': 'Amount', 'Type': 'FLOAT', 'Default': 0.0,
                   'Min': 0.0, 'Max': 1.0, 'Group': 'Demo', 'Order': 0}.items():
    data[amount + '.' + key] = value

flag = tab + '.Config.Flag'
data[flag] = '@Object::DemoFlag'
for key, value in {'Label': 'Enabled', 'Type': 'BOOL', 'Default': False,
                   'Group': 'Demo', 'Order': 1}.items():
    data[flag + '.' + key] = value

bone = arm.data.bones.get('Root') or next(iter(arm.data.bones), None)
if bone is not None:
    selector = tab + '.Bone.Root'
    data[selector] = bone.name
    data[selector + '.Label'] = 'Select root control'
    data[selector + '.Group'] = 'Demo'
    data[selector + '.Order'] = 2

if hasattr(bpy.context.scene, 'rigdata_rig'):
    bpy.context.scene.rigdata_rig = 'Demo'
    bpy.context.scene.rigdata_tab = 'Main'
print('Demo definitions created. Use Rig Controls > Setup > Apply controls and drivers.')
