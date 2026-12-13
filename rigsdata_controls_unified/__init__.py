# Rig Data Controls Unified 1.0.0 — one Python module plus bundled logo.
from types import SimpleNamespace

"""RigsData parser and explicit, conservative driver builder. No eval/exec."""
import ast
import json
import re
from types import SimpleNamespace
import bpy
schema_MANIFEST = '_RigUI_ManagedDrivers'
schema_OWNER_PREFIX = '_RigUI_Owner.'
schema_KINDS = {'Config', 'Property', 'Bone', 'Snap', 'Space'}
schema_COMMON = {'Label', 'Description', 'Order', 'Group', 'Hidden'}
schema_SETTINGS = {'Config': schema_COMMON | {'Type', 'Default', 'Min', 'Max', 'Slider', 'ReadOnly'}, 'Property': schema_COMMON | {'Index', 'Slider', 'ReadOnly'}, 'Bone': schema_COMMON | {'Transform', 'Switch', 'ModeValue', 'SetProperty', 'SetValue'}, 'Snap': schema_COMMON | {'FKUpper', 'FKLower', 'FKEnd', 'IKUpper', 'IKLower', 'IKEnd', 'Control', 'Pole', 'Switch', 'IKValue', 'FKValue', 'Keyframes', 'PoleDistance', 'Type', 'LookAt', 'DisableOnFK', 'Preserve', 'BaseControl'}, 'Space': schema_COMMON | {'Control', 'Switch', 'ValueA', 'ValueB', 'LabelA', 'LabelB', 'Preserve', 'Keyframes'}}

def schema_data_object(scene):
    obj = scene.objects.get('RigsData')
    if obj is None or obj.type != 'EMPTY':
        raise ValueError('Create an Empty named RigsData to hold the UI definitions.')
    return obj

def schema_text(value, key):
    if not isinstance(value, str):
        raise ValueError(key + ': expected a string.')
    return value

def schema_number(value, key):
    if not isinstance(value, (int, float)) or isinstance(value, bool):
        raise ValueError(key + ': expected a number.')
    return value

def schema_order(item):
    value = item['meta'].get('Order', 0)
    return (value if isinstance(value, (int, float)) else 0, item['id'])

def schema_parse(data):
    rigs, errors = ({}, [])
    for key in data.keys():
        if not key.startswith('Rig.'):
            continue
        tokens = key.split('.')
        if len(tokens) < 2 or not all(tokens):
            errors.append(key + ': empty identifier.')
            continue
        rid = tokens[1]
        rig = rigs.setdefault(rid, {'id': rid, 'prefix': 'Rig.' + rid, 'reference': None, 'tabs': {}})
        if len(tokens) == 2:
            rig['reference'] = data[key]
            continue
        if len(tokens) < 4 or tokens[2] != 'Tab':
            errors.append(key + ': expected Rig.<id>.Tab.<tab>.')
            continue
        tab = rig['tabs'].setdefault(tokens[3], {'id': tokens[3], 'prefix': '.'.join(tokens[:4]), 'description': '', 'items': {}, 'meta': {}})
        if len(tokens) == 4:
            tab['description'] = data[key]
            continue
        if len(tokens) == 5 and tokens[4] in {'Label', 'Order'}:
            tab['meta'][tokens[4]] = data[key]
            continue
        if len(tokens) < 6 or tokens[4] not in schema_KINDS:
            errors.append(key + ': use Config, Property, Bone, Snap or Space followed by an identifier.')
            continue
        iid = tokens[4] + '.' + tokens[5]
        item = tab['items'].setdefault(iid, {'id': tokens[5], 'kind': tokens[4], 'prefix': '.'.join(tokens[:6]), 'value': None, 'meta': {}, 'drivers': {}})
        if len(tokens) == 6:
            item['value'] = data[key]
        elif tokens[6] == 'Driver':
            if item['kind'] != 'Config' or len(tokens) not in (8, 9):
                errors.append(key + ': driver definitions belong to Config.<id>.Driver.<id>.')
                continue
            driver = item['drivers'].setdefault(tokens[7], {'id': tokens[7], 'meta': {}, 'path': None, 'prefix': '.'.join(tokens[:8])})
            if len(tokens) == 8:
                driver['path'] = data[key]
            elif tokens[8] in {'Expression', 'Index'}:
                driver['meta'][tokens[8]] = data[key]
            else:
                errors.append(key + ': unknown driver setting.')
        elif len(tokens) == 7:
            if tokens[6] not in schema_SETTINGS[item['kind']]:
                errors.append(key + ': unknown setting.')
            else:
                item['meta'][tokens[6]] = data[key]
        else:
            errors.append(key + ': unexpected nested setting.')
    return (rigs, errors)

def schema_resolve_rig(rig, scene):
    ref = rig['reference']
    if isinstance(ref, bpy.types.Object):
        obj, root = (ref, '')
    elif isinstance(ref, str):
        name, sep, root = ref.partition('::')
        obj = scene.objects.get(name)
    else:
        raise ValueError(rig['prefix'] + ': set an armature Object reference or "Armature::RootBone".')
    if obj is None or obj.type != 'ARMATURE' or scene.objects.get(obj.name) != obj:
        raise ValueError(rig['prefix'] + ': armature not found in this scene.')
    if root and root not in obj.pose.bones:
        raise ValueError(rig['prefix'] + ': root bone not found: ' + root)
    return (obj, root)

def schema_config_ref(obj, root, item):
    ref = schema_text(item['value'], item['prefix'])
    if '::' in ref:
        bone, prop = ref.split('::', 1)
    else:
        bone, prop = (root, ref)
    if not prop:
        raise ValueError(item['prefix'] + ': empty property name.')
    if bone in ('@Object', ''):
        owner = obj
    else:
        owner = obj.pose.bones.get(bone)
        if owner is None:
            raise ValueError(item['prefix'] + ': missing owner bone ' + bone)
    path = (owner.path_from_id() if owner != obj else '') + '["' + bpy.utils.escape_identifier(prop) + '"]'
    return (owner, prop, path)

def schema_config_spec(obj, root, item):
    owner, prop, path = schema_config_ref(obj, root, item)
    meta = item['meta']
    value = meta.get('Default', owner.get(prop, 0.0))
    kind = meta.get('Type', 'BOOL' if isinstance(value, bool) else 'INT' if isinstance(value, int) else 'FLOAT')
    if kind not in ('BOOL', 'INT', 'FLOAT'):
        raise ValueError(item['prefix'] + ': Type must be BOOL, INT or FLOAT.')
    if not isinstance(value, (int, float, bool)):
        raise ValueError(item['prefix'] + ': Default must be numeric or boolean.')
    default = bool(value) if kind == 'BOOL' else int(value) if kind == 'INT' else float(value)
    minimum = meta.get('Min', 0 if kind != 'FLOAT' else 0.0)
    maximum = meta.get('Max', 1 if kind != 'FLOAT' else 1.0)
    if kind != 'BOOL':
        minimum = schema_number(minimum, item['prefix'] + '.Min')
        maximum = schema_number(maximum, item['prefix'] + '.Max')
        if minimum > maximum:
            raise ValueError(item['prefix'] + ': Min exceeds Max.')
        if not minimum <= default <= maximum:
            raise ValueError(item['prefix'] + ': Default is outside Min/Max.')
    if prop in owner:
        existing = owner[prop]
        expected = {'BOOL': bool, 'INT': int, 'FLOAT': float}[kind]
        if type(existing) is not expected:
            raise ValueError(item['prefix'] + ': existing property type differs; no conversion was performed.')
    description = schema_text(meta.get('Description', ''), item['prefix'] + '.Description')
    return {'owner': owner, 'prop': prop, 'path': path, 'kind': kind, 'default': default, 'min': minimum, 'max': maximum, 'description': description, 'item': item}

def schema_native_ref(obj, path, index=-1):
    path = schema_text(path, 'RNA path')
    if isinstance(index, bool) or not isinstance(index, int) or index < -1:
        raise ValueError('Index must be -1 or a nonnegative integer.')
    custom = re.search('\\[("(?:\\\\.|[^"\\\\])*")\\]$', path)
    regular = re.search('(?:^|\\.)([A-Za-z_]\\w*)$', path) if not custom else None
    if custom:
        owner_path = path[:custom.start()]
        prop = json.loads(custom.group(1))
        access = '["' + bpy.utils.escape_identifier(prop) + '"]'
    elif regular:
        owner_path = path[:regular.start()]
        prop = regular.group(1)
        access = prop
    else:
        raise ValueError('Use a full RNA property path; put array component in Index.')
    owner = obj.path_resolve(owner_path) if owner_path else obj
    value = obj.path_resolve(path)
    if index >= 0:
        if not hasattr(value, '__len__') or index >= len(value):
            raise ValueError('Array index out of range.')
        value = value[index]
    return (owner, access, value)

def schema_check_expression(expression):
    expression = schema_text(expression, 'Driver expression')
    try:
        tree = ast.parse(expression, mode='eval')
    except SyntaxError:
        raise ValueError('Invalid driver expression.')
    allowed = (ast.Expression, ast.BinOp, ast.UnaryOp, ast.Name, ast.Load, ast.Constant, ast.Add, ast.Sub, ast.Mult, ast.Div, ast.Pow, ast.Mod, ast.USub, ast.UAdd)
    if len(list(ast.walk(tree))) > 64:
        raise ValueError('Driver expression is too complex.')
    for node in ast.walk(tree):
        if not isinstance(node, allowed):
            raise ValueError('Driver expression permits only v, numbers and arithmetic.')
        if isinstance(node, ast.Name) and node.id != 'v':
            raise ValueError('Only driver variable v is available.')
        if isinstance(node, ast.Constant) and (not isinstance(node.value, (int, float)) or isinstance(node.value, bool)):
            raise ValueError('Driver constants must be numbers.')
    return expression

def schema_driver_at(obj, path, index):
    if not obj.animation_data:
        return None
    return next((f for f in obj.animation_data.drivers if f.data_path == path and f.array_index == max(index, 0)), None)

def schema_signature(fc):
    d = fc.driver
    return {'type': d.type, 'expression': d.expression, 'variables': [{'name': v.name, 'type': v.type, 'targets': [(('$SELF' if t.id == fc.id_data else t.id.name_full) if t.id else None, t.data_path) for t in v.targets]} for v in d.variables]}

def schema_manifest(data):
    raw = data.get(schema_MANIFEST, '{}')
    result = json.loads(raw)
    if not isinstance(result, dict):
        raise ValueError('Invalid managed-driver manifest.')
    return result

def schema_driver_key(rig, path, index):
    return json.dumps([rig['id'], path, max(index, 0)])

