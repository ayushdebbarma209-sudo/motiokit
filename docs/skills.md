# Motiokit skills

The [local Motiokit skill](../codebase/skills/motiokit/SKILL.md) combines these four responsibilities when turning a brief into an editable scene. Use the [command guide](../README.md) for the implemented JSON and MCP workflow.

## External skill references

Choose references based on the brief. Start from the user's brand assets and creative constraints. Use the upstream guidance to resolve open creative decisions, then record the adopted rules and their sources in the scene plan so revisions can follow the same direction.

| Reference | When to consult it | What the agent carries into the scene |
| --- | --- | --- |
| [UI UX Pro Max](https://github.com/nextlevelbuilder/ui-ux-pro-max-skill/blob/main/.claude/skills/ui-ux-pro-max/SKILL.md) | The brief calls for a visual system or a product UI-style reel. Its design-system guidance covers style, palette, typography, and layout. | Palette roles, spacing and alignment, contrast checks, and a clear hierarchy. Apply lettering guidance to supplied SVGs and use the fixed video canvas for layout. |
| [Taste Skill](https://github.com/Leonxlnx/taste-skill/blob/main/skills/taste-skill/SKILL.md) | The composition needs stronger art direction or feels generic. Review the actual supplied assets and how subjects carry across sections. | An asset-led composition, a clear focal subject, deliberate changes in scale or framing, and continuity as the subject moves between beats. |
| [Remotion Agent Skills](https://github.com/remotion-dev/skills/blob/main/skills/remotion-markup/timing.md) | A beat needs precise timing or a transition needs a controlled interpolation. | Explicit time ranges with start and end values for editable properties. Use the Motiokit schema's timing units and choose easing from the runtime's capabilities. |
| [Huashu Art Motion](https://github.com/alchaincyf/huashu-art-motion#whats-included) | The brief needs an art-led reel or explainer. Consult a relevant style recipe or shot technique. The English README indexes references, many of which are in Chinese. | A composed key frame, a subject and action for each shot, a coherent visual treatment, and motions within shots that carry the story. Translate techniques into layers and properties supported by the engine. |
| [Impeccable](https://github.com/pbakaus/impeccable#how-it-works) | A preview needs a focused review of hierarchy, spacing, readability, or visual polish. Adapt its critique approach to the video canvas. | Prioritized findings tied to the brief, with a timestamp, affected layer, and proposed correction for each finding. |

### Applying reference guidance

1. **Set the look.** Pull the relevant palette and hierarchy guidance from UI UX Pro Max. Use Taste Skill to compose a frame around the supplied assets. Confirm it reads at the target aspect ratio.
2. **Plan the movement.** For an explainer or an art-led reel, use Huashu to identify the action that communicates each beat. Use Remotion's timing approach to assign start and end times and sketch the property changes.
3. **Build with Motiokit.** Discover capabilities, then express the plan as supported shapes, SVGs, transforms, opacity, keyframes, and easing. Keep the scene editable and inspect how it renders.
4. **Review and revise.** Use Impeccable's focused critique approach and the [critique skill](#critique-skill) to prioritize fixes. Apply a targeted edit and check the affected timestamps again.

For example, a 10-second product reveal could use a light background and one accent color, with the supplied SVG logo as the focal point. Hold the initial composition briefly, then move the logo into place and bring in an accent shape using position and opacity keyframes. Emphasize the product on the next beat and finish with a legible hold. Preview the opening, the midpoint of the reveal, its landing, and the final hold. If the accent competes with the logo during the reveal, lower its opacity and check the same frame again.

If packaging code, documentation, or assets from an upstream project, record the source revision and check the terms for the specific files. Huashu identifies separate terms for some fonts, stroke data, character assets, and demo material. [Huashu license notes](https://github.com/alchaincyf/huashu-art-motion#license)

## Design skill

**Inputs** include the brief, target aspect ratio, user-supplied style guidance, and brand assets. **Output** is a visual direction the agent can apply to the scene.

- Identify the focal point and supporting elements for each beat. Set palette, contrast, spacing, alignment, layering, and visual hierarchy to keep each frame legible.
- Assign palette colors to roles such as background, foreground, and accent. Record SVG references and any rules for placement, sizing, or clear space.
- Translate a website's color, spacing, and composition rules into the video canvas when the user supplies a web design language. Give the motion skill the visual priorities and any constraints on how those elements can move.
- Use basic shapes and imported SVGs for MVP authoring. Use supplied SVG lettering when the piece calls for text assets.

A reusable design skill can start with this outline.

```markdown
# Design skill name

## Palette and color roles
## Composition, spacing, and alignment
## Visual hierarchy and focal points
## Brand assets and placement rules
## Style constraints
```

## Motion skill

**Inputs** include the duration, desired pacing, visual direction, and runtime capabilities. **Output** is a beat plan with timed layer changes.

- Map the opening, reveals or transitions, and closing hold to timestamps within the requested duration. Identify which element leads each beat and which elements support it.
- Describe the property changes needed for each beat. Use position, scale, rotation, and opacity with supported keyframes and easing.
- Choose easing and stagger to guide attention. Keep important elements visible long enough to read and plan representative preview times around major transitions.
- Record each animated layer's intended timing and property changes so the engine skill can translate the plan into a declarative scene.

## Engine skill

**Inputs** include the scene plan, output settings, referenced assets, and current capabilities. **Output** is a validated editable project, preview frames, and an MP4 after preview acceptance.

1. Use `get_capabilities` to discover supported operations, layer types, properties, and easing. Follow the runtime schema when translating a plan into scene data.
2. Use `create_project` for a new project and `apply_scene` to submit the scene. Assign stable layer IDs and reference the supplied assets. Use `inspect_scene` to confirm state and `edit_scene` for targeted revisions when available.
3. Run `validate_scene`. Use returned diagnostics to resolve schema errors, unsupported values, missing assets, or timing problems before previewing.
4. Use `preview_frame` at representative timestamps. Use `preview_sheet` when supported. Pass the result and the scene intent to the critique skill.
5. After the agent or user accepts the preview, use `render_video` and retain the editable project with the exported MP4.

The local prototype exposes all nine tools. Check the connected engine's capabilities before authoring.

## Critique skill

**Inputs** include the brief, intended visual hierarchy, beat plan, and timestamped previews. **Output** is preview acceptance or a list of actionable scene revisions.

- Check the focal point, alignment, spacing, safe margins where specified, unintended clipping, contrast, and consistency across previewed frames.
- Compare frames taken before, during, and after important transitions to assess continuity, pacing, and readability. Request additional frames where the available previews leave motion quality unclear.
- Tie each finding to a timestamp or beat and a layer ID where possible. Describe the visible issue and the intended correction. For example, `At 1.2 s, move the logo inward so it clears the right edge at the end of the reveal.`
- Reinspect affected moments after revisions. Record acceptance once the preview satisfies the brief, or apply the user's acceptance when they approve it.
