---
name: motiokit
description: Create or revise editable 2D motion graphics with Motiokit. Use for animated SVG logos, shape loops, chart reveals, short social reels, and preview or MP4 requests involving a Motiokit JSON scene.
---

# Motiokit

Choose this engine when the shot can be built from rectangles, ellipses and static SVGs animated by position, uniform scale, rotation and opacity. For lettering, use outlined SVG artwork. If the brief depends on footage editing, audio mixing or 3D, explain the gap and identify the 2D elements that can be delivered separately.

## From brief to shot list

1. Capture what the viewer should remember, where the animation will play, dimensions, FPS, duration, assets, brand rules and any review checkpoint. Preserve supplied constraints. State assumptions for missing details. Ask for a missing mark or dataset when its identity matters.
2. Call `get_capabilities`. Check workspace, renderer, encoder, layers and easing. For an existing scene, call `inspect_scene` and preserve its IDs. For a new one, pick a starter below or sketch the final composition first.
3. Write one row per beat with start and end frames, the focal layer ID, what changes, where the eye lands and what carries into the next shot. Record which design rule motivates each main choice. Keep this plan outside the project JSON.
4. Budget frames before animating. Use half-open ranges and divide frame numbers by FPS for key times. A three-second shot at 30 FPS ends on frame 89. For a logo, reserve enough still time to recognize the mark. For a loop, match the pose and speed at the duration boundary and inspect the last displayed frame against frame zero.

For example, a brief to reveal a mark from a single warm dot maps to the square starter below.

| Frames at 30 FPS | Focal action | Reason |
| --- | --- | --- |
| 0–8 | Hold the small orange `disc` as `halo` expands | Establish the center before the main move |
| 9–19 | Enlarge `disc` with a small overshoot | Make space for the silhouette |
| 20–44 | Fade and turn `mark` upright as the rim settles | Transfer attention to the logo |
| 45–89 | Hold the lockup at full opacity | Give the viewer time to read it |

## Choose a starting composition

Copy the entire selected directory into a fresh, writable project folder. Keep the SVG beside its JSON. Edit the copy. Paths below are relative to this skill.

- [Square reveal](assets/reveal/scene.json) · 1080 × 1080, 3 s. Replace `reveal.svg` with the supplied artwork and set `mark` width and height to preserve its aspect ratio. Check the lightest and darkest parts against `disc`.
- [Landscape comparison](assets/comparison/scene.json) · 1280 × 720, 4 s. The five bars are illustrative. Use one scale for real values and add outlined labels when needed. For visible height H, set height to H + 24 and final center y to 592 − H/2. Set the initial animated center y to 582 + height/2. Keep `floor` and `baseline` above the bars. The first bar is static.
- [Portrait orbit](assets/orbit/scene.json) · 1080 × 1920, 4 s. Twelve copies of a symmetric ellipse fan together and apart. Their half-turn closes the loop. Asymmetric replacement artwork needs a full turn. Retiming requires moving the midpoint and endpoint on every track, including `core`.

For a custom scene, call `create_project` with project settings, then `apply_scene` with the complete scene and design. With MCP alone, a self-contained starter's project, design and scene can also be passed directly to `create_project` with a new path. Referenced SVGs must already exist beside the project.

## Compose and pace

- Give each beat one dominant silhouette. Place it first in a rough still, check at phone size, then add supporting layers. Reuse an anchor, color or direction across cuts. Honor platform safe areas. Allow room for scale overshoot.
- Name palette roles under `design.palette` and reference them as `$token` in shapes and backgrounds. SVG fills and strokes live in their source files. Put foreground layers last. Positions are centers in pixels measured from the upper left. Positive rotation is clockwise.
- Start with 6–12 frames for a quick accent and 15–30 for a primary move at 30 FPS. Stagger related objects by 2–4 frames when they should read as a group. Lengthen the hold for detailed artwork. Adapt these starting points to the brief.
- Use `ease_out_cubic` for a clear arrival, `ease_in_out_cubic` for a reversible gesture and `linear` for constant speed. Avoid overshoot on quantities. Easing belongs to the arriving key. Times increase strictly. Tracks override static values and hold their first and last poses outside the keyed range.

## Review and revise

1. Inspect the saved scene and run `validate_scene`. Fix errors by field path. Render a `preview_sheet` at the opening, each main pose, before and after transitions, and the last displayed frame. Inspect the actual PNG. Use `preview_frame` at adjacent frames around uncertain overlaps or jumps.
2. Judge the intended focal point at thumbnail size, then check edges, contrast, alignment and occlusion at full size. Compare successive poses for changes of direction, dead time and readable holds. Rank missing information and clipping above cosmetic polish.
3. Write each finding as time, layer ID, visible problem and correction. For example, at 1.0 s the mark touches the rim, so reduce its width and height proportionally. Inspect that layer, then `edit_scene` by ID. Objects merge, arrays replace entire tracks and null removes a property. Preserve unaffected keys.
4. Inspect and validate again. Re-render the same timestamps and compare. Repeat until the brief is met. If the user requested review, wait for their acceptance. Otherwise accept only after inspecting the revised frames.
5. Pass the current `preview_id` as `accepted_preview` to `render_video`. Scene or SVG edits require a new preview. Choose fresh output paths unless the user approved replacing that specific file with `overwrite: true`. Deliver the editable JSON, relative assets and exported MP4, distinguishing verified output from planned work.

## Terminal fallback

Prefer connected MCP tools. If the workspace differs, use `python3 ENTRY --workspace PATH TOOL 'JSON_ARGUMENTS'` with `../../motion.py` in the plugin or `scripts/motion.py` in the standalone skill, relative to this file. The npm launcher is `motiokit`. Run `python3 ENTRY setup` if dependencies are missing. Use `-` for JSON on stdin.