def schema_prepare(data, rig, scene):
    obj, root = schema_resolve_rig(rig, scene)
    if not obj.is_editable:
        raise ValueError('Armature object is read-only.')
    specs = []
    bindings = []
    seen = set()
    sources = set()
    owners = {}
    for tab in rig['tabs'].values():
        for item in tab['items'].values():
            if item['kind'] != 'Config':
                continue
            spec = schema_config_spec(obj, root, item)
            if spec['path'] in owners:
                raise ValueError('Two Config definitions write ' + spec['path'] + '. Use a Property entry for a second view.')
            owners[spec['path']] = spec
            specs.append(spec)
            for binding in item['drivers'].values():
                path = schema_text(binding['path'], binding['prefix'])
                index = binding['meta'].get('Index', -1)
                owner, access, value = schema_native_ref(obj, path, index)
                if owner.id_data != obj:
                    raise ValueError(binding['prefix'] + ': driver targets must belong to the armature object, not its data or another datablock. Property widgets can still display that path.')
                if not isinstance(value, (bool, int, float)):
                    raise ValueError(binding['prefix'] + ': driver target must be a numeric scalar or indexed component.')
                if access in owner.bl_rna.properties and owner.bl_rna.properties[access].is_readonly:
                    raise ValueError(binding['prefix'] + ': target is read-only.')
                expression = schema_check_expression(binding['meta'].get('Expression', 'v'))
                key = schema_driver_key(rig, path, index)
                if key in seen:
                    raise ValueError(binding['prefix'] + ': duplicate driver target.')
                seen.add(key)
                sources.add(spec['path'])
                bindings.append({'path': path, 'index': index, 'expression': expression, 'source': spec['path'], 'key': key, 'prefix': binding['prefix']})
    targets = {b['path'] for b in bindings}
    if sources & targets:
        raise ValueError('Config driver sources must not also be targets of this build (cycle or driven control).')
    managed = schema_manifest(data)
    owned_here = any((json.loads(key)[0] == rig['id'] for key in managed))
    if owned_here and data.get(schema_OWNER_PREFIX + rig['id']) != obj:
        raise ValueError('This rig ID has managed drivers on another armature. Remove them before rebinding the ID.')
    for s in specs:
        if schema_driver_at(obj, s['path'], -1):
            raise ValueError(s['item']['prefix'] + ': config source is already driven. Choose an undriven input property.')
    for b in bindings:
        fc = schema_driver_at(obj, b['path'], b['index'])
        if fc:
            record = managed.get(b['key'])
            if not record or data.get(schema_OWNER_PREFIX + rig['id']) != obj or record.get('signature') != json.loads(json.dumps(schema_signature(fc))):
                raise ValueError(b['prefix'] + ': existing driver is not owned by this definition, or was edited externally. It was not replaced.')
        if obj.animation_data and obj.animation_data.action:
            action = obj.animation_data.action
            curves = []
            for layer in getattr(action, 'layers', []):
                for strip in layer.strips:
                    if hasattr(strip, 'channelbags'):
                        for bag in strip.channelbags:
                            curves.extend(bag.fcurves)
            curves.extend(getattr(action, 'fcurves', []))
            if any((f.data_path == b['path'] and f.array_index == max(b['index'], 0) for f in curves)):
                raise ValueError(b['prefix'] + ': target already has animation keyframes.')
    return (obj, specs, bindings, managed)

def schema_apply_definitions(data, rig, scene):
    obj, specs, bindings, managed = schema_prepare(data, rig, scene)
    created = []
    added = []
    modified = []
    metadata = []
    previous_manifest = data.get(schema_MANIFEST)
    previous_owner = data.get(schema_OWNER_PREFIX + rig['id'])
    try:
        for s in specs:
            owner, prop = (s['owner'], s['prop'])
            if prop not in owner:
                owner[prop] = s['default']
                created.append((owner, prop))
            else:
                metadata.append((owner, prop, owner.id_properties_ui(prop).as_dict()))
            ui = {'description': s['description'], 'default': s['default']}
            if s['kind'] != 'BOOL':
                cast = int if s['kind'] == 'INT' else float
                ui.update(min=cast(s['min']), max=cast(s['max']), soft_min=cast(s['min']), soft_max=cast(s['max']))
            owner.id_properties_ui(prop).update(**ui)
        for b in bindings:
            fc = schema_driver_at(obj, b['path'], b['index'])
            if fc:
                modified.append((fc, fc.driver.expression, fc.driver.variables[0].targets[0].data_path))
            else:
                fc = obj.driver_add(b['path']) if b['index'] == -1 else obj.driver_add(b['path'], b['index'])
                added.append((b['path'], b['index']))
            d = fc.driver
            d.type = 'SCRIPTED'
            for var in list(d.variables):
                d.variables.remove(var)
            v = d.variables.new()
            v.name = 'v'
            v.type = 'SINGLE_PROP'
            v.targets[0].id = obj
            v.targets[0].data_path = b['source']
            d.expression = b['expression']
            managed[b['key']] = {'object': obj.name_full, 'path': b['path'], 'index': b['index'], 'signature': schema_signature(fc), 'definition': b['prefix']}
        data[schema_MANIFEST] = json.dumps(managed)
        if bindings:
            data[schema_OWNER_PREFIX + rig['id']] = obj
        obj.update_tag()
        bpy.context.view_layer.update()
    except Exception:
        for path, index in added:
            if index == -1:
                obj.driver_remove(path)
            else:
                obj.driver_remove(path, index)
        for fc, expression, source in modified:
            d = fc.driver
            for var in list(d.variables):
                d.variables.remove(var)
            v = d.variables.new()
            v.name = 'v'
            v.type = 'SINGLE_PROP'
            v.targets[0].id = obj
            v.targets[0].data_path = source
            d.expression = expression
        for owner, prop, ui in metadata:
            owner.id_properties_ui(prop).clear()
            owner.id_properties_ui(prop).update(**ui)
        for owner, prop in created:
            del owner[prop]
        if previous_manifest is None:
            if schema_MANIFEST in data:
                del data[schema_MANIFEST]
        else:
            data[schema_MANIFEST] = previous_manifest
        if previous_owner is None:
            if schema_OWNER_PREFIX + rig['id'] in data:
                del data[schema_OWNER_PREFIX + rig['id']]
        else:
            data[schema_OWNER_PREFIX + rig['id']] = previous_owner
        raise
    return (len(specs), len(bindings))

def schema_remove_managed(data, rig, scene):
    obj, _ = schema_resolve_rig(rig, scene)
    managed = schema_manifest(data)
    removed = 0
    for key, record in list(managed.items()):
        if json.loads(key)[0] != rig['id']:
            continue
        if data.get(schema_OWNER_PREFIX + rig['id']) != obj:
            raise ValueError('Managed driver armature differs from the current rig reference.')
        fc = schema_driver_at(obj, record['path'], record['index'])
        if fc and record.get('signature') != json.loads(json.dumps(schema_signature(fc))):
            raise ValueError('Managed driver was edited externally; removal stopped: ' + record['path'])
    for key, record in list(managed.items()):
        if json.loads(key)[0] != rig['id'] or data.get(schema_OWNER_PREFIX + rig['id']) != obj:
            continue
        fc = schema_driver_at(obj, record['path'], record['index'])
        if fc:
            obj.animation_data.drivers.remove(fc)
            removed += 1
        del managed[key]
    data[schema_MANIFEST] = json.dumps(managed)
    obj.update_tag()
    bpy.context.view_layer.update()
    if schema_OWNER_PREFIX + rig['id'] in data:
        del data[schema_OWNER_PREFIX + rig['id']]
    return removed

def schema_snap_spec(obj, root, item, keyframes=False):
    m = item['meta']
    mapping = {'FKUpper': 'fk_upper', 'FKLower': 'fk_lower', 'FKEnd': 'fk_end', 'IKUpper': 'ik_upper', 'IKLower': 'ik_lower', 'IKEnd': 'ik_end', 'Control': 'control', 'Pole': 'pole'}
    fields = {field: schema_text(m.get(key, ''), item['prefix'] + '.' + key) for key, field in mapping.items()}
    switch = m.get('Switch', '')
    bone, prop = ('', '')
    if switch:
        owner, prop, _ = schema_config_ref(obj, root, {'value': switch, 'prefix': item['prefix'] + '.Switch'})
        bone = owner.name if owner != obj else ''
    return SimpleNamespace(**fields, name=m.get('Label', item['id']), pole_distance=float(m.get('PoleDistance', 1)), snap_type=m.get('Type', 'LIMB'), look_at=m.get('LookAt', ''), disable_on_fk=m.get('DisableOnFK', ''), warnings=[], preserve=[n.strip() for n in m.get('Preserve', '').split(',') if n.strip()], base_control=m.get('BaseControl', ''), switch_after=bool(switch), switch_bone=bone, switch_property=prop, ik_value=m.get('IKValue', 0), fk_value=m.get('FKValue', 1), insert_keys=bool(keyframes or m.get('Keyframes', False)))

def schema_space_spec(obj, root, item):
    m = item['meta']
    owner, prop, path = schema_config_ref(obj, root, {'value': m.get('Switch', ''), 'prefix': item['prefix'] + '.Switch'})
    if prop not in owner or not isinstance(owner[prop], (bool, int, float)):
        raise ValueError('Space switch must reference an existing boolean or numeric property.')
    if schema_driver_at(obj, path, -1):
        raise ValueError('Space switch property is itself driven; use its upstream control.')
    control = schema_text(m.get('Control', ''), item['prefix'] + '.Control')
    preserve = schema_text(m.get('Preserve', ''), item['prefix'] + '.Preserve')
    names = list(dict.fromkeys([control] + [n.strip() for n in preserve.split(',') if n.strip()]))
    if any((n not in obj.pose.bones for n in names)):
        raise ValueError('Space control or preserved bone is missing.')
    return (owner, prop, names)

schema = SimpleNamespace(COMMON=schema_COMMON, KINDS=schema_KINDS, MANIFEST=schema_MANIFEST, OWNER_PREFIX=schema_OWNER_PREFIX, SETTINGS=schema_SETTINGS, apply_definitions=schema_apply_definitions, check_expression=schema_check_expression, config_ref=schema_config_ref, config_spec=schema_config_spec, data_object=schema_data_object, driver_at=schema_driver_at, driver_key=schema_driver_key, manifest=schema_manifest, native_ref=schema_native_ref, number=schema_number, order=schema_order, parse=schema_parse, prepare=schema_prepare, remove_managed=schema_remove_managed, resolve_rig=schema_resolve_rig, signature=schema_signature, snap_spec=schema_snap_spec, space_spec=schema_space_spec, text=schema_text)

import bpy
import math
from mathutils import Matrix, Vector
from bpy.props import StringProperty, BoolProperty, FloatProperty, IntProperty, CollectionProperty
core_FIELDS = ('fk_upper', 'fk_lower', 'fk_end', 'ik_upper', 'ik_lower', 'ik_end', 'control', 'pole')

def core_refresh(obj):
    obj.update_tag(refresh={'OBJECT'})
    bpy.context.view_layer.update()

def core_poses(obj, names):
    core_refresh(obj)
    evaluated = obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
    return {name: evaluated.pose.bones[name].matrix.copy() for name in names}

def core_matrix_error(actual, desired):
    location = (actual.translation - desired.translation).length
    rotation = actual.to_quaternion().rotation_difference(desired.to_quaternion()).angle
    scale = (actual.to_scale() - desired.to_scale()).length
    return (location, min(rotation, abs(2 * math.pi - rotation)), scale)

def core_raw_pose(pb):
    args = {}
    if pb.parent:
        args['parent_matrix'] = pb.parent.matrix
        args['parent_matrix_local'] = pb.parent.bone.matrix_local
    return pb.bone.convert_local_to_pose(pb.matrix_basis, pb.bone.matrix_local, **args)

def core_set_visual(obj, name, desired, strict=True):
    """Account for parenting and full-transform Child Of offsets, checking the result.

    This is not a general inverse for arbitrary rigs: fully overriding constraints
    and conflicting limits are detected as unreachable and rolled back by caller.
    """
    pb = obj.pose.bones[name]
    best_basis = pb.matrix_basis.copy()
    best_score = float('inf')
    for _ in range(12):
        actual = core_poses(obj, [name])[name]
        error = core_matrix_error(actual, desired)
        score = sum((v * v for v in error))
        if math.isfinite(score) and score < best_score:
            best_score = score
            best_basis = pb.matrix_basis.copy()
        if max(error) < 2e-05:
            return error
        raw = core_raw_pose(pb)
        effective = actual @ raw.inverted_safe()
        pb.matrix = effective.inverted_safe() @ desired
        core_refresh(obj)
    error = core_matrix_error(core_poses(obj, [name])[name], desired)
    if not all((math.isfinite(v) for v in error)):
        pb.matrix_basis = best_basis
        core_refresh(obj)
        raise ValueError('Non-finite transform encountered while positioning ' + name)
    if sum((v * v for v in error)) > best_score:
        pb.matrix_basis = best_basis
        core_refresh(obj)
        error = core_matrix_error(core_poses(obj, [name])[name], desired)
    if strict and max(error) > 0.001:
        raise ValueError('Cannot position %s (error %.5g). Check overriding constraints, limits or control mapping.' % (name, max(error)))
    return error

