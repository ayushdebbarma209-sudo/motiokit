# Motiokit agent instructions

When the user requests Cloudflare’s `security-audit` skill in this workspace, load [its local instructions](skills/security-audit/SKILL.md).

Read [prd.md](docs/prd.md) for scope and acceptance criteria. Use the [command guide](README.md) and [agent skill](codebase/skills/motiokit/SKILL.md) for the implemented workflow. [skills.md](docs/skills.md) contains the design and motion references. Record significant decisions, evidence, limitations, and follow-up work in [logs.md](docs/logs.md).

## Engineering workflow

1. Start with the end-to-end acceptance reel in the PRD. Prioritize an editable scene, selected-frame preview, and MP4 export through MCP.
2. The prototype uses Python and Swift on macOS. Before selecting a long-term renderer, evaluate EffectCraft's headless operation and AgentFX's script-driven workflow on Apple Silicon. Record the tested versions, headless and MCP behavior, SVG rendering, editability, preview and export behavior, and relevant performance observations. Verify platform support and licensing before reuse.
3. Build in milestone order, starting with shape rendering and transforms, then animation and validation, MCP integration, skill-driven authoring and visual feedback, and the complete export workflow.
4. When building a feature, exercise it from its normal entry point. Use the repository's documented checks where available. For changes that affect scene output, validate a project and inspect a representative render.

## Implementation boundaries

- The agent interprets the brief, selects assets, plans timing and composition, authors revisions, and reviews preview frames. Creative skills supply its rules.
- MCP exposes capabilities and translates requests into supported project operations. Keep inputs and results structured, and report validation failures with enough context to fix them.
- The engine owns scene validation, frame evaluation, keyframe interpolation, and compositing. Keep evaluation visually repeatable for the same saved project and assets.
- Keep the scene declarative and persist the editable project. Preserve stable layer IDs across edits so agents can inspect and revise individual properties.
- Keep P0 centered on shapes, imported SVG, position, scale, rotation, opacity, keyframes and easing, compositing, preview frames, validation, and MP4 export. Use the PRD priorities for additional features.
- Treat the sample scene, tool names, and technology choices in the PRD as proposals. Base usage examples and implementation claims on behavior available in the project or confirmed through capability discovery.

## Scene authoring and revisions

1. Capture the brief, output dimensions and frame rate, duration, supplied assets, and any design or pacing constraints.
2. Discover available MCP tools and supported layer types, properties, and easing values. Use the supplied design skill and brand assets as the basis for the visual direction, then consult the relevant [external skill references](docs/skills.md#external-skill-references). Record the chosen visual rules, timed beats, and supported layer changes in the scene plan.
3. Create or open the project. Apply a full scene for initial authoring and use targeted edits for revisions when the runtime supports them.
4. Inspect the resulting state and validate it. Resolve errors before previewing. Review selected frames around the opening, major transitions, and final hold. Use a contact sheet if supported. Rank visual findings by their impact on the brief and attach them to specific layers and times.
5. Revise by stable layer ID, then inspect, validate, and preview the affected moments again. Export only after the agent or user accepts the preview. Retain the editable scene and identify the exported MP4.

## Verification before claiming MVP completion

- Demonstrate the workflow through the MCP interface with a natural-language brief, a custom design skill, an imported SVG, and basic shape layers.
- Exercise transforms, opacity, keyframes, easing, and compositing. Confirm a targeted edit persists and is visible in a new preview.
- Submit an invalid scene and check that the returned error identifies what needs to change.
- Trace the reference guidance used in a reel to visible choices or editable properties, such as the palette on shape layers, the timing of an SVG reveal, or the change made after critique.
- Export the accepted 10-second reel and verify a 1080 × 1920 MP4 at 30 FPS with 300 frames.
- Reopen the saved project and compare representative frames from a second render for visual repeatability.
