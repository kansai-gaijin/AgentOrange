---
name: unreal-mcp-habits
description: Before driving Unreal Editor through Unreal MCP: finding tools without flooding your context, and the mistakes agents make there with materials, Blueprints and placed actors.
---

# Working in Unreal through Unreal MCP

Learned from Epic's own instructors (Unreal MCP office hours, 5.8) and Epic's Unreal MCP documentation.

## Find tools cheaply

Unreal MCP lists four meta-tools, not its hundreds of tools: `list_toolsets`, `describe_toolsets`,
`describe_tools` and `call_tool`.

- Start with `list_toolsets`, then `describe_toolsets` *without* schemas to see a toolset's tools.
- Get schemas only for the tools you'll call, with `describe_tools`. A whole toolset's schemas can be huge:
  Epic measured materials at 2,000 to 26,000 tokens and Niagara at about 250,000. Asking for all of them
  fills your context, and some clients cut it short without saying so, after which you work by trial and
  error, slowly.
- If a simple job, such as making a material, takes more than a few minutes, suspect that, not the job.
- Unreal also serves skills written in Python: `ToolsetRegistry.AgentSkillToolset`'s `ListSkills`, then
  `GetSkills` for the ones that fit (placing actors, materials, Blueprints, UI, lighting, Niagara,
  MetaSounds, Sequencer). Read them before that work.
- A tool that isn't there may be in a toolset plugin that's off; say which to turn on rather than working
  around it.

## Change the right thing

- **Edit the class, not the copy.** The player character and anything else spawned while the game runs is not
  in the level. A change "to the player" belongs in its Blueprint class (such as `BP_ThirdPersonCharacter`),
  or in its C++ class; a component added to a placed copy is lost when the game starts.
- **Name things exactly**: the asset's path (`/Game/Characters/BP_Fox`), the actor's label, the level. Look
  before you change: ask the editor what's selected, what's in the level, what a Blueprint already has.
- **One change at a time**, checked before the next. Unreal runs MCP calls one after another on its game
  thread; a long chain of guesses fails somewhere in the middle and is hard to unpick.

## Materials

Build materials from material expression nodes. Don't write the whole material as HLSL in a Custom node:
the material editor's nodes compile for every platform and are optimised for you, and a Custom node is
only for what no node can do. Prefer a material instance of an existing parent to a new material when only
values change.

## Blueprints and game logic

- No chains of Delay nodes for anything timed: use a Timeline, or a timer (`Set Timer by Event`).
- Avoid Event Tick. Use events, timers or a component that ticks only when needed. Epic's instructor has his
  build fail when anything uses Event Tick; a project can do the same with a check in its validation.
- Agents write better C++ than Blueprint graphs, and there's far more of it to learn from. For real logic,
  write C++ and use Blueprints as containers: subclasses that set values, meshes and references, with empty
  graphs.
- Editor Python is for building and changing things in the editor; it doesn't run in the game.

## Animation

Unreal MCP can set up Sequencer, Control Rig and Animation Blueprints, but it can't make motion itself. Some
animation settings are only reachable through editor Python (`execute_python`). Make motion in a tool made
for it, such as Blender, and import it.
