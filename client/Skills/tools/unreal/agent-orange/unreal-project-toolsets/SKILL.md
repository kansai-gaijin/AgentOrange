---
name: unreal-project-toolsets
description: Turn editor work you'd otherwise script again and again in Unreal (a check, a setup step, a placement or import routine) into a tool of the game's own, a Python toolset registered with Unreal's Toolset Registry, so every later agent calls it through Unreal MCP instead of rewriting the script. Use when you've written the same editor Python twice, when a check or setup step will be needed again, or when the person asks for a tool for agents in Unreal 5.8 or later.
---

# Tools of the game's own, in Unreal

Unreal MCP (5.8 and later) offers every tool registered with the Toolset Registry to every agent that
connects. A game can register its own, in Python, from its Content folder. A script you run once through
`execute_python` is gone when the conversation ends; a toolset stays with the game, shows up in
`list_toolsets`, has a schema the agent can read, and is called the same way every time.

Make one when:
- you've written the same editor Python twice, or you would have to next time;
- a check the game will need again (its data is valid, every level has a player start, creatures sit on
  the ground) or a setup step (place props on a surface, wire a material) is being done by hand;
- the person asks for a tool.

Don't make one for a one-off change, or to wrap a tool Unreal already has: look in `list_toolsets` first.

## Where it goes

```
<Project>/Content/Python/init_unreal.py           runs when the editor starts; registers the toolsets
<Project>/Content/Python/<game>_tools/__init__.py  register() and unregister()
<Project>/Content/Python/<game>_tools/<area>.py    one toolset class per area, such as checks.py
<Project>/Skills/<skill-name>/SKILL.md             optional: how and when to use them (see below)
```

The Python Editor Script Plugin and the Toolset Registry are on wherever Unreal MCP's All Toolsets plugin
is, as in projects Agent Orange makes. Use the game's own short name for `<game>_tools`, in snake case.

`init_unreal.py`, guarded so the game still opens where the registry isn't:

```python
import unreal

if hasattr(unreal, "ToolsetRegistry"):
    import mygame_tools
    mygame_tools.register()
```

`mygame_tools/__init__.py`, as Epic's own plugins do it (ML Deformer's, for example):

```python
"""MyGame's own tools for agents."""
from toolset_registry.registration import Registration

from mygame_tools.checks import MyGameChecks

_registration = Registration([MyGameChecks])


def register() -> None:
    if not _registration.register():
        raise RuntimeError("Toolset Registry is unavailable.")


def unregister() -> None:
    _registration.unregister()
```

## A toolset

```python
import unreal
import toolset_registry


@unreal.ustruct()
class MissingStart(unreal.StructBase):
    """A level with no player start."""
    level = unreal.uproperty(str, meta={"ToolTip": "The level's package path, such as /Game/Maps/Island"})


@unreal.ustruct()
class LevelCheck(unreal.StructBase):
    """What check_levels found."""
    checked = unreal.uproperty(int)
    missing_start = unreal.uproperty(unreal.Array(MissingStart))


@unreal.uclass()
class MyGameChecks(unreal.ToolsetDefinition):
    """Checks MyGame's content the way the game needs it: levels, creatures and data."""

    @toolset_registry.tool_call(mode=unreal.ToolAccessMode.READ)
    @staticmethod
    def check_levels(folder: str = "/Game/Maps") -> LevelCheck:
        """Find every level under a folder that has no player start.

        Args:
            folder: Content folder to search, such as /Game/Maps.

        Returns:
            How many levels were checked, and each one with no player start.
        """
        ...
```

What Epic asks of a tool, and why:
- **One small job per tool**, named for what it does. Agents pick tools by name and description.
- **Typed arguments and a struct back**, not a string. Annotations and `unreal.uproperty` fields become the
  tool's JSON schema; `meta={"ToolTip": ...}` becomes a field's description and `ClampMin`/`ClampMax` its
  limits. A free-form string has no schema, so the agent has to guess how to read it.
- **The docstring is the tool's description**, with `Args:` and `Returns:` sections as above. Write it for
  an agent that has never seen the game.
- **Set `mode` on every tool**: `READ` changes nothing, `WRITE` changes assets or the level, `EXECUTE` runs
  something (a build, play in editor). It defaults to `EXECUTE`, and it's sent to clients as whether the
  tool only reads.
- **Tools are static methods** on a `ToolsetDefinition`, with `@toolset_registry.tool_call` above
  `@staticmethod`.
- **Raise an exception for a failure** with a message that says what to do; the agent gets it as the tool's
  error.
- **Keep each call short.** Unreal runs MCP calls one at a time on its game thread, and Claude Code gives up
  on one after about two minutes. Split long work, such as scanning every asset, into calls by folder;
  through Agent Orange, run a long one with `start_tool_call`.
- **Save on purpose.** A `WRITE` tool that changes assets should say whether it saved them, or take a
  `save: bool` argument, as Unreal's own import tools do (`bSave`, false unless given).

## Try it without restarting the editor

1. Run this through Unreal's own `execute_python` tool (in `editor_toolset.toolsets.python_scripting.PythonScriptingTools`,
   reached with `call_tool`):
   ```python
   import toolset_registry, mygame_tools
   toolset_registry.reload_module(mygame_tools)
   unreal.SystemLibrary.execute_console_command(None, "ModelContextProtocol.RefreshTools")
   ```
   On the very first run, `mygame_tools.register()` in place of `reload_module`, as nothing is registered yet.
   `reload_module` reloads the package and every module in it, and registers its toolsets again;
   `ModelContextProtocol.RefreshTools` has Unreal MCP read the registry again.
2. Find it with `list_toolsets`: a Python toolset is named by its module path, such as
   `mygame_tools.checks.MyGameChecks`. `describe_toolsets` with `include_schemas: true` shows its schema.
3. Call it with `call_tool`, once with good arguments and once with bad ones, and read both answers.
4. If it doesn't appear, look in the Output Log for `LogToolsetRegistry` and `LogPython` errors. If the
   schema looks stale, reconnect, or restart the editor with `close_tool` and `open_tool`.

A tool isn't done until a call through MCP has given the right answer on the real game's content.

## Tell the next agent

- If the tools need know-how (an order to call them in, what a result means), write a skill beside the game:
  `<Project>/Skills/<skill-name>/SKILL.md`, with `name` and `description` frontmatter. Unreal serves it to
  agents, and Agent Orange gives the game's skills to every conversation about it.
- Add a lesson with `add_lesson`, tool `Unreal Engine`, such as: "check_levels in mygame_tools.checks finds
  levels with no player start; run it before a playtest build."
- Commit the toolset with the work that needed it.

## Not for

- Work in a packaged game: Python toolsets run in the editor only. A tool a cooked build needs is C++,
  marked `AIRuntimeCallable`.
- Anything that needs to run while another MCP call is still going: calls queue on the game thread.
