# Motiokit product requirements

**Version 0.1 · 19 December 2026 · Proposed MVP · Working title**

Based on [GPT_Motion_PRD.docx](GPT_Motion_PRD.docx).

**Prototype status, 20 December 2026.** The local macOS build implements the nine tools below with JSON projects, Python scene evaluation, Swift rendering, and FFmpeg export. The following sections preserve the original proposals, including the Rust option. See the [running example](../README.md), [agent skill](../codebase/skills/motiokit/SKILL.md), and [decision journal](logs.md).

## Product vision

Motiokit is an AI-native motion graphics engine. A user gives an AI agent a natural-language brief, visual assets, and a reusable design skill. The agent makes creative decisions and builds a declarative scene. A headless Rust engine validates, animates, composites, and renders it. The user can revise the scene conversationally and retain the editable project alongside the exported video.

Swapping the design skill changes the visual identity while using the same motion engine. The workflow preserves repeatable timing, consistent geometry, and editable project state. Local development and headless operation use MCP. Per-frame AI image generation is outside the workflow.

The MVP excludes a traditional graphical editor, full After Effects feature parity, generative video, and advanced 3D. Text authoring is deferred. Logos and lettering can be imported as SVG assets.

## User workflow

1. Connect the Motiokit engine skill and supply a reusable design skill, such as a visual language adapted from a website.
2. Describe the reel, target platform, duration, output format, visual assets, and desired pacing.
3. The agent uses the design and motion skills to outline the visual direction, plan the beats, and author the scene.
4. The engine validates the scene and renders representative frames. The agent inspects them and revises the editable project in response to findings or user feedback.
5. Once the agent or user accepts the preview, export the final MP4 and retain the editable project.

## Architecture

| Component | Responsibility |
| --- | --- |
| User and AI agent | The user supplies the brief, target duration and format, and assets. The agent interprets the brief, selects assets, authors the scene, and guides revisions through the existing conversation. |
| Skills and creative planner | Turn design and motion rules into a storyboard or scene plan. |
| MCP server | Expose supported operations and return structured results for discovery, creation, edits, inspection, validation, preview, and export. |
| Rust motion engine | Own the scene graph, frame evaluation, project validation, transforms, keyframes, supported effects, compositing, and deterministic rendering. |
| Renderer and encoder | Produce preview images, contact sheets when supported, and final MP4 output. |

## Skill system

| Skill | Responsibility |
| --- | --- |
| Design | Palette, spacing, composition, hierarchy, brand assets, and visual identity. |
| Motion | Timing, pacing, easing, transitions, and choreography. |
| Engine | Supported tools, scene schema, limitations, and rendering operations. |
| Critique | Inspect alignment, clipping, contrast, consistency, and motion quality. |

Web design rules can inform the visual system. Temporal rules belong in the motion skill. See [skills.md](skills.md) for the proposed authoring and review workflows.

### External skill references

The proposed Motiokit agent skill can consult the following upstream guidance when it fits the brief. The agent records the rules it adopts in the creative plan and translates them into operations supported by the Motiokit runtime.

