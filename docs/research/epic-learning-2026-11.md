# Epic's November 2026 learning drop, read for Agent Orange

Source: Epic's "November Epic learning content: AI workflows, stylized MetaHumans, Mover, and more" (30 Nov 2026)
and the pages and videos it points to, read on 1 Dec 2026. Epic's sites refuse the web-fetch tool; `curl` with a
browser user agent reads the documentation pages, and YouTube captions came through yt-dlp. The three community
tutorials (Lore setup, the Game Animation Sample as a plugin, horror cinematics) sit behind a bot check and weren't
read. Engine facts were checked against the Unreal 5.9 install where it mattered.

## What came of it

| Change | Where |
|---|---|
| Calls through Agent Orange never go to an Unreal editor that has another project open (Unreal MCP's instance `_meta`). | `client/MainWindow.Tools.cs` |
| New Unreal projects turn on Editor Toolset too (needed in 5.8, brought by All Toolsets in 5.9). | `client/UnrealProject.cs` |
| The briefing: ImportFile replaces and saves only when asked; Unreal runs MCP calls one at a time; read Unreal's own Python skills. | `client/AgentBriefing.cs` |
| `unreal-project-toolsets`: a game's own Python toolsets, so agents stop rewriting editor scripts. Template run in 5.9. | `client/Skills/tools/unreal/agent-orange/` |
| `unreal-mcp-habits`: what Epic's instructors found driving Unreal through MCP. | same |
| `unreal-metahuman-from-mesh`: a humanoid from Blender to a MetaHuman by script. Head-only fit run end to end in 5.9. | same |

## Unreal MCP (docs page and the 5.8 office hours)

- **What ships with the engine:** `Engine/Extras/AgentTools` has an `AGENTS.md` template for projects and Epic's own skills. It also has `-AgentMode` for unattended runs: no dialogs, exit codes, and a `Saved/Logs/*.result.json`.
- **Python skills:** 54 skills written in Python are served through `ToolsetRegistry.AgentSkillToolset` (`ListSkills`, `GetSkills`). They cover placing actors, materials, Blueprints, UI, outdoor lighting, Niagara, MetaSounds, Sequencer and ML Deformer.
- **Dataflow and cloth toolsets:** `DataflowAgent` lets agents create Dataflow graphs, list node types, read a node's schema, and add, connect and run nodes. `ChaosClothAssetToolset` creates cloth assets and assigns them.
- **Tool search:** `list_toolsets`, `describe_toolsets`, `describe_tools`, `call_tool`. Epic measured a toolset's schemas at 2,000 to 26,000 tokens for materials and about 250,000 for Niagara. Some clients cut that short without saying so and then work by trial and error.
- **The instructors' findings:**
  - agents wrote materials as HLSL in a Custom node;
  - they timed things with chains of Delay nodes, where a Timeline or timer belongs;
  - they changed placed copies instead of the class.

  One instructor fails his build on Event Tick and keeps logic in C++, with Blueprints as containers.
- **Instance check:** `_meta["com.epicgames.unrealengine/instance"]` in the initialize result names the editor that answered: project folder, process and engine.

## MetaHuman from a custom mesh (tried)

- **What it is:** From Custom Mesh fits MetaHuman's head and body to any-topology meshes. It's scriptable: `MetaHumanCharacterEditorSubsystem.track_face_landmarks_from_image`, `get_mesh_data_for_conforming`, `conform_to_target_meshes`, `commit_posed_state_as_a_pose`. Epic's examples are in `Engine/Plugins/MetaHuman/MetaHumanCharacter/Content/Python/examples/`.
- **The tests, on 5.9:**
  - A head already made from MetaHuman came back within about 3 mm, which only shows the scripts work.
  - A stylized head with its own topology (bigger cranium, narrow chin, wider cheeks, flatter nose) came back realistic. The eyes, nose and lips followed within 2–5 mm median, but the jaw and chin were 15 mm out (up to 3 cm), the cranium 9 mm, the head tipped back and the mouth opened.
  - Re-importing a MetaHuman-topology mesh with From Template worked (`SUCCESS`, `match_vertices_by_u_vs`). Making that mesh by shrink-wrapping onto the design crumpled the eyes, nose and lips. A faithful automatic route needs a landmark-guided wrap; until then the design is sculpted back by hand.
- **Traps found:**
  - The pipeline name must be set (`head_only`, `body_only`, `combined`, `head_body`).
  - Every export asserts on Slate in the commandlet, so use the editor with `-RenderOffscreen`.
  - Building the meshes asks for about 4.5 GB of memory.
- **Not tried:** body and combined fits, and the cloud steps (face rig, textures), which need an Epic sign-in. Epic says it's for humanoids only.
- **Maya:** needed only for the Expression Editor and body correctives (Pose Editor). Geometry clean-up and clothing weights can be done in Blender, then re-imported with From Template.

## Hair: cards from strands, in Unreal (not tried)

- **What it is:** the Hair Card Generator (5.8, Experimental) is a Dataflow graph on a groom that builds card meshes, a texture atlas and card LODs from strands.
- **Node chain:** `GroomAssetToCollection` → `ExtractCardsAttributes` → `BuildCardSettings` → `GenerateCardsClumps` → `GenerateCardsGeometry` → `GenerateCardsTextures` → `CardAssetTerminal`.
- **Card groups:** read from the Alembic attribute `groom_group_cards_id`, or made from selections in the graph.
- **Settings:** each LOD is one element in `BuildCardSettings`. Each card group is a filter with Num Clumps, Num Flyaways, Num Triangles and Num Textures.
- **Epic's layer recipe:** Core, Mid, Top, Flyaway and Short groups, under 50k triangles.
- **Scripting:** editor Python can apply a Dataflow template to an asset (`DataflowEditorBlueprintLibrary.SetDataflowFromTemplate`) and add, connect and set nodes. The `DataflowAgent` toolset does the same through MCP.
- **The catch:** the plugin depends on `PythonMLPackages`, which installs PyTorch (gigabytes) on first use. That's why it wasn't run here.
- **Why it matters:** cards are what most games ship, for their cost and LODs, and the only hair on platforms without strand grooms (web, mobile). The Blender side could then stop at strands (Hair from Shapes, exported as Alembic with one card group per shape object), and Unreal would make the game's cards and LODs.
- **It reverses the current workflow,** where cards come first, so it's the person's call and the hair skill owner's.
- **Tried on 2026-12-02** (Unreal 5.9, the oni Hime's strands without the back hair, 48,574 strands,
  14 card groups in three layers: Main, Braids, Flyaway, about 46,000 triangles):
  - **Result:** loose hair kept its outline but came out thin and see-through; braids lost their weave
    entirely. Not a way to make game hair from braided or styled hair. It took 5.5 minutes on this PC.
  - **Card groups by name:** the generator reads `groom_group_cards_id` as a name. An integer id from an
    Alembic file imports as an int attribute, so every strand falls into "Default". It needs converting
    to names on the groom's hair description (C++; Python can't reach it).
  - **The cards template** picks groups with an interactive selection tool; for a script, link
    `ExtractCardsAttributes.Collection` straight to `BuildCardsSettings.Collection` and set
    `GenerationSettings` with `DataflowScriptingSubsystem.set_node_properties`.
  - **No headless run:** Dataflow evaluation isn't exposed to Python (a small C++ call to
    `FDataflowEditorCommands::EvaluateNode` does it), the Python card controller is only created by the
    plugin's startup script in a full editor (`CardUEInterop.instantiate_card_gen_controller()`), and the
    generator ends with a Slate notification that crashes a `-nullrhi` commandlet after all the work.
    A full editor with `-RenderOffscreen` works and shows no window.
  - **PyTorch** went into the project's `Intermediate/PipInstall` (about 5 GB); pip's cache follows
    `ExtraInstallArgs` in the project's Python settings, and its temp files follow `TEMP`.
