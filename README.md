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
- Action-backed, keyframed attachments with one permanent constraint per control.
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

**Version:** 1.1.0. Tested in **Blender 5.3.1**. The declared minimum is Blender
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
| Attachment | Key an object/bone attachment or detachment, with target mappings stored inside the Action. |

Bone names, property paths and switch values are configured per rig. Bones and
constraints must already exist; creating a UI entry does not generate them.
Within each UI group, properties appear first, then spaces, attachments and snap
buttons. Numeric Order values sort controls within those sections, so both
limbs retain a consistent layout even with different tab-wide order numbers.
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

The three panel options default to off:

| Option | Effect |
| --- | --- |
| Selected only | Show groups matching selected controls in the current tab. If nothing matches, keep all groups visible. |
| Control buttons | Show optional bone-selection buttons; these can activate the selected control's IK/FK mode without snapping. |
| Key snaps | Key moved controls and switch properties when snapping or changing spaces. Blender Auto Key also enables keying. Attachment buttons always key, independently of this option. |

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
field, each with an eyedropper, followed by **Attach** and **Detach**. An empty object field uses the rig
itself. Both buttons preserve the pose and always record real switch and snap-offset
keys on the limb config bone in the active Action, independently of Auto Key and Key snaps. Use the
control's IK mode when its FK mode does not follow the mapped control.

Choose a target and press **Attach** at the desired frame. Move to another frame
and press **Detach**. Manage the resulting keys in Blender's Dope Sheet or Graph
Editor. The panel does not expose numeric IDs or maintenance buttons. **Attach**
is disabled while attached; detach before changing targets. **Detach** is
disabled when no valid attachment is active at the current frame. The operator
also rejects reattaching without detaching first.

The Target eyedropper picks a viewport object. The Bone eyedropper picks a bone
and fills both its armature object and bone name, including bones on a different
armature. It also works when the previous target was a mesh or empty. Picking
highlights the hovered bone/object and shows its name beside the cursor. Picking
restores the original rig selection/mode and does not create keys or constraints.
Press Escape or right-click to cancel.

The selector always behaves as a stepped choice, even if Blender inserts a key
with its default Bezier interpolation. No manual interpolation change is needed.
Attachment events key the chosen frame and leave the control's normal transform
curves unchanged. The integer switch channel is on the limb config bone; `0` means
detached. Its target mappings are stored in that same Action's custom properties.
Duplicating the Action copies the keys and mappings. External object references
survive object renaming; same-rig targets are relative to the current rig.
Target bones must continue to exist with their mapped names.
The config bone also stores an `AttachOffset` matrix channel (16 scalar curves).
Select the config-bone event in the Dope Sheet to move/copy all its keys together.
The plugin reads the offset at the selected switch key, so deleting a switch
key does not activate a later orphan offset.
Actions keyed or written by the attachment tools are marked to keep saved
(`Fake User`) so switching to another Action does not orphan the animation.

One permanent Child Of constraint is reused per control. A frame-change callback
reads the Action's switch and saved offset before Blender evaluates the rig.
Attached offsets use the same attachment constraint. Detached offsets use the
configured parent-space constraints, whose original inverse matrices
are retained in the rig setup. No extra bones, objects or constraints are
created for individual attachment events. Keep this add-on enabled for playback and export. No external files or
global animation-event database are required.

Delete switch keys in the Dope Sheet/Graph Editor to change attachment timing.
The switch and snap-offset keys live together on the config bone. Native
Action duplication preserves all animation and mappings together.

### Editing attachment timing: later events stay in place

Attach/Detach authors an event at the current frame; it does not replace the
remaining timeline. Each event stores a stepped attachment choice and the snap
offset calculated from the visible pose when that button was pressed. The most
recent event at or before the evaluated frame determines the state. Before the
first event, the control uses its normal detached spaces.

Adding an earlier event leaves later events and their saved offsets unchanged.
If the new event replaces a later one, delete the obsolete event. If both are
needed, check the later transition and re-author it when necessary. Moving or
copying an event changes its timing without recalculating its snap offset.

To remove an event, select its selector and all 16 `AttachOffset` keys on the
config bone at that frame and delete them, or use **F3 > Delete attachment event
here** with that config bone or IK control selected. Avoid selecting unrelated
config properties. Deleting only the selector also removes that switch from
playback; its remaining offset keys are ignored. Move/copy the selector and
offset keys together within the same Action. To copy between Actions, duplicate
the whole Action or use the F3 transfer tool so target mappings travel too.

After removing a detach event, the preceding attachment remains active until
the next remaining event. Removing an attach event similarly exposes the
preceding state. Deleting keys does not rebake or rewrite other animation.

Optional maintenance commands are available through **F3** after selecting the
limb config bone or IK hand control: **Delete attachment event here**, **Copy
attachment keys to Action**, and **Clean unused Action targets**. They remove a
complete snap, transfer attachment channels with target-ID remapping, or remove unused
mappings respectively. They are not required for ordinary Attach/Detach use.
Plain numeric-key clipboard pasting between Actions does not transfer mappings.

If there are no switch keys or no active Action, the control returns to its
regular spaces. Invalid targets and cyclic attachments are disabled with a UI
warning. Detach before changing the regular control space.

For pose-preserving detach, configure the existing full-transform Child Of
parent spaces in `SpaceConstraints`.
These spaces should be mutually exclusive. The original rig setup is retained
for restoring the normal parent behavior.

Attachments evaluate the active Action. Attachment switching in NLA strips
and NLA Tweak Mode is not supported; use an active Action with NLA tracks muted.
Keep the add-on enabled when baking or exporting so exporters sampling Blender's
evaluated poses receive the attachment result.

## AI assistance

The Python implementation, documentation and testing were developed with
substantial assistance from **OpenAI ChatGPT/Codex**, under the project
maintainer's direction. The maintainer supplied the requirements, workflow
decisions, logo and hands-on Blender feedback.

AI is not required to use the add-on. The runtime does not connect to AI services.

## License

[Apache License 2.0](LICENSE).
