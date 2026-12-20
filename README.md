# Motiokit

**Editable motion graphics for AI agents.** Motiokit turns a creative brief and design rules into a JSON scene, renders selected frames for review, and exports an MP4. The scene and its SVG assets remain editable, so an agent can revise individual layers instead of starting over.

![Contact sheet from the sample reel](demo/output/preview.png)

[Watch the 10-second sample reel](demo/output/reel.mp4) · [Open its scene](demo/examples/reel.json) · [Read its design rules](demo/examples/design.md)

## What it does

- Draws rectangles, ellipses, and imported SVG artwork in ordered layers.
- Animates position, scale, rotation, and opacity with keyframes and easing.
- Resolves editable palette tokens in shape and background colors.
- Validates scenes, previews a frame or contact sheet, and exports H.264 MP4.
- Exposes the same nine operations through a CLI and a local stdio MCP server.

The current runtime uses Python for scene validation and frame evaluation, Swift for native macOS rendering, and a portable SVG renderer on supported systems. FFmpeg handles video encoding. The renderer runs locally; the agent supplies the creative plan. See the [product requirements](docs/prd.md) and [decision journal](docs/logs.md) for scope and implementation status.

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

Motiokit requires a reviewed preview before export. If the scene or an SVG changes, render a new preview and use its new ID. The [agent skill](codebase/skills/motiokit/SKILL.md) describes the full authoring and revision workflow.

## Connect an MCP client

Generate configuration for a dedicated project directory:

```sh
python3 codebase/motion.py --workspace "/path/to/project" config mcp
```

The server uses that directory as the project workspace. SVG paths are relative to the project JSON, and project and output paths stay inside the workspace. The nine tools are:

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
| `render_video` | Export an accepted scene to MP4 |

For client-specific setup, plugin and standalone skill packages, and release verification, see the [installation guide](docs/INSTALL.md).

## Project layout

| Path | Contents |
| --- | --- |
| [`codebase/`](codebase/) | CLI, MCP server, scene engine, renderers, manifests, and package builder |
| [`codebase/skills/motiokit/`](codebase/skills/motiokit/) | Agent authoring skill |
| [`demo/examples/`](demo/examples/) | Editable sample project, SVG assets, and design rules |
| [`demo/output/`](demo/output/) | Sample MP4 and preview images |
| [`docs/`](docs/) | Requirements, installation, design references, and decision journal |
| [`tests/`](tests/) | Regression checks |
| [`skills/security-audit/`](skills/security-audit/) | Local development audit skill; excluded from release packages |

## Develop and package

Run the regression suite from the repository root:

```sh
PYTHONPATH=codebase python3 -B -m unittest discover -s tests -v
```

Build the plugin marketplace, standalone skill, Python archive, and npm package:

```sh
python3 -B codebase/package_plugin.py --one-time-key
```

Packages are written to `dist/`. For a public release, use a persistent signing key held outside the project; the [installation guide](docs/INSTALL.md) explains signature and checksum verification. Local build caches, previous packages, and the older journal are stored in the Git-ignored `diff/` folder on the development machine.
