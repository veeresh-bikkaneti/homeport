# Homeport command center mockup: how it is built

Shell plus components, plain ES modules, no framework and no build step.

| Layer | Folder | Owns | May import |
|---|---|---|---|
| core | `core/` | state (`data.js`), commands (`commands.js`), read-only views (`derive.js`), simulator (`sim.js`), event bus (`bus.js`) | core only, never the DOM |
| ui | `ui/` | DOM helpers (`dom.js`), toast and web command runner (`actions.js`) | core, ui |
| components | `components/` | one panel each: `template`, `mount(el)`, `update()` | core, ui, never another component |
| shell | `shell/main.js` | layout slots, mounting, global event routing, the one clock, view switch | anything |

Rules a refactor should keep:
- Every action is a typed command string run through `run()` in `core/commands.js`. Buttons carry `data-cmd`; the shell routes them.
- Core never touches the screen. It calls `render()` or `emit()` on `core/bus.js`; the shell redraws components.
- A component only reads shared state and writes inside its own slot.
- Colors and type live only in `styles/tokens.css`. Each component has `styles/<name>.css`.

Mapping to antigravity-local layers (inferred): core -> `agl/core`, commands -> `agl/app`, components and shell -> `agl/ui` (web) and the terminal deck -> `run.py --monitor`.

Known shortcuts (mockup only): sample data is generated in `core/data.js`; component draw functions build HTML strings; components look up elements by id after mount.