def core_set_position(obj, name, position, strict=True):
    """Move a widget without trying to override its tracking rotation."""
    pb = obj.pose.bones[name]
    best_basis = pb.matrix_basis.copy()
    best_error = float('inf')
    for _ in range(8):
        actual = core_poses(obj, [name])[name]
        error = (actual.translation - position).length
        if error < best_error:
            best_error = error
            best_basis = pb.matrix_basis.copy()
        if error < 2e-06:
            return error
        raw = core_raw_pose(pb)
        raw.translation += position - actual.translation
        pb.matrix = raw
        core_refresh(obj)
    error = (core_poses(obj, [name])[name].translation - position).length
    if not math.isfinite(error):
        pb.matrix_basis = best_basis
        core_refresh(obj)
        raise ValueError('Non-finite position encountered on ' + name)
    if error > best_error:
        pb.matrix_basis = best_basis
        core_refresh(obj)
        error = best_error
    if strict and error > 0.001:
        raise ValueError('Cannot position ' + name + '; check its location constraints.')
    return error

def core_move_visual(obj, name, desired, limb):
    error = core_set_visual(obj, name, desired, strict=False)
    core_control_warning(limb, name, 'Control ' + name + ' could only be matched approximately.' if max(error) > 0.001 else '')

def core_move_position(obj, name, position, limb):
    error = core_set_position(obj, name, position, strict=False)
    core_control_warning(limb, name, 'Control ' + name + ' could only be positioned approximately.' if error > 0.001 else '')

def core_control_warning(limb, name, message):
    if not hasattr(limb, 'control_warnings'):
        limb.control_warnings = {}
    if message:
        limb.control_warnings[name] = message
    else:
        limb.control_warnings.pop(name, None)

def core_validate(obj, limb):
    kind = getattr(limb, 'snap_type', 'LIMB')
    if kind not in ('LIMB', 'FINGER', 'LOOK_AT'):
        raise ValueError('Snap Type must be LIMB, FINGER or LOOK_AT.')
    required = core_FIELDS if kind == 'LIMB' else core_FIELDS[:-1] if kind == 'FINGER' else ('fk_end', 'ik_end', 'control', 'look_at')
    missing = [f for f in required if not getattr(limb, f, '') or getattr(limb, f) not in obj.pose.bones]
    if missing:
        raise ValueError('Set valid bone mappings: ' + ', '.join(missing))
    fk = [limb.fk_end] if kind == 'LOOK_AT' else [getattr(limb, f) for f in core_FIELDS[:3]]
    ik = [limb.ik_end] if kind == 'LOOK_AT' else [getattr(limb, f) for f in core_FIELDS[3:6]]
    controls = [limb.control] + ([limb.pole] if kind == 'LIMB' else [limb.look_at] if kind == 'LOOK_AT' else [])
    if len(set(fk + ik + controls)) != len(fk + ik + controls):
        raise ValueError('FK, IK result and control mappings must refer to separate bones.')
    for n in getattr(limb, 'preserve', []) + ([limb.base_control] if getattr(limb, 'base_control', '') else []):
        if n not in obj.pose.bones:
            raise ValueError('Additional control not found: ' + n)
    if getattr(limb, 'disable_on_fk', ''):
        b, sep, p = limb.disable_on_fk.partition('::')
        if not sep or b not in obj.pose.bones or p not in obj.pose.bones[b]:
            raise ValueError('DisableOnFK must reference an existing Bone::property.')
    if limb.switch_after:
        owner = obj.pose.bones.get(limb.switch_bone) if limb.switch_bone else obj
        if owner is None or limb.switch_property not in owner:
            raise ValueError('Switch property is missing. Set its owner/key, or disable Switch after snap.')
        value = owner[limb.switch_property]
        if not isinstance(value, (bool, int, float)):
            raise ValueError('The switch must be a boolean or numeric custom property.')
        path = (owner.path_from_id() if owner != obj else '') + '["' + bpy.utils.escape_identifier(limb.switch_property) + '"]'
        if obj.animation_data:
            for driver in obj.animation_data.drivers:
                if driver.data_path == path:
                    raise ValueError('The switch property is itself driven; choose the upstream property instead.')
    return (fk, ik)

def core_switch_mode(obj, limb, to_ik):
    owner = obj.pose.bones[limb.switch_bone] if limb.switch_bone else obj
    old = owner[limb.switch_property]
    value = limb.ik_value if to_ik else limb.fk_value
    owner[limb.switch_property] = bool(value) if isinstance(old, bool) else int(value) if isinstance(old, int) else value
    core_refresh(obj)
    return (owner, old)

def core_objective(obj, ik, desired):
    current = core_poses(obj, ik)
    return sum(((current[n].translation - goal.translation).length_squared + 0.05 * core_matrix_error(current[n], goal)[1] ** 2 for n, goal in zip(ik, desired)))

def core_snap_ik(obj, limb, fk, ik):
    if not hasattr(limb, 'warnings'):
        limb.warnings = []
    kind = getattr(limb, 'snap_type', 'LIMB')
    if kind == 'FINGER':
        return core_snap_finger(obj, limb, fk, ik)
    if kind == 'LOOK_AT':
        return core_snap_look_at(obj, limb, fk, ik)
    snapshot = core_poses(obj, fk + ik + [limb.control, limb.pole])
    goals = [snapshot[n] for n in fk]
    if getattr(limb, 'base_control', ''):
        n = limb.base_control
        m = core_poses(obj, [n])[n]
        m.translation += goals[0].translation - snapshot[ik[0]].translation
        core_move_visual(obj, n, m, limb)
        snapshot.update(core_poses(obj, ik + [limb.control, limb.pole]))
    control_goal = goals[2] @ core_raw_pose(obj.pose.bones[ik[2]]).inverted_safe() @ snapshot[limb.control]
    core_move_visual(obj, limb.control, control_goal, limb)
    constraints = [c for n in ik[:2] for c in obj.pose.bones[n].constraints if not c.mute]
    try:
        for constraint in constraints:
            constraint.mute = True
        core_refresh(obj)
        for n, m in zip(ik[:2], goals[:2]):
            core_move_visual(obj, n, m, limb)
    finally:
        for constraint in constraints:
            constraint.mute = False
        core_refresh(obj)
    a, b, c = [m.translation.copy() for m in goals]
    axis = c - a
    if axis.length < 1e-07:
        limb.warnings.append('Limb endpoints coincide; kept the existing pole and closest end position.')
        return core_result_error(obj, ik, goals)
    axis.normalize()
    center = a + axis * (b - a).dot(axis)
    bend = b - center
    old_pole = snapshot[limb.pole]
    fallback = old_pole.translation - center
    fallback -= axis * fallback.dot(axis)
    if bend.length < 1e-05:
        bend = fallback if fallback.length > 1e-05 else axis.orthogonal()
    bend.normalize()
    perpendicular = axis.cross(bend).normalized()
    length = (b - a).length + (c - b).length
    distance = max(fallback.length, length * limb.pole_distance, 0.001)

    def position(angle):
        matrix = old_pole.copy()
        matrix.translation = center + distance * (math.cos(angle) * bend + math.sin(angle) * perpendicular)
        core_move_position(obj, limb.pole, matrix.translation, limb)
        return core_objective(obj, ik, goals)
    steps = 24
    best_angle, best_score = (0.0, float('inf'))
    for i in range(steps):
        angle = 2 * math.pi * i / steps
        score = position(angle)
        if score < best_score:
            best_angle, best_score = (angle, score)
    radius = 2 * math.pi / steps
    lo, hi = (best_angle - radius, best_angle + radius)
    ratio = (math.sqrt(5) - 1) / 2
    x1, x2 = (hi - ratio * (hi - lo), lo + ratio * (hi - lo))
    f1, f2 = (position(x1), position(x2))
    for _ in range(24):
        if f1 < f2:
            hi, x2, f2 = (x2, x1, f1)
            x1 = hi - ratio * (hi - lo)
            f1 = position(x1)
        else:
            lo, x1, f1 = (x1, x2, f2)
            x2 = lo + ratio * (hi - lo)
            f2 = position(x2)
    position(x1 if f1 < f2 else x2)
    for _ in range(3):
        now = core_poses(obj, [ik[2], limb.control])
        if max(core_matrix_error(now[ik[2]], goals[2])) < 0.0001:
            break
        core_move_visual(obj, limb.control, goals[2] @ now[ik[2]].inverted_safe() @ now[limb.control], limb)
    current = core_poses(obj, ik)
    position_error = max(((current[n].translation - m.translation).length for n, m in zip(ik, goals)))
    rotation_error = max((core_matrix_error(current[n], m)[1] for n, m in zip(ik, goals)))
    return (position_error, rotation_error)

def core_snap_fk(obj, limb, fk, ik):
    if not hasattr(limb, 'warnings'):
        limb.warnings = []
    snapshot = core_poses(obj, ik)
    if getattr(limb, 'disable_on_fk', ''):
        b, _, p = limb.disable_on_fk.partition('::')
        obj.pose.bones[b][p] = False
        core_refresh(obj)
    for dst, src in zip(fk, ik):
        core_move_visual(obj, dst, snapshot[src], limb)
    result = core_poses(obj, fk)
    return (max((core_matrix_error(result[d], snapshot[s])[0] for d, s in zip(fk, ik))), max((core_matrix_error(result[d], snapshot[s])[1] for d, s in zip(fk, ik))))

def core_result_error(obj, names, goals):
    current = core_poses(obj, names)
    return (max((core_matrix_error(current[n], m)[0] for n, m in zip(names, goals))), max((core_matrix_error(current[n], m)[1] for n, m in zip(names, goals))))

def core_snap_finger(obj, limb, fk, ik):
    """Seed a redundant three-link IK chain with the exact FK pose.

    Endpoint-only matching cannot determine all three joint angles. Store the
    matched basis pose on the solver bones as its starting pose, then let the
    existing IK solver/limits evaluate it and check the result.
    """
    source = core_poses(obj, fk)
    goals = [source[n] for n in fk]
    constraints = [c for n in ik for c in obj.pose.bones[n].constraints if not c.mute]
    try:
        for c in constraints:
            c.mute = True
        core_refresh(obj)
        for n, m in zip(ik, goals):
            core_move_visual(obj, n, m, limb)
        target = goals[-1].copy()
        target.translation = target @ Vector((0, obj.data.bones[fk[-1]].length, 0))
        core_move_visual(obj, limb.control, target, limb)
    finally:
        for c in constraints:
            c.mute = False
        core_refresh(obj)
    return core_result_error(obj, ik, goals)

def core_snap_look_at(obj, limb, fk, ik):
    goal = core_poses(obj, fk)[fk[0]]
    core_refresh(obj)
    constraints = [c for c in obj.pose.bones[ik[0]].constraints if c.type in ('DAMPED_TRACK', 'TRACK_TO') and (not c.mute) and (c.influence > 0.5)]
    if len(constraints) != 1 or constraints[0].subtarget != limb.look_at:
        raise ValueError('LOOK_AT needs one active Damped Track or Track To pointing to the mapped LookAt bone.')
    constraint = constraints[0]
    axis = constraint.track_axis
    direction = {'TRACK_X': (1, 0, 0), 'TRACK_Y': (0, 1, 0), 'TRACK_Z': (0, 0, 1), 'TRACK_NEGATIVE_X': (-1, 0, 0), 'TRACK_NEGATIVE_Y': (0, -1, 0), 'TRACK_NEGATIVE_Z': (0, 0, -1)}[axis]
    now = core_poses(obj, [ik[0], limb.look_at])
    distance = max((now[limb.look_at].translation - now[ik[0]].translation).length, 0.1)
    now = core_poses(obj, [ik[0], limb.control, limb.look_at])
    grab_goal = goal @ core_raw_pose(obj.pose.bones[ik[0]]).inverted_safe() @ now[limb.control]
    core_move_visual(obj, limb.control, grab_goal, limb)
    front = goal.translation + goal.to_quaternion() @ (Vector(direction) * distance)
    core_move_position(obj, limb.look_at, front, limb)
    core_refresh(obj)
    if constraint.type == 'TRACK_TO':
        actual = core_poses(obj, ik)[ik[0]]
        actual_aim = actual.to_quaternion() @ Vector(direction)
        desired_aim = goal.to_quaternion() @ Vector(direction)
        limb.aim_only = True
        limb.discarded_roll = core_matrix_error(actual, goal)[1]
        return ((actual.translation - goal.translation).length, actual_aim.angle(desired_aim))
    return core_result_error(obj, ik, [goal])

