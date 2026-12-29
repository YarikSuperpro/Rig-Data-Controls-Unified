<p align="center">
  <img src="logo.svg" alt="Rig Data Controls Unified" width="180">
</p>

# Rig Data Controls Unified

A Blender add-on for custom rig interfaces, IK/FK snapping and control-space switching.

Controls are configured through custom properties on a `RigsData` Empty and
saved with the `.blend` file. The built-in editor provides tabs, grouped
controls, bone selectors, property widgets and driver bindings for existing
armatures.

## Features

- Custom rig UI with configurable tabs, groups and labels.
- Float, integer and boolean controls, plus existing Blender properties.
- IK/FK matching for limbs, three-joint fingers and look-at heads.
- Space switching that preserves the mapped controls' visual pose.
- Target-object or target-bone attachment with pose-preserving Attach/Detach buttons.
- Bone selectors that can switch modes without snapping.
- Best-effort matching with warnings when constraints prevent an exact match.
- Keyframe support through **Key snaps** or Blender Auto Key.
- Native Undo/Redo for snap, space-switch, selector and builder operations.
- Managed driver bindings, definition validation and rig-layer visibility.

## Installation

1. Download [RigDataControlsUnified.zip](RigDataControlsUnified.zip).
2. In Blender, open **Edit > Preferences > Add-ons > Install from Disk**.
3. Select the ZIP and enable **Rig Data Controls Unified**.
4. Select an armature, enter Pose Mode and open **N > Rig Controls**.

When updating, disable the installed copy before replacing it, then enable the
updated add-on. Older separate RigsData Controls add-ons should remain disabled
so their panels do not appear alongside this one.

**Version:** 1.0.0. Tested in **Blender 5.3.1**. The declared minimum is Blender
4.2; earlier versions have not received the same testing.

## Configuration

Expand **Rig Control Building** at the bottom of the **Rig Controls** tab.
It creates `RigsData` when needed and supports creating, editing, renaming and
deleting rig definitions, tabs, controls and settings.

The available control types are:

| Type | Purpose |
| --- | --- |
| Config | Create or expose an animatable custom property and optional driver bindings. |
| Property | Display an existing Blender RNA property. |
| Bone | Select a control bone and optionally change its mode properties. |
| Snap | Match configured IK/FK or look-at controls and switch modes. |
| Space | Change a configured parent-space property while keeping controls in place. |
| Attachment | Attach a control to an object or bone and restore its previous spaces when detached. |

Bone names, property paths and switch values are configured per rig. Bones and
constraints must already exist; creating a UI entry does not generate them.
**Validate definitions** checks references, and **Apply controls and drivers**
creates the configured properties and managed bindings while preserving existing
property values.

[RigsData authoring reference](ai_prompt.txt) contains the full configuration
format and can also be supplied to an AI assistant for rig setup.

## Animation

**To IK / To FK** matches destination controls and changes the configured mode.
Ordinary property toggles and bone-selector buttons can change modes without
matching the pose. **Control buttons** reveals optional selectors, while
**Selected only** filters controls for the current selection.

Enable **Key snaps** or Blender Auto Key to record changed transforms and switch
properties. Exact matches depend on the rig's constraints and IK limits;
approximate results are retained with a warning. With head roll disabled,
look-at matching preserves position and aim while allowing unsupported roll to
be lost.

Space buttons preserve the control pose at the switch frame. The rig's parent
constraints and animation curves determine its behaviour between keys.

Space entries can also appear as a follow toggle with separate Snap off / Snap on
buttons. The toggle changes inheritance without compensating control transforms;
Snap matches the visible pose and changes the follow state. With keying enabled,
the toggle keys the follow property, while Snap also keys compensated transforms.
Position-only matching
is available for pole controls whose tracking constraints determine orientation.
Rig authors can enable strict space matching to cancel and restore a switch
when the control's visual matrix cannot be preserved. Nonuniform scale combined
with rotation can create shear that ordinary location/rotation/scale channels
cannot reproduce after a parent-space change.

Attachment entries provide a target-object field and an optional target-bone
field. An empty object field uses the rig itself. Attach and Detach preserve the
control's current pose, and the backup persists in the rig's configured custom
property across saves. Targets that depend on the control are rejected. Detach
before changing its regular parent space.

Attach/Detach changes the constraint setup; these changes are not animated.
Auto Key or Key snaps can key the compensated transforms, but do not create an
animated attachment switch.

## AI assistance

The Python implementation, documentation and testing were developed with
substantial assistance from **OpenAI ChatGPT/Codex**, under the project
maintainer's direction. The maintainer supplied the requirements, workflow
decisions, logo and hands-on Blender feedback.

AI is not required to use the add-on. The runtime does not connect to AI services.

## License

[Apache License 2.0](LICENSE).
