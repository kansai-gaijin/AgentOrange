# Agent Orange's own Unreal skills

Skills written for Agent Orange, for games made in Unreal Engine. Sessions of a project whose engine is Unreal get them,
beside the skills Unreal ships (`Engine/Extras/AgentTools/Skills`, plugins' `Skills` folders and the game's own `Skills`
folder, `client/UnrealSkills.cs`).

| Skill | Why |
|---|---|
| `unreal-metahuman-from-mesh` | Nothing turned a character modelled in Blender into a rigged human short of Maya. MetaHuman Creator's From Custom Mesh does, and it's scriptable. Its two scripts were run end to end on 5.9. On a head already made from MetaHuman it reproduces the head (which only shows the scripts work); on a stylized head of other topology the features followed but the design was pulled back to a realistic human (jaw and chin 15 mm out, head tipped, mouth open), so the skill says to sculpt the design back and re-import with From Template, which was also run. Shrink-wrapping instead crumpled the face. Body, combined, cloud rigging and assembly not run. See `docs/research/epic-learning-2026-11.md`. |
| `unreal-mcp-habits` | What Epic's own instructors found driving Unreal through MCP (office hours on Unreal MCP in 5.8): describing a whole toolset can cost hundreds of thousands of tokens, agents wrote materials as HLSL and timed things with chains of Delay nodes, and changed placed copies instead of classes. |
| `unreal-project-toolsets` | Agents wrote the same editor Python again in each conversation. Unreal MCP (5.8 on) serves any tool registered with the Toolset Registry, so a game can keep its own checks and setup steps as tools every later agent finds in `list_toolsets`. Written from Epic's Unreal MCP documentation and the Python toolsets in Unreal 5.9's own plugins (ML Deformer, Toolset Registry). Its template was run headless in a blank Unreal 5.9 project (`UnrealEditor-Cmd -AgentMode -run=pythonscript`): `init_unreal.py` registered it as `mygame_tools.checks.MyGameChecks`, the tool answered, and `toolset_registry.reload_module` registered it again. Not yet called through MCP by an agent on a real game. |