def core_destination_names(limb, fk, ik, to_ik):
    if not to_ik:
        return fk
    kind = getattr(limb, 'snap_type', 'LIMB')
    result = [limb.control]
    if kind == 'LIMB':
        result.extend([limb.pole] + ik[:2])
    if kind == 'FINGER':
        result.extend(ik)
    if kind == 'LOOK_AT':
        result.append(limb.look_at)
    if getattr(limb, 'base_control', ''):
        result.append(limb.base_control)
    return list(dict.fromkeys(result + getattr(limb, 'preserve', [])))

def core_key_transform(pb):
    pb.keyframe_insert(data_path='location', group=pb.name)
    path = 'rotation_quaternion' if pb.rotation_mode == 'QUATERNION' else 'rotation_axis_angle' if pb.rotation_mode == 'AXIS_ANGLE' else 'rotation_euler'
    pb.keyframe_insert(data_path=path, group=pb.name)
    pb.keyframe_insert(data_path='scale', group=pb.name)

snap_core = SimpleNamespace(FIELDS=core_FIELDS, control_warning=core_control_warning, destination_names=core_destination_names, key_transform=core_key_transform, matrix_error=core_matrix_error, move_position=core_move_position, move_visual=core_move_visual, objective=core_objective, poses=core_poses, raw_pose=core_raw_pose, refresh=core_refresh, result_error=core_result_error, set_position=core_set_position, set_visual=core_set_visual, snap_finger=core_snap_finger, snap_fk=core_snap_fk, snap_ik=core_snap_ik, snap_look_at=core_snap_look_at, switch_mode=core_switch_mode, validate=core_validate)

"""Optional bundled logo. Preview allocation happens after restricted enable."""
import os
import bpy

_logo_previews=None
_logo_attempted=False

def ensure_logo():
    global _logo_previews,_logo_attempted
    if _logo_previews is not None or _logo_attempted:return
    _logo_attempted=True
    path=os.path.join(os.path.dirname(__file__),'assets','logo.png')
    if not os.path.isfile(path):return
    import bpy.utils.previews
    collection=bpy.utils.previews.new()
    try:
        collection.load('rdcu_logo',path,'IMAGE',force_reload=True)
    except (OSError,RuntimeError) as error:
        bpy.utils.previews.remove(collection)
        print('Rig Data Controls Unified: logo could not be loaded:',error)
        return
    _logo_previews=collection
    for window in bpy.context.window_manager.windows:
        for area in window.screen.areas:area.tag_redraw()

def dispose_logo():
    global _logo_previews,_logo_attempted
    if _logo_previews is not None:
        import bpy.utils.previews
        bpy.utils.previews.remove(_logo_previews)
        _logo_previews=None
    _logo_attempted=False

def logo_icon():
    if _logo_previews is None:return 0
    preview=_logo_previews.get('rdcu_logo')
    return preview.icon_id if preview else 0

def draw_brand(layout):
    icon=logo_icon()
    if icon:
        row=layout.row(align=True)
        row.template_icon(icon_value=icon,scale=3.0)
        col=row.column(align=True)
        col.label(text='Rig Data Controls Unified')
        col.label(text='Version 1.0.0')
    else:layout.label(text='Rig Data Controls Unified 1.0.0',icon='INFO')


bl_info = {
    'name':'Rig Data Controls Unified', 'author':'Rig Data Controls Unified', 'version':(1,0,0),
    'blender':(4,2,0), 'category':'Rigging',
    'location':'3D View > Sidebar > Rig Controls',
    'description':'Build rig controls, driver bindings and IK/FK snapping from dotted RigsData properties',
}

import json
import textwrap
import bpy
from bpy.props import StringProperty,BoolProperty,FloatProperty


def state(context,rid=''):
    data=schema.data_object(context.scene)
    rigs,errors=schema.parse(data)
    key=rid or context.scene.rigdata_rig
    if key not in rigs:
        if not rigs:raise ValueError('No Rig.<id> definitions found on RigsData.')
        key=next(iter(sorted(rigs)))
    rig=rigs[key]
    obj,root=schema.resolve_rig(rig,context.scene)
    return data,rig,obj,root,errors


def item_at(rig,prefix):
    for tab in rig['tabs'].values():
        for item in tab['items'].values():
            if item['prefix']==prefix:return item
    raise ValueError('Definition no longer exists: '+prefix)


def lines(layout,message,width=65):
    for paragraph in str(message).splitlines():
        for line in textwrap.wrap(paragraph,width=width) or ['']:
            layout.label(text=line)


def edit_ready(obj):
    if not obj.is_editable:raise ValueError('Armature is read-only.')


class RIGUNIFIED_OT_choose(bpy.types.Operator):
    bl_idname='rigunified.choose';bl_label='Choose rig UI'
    bl_description='Show the controls for this rig or body-part tab'
    rig: StringProperty();tab: StringProperty()
    def execute(self,context):
        if self.rig:context.scene.rigdata_rig=self.rig;context.scene.rigdata_tab=''
        if self.tab:context.scene.rigdata_tab=self.tab
        return {'FINISHED'}


class RIGUNIFIED_OT_build(bpy.types.Operator):
    bl_idname='rigunified.build';bl_label='Apply controls and drivers';bl_options={'REGISTER','UNDO'}
    bl_description='Create configured properties and managed drivers; keep existing property values'
    def execute(self,context):
        try:
            data,rig,obj,root,errors=state(context)
            if errors:raise ValueError(errors[0])
            count,drivers=schema.apply_definitions(data,rig,context.scene)
            message=f'Applied {count} controls and {drivers} driver bindings for {rig["id"]}.'
            context.scene.rigdata_report=message;self.report({'INFO'},message)
        except Exception as error:
            context.scene.rigdata_report=str(error);self.report({'ERROR'},str(error));return {'CANCELLED'}
        return {'FINISHED'}


class RIGUNIFIED_OT_remove_drivers(bpy.types.Operator):
    bl_idname='rigunified.remove_drivers';bl_label='Remove managed drivers';bl_options={'REGISTER','UNDO'}
    bl_description='Remove only drivers created and still owned by this add-on; retain control properties'
    def execute(self,context):
        try:
            data,rig,obj,root,_=state(context)
            count=schema.remove_managed(data,rig,context.scene)
            context.scene.rigdata_report=f'Removed {count} managed drivers. Control values were kept.'
            self.report({'INFO'},context.scene.rigdata_report)
        except Exception as error:
            self.report({'ERROR'},str(error));return {'CANCELLED'}
        return {'FINISHED'}


def validate_rig(data,rig,scene):
    errors=[]
    try:obj,root=schema.resolve_rig(rig,scene)
    except Exception as error:return [str(error)]
    try:schema.prepare(data,rig,scene)
    except Exception as error:errors.append(str(error))
    for tab in rig['tabs'].values():
        if not isinstance(tab['description'],str):errors.append(tab['prefix']+': tab description must be a string.')
        for item in tab['items'].values():
            try:
                if item['kind']=='Snap':snap_core.validate(obj,schema.snap_spec(obj,root,item))
                elif item['kind']=='Bone':
                    if item['value'] not in obj.pose.bones:raise ValueError('Bone not found: '+str(item['value']))
                elif item['kind']=='Property':schema.native_ref(obj,item['value'],item['meta'].get('Index',-1))
                elif item['kind']=='Space':schema.space_spec(obj,root,item)
            except Exception as error:errors.append(item['prefix']+': '+str(error))
    return errors


class RIGUNIFIED_OT_validate(bpy.types.Operator):
    bl_idname='rigunified.validate';bl_label='Validate definitions'
    bl_description='Check UI keys, property references and snap mappings; display specific errors below Setup'
    def execute(self,context):
        try:
            data=schema.data_object(context.scene);rigs,errors=schema.parse(data)
            for rig in rigs.values():errors.extend(validate_rig(data,rig,context.scene))
            if not rigs:errors.append('No Rig.<id> roots defined.')
            message='Definitions valid.' if not errors else '\n'.join(errors)
            context.scene.rigdata_report=message
            print('RigsData validation:\n'+message)
            self.report({'WARNING'} if errors else {'INFO'},f'{len(errors)} errors. First: {errors[0]}' if errors else message)
        except Exception as error:
            context.scene.rigdata_report=str(error);self.report({'ERROR'},str(error));return {'CANCELLED'}
        return {'FINISHED'}


class RIGUNIFIED_OT_diagnostics(bpy.types.Operator):
    bl_idname='rigunified.diagnostics';bl_label='Copy diagnostics'
    bl_description='Copy the loaded add-on version, source path and validation errors for troubleshooting'
    def execute(self,context):
        report={'addon':bl_info['name'],'version':list(bl_info['version']),'loaded_from':__file__,'blender':bpy.app.version_string}
        try:
            data=schema.data_object(context.scene);rigs,errors=schema.parse(data)
            for rig in rigs.values():errors.extend(validate_rig(data,rig,context.scene))
            report['definition_errors']=errors
        except Exception as error:report['definition_errors']=[str(error)]
        context.window_manager.clipboard=json.dumps(report,indent=2)
        self.report({'INFO'},'Copied loaded version and diagnostics.')
        return {'FINISHED'}


class RIGUNIFIED_OT_key(bpy.types.Operator):
    bl_idname='rigunified.key';bl_label='Keyframe control';bl_options={'REGISTER','UNDO'}
    bl_description='Insert a keyframe for this property at the current frame'
    prefix: StringProperty()
    def execute(self,context):
        try:
            data,rig,obj,root,_=state(context);edit_ready(obj);item=item_at(rig,self.prefix)
            if item['kind']=='Config':
                owner,prop,_=schema.config_ref(obj,root,item)
                if prop not in owner:raise ValueError('Apply controls and drivers first.')
                owner.keyframe_insert(data_path='["'+bpy.utils.escape_identifier(prop)+'"]',group='Rig Controls')
            elif item['kind']=='Property':
                owner,access,_=schema.native_ref(obj,item['value'],item['meta'].get('Index',-1))
                owner.keyframe_insert(data_path=access,index=item['meta'].get('Index',-1),group='Rig Controls')
            else:raise ValueError('This item is not a property.')
        except Exception as error:self.report({'ERROR'},str(error));return {'CANCELLED'}
        return {'FINISHED'}


class RIGUNIFIED_OT_select_bone(bpy.types.Operator):
    bl_idname='rigunified.select_bone';bl_label='Select control bone';bl_options={'REGISTER','UNDO'}
    bl_description='Switch to this control\'s IK/FK mode without snapping, then select the control'
    prefix: StringProperty()
    @classmethod
    def description(cls,context,properties):
        try:
            _,rig,_,_,_=state(context);item=item_at(rig,properties.prefix)
            return 'Select '+str(item['meta'].get('Label',item['value']))+'; activate its control mode without moving the rig'
        except Exception:return cls.bl_description
    def execute(self,context):
        try:
            _,rig,obj,root,_=state(context);edit_ready(obj);item=item_at(rig,self.prefix)
            bone=obj.data.bones.get(item['value'])
            if bone is None:raise ValueError('Bone not found: '+str(item['value']))
            actions=bone_mode_actions(rig,item)
            for reference,value in actions:
                owner,prop,_=schema.config_ref(obj,root,{'value':reference,'prefix':item['prefix']})
                old=owner[prop];owner[prop]=bool(value) if isinstance(old,bool) else value
                if context.scene.rigdata_key_snaps or context.scene.tool_settings.use_keyframe_insert_auto:
                    owner.keyframe_insert(data_path='["'+bpy.utils.escape_identifier(prop)+'"]',group='Control Mode')
            snap_core.refresh(obj)
            if context.object!=obj or context.mode!='POSE':
                if context.object and context.object.mode!='OBJECT':bpy.ops.object.mode_set(mode='OBJECT')
                for other in list(context.selected_objects):other.select_set(False)
                obj.hide_set(False);obj.hide_viewport=False;obj.hide_select=False;obj.select_set(True)
                context.view_layer.objects.active=obj
                bpy.ops.object.mode_set(mode='POSE')
            for collection in bone.collections:
                while collection:
                    collection.is_visible=True;collection=collection.parent
            bone.hide=False
            reset_selection(obj,set())
            pb=obj.pose.bones[bone.name]
            select_flag(pb,True)
            obj.data.bones.active=bone
            redraw_selection(obj)
        except Exception as error:self.report({'ERROR'},str(error));return {'CANCELLED'}
        return {'FINISHED'}