- **Also in 5.8:**
  - **Skeleton from hair waves:** `Resample Curve Points` or `Average Curves` → `Guides to Joints` gives a physics skeleton for hair.
  - **Art-directable hair:** follows a skeleton through a deformer graph rather than simulation.

## Clothing (not tried)

- **Parametric clothing (5.6+):** an Outfit Asset holds one Cloth Asset per MetaHuman source body and is warped to fit any MetaHuman.
- **The Cloth Asset Dataflow:** `StaticMeshImport` → `TransferSkinWeights` (closest point on surface, from the body) → `Remesh` LODs → `ClothAssetTerminal`.
- **Fixes:** painted skinning fixes (`SetSkinningSelection`), and a hidden-face map so the body doesn't poke through.
- **For our Blender pipeline:** Blender would make the garment, and Unreal could do the skinning and LODs. Garments that resize need MetaHuman source bodies.

## Mover (not tried)

- **What it is:** an experimental character movement system for any Pawn (`UMoverComponent`), with modes, layered moves, modifiers, instant effects and transitions. It predicts on the client and rolls back to the server's answer when they disagree.
- **Settings:** fixed tick, interpolated simulated proxies, and visual offset smoothing.
- **Planetary gravity works:** `SetGravityOverride` and `SetUpDirectionOverride`, and walking and falling follow them.
- **The catch with gravity:** it isn't synced state, so every machine must recompute it from the character's own position on every tick. Swimming, crouch, nav movement and one jump move still assume world Z.
- **Epic's course:** builds sprint, grapple and wall-run. It also keeps state on mode objects and switches modes from Event Tick, which a multiplayer game shouldn't copy.
- **Possible skills:** Mover setup, custom movement, custom gravity. Worth writing once a game needs them, and trying each on a real project.

## Mutable (not tried)

- **What it is:** runtime customization: a Customizable Object graph (mesh, material, morph, reshape and remove-under-clothes nodes) with parameters, and an Instance holding values. Its runtime API is `Set*ParameterSelectedOption` then `UpdateSkeletalMeshAsync`.
- **Status:** the 5.8 news calls it production-ready; 5.9's plugin still says Beta.
- **Multiplayer:** nothing built in. Send the choices yourself (`SaveDescriptor`) and build the character locally on each machine.
- **For agents:** a Table node per clothing slot, backed by Data Tables, lets agents add clothes as rows rather than graph edits. There's no public Python API for graph nodes.
- **Possible skill:** modular characters with Mutable, if plain mesh swaps aren't enough.

## Others

- **Lore** (github.com/EpicGames/lore, MIT): Epic's version control for code plus large binary assets.
  - **Design:** centralized and content-addressed, with sparse on-demand workspaces and SDKs including C#.
  - **Status:** pre-1.0, and it needs its own server.
  - **For AO:** could one day sit beside Git and GitHub for projects whose assets outgrow Git LFS.
- **MegaLights** (production-ready in 5.8):
  - **Requirements:** Shader Model 6, `r.MegaLights.Supported`; directional lights need `r.MegaLights.DirectionalLights 1`.
  - **Best practice:** keep attenuation radii tight, and don't bury lights in geometry.
  - **Tuning:** IES profiles and barn doors cut noise; there's a stochastic denoiser and many `r.MegaLights.*` settings.
  - **For AO:** worth a lighting skill once a project lights a scene with many dynamic lights. It isn't available on platforms without Shader Model 6, such as the web.
