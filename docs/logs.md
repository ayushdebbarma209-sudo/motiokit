# Motiokit decision journal

## 20 December 2026 · Local MVP

### 01 · Run locally on Apple Silicon

**Decision.** Use Python 3.9+ for the CLI, MCP server, JSON validation, and keyframe evaluation. Compile a Swift renderer on first preview. It uses Core Graphics for drawing and AppKit for SVG import. FFmpeg encodes the verified MP4. AVFoundation is a fallback on hosts with a system H.264 encoder.

**Evidence.** The development host is arm64 macOS with Python 3.9.6 and Swift 6.4.2. Rust, Cargo, FFmpeg, Docker, and both candidate engines were absent from the executable path. Shell DNS failed for GitHub. The GitHub connector made a source review possible.

| Candidate | Evidence from upstream | Pending |
| --- | --- | --- |
| [EffectCraft / ArtCraft](https://github.com/storytold/effectcraft) | README blob `2822f62` describes JSON projects, a CLI render queue, MCP, and native macOS operation. | Test headless SVG, edits, preview, MP4, and integration cost locally. |
| [AgentFX](https://github.com/agentfxhq/agentfx) | README blob `c9ffa73` describes Reel Script, a Python MCP server, and Rust and FFmpeg build requirements. | Run a matching scene and compare frame output, performance, and edit round trips. |

**Revisit.** The backend is provisional. Reconsider the PRD's Rust option after measuring both candidates on the target Mac and verifying licenses for any code proposed for reuse. Keep the renderer input boundary small so a replacement can consume the same evaluated poses.

### 02 · Make each scene portable and editable

**Decision.** Store the project, optional named palette, and ordered scene layers together in JSON. Keep SVGs beside the project under relative paths. A color such as `$ink` resolves through the palette. SVG artwork keeps its authored internal colors. A skill supplies the creative rules and the agent translates them into the project.

**Reason.** JSON works in Python, Swift, and MCP without a package install. Stable IDs let the agent adjust a single layer. A track holds its first and last values outside its keys. Easing belongs to the destination key. Integer frame indices divided by FPS give consistent timestamps for seeking and export. At 30 FPS, the last frame of a 10-second reel is at 299/30 seconds.

**Trade-off.** The prototype evaluates a complete job in memory. Use the limits in `scene.py` until longer projects justify streaming. The original PRD's YAML block is illustrative.

### 03 · Keep CLI and MCP behavior aligned

**Decision.** Expose the same nine operations through a JSON CLI and a local stdio server. Match the [MCP lifecycle](https://modelcontextprotocol.io/specification/2025-06-18/basic/lifecycle) and [tools contract](https://modelcontextprotocol.io/specification/2025-06-18/server/tools) for protocol version 2025-06-18. Return both image data and local paths for previews.

**Reason.** One implementation lets an agent rehearse commands locally and run them through MCP. The server uses its working directory as its project root. A workspace lock serializes tool writes and renders. Validation happens before replacement, and temporary files keep failed edits and exports from replacing the last good output.

### 04 · Tie export to preview review

**Decision.** Hash the scene document and referenced SVG contents. A successful preview records its revision locally and supplies a preview ID. The agent or user reviews the PNG, then the caller passes the accepted ID to export.

**Trade-off.** The ID confirms the revision was previewed. Visual approval is the caller's decision. Changing a property or SVG invalidates the old ID. Clearing the build cache requires another preview.

### 05 · Translate the five design references into one workflow

**Decision.** Use UI UX Pro Max for visual roles, Taste Skill for composition, Huashu for shot direction, Remotion for explicit timing, and Impeccable for targeted critique. Keep their suggestions in the agent layer. See [skills.md](skills.md) for the sources.

**Example.** With no supplied brand artwork, the demo uses an original Motiokit identity. Its repeated point becomes an orbit and then the center of a folding emblem. The sample uses outlined SVG lettering, timed transforms, and explicit palette roles. The asset directory travels with the editable project.

### 06 · Encode H.264 with FFmpeg

**Evidence.** VideoToolbox exposed no H.264 encoder in this session. The native JPEG MP4 experiment failed during an actual write. An existing npm cache contained FFmpeg 6.0 with libx264, verified through its encoder listing and a test export.

**Decision.** Stream packed BGRA frames from Swift to FFmpeg, using libx264, CRF 16, YUV 4:2:0 and fast-start MP4. This avoids intermediate frame files. Share the raster for repeated SVG instances at the same size.

**Local setup.** The encoder lookup order is `MOTIOKIT_FFMPEG`, the executable path, then a local `.build/ffmpeg` link to the cached binary. A clean checkout or cleared npm cache may need the environment variable. The AVFoundation H.264 path still needs a test on a host that exposes the encoder.

### 07 · Verification record

| Check | Observed result |
| --- | --- |
| MCP stdio | Exercised initialization, discovery, and all nine tools. Created a project, applied a design and scene, revised a layer by ID, and reopened it. |
| Invalid edits | The opacity error identified `scene.layers[0].opacity`. The saved project survived the failed patch. Updates to either a layer or an SVG blocked reuse of the previous approval. |
| Agent skill | The skill validator accepted [the local entry point](../codebase/skills/motiokit/SKILL.md). The agent reads the brief and authors the JSON. No remote model service is required by the server. |
| Visual review | Reviewed the [eight-frame sheet](../demo/output/preview.png) and [transition samples](../demo/output/transitions.png). The incoming guides were delayed to clear the expanding color wipes. |
| Full export | [Point, Path, Motion](../demo/output/reel.mp4) uses 44 layers and 10 SVG files. FFmpeg and OpenCV decoded all 300 frames at 1080 × 1920, 30 FPS, 10 seconds. The silent H.264 file is 7,553,336 bytes. |
| Preview fidelity | Compared nine decoded frames with freshly rendered full-resolution PNGs at matching timestamps. Mean absolute channel differences ranged from 1.11 to 3.01 on a 0–255 scale. |
| Repeatability | Two full exports and the repeated preview sheet matched byte for byte on this host. The movie SHA-256 is `1023f71450693d06a8c89258b51dbb33a713167ac9b417e38ba612e3c771e25f`. |
| Timing | Full MCP renders took 23.15 and 14.22 seconds, excluding first compilation. These are individual observations with different cache conditions. |
| Regression suite | Six tests passed with `python3 -B -m unittest -v`, covering schema checks, SVG constraints, interpolation, edit persistence, and rejected exports. |

## 20 December 2026 · Version 0.2.0 · Agent distribution

### 08 · Package one engine for multiple hosts

**Decision.** Follow [Sculta's agent connection model](https://github.com/wrong-nebula/sculta/blob/main/docs/how-to/connect-ai-agents.md) with a local stdio server, CLI and drop-in skill. The marketplace ZIP includes [Agent Plugins manifests](https://developers.openai.com/codex/plugins/build/) and [Claude Code metadata](https://code.claude.com/docs/en/plugins-reference). Also build a standalone skill, a single Python archive, and an npm tarball with CLI and MCP launchers. Python 3.9+ runs the shared engine in every format.

**Workspace behavior.** A client can set the project root explicitly with `--workspace`. The `config` command prints client settings containing this root and the interpreter path. Cache files live under `.motiokit-cache/` in that project. The renderer and version participate in preview IDs, so projects opened after upgrading need a new preview.

### 09 · Keep native rendering and add a portable option

**Decision.** Swift remains the default when available on macOS. Other platforms use [resvg-py](https://pypi.org/project/resvg-py/) to rasterize SVG frames and pipe PNGs to FFmpeg. The setup command installs renderer wheels and [imageio-ffmpeg](https://pypi.org/project/imageio-ffmpeg/) in a versioned user directory. Windows uses a byte-range file lock. Unix hosts use flock.

**Release scope.** Run `python3 -B codebase/package_plugin.py` with npm available to rebuild the local archives and checksums. The build uses an explicit list of files and excludes the original Word document, generated videos, machine cache and FFmpeg symlink. The release is local. The host could not resolve PyPI, so portable dependencies, Windows and Linux rendering, and live agent installation still need verification. The rendering measurements above apply to the earlier macOS build.

## 20 December 2026 · Version 0.3.0 · Security hardening

### 10 · Separate the runtime from user projects

The runtime uses a private per-user cache with a separate folder for each workspace. It selects the OS cache directory first and falls back to a private temporary cache. Swift binaries are keyed by the bundled source digest. The engine no longer discovers FFmpeg through a project's `.build` link. On this development Mac the previously installed encoder can be selected by setting `MOTIOKIT_FFMPEG` to `/Users/ayush/.npm/_npx/3cec9f75248a552c/node_modules/ffmpeg-static/ffmpeg` while that cache exists.

### 11 · Scope edits and output replacement

MCP now requires a specific workspace. Portable plugin manifests use the host's dedicated projects directory. Claude Code supplies its project path. The CLI retains its current-directory default for individual commands. Project and output paths reject hidden components, parent traversal, and symbolic links. New files publish with an atomic hard link, which requires a filesystem supporting hard links. The user can approve replacing a PNG or MP4 through `overwrite: true`. The agent is responsible for obtaining approval. The server enforces the flag and checks the preview revision separately.

### 12 · Pin dependency hashes and sign release artifacts

All four packages include `requirements.lock` with SHA-256 digests from [resvg-py 0.5.0](https://pypi.org/project/resvg-py/0.5.0/#files) and [imageio-ffmpeg 0.6.0](https://pypi.org/project/imageio-ffmpeg/0.6.0/#files). Setup uses pip's isolated mode, wheel-only installation, and [required hashes](https://pip.pypa.io/en/stable/topics/secure-installs/). Portable setup requires Python 3.10+. The native Mac path can use Python 3.9 with the encoder dependency.

The local build used `python3 -B codebase/package_plugin.py --one-time-key`. OpenSSH signed the checksum manifest covering all four packages. The one-time Ed25519 key fingerprint is `SHA256:LK5fI5VT7UB0VX3Eqs+oHtrXCCIDWKy+ZMBqDHj0OWI`. Its private half was discarded. Future releases can use `--signing-key /absolute/path/to/key` with a publisher-controlled key outside the workspace. See [installation and verification](INSTALL.md).

The build completed and archive listings showed the lock in every package. PyPI was unreachable from the shell. Dependency installation, runtime regression checks and live client operation remain unverified for this release.

## 20 December 2026 · Motiokit repository and package rebrand

**Decision.** Put deployable runtime and packaging files in `codebase/`, documentation in `docs/`, demo assets and output in `demo/`, and regression checks in `tests/`. Rename the plugin, MCP server, agent skill, npm commands, archives, cache settings, and release identity to Motiokit; bump the release to 0.3.0. Keep `motion.py` as the internal Python entry point so renderer imports and scene logic remain stable.

**Evidence.** The six existing regression checks pass after the move. The package builder copies an explicit runtime file list and does not include project documents or demo output. The standalone skill now contains its own operating guidance and bundled CLI scripts.

**Follow-up.** The original DOCX remains a historical source document. The earlier 0.2.1 release and its one-time signing key are superseded by the Motiokit artifacts.

## 20 December 2026 · Local repository cleanup

**Decision.** Keep the source, tests, documentation, editable example, and sample renders in the project root. Move the generated `.build/` cache, existing `dist/` release artifacts, and the older root-level `logs.md` into a local `diff/` archive. Ignore `diff/` in Git so those machine-specific or superseded files stay local when a repository is connected. The package builder recreates `dist/` as needed.

## Motiokit display name and demo refresh

The Codex manifest now declares the same Motiokit display name as the portable plugin. The lowercase plugin and MCP identifiers stay stable. The three guide SVGs and closing wordmark now use outlined Motiokit lettering. The closing layer retains its ID and timing, with dimensions adjusted to the new artwork. The earlier media hashes above refer to the original reel.

The scene validated and both sheets were reviewed, including the color changes and final hold. All six regression tests passed. The local package build includes the updated Codex manifest. The development-only audit tools were moved out of the tracked tree.