def bone_mode_actions(rig,item):
    meta=item['meta'];name=item['value'];actions=[]
    if meta.get('Switch'):
        actions.extend((ref.strip(),meta.get('ModeValue',1)) for ref in meta['Switch'].split(',') if ref.strip())
    else:
        # Infer from mappings for existing files that predate selector metadata.
        for tab in rig['tabs'].values():
            for snap in tab['items'].values():
                if snap['kind']!='Snap':continue
                m=snap['meta'];switch=m.get('Switch')
                if not switch:continue
                if name in [m.get(k) for k in ('FKUpper','FKLower','FKEnd')]:
                    actions.append((switch,m.get('FKValue',1)))
                    if m.get('DisableOnFK'):actions.append((m['DisableOnFK'],False))
                elif name in [m.get(k) for k in ('Control','Pole','LookAt','BaseControl')]+m.get('Preserve','').split(','):
                    actions.append((switch,m.get('IKValue',0)))
    if meta.get('SetProperty'):
        actions.extend((ref.strip(),meta.get('SetValue',True)) for ref in meta['SetProperty'].split(',') if ref.strip())
    return list(dict(actions).items())


class RIGUNIFIED_OT_space_switch(bpy.types.Operator):
    bl_idname='rigunified.space_switch';bl_label='Switch control space';bl_options={'REGISTER','UNDO'}
    bl_description='Change the control\'s parent space while preserving its current visual pose; optionally key the switch and controls'
    prefix:StringProperty();value:FloatProperty()
    def execute(self,context):
        obj=None;backups={};owner=None;old=None
        try:
            _,rig,obj,root,_=state(context);edit_ready(obj)
            if context.object!=obj or context.mode!='POSE':raise ValueError('Select this rig in Pose Mode to switch spaces.')
            item=item_at(rig,self.prefix);owner,prop,names=schema.space_spec(obj,root,item)
            snapshot=snap_core.poses(obj,names)
            backups={n:obj.pose.bones[n].matrix_basis.copy() for n in names};old=owner[prop]
            owner[prop]=bool(self.value) if isinstance(old,bool) else int(self.value) if isinstance(old,int) else self.value
            snap_core.refresh(obj)
            warnings=[]
            # Parent controls must be restored before their preserved children.
            names.sort(key=lambda n:len(obj.pose.bones[n].parent_recursive))
            for name in names:
                errors=snap_core.set_visual(obj,name,snapshot[name],strict=False)
                if max(errors)>1e-3:warnings.append(name+' could only be kept approximately in place.')
            keys=context.scene.rigdata_key_snaps or context.scene.tool_settings.use_keyframe_insert_auto or item['meta'].get('Keyframes',False)
            if keys:
                for name in names:snap_core.key_transform(obj.pose.bones[name])
                owner.keyframe_insert(data_path='["'+bpy.utils.escape_identifier(prop)+'"]',group='Control Space')
            redraw_selection(obj)
            if warnings:
                self.report({'WARNING'},warnings[0]);show_snap_warning(context,warnings)
            else:self.report({'INFO'},'Changed control space; visual pose preserved.')
            return {'FINISHED'}
        except Exception as error:
            if owner is not None and old is not None:owner[prop]=old
            if obj:
                for name,matrix in backups.items():obj.pose.bones[name].matrix_basis=matrix
                snap_core.refresh(obj)
            self.report({'WARNING'},str(error));return {'CANCELLED'}


class RIGUNIFIED_OT_snap(bpy.types.Operator):
    bl_idname='rigunified.snap';bl_label='Match limb pose';bl_options={'REGISTER','UNDO'}
    bl_description='Match controls and switch IK/FK. With head Roll off, match position and aim while Track To determines the up axis'
    prefix: StringProperty();to_ik: BoolProperty(default=True)
    def execute(self,context):
        backups={};switch_backup=None;extra_backup=None;obj=None
        try:
            _,rig,obj,root,_=state(context);edit_ready(obj)
            if context.object!=obj or context.mode!='POSE':raise ValueError('Select this rig in Pose Mode to snap.')
            item=item_at(rig,self.prefix);limb=schema.snap_spec(obj,root,item,context.scene.rigdata_key_snaps or context.scene.tool_settings.use_keyframe_insert_auto)
            fk,ik=snap_core.validate(obj,limb)
            moved=snap_core.destination_names(limb,fk,ik,self.to_ik)
            backups={n:obj.pose.bones[n].matrix_basis.copy() for n in moved}
            preserved=snap_core.poses(obj,limb.preserve) if self.to_ik and limb.preserve else {}
            if not self.to_ik and limb.disable_on_fk:
                b,_,p=limb.disable_on_fk.partition('::');owner=obj.pose.bones[b]
                extra_backup=(owner,p,owner[p])
            errors=snap_core.snap_ik(obj,limb,fk,ik) if self.to_ik else snap_core.snap_fk(obj,limb,fk,ik)
            for n,m in preserved.items():snap_core.move_visual(obj,n,m,limb)
            limb.warnings.extend(getattr(limb,'control_warnings',{}).values())
            if errors[0]>1e-3 or errors[1]>0.008726646:
                limb.warnings.append('Kept the best match found. Position difference: %.5g; rotation difference: %.2f degrees. Existing constraints and IK limits remain enabled.' % (errors[0],errors[1]*57.2957795))
            if getattr(limb,'discarded_roll',0)>.00087:
                limb.warnings.append('Roll is disabled. Head position and aim were matched; FK roll could not be preserved (%.2f degrees).' % (limb.discarded_roll*57.2957795))
            if limb.switch_after:
                owner,old=snap_core.switch_mode(obj,limb,self.to_ik);switch_backup=(owner,old,limb.switch_property)
            if limb.insert_keys:
                for n in moved:snap_core.key_transform(obj.pose.bones[n])
                if switch_backup:
                    owner,_,prop=switch_backup;owner.keyframe_insert(data_path='["'+bpy.utils.escape_identifier(prop)+'"]',group='IK FK Switch')
                if extra_backup:
                    owner,prop,_=extra_backup;owner.keyframe_insert(data_path='["'+bpy.utils.escape_identifier(prop)+'"]',group='Finger Curl')
            clear_inactive_selection(obj,limb,fk,ik,self.to_ik)
            message='Matched '+limb.name+(' IK to FK pose.' if self.to_ik else ' FK to IK pose.')
            if getattr(limb,'aim_only',False):message+=' Position and aim matched; Roll is off.'
            if limb.warnings:
                warnings=list(dict.fromkeys(limb.warnings))
                self.report({'WARNING'},'Snap completed. '+warnings[0])
                show_snap_warning(context,warnings)
            else:self.report({'INFO'},message)
        except Exception as error:
            if switch_backup:switch_backup[0][switch_backup[2]]=switch_backup[1]
            if extra_backup:extra_backup[0][extra_backup[1]]=extra_backup[2]
            if obj:
                for name,matrix in backups.items():obj.pose.bones[name].matrix_basis=matrix
                snap_core.refresh(obj)
            self.report({'WARNING'},'Snap could not start or complete safely: '+str(error));return {'CANCELLED'}
        return {'FINISHED'}


def show_snap_warning(context,warnings):
    context.scene.rigdata_report='Snap completed with warning:\n'+'\n'.join(warnings)
    if bpy.app.background or context.window is None:return
    def draw(menu,_context):
        lines(menu.layout,'Closest pose kept. You can continue animating or Undo.')
        for warning in warnings:lines(menu.layout,warning)
    try:context.window_manager.popup_menu(draw,title='Snap completed with warning',icon='INFO')
    except RuntimeError:print(context.scene.rigdata_report)


def clear_inactive_selection(obj,limb,fk,ik,to_ik):
    """Hidden pose controls can remain selected in Blender 5.3."""
    inactive=set(fk if to_ik else snap_core.destination_names(limb,fk,ik,True))
    # Seeding solver bones does not make them user-facing controls.
    inactive.update(ik)
    keep=set()
    for pb in obj.pose.bones:
        hidden=pb.hide if hasattr(pb,'hide') else False
        selected=pb.select if hasattr(pb,'select') else pb.bone.select
        if selected and not (pb.name in inactive or hidden or pb.bone.hide):keep.add(pb.name)
    reset_selection(obj,keep)


def select_flag(pb,value):
    for owner,prop in ((pb,'select'),(pb.bone,'select'),(pb.bone,'select_head'),(pb.bone,'select_tail')):
        if hasattr(owner,prop):setattr(owner,prop,value)


def redraw_selection(obj):
    obj.data.update_tag();obj.update_tag();bpy.context.view_layer.update()
    for window in bpy.context.window_manager.windows:
        for area in window.screen.areas:area.tag_redraw()


def reset_selection(obj,keep):
    active=obj.data.bones.active
    if bpy.context.object==obj and bpy.context.mode=='POSE':
        bpy.ops.pose.select_all(action='DESELECT')
    for pb in obj.pose.bones:select_flag(pb,pb.name in keep)
    obj.data.bones.active=active if active and active.name in keep else None
    redraw_selection(obj)


def refresh_loaded_rigs():
    """Safe when enabled after opening a file: read definitions, tag evaluation."""
    for scene in bpy.data.scenes:
        data=scene.objects.get('RigsData')
        if data is None:continue
        rigs,_=schema.parse(data)
        for rig in rigs.values():
            try:
                obj,_=schema.resolve_rig(rig,scene);obj.update_tag(refresh={'OBJECT'})
            except (ValueError,ReferenceError):pass
    bpy.context.view_layer.update()


from bpy.app.handlers import persistent
@persistent
def on_file_loaded(_):
    schedule_refresh()


def deferred_refresh():
    # addon_utils.enable runs register() under bpy_restrict_state.RestrictBlend.
    # The first safe scene access is after that context has been exited.
    if not hasattr(bpy.data,'scenes') or not getattr(bpy.context,'view_layer',None):return 0.1
    ensure_logo()
    refresh_loaded_rigs()
    return None


def schedule_refresh():
    if not bpy.app.timers.is_registered(deferred_refresh):
        bpy.app.timers.register(deferred_refresh,first_interval=0.0)


def sample(context):
    obj=context.object
    if not obj or obj.type!='ARMATURE':raise ValueError('Select an armature to create an example definition.')
    root=obj.pose.bones.get('Root') or next(iter(obj.pose.bones),None)
    if not root:raise ValueError('Armature has no bones.')
    data=context.scene.objects.get('RigsData')
    if data is None:
        data=bpy.data.objects.new('RigsData',None);context.scene.collection.objects.link(data);data.empty_display_type='PLAIN_AXES'
    elif data.type!='EMPTY':raise ValueError('RigsData exists but is not an Empty.')
    if 'Rig.Human' in data:raise ValueError('Rig.Human already exists; the example will not overwrite it.')
    base='Rig.Human.Tab.Configs'
    data['Rig.Human']=obj.name+'::'+root.name
    data[base]='Example controls. Edit dotted properties on the RigsData Empty.'
    cfg=base+'.Config.Demo'
    data[cfg]=root.name+'::RigUI_Demo';data[cfg+'.Label']='Example blend'
    data[cfg+'.Type']='FLOAT';data[cfg+'.Default']=0.5;data[cfg+'.Min']=0.0;data[cfg+'.Max']=1.0
    data[cfg+'.Description']='An animatable property on the root bone.'
    data[base+'.Bone.Root']=root.name
    data[base+'.Bone.Root.Label']='Select root'
    context.scene.rigdata_rig='Human';context.scene.rigdata_tab='Configs'
    return data


