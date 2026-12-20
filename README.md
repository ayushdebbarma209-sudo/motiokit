# Motiokit

**Editable motion graphics for AI agents.** Motiokit turns a creative brief and design rules into a JSON scene, renders selected frames for review, and exports an MP4. The scene and its SVG assets remain editable, so an agent can revise individual layers instead of starting over.

![Motiokit reel showing Point, Path, Motion and the Motiokit wordmark](demo/output/motiokit-preview.png)

[Watch the 10-second sample reel](demo/output/reel.mp4) · [Open its scene](demo/examples/reel.json)

## What it does

- Editable text, SVG paths, shapes, PNG and JPEG images, and video layers
- Strokes, gradients, shadows, blur, and vector masks
- Parent transforms, reusable components, staggered copies, and beat-based loops
- Animated colors, dimensions, corner radii, independent axis scaling, motion paths, Bézier easing, and springs
- Local music, effects, and narration tracks mixed into MP4 or WebM exports

## Editable titles and audio

![Night Shift title with animated audio bars](demo/output/title.png)

[Watch Night Shift with sound](demo/output/night-shift.mp4) · [Inspect the scene](demo/examples/title.json) · [Review eight frames](demo/output/title-sheet.png)

Use Python 3.10+ and run setup with the same interpreter that starts MCP. Extended scenes use the portable renderer on all platforms, including macOS. Check `extended_renderer.ready` in the capability response. Basic shapes and SVG scenes can still use native Swift. Text uses installed fonts, so type metrics can differ across computers.

```sh
python3 codebase/motion.py setup
python3 codebase/motion.py --workspace demo validate_scene '{"path":"examples/title.json"}'
python3 codebase/motion.py --workspace demo preview_frame '{"path":"examples/title.json","output":"output/title-check.png","time":1.25}'
```

After reviewing the PNG, substitute its preview ID below. Use fresh output paths. Each additional delivery transcodes the master. `contain` preserves the full scene with black padding. `cover` trims the edges to fill the frame. Adjust the scene layout separately when important elements would be cropped.

```sh
python3 codebase/motion.py --workspace demo render_video '{"path":"examples/title.json","output":"output/master.mp4","accepted_preview":"PASTE_PREVIEW_ID","deliveries":[{"output":"output/square.webm","resolution":[720,720],"fit":"contain"},{"output":"output/portrait.mp4","resolution":[1080,1920],"fit":"contain"}]}'
```

The [scene field guide](codebase/skills/motiokit/SKILL.md#scene-fields) covers layer properties, timing, direct asset downloads, and audio. The [original reel](demo/examples/reel.json) uses three repeat definitions for its 30 latitude, coil, and blade layers. Individual IDs such as `latitude-3` remain editable.

## Agent skill and starter scenes

The [Motiokit skill](codebase/skills/motiokit/SKILL.md) turns a brief into a timed shot list, sets visual priorities, and guides the agent through preview critique and layer edits. With a standalone MCP connection, give your agent the skill file alongside the tools.

> Animate my SVG as a three-second square reveal. Use the brand colors, hold the final mark for at least a second, and show me the opening, reveal, and final pose before export.

| Starter | Format at 30 fps | Editable elements |
| --- | --- | --- |
| [Logo reveal](codebase/skills/motiokit/assets/reveal/) | 1080 × 1080 · 3 s | SVG mark, expanding disc, and halo |
| [Comparison](codebase/skills/motiokit/assets/comparison/) | 1280 × 720 · 4 s | Five sample bars, staggered entrances, and accent color |
| [Orbit loop](codebase/skills/motiokit/assets/orbit/) | 1080 × 1920 · 4 s | Twelve ellipse rotations and a pulsing center |

Copy a starter into a fresh folder to keep its assets together. For example, after setup, run these commands from the repository root and open `my-reveal/preview.png`.

```sh
cp -R codebase/skills/motiokit/assets/reveal my-reveal
python3 codebase/motion.py --workspace my-reveal validate_scene '{"path":"scene.json"}'
python3 codebase/motion.py --workspace my-reveal preview_sheet '{"path":"scene.json","output":"preview.png","times":[0,0.5,1,2.95],"columns":4}'
```

## Try the example

Use Python 3.10+ for portable rendering. The native macOS path supports Python 3.9 when an H.264 encoder is available. `setup` installs the pinned renderer and encoder dependencies when needed.

```sh
python3 codebase/motion.py setup
python3 codebase/motion.py --workspace demo get_capabilities
python3 codebase/motion.py --workspace demo validate_scene '{"path":"examples/reel.json"}'
python3 codebase/motion.py --workspace demo preview_sheet '{"path":"examples/reel.json","output":"output/my-preview.png","times":[1.65,3.85,6.5,9.2],"columns":4}'
```

Inspect `demo/output/my-preview.png`. The preview response contains a `preview_id` tied to the saved scene and SVG assets. Pass it to export, using a fresh output name:

```sh
python3 codebase/motion.py --workspace demo render_video '{"path":"examples/reel.json","output":"output/my-reel.mp4","accepted_preview":"PASTE_PREVIEW_ID"}'
```

Motiokit requires a reviewed preview before export. If the scene or an SVG changes, render a new preview and use its new ID.

## Connect an MCP client

Generate configuration for a dedicated project directory:

```sh
python3 codebase/motion.py --workspace "/path/to/project" config mcp
```

The server uses that directory as the project workspace. SVG paths are relative to the project JSON, and project and output paths stay inside the workspace. The CLI and MCP server share these operations.

| Tool | Purpose |
| --- | --- |
| `get_capabilities` | Discover the renderer, formats, layers, properties, and easing values |
| `create_project` | Create an editable project |
| `apply_scene` | Set an initial declarative scene |
| `edit_scene` | Revise a saved scene by stable layer ID |
| `inspect_scene` | Read project or layer state |
| `validate_scene` | Return actionable schema and asset errors |
| `preview_frame` | Render a PNG at a selected time |
| `preview_sheet` | Render a contact sheet of selected times |
| `import_asset` | Download a direct public HTTPS SVG, PNG, or JPEG into the workspace |
| `render_video` | Export a reviewed revision to MP4 or WebM with optional delivery sizes |

Replace `config mcp` with `config codex` for Codex TOML or `config claude` for Claude Code JSON.

## Project layout

| Path | Contents |
| --- | --- |
| [`codebase/`](codebase/) | CLI, MCP server, scene engine, renderers, manifests, and package builder |
| [`demo/examples/`](demo/examples/) | JSON projects, SVG artwork, and an original audio track |
| [`demo/output/`](demo/output/) | MP4 reels, preview sheets, and transition frames |
| [`docs/`](docs/) | Original product requirements and acceptance criteria |
| [`tests/`](tests/) | Regression tests for scene validation, animation, MCP edits, and preview approval |

## Develop and package

Run the regression suite from the repository root:

```sh
PYTHONPATH=codebase python3 -B -m unittest discover -s tests -v
```

Build the plugin marketplace, Python archive, and npm package with Python, npm, and OpenSSH installed.

```sh
python3 -B codebase/package_plugin.py --one-time-key
```

Packages are written to `dist/`. The plugin, standalone skill ZIP, and npm archive include the agent instructions and all three starter directories. The Python archive contains the runtime only. For a public release, replace `--one-time-key` with `--signing-key /absolute/path/to/key` and keep the key outside the repository.