| Source | Role in Motiokit |
| --- | --- |
| [UI UX Pro Max](https://github.com/nextlevelbuilder/ui-ux-pro-max-skill) | Establish palette roles, hierarchy, spacing, and contrast for the visual system. |
| [Taste Skill](https://github.com/Leonxlnx/taste-skill) | Use the supplied assets to compose distinctive frames and preserve a focal subject across beats. |
| [Remotion Agent Skills](https://github.com/remotion-dev/skills) | Plan explicit frame ranges, interpolation, and easing for editable properties. |
| [Huashu Art Motion](https://github.com/alchaincyf/huashu-art-motion) | Draw on art-direction recipes and explainer techniques to plan shots, transitions, and meaningful motion within each shot. |
| [Impeccable](https://github.com/pbakaus/impeccable) | Review rendered frames against the brief and prioritize specific visual and readability fixes. |

This is an agent-side reference integration. The executable skill package, installation workflow, and distribution strategy remain open. Motiokit scenes continue to use the declarative schema and render through MCP and the Rust engine.

## Scope and priorities

| Priority | Requirements |
| --- | --- |
| P0 · MVP | Custom design skills, MCP server, declarative scene, basic shapes and imported SVG assets, position, scale, rotation, opacity, keyframes and easing, layer compositing, preview frames, scene validation, and MP4 export. |
| P1 · Next | Masks and clipping, motion blur, storyboard generation, and richer preview contact sheets. |
| P2 · Expansion | Audio synchronization, particle systems, and additional formats and effects. |
| P3 · Future | Advanced 3D. |

## Proposed MCP contract

| Tool | Purpose |
| --- | --- |
| `get_capabilities` | Discover available operations and supported properties. |
| `create_project` | Initialize an editable animation project. |
| `apply_scene` | Apply a declarative scene definition. |
| `edit_scene` | Change an existing animation, with granular edits to stable layer IDs. |
| `inspect_scene` | Retrieve project and layer state. |
| `validate_scene` | Detect structural and semantic errors with actionable feedback. |
| `preview_frame` | Render a selected timestamp. |
| `preview_sheet` | Inspect representative moments when the operation is available. |
| `render_video` | Export the complete animation after preview acceptance. |

P0 requires timestamped preview frames. The contract includes `preview_sheet` as a proposed tool, and richer contact sheets are P1.

### Illustrative scene

This five-second example shows the proposed syntax. JSON and YAML are candidates, and the final schema remains open.

```yaml
project:
  name: product-reveal
  resolution: [1080, 1920]
  fps: 30
  duration: 5
scene:
  background: "#101010"
  layers:
    - id: logo
      type: svg
      source: assets/logo.svg
      position: [540, 960]
      animation:
        scale:
          - {time: 0, value: 0.5}
          - {time: 1.2, value: 1, easing: ease_out_cubic}
        opacity:
          - {time: 0, value: 0}
          - {time: 0.8, value: 1}
```

## Reference engines

The comparison records the source PRD's prior research. Platform support, license terms, project formats, and tool capabilities still need verification before reuse.

| Dimension | EffectCraft | AgentFX |
| --- | --- | --- |
| Orientation | Engine-first operation | Agent-first video direction |
| Authoring | Commands and properties | Declarative scripts |
| Reported project format | `.ecproj` JSON | `.reel` DSL |
| MCP and headless rendering | Reported supported | Reported supported |
| Edits | Granular property changes | Script-based changes |
| Feedback | Preview frames | Frames and contact sheets |
| Creative guidance | Depends on the agent | Design lenses and guides |
| Reported macOS readiness | More established | Experimental, pending verification |
| Reported license | MIT / Apache 2.0 | Apache 2.0 |

Take inspiration from EffectCraft's stable layer IDs, granular edits, runtime capability discovery, post-edit inspection, and persistent projects. Draw on AgentFX's script-level authoring, design guidance, storyboarding, and preview-driven critique. Evaluate both engines before committing to a rendering backend.

- [EffectCraft source](https://github.com/storytold/effectcraft) · [EffectCraft agent skill](https://github.com/storytold/effectcraft/blob/main/.opencode/skills/effectcraft/SKILL.md)
- [AgentFX source](https://github.com/agentfxhq/agentfx) · [AgentFX agent skill](https://github.com/agentfxhq/agentfx/blob/main/skill/agentfx/SKILL.md)

## Engineering plan

| Component | Proposed technology |
| --- | --- |
| Core language | Rust |
| GPU abstraction | wgpu |
| Vector rendering | Vello or tiny-skia |
| Serialization | Serde |
| Scene format | JSON or YAML |
| Video encoding | FFmpeg |
| Agent communication | MCP over stdio |
| CLI | Clap |
| Parallel processing | Rayon |

| Milestone | Outcome |
| --- | --- |
| 1. Rendering foundation | Evaluate existing headless engines, then render shapes and apply transforms with the selected approach. |
| 2. Animation engine | Define the scene schema and implement keyframes, interpolation, easing, and compositing. |
| 3. Agent integration | Expose MCP tools, capability discovery, structured errors, and an engine skill. |
| 4. Design intelligence | Support custom design and motion skills and establish the preview and revision workflow. |
| 5. End-to-end generation | Produce an editable reel and MP4 from a natural-language brief. |

## MVP acceptance

Produce a **10-second, 1080 × 1920 reel at 30 FPS (300 frames)** from natural-language instructions, a custom design skill, and imported SVG assets.

- An agent can initialize a project and create a valid scene using a documented skill and MCP tools.
- The reel includes imported SVG and basic shape layers, with position, scale, rotation, opacity, easing, and keyframes available.
- Invalid scene definitions return actionable errors. The agent can inspect project state and edit an existing scene.
- The agent can render a preview frame, revise the composition, and export the accepted scene as an MP4 at the requested dimensions and frame rate.
- The editable project is retained. Re-rendering it produces visually repeatable output.

## Open decisions

- Test EffectCraft's headless renderer and AgentFX's script-driven workflow on an M2 MacBook Air with 16 GB RAM. Compare rendering and integration trade-offs before selecting an existing backend or a minimal custom engine.
- Verify upstream licenses, Apple Silicon support, and MCP capabilities before reuse.
- Finalize the scene format, skill packaging, and performance targets through prototyping.