class RIGUNIFIED_OT_example(bpy.types.Operator):
    bl_idname='rigunified.example';bl_label='Create example for active armature';bl_options={'REGISTER','UNDO'}
    bl_description='Create a small example UI definition on a RigsData Empty for the active armature'
    def execute(self,context):
        try:sample(context)
        except Exception as error:self.report({'ERROR'},str(error));return {'CANCELLED'}
        return {'FINISHED'}


class RIGUNIFIED_OT_import_snaps(bpy.types.Operator):
    bl_idname='rigunified.import_snaps';bl_label='Import previous snap mappings';bl_options={'REGISTER','UNDO'}
    bl_description='Copy mappings from the older R15 snap add-on into RigsData definitions'
    def execute(self,context):
        try:
            data,rig,obj,root,_=state(context)
            limbs=getattr(obj,'r15_snap_limbs',None)
            if not limbs:raise ValueError('No old snap mappings found. Enable the previous add-on temporarily to expose saved mappings.')
            import re
            count=0
            for limb in limbs:
                iid=re.sub(r'[^A-Za-z0-9_]','',limb.name) or 'Limb'
                base=rig['prefix']+'.Tab.Snapping.Snap.'+iid
                if any(k==base or k.startswith(base+'.') for k in data.keys()):continue
                data[rig['prefix']+'.Tab.Snapping']='IK and FK matching'
                data[base]=limb.name
                mapping={'FKUpper':'fk_upper','FKLower':'fk_lower','FKEnd':'fk_end','IKUpper':'ik_upper','IKLower':'ik_lower','IKEnd':'ik_end','Control':'control','Pole':'pole'}
                for key,field in mapping.items():data[base+'.'+key]=getattr(limb,field)
                data[base+'.PoleDistance']=limb.pole_distance
                data[base+'.Keyframes']=limb.insert_keys
                if limb.switch_after:
                    data[base+'.Switch']=(limb.switch_bone or '@Object')+'::'+limb.switch_property
                    data[base+'.IKValue']=limb.ik_value;data[base+'.FKValue']=limb.fk_value
                count+=1
            self.report({'INFO'},f'Imported {count} snap definitions.')
        except Exception as error:self.report({'ERROR'},str(error));return {'CANCELLED'}
        return {'FINISHED'}


def draw_item(layout,context,obj,root,item):
    label=item['meta'].get('Label',item['id'])
    if not isinstance(label,str):raise ValueError(item['prefix']+'.Label: expected string.')
    kind=item['kind'];meta=item['meta']
    if kind in ('Config','Property'):
        row=layout.row(align=True)
        if kind=='Config':
            owner,prop,_=schema.config_ref(obj,root,item)
            if prop not in owner:
                row.label(text=label+': apply setup first',icon='INFO');return
            access='["'+bpy.utils.escape_identifier(prop)+'"]'
        else:owner,access,_=schema.native_ref(obj,item['value'],meta.get('Index',-1))
        value_row=row.row(align=True);value_row.enabled=not meta.get('ReadOnly',False)
        args={'text':label}
        if kind=='Property':args['index']=meta.get('Index',-1)
        if meta.get('Slider',True):args['slider']=True
        value_row.prop(owner,access,**args)
        if not meta.get('ReadOnly',False):row.operator('rigunified.key',text='',icon='KEY_HLT').prefix=item['prefix']
    elif kind=='Bone':
        layout.operator('rigunified.select_bone',text=label,icon='BONE_DATA').prefix=item['prefix']
        if meta.get('Transform',False):
            pb=obj.pose.bones.get(item['value'])
            if pb is None:raise ValueError('Bone not found: '+str(item['value']))
            box=layout.box();box.prop(pb,'location')
            box.prop(pb,'rotation_quaternion' if pb.rotation_mode=='QUATERNION' else 'rotation_axis_angle' if pb.rotation_mode=='AXIS_ANGLE' else 'rotation_euler')
            box.prop(pb,'scale')
    elif kind=='Snap':
        col=layout.row(align=True);col.enabled=context.object==obj and context.mode=='POSE'
        switching=bool(meta.get('Switch',''))
        for to_ik,caption in [(True,'To IK' if switching else 'FK → IK'),(False,'To FK' if switching else 'IK → FK')]:
            button=col.row(align=True)
            if switching:
                spec=schema.snap_spec(obj,root,item)
                owner=obj.pose.bones[spec.switch_bone] if spec.switch_bone else obj
                button.enabled=owner[spec.switch_property]!=(spec.ik_value if to_ik else spec.fk_value)
            op=button.operator('rigunified.snap',text=caption,icon='SNAP_ON');op.prefix=item['prefix'];op.to_ik=to_ik
    elif kind=='Space':
        owner,prop,_=schema.space_spec(obj,root,item)
        layout.label(text=label)
        row=layout.row(align=True);row.enabled=context.object==obj and context.mode=='POSE'
        for suffix,default,label_default in (('A',0,'Root'),('B',1,'Chest')):
            value=float(meta.get('Value'+suffix,default));active=owner[prop]==value
            button=row.row(align=True);button.enabled=not active
            op=button.operator('rigunified.space_switch',text=str(meta.get('Label'+suffix,label_default)),depress=active)
            op.prefix=item['prefix'];op.value=value


def group_bones(item):
    if item['kind']=='Bone':return {item['value']}
    if item['kind']=='Snap':
        keys=('FKUpper','FKLower','FKEnd','IKUpper','IKLower','IKEnd','Control','Pole','LookAt','BaseControl')
        return {item['meta'][k] for k in keys if item['meta'].get(k)}
    if item['kind']=='Space':return {item['meta'].get('Control','')}|set(item['meta'].get('Preserve','').split(','))
    return set()


def draw_groups(layout,context,obj,root,tab):
    groups={}
    for item in sorted(tab['items'].values(),key=schema.order):
        if item['meta'].get('Hidden',False):continue
        groups.setdefault(item['meta'].get('Group','Controls'),[]).append(item)
    selected={p.name for p in obj.pose.bones if (p.select if hasattr(p,'select') else p.bone.select)}
    matching={name for name,items in groups.items() if selected.intersection(set().union(*(group_bones(i) for i in items)))}
    for name,items in groups.items():
        if context.scene.rigdata_selected_only and matching and name not in matching:continue
        box=layout.box();box.label(text=name,icon='BONE_DATA')
        properties=[i for i in items if i['kind'] in ('Config','Property','Space')]
        snaps=[i for i in items if i['kind']=='Snap']
        bones=[i for i in items if i['kind']=='Bone']
        body=box.column(align=True)
        body.use_property_split=True;body.use_property_decorate=False
        for item in properties+snaps:
            try:draw_item(body,context,obj,root,item)
            except Exception as error:
                row=body.row();row.alert=True;lines(row,error)
        if bones and (context.scene.rigdata_show_controls or not (properties or snaps)):
            grid=box.grid_flow(columns=2,even_columns=True,align=True)
            for item in bones:
                try:draw_item(grid,context,obj,root,item)
                except Exception as error:lines(box,error)


class RIGUNIFIED_PT_panel(bpy.types.Panel):
    bl_label='Rig Data Controls Unified';bl_space_type='VIEW_3D';bl_region_type='UI';bl_category='Rig Controls'
    def draw_header(self,context):
        if logo_icon():self.layout.label(text='',icon_value=logo_icon())
    def draw(self,context):
        layout=self.layout
        draw_brand(layout)
        try:
            data=schema.data_object(context.scene);rigs,errors=schema.parse(data)
            if not rigs:raise ValueError('No Rig.<id> roots defined on RigsData.')
        except Exception as error:
            lines(layout,error);layout.operator('rigunified.example');return
        row=layout.row(align=True)
        selected=context.scene.rigdata_rig
        if selected not in rigs:selected=next(iter(sorted(rigs)))
        for rid in sorted(rigs):row.operator('rigunified.choose',text=rid,depress=rid==selected).rig=rid
        rig=rigs[selected]
        try:obj,root=schema.resolve_rig(rig,context.scene)
        except Exception as error:lines(layout,error);return
        layout.use_property_decorate=False
        tabs=sorted(rig['tabs'].values(),key=schema.order)
        selected_tab=context.scene.rigdata_tab
        if selected_tab not in rig['tabs']:selected_tab=tabs[0]['id'] if tabs else ''
        grid=layout.grid_flow(columns=3,even_columns=True,align=True)
        for tab in tabs:
            grid.operator('rigunified.choose',text=str(tab['meta'].get('Label',tab['id'])),depress=tab['id']==selected_tab).tab=tab['id']
        if selected_tab:
            tab=rig['tabs'][selected_tab]
            draw_groups(layout,context,obj,root,tab)
            row=layout.row(align=True);row.prop(context.scene,'rigdata_selected_only');row.prop(context.scene,'rigdata_show_controls')
            if any(item['kind']=='Snap' for item in tab['items'].values()):
                layout.prop(context.scene,'rigdata_key_snaps')
                if context.scene.tool_settings.use_keyframe_insert_auto:layout.label(text='Auto Key is also enabled',icon='REC')
        layout.separator();layout.prop(context.scene,'rigdata_show_setup',text='Setup',icon='TRIA_DOWN' if context.scene.rigdata_show_setup else 'TRIA_RIGHT',emboss=False)
        if context.scene.rigdata_show_setup:
            box=layout.box();box.operator('rigunified.build');box.operator('rigunified.validate')
            box.operator('rigunified.diagnostics',icon='COPYDOWN')
            box.operator('rigunified.import_snaps');box.operator('rigunified.example');box.operator('rigunified.remove_drivers')
            if errors:
                box.alert=True
                for error in errors[:5]:lines(box,error)
            if context.scene.rigdata_report:lines(box,context.scene.rigdata_report)


class RIGUNIFIED_PT_layers(bpy.types.Panel):
    bl_label='Rig Layers';bl_space_type='VIEW_3D';bl_region_type='UI';bl_category='Rig Controls'
    bl_options={'DEFAULT_CLOSED'}
    def draw(self,context):
        try:_,_,obj,_,_=state(context)
        except Exception as error:lines(self.layout,error);return
        col=self.layout.column(align=True)
        for collection in obj.data.collections:
            col.prop(collection,'is_visible',text=collection.name,toggle=True)


class RIGUNIFIED_Preferences(bpy.types.AddonPreferences):
    bl_idname=__package__ or __name__
    def draw(self,context):
        draw_brand(self.layout)
        self.layout.label(text='Rig controls, drivers, IK/FK snapping and UI building')



"""Interactive RigsData authoring. All definitions remain native ID properties."""
import bpy,json,re
from bpy.props import StringProperty,EnumProperty,BoolProperty,FloatProperty,IntProperty



def builder_ensure():
    data=bpy.context.scene.objects.get('RigsData')
    if data is None:
        data=bpy.data.objects.new('RigsData',None)
        bpy.context.scene.collection.objects.link(data)
        data.empty_display_type='PLAIN_AXES';data.empty_display_size=.15;data.hide_render=True;data.hide_set(True)
    if data.type!='EMPTY':raise ValueError('RigsData exists and must be an Empty.')
    return data

def builder_initialize():
    if not hasattr(bpy.data,'scenes') or not getattr(bpy.context,'scene',None):return .1
    builder_ensure()
    return None

