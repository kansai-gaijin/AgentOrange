---
name: unreal-metahuman-from-mesh
description: Turning a human head or body modelled in Blender into a MetaHuman in Unreal 5.8+, by script and without Maya. Stylized designs come back realistic and need sculpting back; not for animals or chibi.
---

# A MetaHuman from your own mesh

MetaHuman Creator's From Custom Mesh fits MetaHuman's own head and body to a mesh of any topology. The result
is a `MetaHumanCharacter` with MetaHuman topology, UVs and skeleton, which can then be rigged and assembled
like any MetaHuman. It's all reachable from editor Python; both scripts here were run end to end on Unreal 5.9.

## Is it the right tool?

The fit stays inside MetaHuman's space of real human faces. It finds the face's features and the head's broad
shape, but pulls anything else back toward a realistic human. What was found running it on 5.9:

- **A head that's already MetaHuman-shaped** comes back almost as it was (about 3 mm). That proves only that the
  scripts work.
- **A stylized head of other topology** (a bigger cranium, a narrow chin, wider cheeks, a flatter nose) came back as
  a realistic head: the eyes, nose and lips followed (2 to 5 mm median), but the cranium was 9 mm out, the narrow jaw
  and chin 15 mm (up to 3 cm), the head tipped back and the mouth opened. A median over the whole head hid it; the
  side-by-side render showed it at once.

So:
- **Yes** for realistic and near-realistic humans.
- **A starting point only** for stylized humans: expect to sculpt the design back (see "Keep a stylized design").
- **No** for animals, creatures, chibi or an oversized head on a tiny body: Epic says the solve "diverges", with
  volume lost or pinched at the shoulders and hips, and it's "designed for humanoid characters only". The face
  needs two eyes and a mouth below them. Rig those characters in Blender.
- MetaHumans are heavy (a face rig with hundreds of joints and blend shapes, 4K textures). For a small or web
  game, check the budget first; the joints-only face rig and low assembly quality help.

## What the mesh needs

- A humanoid in an **A-pose** (arms down about 45°), not a T-pose. It needn't match MetaHuman's A-pose exactly.
- **One clean, connected piece** for each part: a head (a bust is fine), a body, or both together. No clothing or
  hair on it: the solver reads cloth as skin. No eyeballs needed; the face's features are what count.
- **Real scale**: an adult about 1.6 to 1.9 m tall, standing on the ground, facing -Y in Blender (its front view).
- Exported to FBX with `apply_scale_options='FBX_SCALE_ALL'` and imported into Unreal as a static mesh. Blender
  (x, y, z) in metres then becomes Unreal (x, -y, z) in centimetres, so the face points +Y in Unreal.

## Steps

1. **Render the portrait in Blender** with `scripts/render_portrait.py`. It renders the face front-on from a known
   camera and prints the camera as Unreal sees it:
   `blender -b <file.blend> -P <skills_dir>/unreal-metahuman-from-mesh/scripts/render_portrait.py -- --object <mesh> --out <portrait.png>`.
   The face needs its features to show: a textured or well-sculpted face, evenly lit. A blank blockout face finds
   no landmarks.
2. **Export the mesh** to FBX as above, and import it (an `AssetImportTask`, or Unreal's import tool).
3. **Enable the plugins**: `MetaHumanCharacter` (and `PythonScriptPlugin`). Restart the editor if they were off.
4. **Conform** with `scripts/conform_from_mesh.py` in the open editor (run its file with `execute_python`, then
   call `conform(...)` with the mesh's asset path, the portrait, the printed camera location, `parts` as
   `"head"`, `"body"` or `"combined"`, a new character path, and optionally a folder to export FBX to). It tracks the
   face's contours (16 curves for a good portrait), fits, moves the result to MetaHuman's A-pose and saves.
5. **Look at it.** Export the head (and body) with `export_fbx_dir`, import beside the original in Blender, and
   render both from the front, the side and three-quarters in one plain grey material. The result sits at
   MetaHuman's standard head position, so line them up before comparing. Look for: the head's outline (cranium,
   jaw, chin), whether it tipped, whether the mouth or eyes opened, the ears, the neck. Measure per region if you
   measure at all; a whole-head median hides a lost chin.

## Keep a stylized design

The fitted head has MetaHuman's topology and UVs, so its shape can be changed in Blender and brought back:
export it, sculpt it back to the design there **moving vertices only** (no adding, deleting or reordering, and
the UVs untouched), export it as FBX, import it as a static mesh, and give it to the character with
`import_from_template(character, mesh, None, None, None, params)`. Set `params.match_vertices_by_u_vs = True` (that's
the Python name), `use_eye_meshes` and `use_teeth_mesh` False when you give no eye or teeth meshes, and
`alignment_options` `SCALING_ROTATION_TRANSLATION`. On 5.9 this returned `ImportErrorCode.SUCCESS`.

Don't shrink-wrap the MetaHuman head onto the design to do the sculpting for you: snapping each vertex to the
nearest surface crumples the eyelids, nose, lips and ears, and the fit then breaks around them. Fitting one
topology onto another faithfully needs landmarks matched between the two (a wrap guided by them), which Blender
doesn't have built in. Sculpt by eye against the design, with both side by side.
6. **Then, as for any MetaHuman**: rig the face (`request_auto_rigging`, `JOINTS_ONLY` or
   `JOINTS_AND_BLENDSHAPES`), fetch textures (`request_texture_sources`) and assemble (`build_meta_human`). Epic's
   examples for each are in the engine, in `Engine/Plugins/MetaHuman/MetaHumanCharacter/Content/Python/examples/`.
   **Rigging and textures run in Epic's cloud and need the person's Epic account signed in to the editor.**
   Ask the person; never try to sign in yourself.

## Traps (found by running it)

- **`pipeline_name` must be set** to the parts' pipeline (`head_only`, `body_only`, `combined`, `head_body`); left
  empty, the solve fails with "Failed to find pipeline". The script does this.
- **Exports need the editor's UI.** In the commandlet (`UnrealEditor-Cmd -run=pythonscript`) the conform and save
  work, but `export_posed_dna`, `export_geometry` and the other exports hit a Slate assertion and crash it. Run
  in the open editor, or headless as `UnrealEditor.exe <project> -ExecutePythonScript=<script> -RenderOffscreen
  -unattended`, ending the script with `unreal.SystemLibrary.quit_editor()`.
- **The camera must be the one that made the portrait**: same position, rotation and horizontal field of view.
  The face's 2D contours are projected back into 3D through it.
- **Memory**: building MetaHuman's meshes asks for about 4.5 GB. On a PC short of memory it warns and goes on,
  slowly.
- "MetaHuman Optional Content folder not found" means the engine's optional MetaHuman content isn't installed:
  the conform still works, but skin texture synthesis and skin editing don't. It's an engine install option.
- Never add, remove or rename the character's joints, and don't delete its DNA asset before re-importing: the
  rig breaks without saying so.

## Not tried yet

The body and combined fits, cloud rigging, textures and assembly were not run when this skill was written; the
head-only fit and the From Template re-import were. Follow Epic's examples for those, and look at the result each
time.