def builder_state(context):
    data=schema.data_object(context.scene);rigs,errors=schema.parse(data)
    rid=context.scene.rigdata_builder_rig
    if rid not in rigs:rid=next(iter(sorted(rigs)),'')
    rig=rigs.get(rid)
    tid=context.scene.rigdata_builder_tab
    tabs=rig['tabs'] if rig else {}
    if tid not in tabs:tid=next(iter(sorted(tabs)),'')
    tab=tabs.get(tid)
    items=tab['items'] if tab else {}
    selected=context.scene.rigdata_builder_item
    item=next((i for i in items.values() if i['prefix']==selected),None)
    if not item:item=next(iter(sorted(items.values(),key=schema.order)),None)
    return data,rig,tab,item,errors

def builder_identifier(value):
    if not re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]*',value):
        raise ValueError('Use letters, digits and underscores; start with a letter or underscore.')
    return value

def builder_access(key):return '["'+bpy.utils.escape_identifier(key)+'"]'

def builder_draw_field(layout,data,key,label=None):
    row=layout.row(align=True)
    row.prop(data,builder_access(key),text=label or key.rsplit('.',1)[-1])
    edit=row.operator('rigunified.builder_field',text='',icon='GREASEPENCIL');edit.key=key
    remove=row.operator('rigunified.builder_delete',text='',icon='X');remove.prefix=key;remove.single=True

class RIGUNIFIED_OT_builder_choose(bpy.types.Operator):
    bl_idname='rigunified.builder_choose';bl_label='Choose definition'
    bl_description='Choose the rig, tab or control to edit in Rig Control Building'
    rig:StringProperty();tab:StringProperty();item:StringProperty()
    def execute(self,context):
        if self.rig:context.scene.rigdata_builder_rig=self.rig;context.scene.rigdata_builder_tab='';context.scene.rigdata_builder_item=''
        if self.tab:context.scene.rigdata_builder_tab=self.tab;context.scene.rigdata_builder_item=''
        if self.item:context.scene.rigdata_builder_item=self.item
        return {'FINISHED'}

class RIGUNIFIED_MT_builder_rigs(bpy.types.Menu):
    bl_idname='RIGUNIFIED_MT_builder_rigs';bl_label='Rig'
    def draw(self,context):
        try:
            for rid in sorted(schema.parse(schema.data_object(context.scene))[0]):
                self.layout.operator('rigunified.builder_choose',text=rid).rig=rid
        except ValueError:pass

class RIGUNIFIED_MT_builder_tabs(bpy.types.Menu):
    bl_idname='RIGUNIFIED_MT_builder_tabs';bl_label='Tab'
    def draw(self,context):
        _,rig,_,_,_=builder_state(context)
        for tab in sorted(rig['tabs'].values(),key=schema.order) if rig else []:
            self.layout.operator('rigunified.builder_choose',text=str(tab['meta'].get('Label',tab['id']))).tab=tab['id']

class RIGUNIFIED_MT_builder_items(bpy.types.Menu):
    bl_idname='RIGUNIFIED_MT_builder_items';bl_label='Control'
    def draw(self,context):
        _,_,tab,_,_=builder_state(context)
        for item in sorted(tab['items'].values(),key=schema.order) if tab else []:
            self.layout.operator('rigunified.builder_choose',text=item['kind']+' / '+item['id']).item=item['prefix']

class RIGUNIFIED_OT_builder_add(bpy.types.Operator):
    bl_idname='rigunified.builder_add';bl_label='Create definition';bl_options={'REGISTER','UNDO'}
    bl_description='Create a rig, tab or UI control on RigsData; no bones are generated'
    level:EnumProperty(items=[('Rig','Rig','Armature UI definition'),('Tab','Tab','UI page'),('Control','Control','Property, selector or snap control')])
    identifier:StringProperty(name='ID',default='NewControl')
    label:StringProperty(name='Label',default='New control')
    kind:EnumProperty(name='Control type',items=[('Config','Custom property','Create or expose an animatable custom property'),('Property','Existing property','Expose a native RNA property'),('Bone','Bone selector','Select a bone and optionally change control modes'),('Snap','IK/FK snapping','Pose matching and mode switching'),('Space','Space switch','Change parent space while preserving control pose')])
    snap_type:EnumProperty(name='Snap type',items=[('LIMB','Arm / leg','Two segments, end control and pole'),('FINGER','Finger','Three-joint target and limits, no pole'),('LOOK_AT','Look-at head','Grab control and tracking target')])
    config_type:EnumProperty(name='Property type',items=[('FLOAT','Decimal','Decimal control'),('INT','Integer','Whole-number control'),('BOOL','Toggle','Boolean control')])
    value:StringProperty(name='Reference',description='Config: Bone::property; Property: RNA path; Bone: bone name')
    def invoke(self,context,event):return context.window_manager.invoke_props_dialog(self,width=420)
    def draw(self,context):
        self.layout.prop(self,'identifier');self.layout.prop(self,'label')
        if self.level=='Control':
            self.layout.prop(self,'kind')
            if self.kind=='Config':self.layout.prop(self,'config_type')
            if self.kind=='Snap':self.layout.prop(self,'snap_type')
            elif self.kind!='Space':self.layout.prop(self,'value')
    def execute(self,context):
        try:
            ident=builder_identifier(self.identifier);data=builder_ensure()
            _,rig,tab,_,_=builder_state(context)
            if self.level=='Rig':
                obj=context.object
                if not obj or obj.type!='ARMATURE':raise ValueError('Select the armature for the new rig first.')
                prefix='Rig.'+ident;value=obj
            elif self.level=='Tab':
                if not rig:raise ValueError('Create a rig first.')
                prefix=rig['prefix']+'.Tab.'+ident;value=self.label
            else:
                if not tab:raise ValueError('Create a tab first.')
                prefix=tab['prefix']+'.'+self.kind+'.'+ident;value=self.label if self.kind in ('Snap','Space') else self.value
            if any(k==prefix or k.startswith(prefix+'.') for k in data.keys()):raise ValueError('That ID already exists.')
            if len(prefix+'.Description')>63:raise ValueError('Choose shorter IDs: Blender limits each complete property name to 63 characters.')
            data[prefix]=value
            if self.level=='Rig':context.scene.rigdata_builder_rig=ident
            elif self.level=='Tab':
                data[prefix+'.Label']=self.label;data[prefix+'.Order']=len(rig['tabs'])
                context.scene.rigdata_builder_tab=ident
            else:
                data[prefix+'.Label']=self.label;data[prefix+'.Order']=len(tab['items'])
                if self.kind=='Config':
                    data[prefix+'.Type']=self.config_type
                    data[prefix+'.Default']=False if self.config_type=='BOOL' else 0 if self.config_type=='INT' else 0.0
                    data[prefix+'.Min']=0.0;data[prefix+'.Max']=1.0
                elif self.kind=='Snap':
                    data[prefix+'.Type']=self.snap_type
                    required={'LIMB':('FKUpper','FKLower','FKEnd','IKUpper','IKLower','IKEnd','Control','Pole'),
                              'FINGER':('FKUpper','FKLower','FKEnd','IKUpper','IKLower','IKEnd','Control'),
                              'LOOK_AT':('FKEnd','IKEnd','Control','LookAt')}[self.snap_type]
                    for key in required:data[prefix+'.'+key]=''
                    data[prefix+'.IKValue']=1;data[prefix+'.FKValue']=0
                elif self.kind=='Space':
                    for key,value in dict(Control='',Switch='',ValueA=0,ValueB=1,LabelA='Root',LabelB='Chest').items():data[prefix+'.'+key]=value
                context.scene.rigdata_builder_item=prefix
            return {'FINISHED'}
        except Exception as error:self.report({'ERROR'},str(error));return {'CANCELLED'}

class RIGUNIFIED_OT_builder_bind(bpy.types.Operator):
    bl_idname='rigunified.builder_bind';bl_label='Use active armature';bl_options={'REGISTER','UNDO'}
    bl_description='Point the selected rig definition at the active armature object'
    def execute(self,context):
        try:
            data,rig,_,_,_=builder_state(context);obj=context.object
            if not rig:raise ValueError('Create a rig definition first.')
            if not obj or obj.type!='ARMATURE':raise ValueError('Select an armature first.')
            data[rig['prefix']]=obj
            return {'FINISHED'}
        except Exception as error:self.report({'ERROR'},str(error));return {'CANCELLED'}

class RIGUNIFIED_OT_builder_rename(bpy.types.Operator):
    bl_idname='rigunified.builder_rename';bl_label='Rename definition ID';bl_options={'REGISTER','UNDO'}
    bl_description='Rename this definition and its nested settings; retain the actual bones and properties'
    prefix:StringProperty();identifier:StringProperty(name='New ID')
    def invoke(self,context,event):
        self.identifier=self.prefix.rsplit('.',1)[-1]
        return context.window_manager.invoke_props_dialog(self)
    def execute(self,context):
        try:
            data=builder_ensure();ident=builder_identifier(self.identifier)
            dest=self.prefix.rsplit('.',1)[0]+'.'+ident
            if dest==self.prefix:return {'FINISHED'}
            if any(k==dest or k.startswith(dest+'.') for k in data.keys()):raise ValueError('The new ID already exists.')
            values={k:data[k] for k in data.keys() if k==self.prefix or k.startswith(self.prefix+'.')}
            if any(len(dest+k[len(self.prefix):])>63 for k in values):raise ValueError('That ID makes a nested property name longer than Blender\'s 63-character limit.')
            for k,v in values.items():data[dest+k[len(self.prefix):]]=v
            for k in values:del data[k]
            if self.prefix.count('.')==1:
                old=self.prefix.split('.')[1];managed=schema.manifest(data);updated={}
                for k,v in managed.items():
                    parsed=json.loads(k)
                    if parsed[0]==old:parsed[0]=ident
                    updated[json.dumps(parsed)]=v
                data[schema.MANIFEST]=json.dumps(updated)
                owner=schema.OWNER_PREFIX+old
                if owner in data:data[schema.OWNER_PREFIX+ident]=data[owner];del data[owner]
                context.scene.rigdata_builder_rig=ident;context.scene.rigdata_rig=ident
            elif self.prefix.count('.')==3:context.scene.rigdata_builder_tab=ident;context.scene.rigdata_tab=ident
            else:context.scene.rigdata_builder_item='.'.join(dest.split('.')[:6])
            return {'FINISHED'}
        except Exception as error:self.report({'ERROR'},str(error));return {'CANCELLED'}

class RIGUNIFIED_OT_builder_delete(bpy.types.Operator):
    bl_idname='rigunified.builder_delete';bl_label='Delete definition';bl_options={'REGISTER','UNDO'}
    bl_description='Delete UI definitions only; retain existing bones, custom properties and applied drivers'
    prefix:StringProperty();single:BoolProperty(default=False)
    def invoke(self,context,event):return context.window_manager.invoke_confirm(self,event)
    def execute(self,context):
        data=builder_ensure()
        for key in list(data.keys()):
            if key==self.prefix or (not self.single and key.startswith(self.prefix+'.')):del data[key]
        return {'FINISHED'}

FIELD_DEFAULTS={'Type':'FLOAT','Label':'','Description':'','Group':'','Order':0,'Default':0.0,'Min':0.0,'Max':1.0,
 'Slider':True,'ReadOnly':False,'Transform':False,'Index':-1,'ModeValue':1,'SetValue':True,
 'IKValue':1,'FKValue':0,'PoleDistance':1.0,'Keyframes':False,'Hidden':False,'ValueA':0,'ValueB':1,'LabelA':'Root','LabelB':'Chest'}

_builder_setting_cache={}
def builder_settings(self,context):
    prefix=self.prefix
    if '.Driver.' in prefix:settings={'Expression','Index'}
    elif prefix.count('.')==3:settings={'Label','Order'}
    else:
        tokens=prefix.split('.');settings=schema.SETTINGS.get(tokens[4] if len(tokens)>4 else '',{'Label'})
    cachekey=tuple(sorted(settings))
    if cachekey not in _builder_setting_cache:
        _builder_setting_cache[cachekey]=[(key,key,'Set '+key) for key in cachekey]
    return _builder_setting_cache[cachekey]

def builder_setting_changed(self,context):
    value=FIELD_DEFAULTS.get(self.setting,'')
    if self.setting=='Expression':value='v'
    if self.setting=='Type' and '.Snap.' in self.prefix:value='LIMB'
    self.value_type='BOOL' if isinstance(value,bool) else 'INT' if isinstance(value,int) else 'FLOAT' if isinstance(value,float) else 'STRING'
    setattr(self,{'BOOL':'boolean','INT':'integer','FLOAT':'number','STRING':'string'}[self.value_type],value)

class RIGUNIFIED_OT_builder_field(bpy.types.Operator):
    bl_idname='rigunified.builder_field';bl_label='Edit setting';bl_options={'REGISTER','UNDO'}
    bl_description='Add or edit a typed setting directly on RigsData'
    key:StringProperty();prefix:StringProperty()
    setting:EnumProperty(name='Setting',description='Supported setting for this definition',items=builder_settings,update=builder_setting_changed)
    value_type:EnumProperty(name='Value type',items=[('STRING','Text','Reference, label or expression'),('BOOL','Boolean','Toggle'),('INT','Integer','Whole number'),('FLOAT','Number','Decimal value')])
    string:StringProperty(name='Value');boolean:BoolProperty(name='Value');integer:IntProperty(name='Value');number:FloatProperty(name='Value')
    def invoke(self,context,event):
        data=builder_ensure()
        if self.key:
            value=data.get(self.key,'')
            self.value_type='BOOL' if isinstance(value,bool) else 'INT' if isinstance(value,int) else 'FLOAT' if isinstance(value,float) else 'STRING'
            setattr(self,{'BOOL':'boolean','INT':'integer','FLOAT':'number','STRING':'string'}[self.value_type],value)
        return context.window_manager.invoke_props_dialog(self,width=460)
    def draw(self,context):
        if not self.key:self.layout.prop(self,'setting')
        self.layout.prop(self,'value_type')
        self.layout.prop(self,{'BOOL':'boolean','INT':'integer','FLOAT':'number','STRING':'string'}[self.value_type])
    def execute(self,context):
        try:
            data=builder_ensure();key=self.key or self.prefix+'.'+self.setting
            if not key.startswith('Rig.'):raise ValueError('Choose a RigsData definition first.')
            value=getattr(self,{'BOOL':'boolean','INT':'integer','FLOAT':'number','STRING':'string'}[self.value_type])
            old=data.get(key);existed=key in data
            data[key]=value
            errors=schema.parse(data)[1]
            if errors:
                if existed:data[key]=old
                else:del data[key]
                raise ValueError(errors[0])
            return {'FINISHED'}
        except Exception as error:self.report({'ERROR'},str(error));return {'CANCELLED'}

class RIGUNIFIED_OT_builder_driver(bpy.types.Operator):
    bl_idname='rigunified.builder_driver';bl_label='Add driver binding';bl_options={'REGISTER','UNDO'}
    bl_description='Define a driver from this control property to an RNA path; Apply controls and drivers builds it'
    identifier:StringProperty(name='Driver ID',default='Binding')
    path:StringProperty(name='Target RNA path',description='Relative to the armature object')
    expression:StringProperty(name='Expression',default='v',description='v is the config property; arithmetic only, for example 1-v')
    index:IntProperty(name='Array index',default=-1,min=-1)
    def invoke(self,context,event):return context.window_manager.invoke_props_dialog(self,width=480)
    def execute(self,context):
        try:
            data,_,_,item,_=builder_state(context)
            if not item or item['kind']!='Config':raise ValueError('Choose a custom-property control first.')
            ident=builder_identifier(self.identifier);schema.check_expression(self.expression)
            p=item['prefix']+'.Driver.'+ident
            if p in data:raise ValueError('That binding ID already exists.')
            if len(p+'.Expression')>63:raise ValueError('Choose a shorter binding ID: the complete key must fit Blender\'s 63-character limit.')
            data[p]=self.path;data[p+'.Expression']=self.expression;data[p+'.Index']=self.index
            return {'FINISHED'}
        except Exception as error:self.report({'ERROR'},str(error));return {'CANCELLED'}

def builder_header(layout,prefix,label):
    row=layout.row(align=True);row.label(text=label)
    row.operator('rigunified.builder_rename',text='',icon='GREASEPENCIL').prefix=prefix
    row.operator('rigunified.builder_delete',text='',icon='TRASH').prefix=prefix

class RIGUNIFIED_PT_builder(bpy.types.Panel):
    bl_label='Rig Control Building';bl_space_type='VIEW_3D';bl_region_type='UI';bl_category='Rig Controls'
    bl_options={'DEFAULT_CLOSED'}
    bl_order=100
    def draw_header(self,context):
        if logo_icon():self.layout.label(text='',icon_value=logo_icon())
    def draw(self,context):
        layout=self.layout;draw_brand(layout)
        if context.scene.objects.get('RigsData') is None:
            if not bpy.app.timers.is_registered(builder_initialize):bpy.app.timers.register(builder_initialize,first_interval=0.0)
            layout.label(text='Creating RigsData…');return
        try:data,rig,tab,item,errors=builder_state(context)
        except Exception as error:layout.label(text=str(error),icon='ERROR');return
        row=layout.row(align=True);row.menu('RIGUNIFIED_MT_builder_rigs',text=rig['id'] if rig else 'Choose rig')
        op=row.operator('rigunified.builder_add',text='',icon='ADD');op.level='Rig';op.identifier='NewRig';op.label='New rig'
        if not rig:return
        box=layout.box();builder_header(box,rig['prefix'],'Rig: '+rig['id'])
        box.prop(data,builder_access(rig['prefix']),text='Armature / root')
        box.operator('rigunified.builder_bind')
        row=layout.row(align=True);row.menu('RIGUNIFIED_MT_builder_tabs',text=str(tab['meta'].get('Label',tab['id'])) if tab else 'Choose tab')
        op=row.operator('rigunified.builder_add',text='',icon='ADD');op.level='Tab';op.identifier='NewTab';op.label='New tab'
        if not tab:return
        box=layout.box();builder_header(box,tab['prefix'],'Tab: '+tab['id'])
        box.prop(data,builder_access(tab['prefix']),text='Description')
        for k in ('Label','Order'):
            key=tab['prefix']+'.'+k
            if key in data:builder_draw_field(box,data,key)
        op=box.operator('rigunified.builder_field',text='Add tab setting',icon='ADD');op.prefix=tab['prefix']
        row=layout.row(align=True);row.menu('RIGUNIFIED_MT_builder_items',text=item['kind']+' / '+item['id'] if item else 'Choose control')
        op=row.operator('rigunified.builder_add',text='',icon='ADD');op.level='Control';op.identifier='NewControl';op.label='New control'
        if item:
            box=layout.box();builder_header(box,item['prefix'],item['kind']+': '+item['id'])
            box.prop(data,builder_access(item['prefix']),text='Reference / description')
            for key in sorted(data.keys()):
                if key.startswith(item['prefix']+'.') and '.Driver.' not in key:builder_draw_field(box,data,key)
            op=box.operator('rigunified.builder_field',text='Add control setting',icon='ADD');op.prefix=item['prefix']
            col=box.column(align=True);col.label(text='Available settings:')
            import textwrap
            for line in textwrap.wrap(', '.join(sorted(schema.SETTINGS[item['kind']])),width=44):col.label(text=line)
            if item['kind']=='Config':
                box.operator('rigunified.builder_driver',icon='DRIVER')
                for driver in item['drivers'].values():
                    sub=box.box();builder_header(sub,driver['prefix'],'Driver: '+driver['id'])
                    sub.prop(data,builder_access(driver['prefix']),text='Target path')
                    for key in sorted(data.keys()):
                        if key.startswith(driver['prefix']+'.'):builder_draw_field(sub,data,key)
                    op=sub.operator('rigunified.builder_field',text='Add binding setting',icon='ADD');op.prefix=driver['prefix']
        layout.separator();row=layout.row(align=True);row.operator('rigunified.validate');row.operator('rigunified.build')
        if errors:
            for error in errors[:3]:layout.label(text=error,icon='ERROR')
        if context.scene.rigdata_report:
            import textwrap
            for line in textwrap.wrap(context.scene.rigdata_report,width=48):layout.label(text=line)

BUILDER_CLASSES=(RIGUNIFIED_OT_builder_choose,RIGUNIFIED_MT_builder_rigs,RIGUNIFIED_MT_builder_tabs,RIGUNIFIED_MT_builder_items,
 RIGUNIFIED_OT_builder_add,RIGUNIFIED_OT_builder_bind,RIGUNIFIED_OT_builder_rename,RIGUNIFIED_OT_builder_delete,RIGUNIFIED_OT_builder_field,
 RIGUNIFIED_OT_builder_driver,RIGUNIFIED_PT_builder)


CLASSES=(RIGUNIFIED_OT_choose,RIGUNIFIED_OT_build,RIGUNIFIED_OT_remove_drivers,RIGUNIFIED_OT_validate,RIGUNIFIED_OT_diagnostics,RIGUNIFIED_OT_key,RIGUNIFIED_OT_select_bone,RIGUNIFIED_OT_snap,RIGUNIFIED_OT_space_switch,RIGUNIFIED_OT_example,RIGUNIFIED_OT_import_snaps,RIGUNIFIED_PT_panel,RIGUNIFIED_PT_layers,RIGUNIFIED_Preferences)+BUILDER_CLASSES
def register():
    # Recover classes left registered by a previous failed enable of this add-on.
    for cls in CLASSES:
        base=next(t for t in (bpy.types.Operator,bpy.types.Menu,bpy.types.Panel,bpy.types.AddonPreferences) if issubclass(cls,t))
        old=base.bl_rna_get_subclass_py(cls.__name__)
        if old is not None:bpy.utils.unregister_class(old)
        bpy.utils.register_class(cls)
    bpy.types.Scene.rigdata_rig=StringProperty()
    bpy.types.Scene.rigdata_tab=StringProperty()
    bpy.types.Scene.rigdata_show_setup=BoolProperty(default=True)
    bpy.types.Scene.rigdata_selected_only=BoolProperty(name='Selected only',description='Show groups for selected controls when they belong to the current tab',default=False)
    bpy.types.Scene.rigdata_show_controls=BoolProperty(name='Control buttons',description='Show the optional bone-selection buttons',default=False)
    bpy.types.Scene.rigdata_key_snaps=BoolProperty(name='Key snaps',description='Key moved controls and mode/curl switches. Blender Auto Key also enables this',default=False)
    bpy.types.Scene.rigdata_report=StringProperty()
    bpy.types.Scene.rigdata_builder_rig=StringProperty(default='Human')
    bpy.types.Scene.rigdata_builder_tab=StringProperty()
    bpy.types.Scene.rigdata_builder_item=StringProperty()
    for handler in list(bpy.app.handlers.load_post):
        if handler.__module__==__name__ and handler.__name__=='on_file_loaded':bpy.app.handlers.load_post.remove(handler)
    bpy.app.handlers.load_post.append(on_file_loaded)
    schedule_refresh()
def unregister():
    dispose_logo()
    if bpy.app.timers.is_registered(builder_initialize):bpy.app.timers.unregister(builder_initialize)
    if bpy.app.timers.is_registered(deferred_refresh):bpy.app.timers.unregister(deferred_refresh)
    if on_file_loaded in bpy.app.handlers.load_post:bpy.app.handlers.load_post.remove(on_file_loaded)
    for name in ('rigdata_builder_rig','rigdata_builder_tab','rigdata_builder_item','rigdata_report','rigdata_key_snaps','rigdata_show_setup','rigdata_selected_only','rigdata_show_controls','rigdata_tab','rigdata_rig'):delattr(bpy.types.Scene,name)
    for cls in reversed(CLASSES):bpy.utils.unregister_class(cls)
