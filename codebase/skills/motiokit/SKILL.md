---
name: motiokit
description: Author, revise, preview, and export editable Motiokit reels with the local MCP server or JSON CLI. Use for motion graphics from briefs, design rules, shapes, and SVG assets.
---

# Motiokit

Use the connected Motiokit tools first. For terminal access use `motiokit TOOL 'JSON_ARGUMENTS'`. In a plugin, the Python entry point is `../../motion.py` relative to this file. In a standalone skill, use `scripts/motion.py` beside this file. Run its `setup` command once if rendering dependencies are missing. Use `--workspace PATH` before the tool name to target the user's project. Use `-` for JSON on stdin. Start with `get_capabilities` to check the workspace, renderer, encoder, layer types, and easing. If the reported workspace differs from the intended project, switch to the CLI with an explicit workspace.

## Plan and author

- Use the requested dimensions, FPS, duration, and assets. When the user gives an existing project, inspect it before editing. For a new project, turn the brief into a short sequence of visible actions with times and a focal subject.
- Read supplied design guidance. Plan a visual hierarchy, palette, typography or SVG treatment, and timed beats before authoring. Translate selected colors into a named `design.palette`. Keep shape and background colors editable with `$token` references. Imported SVGs retain their own fills and strokes.
- Use `create_project` to create a JSON project. Pass a full `scene` to `apply_scene` for initial authoring. Use a stable `id` per layer and place foreground layers last. Use project-relative paths for static SVGs and outline lettering in the asset.
- Position is a center point in canvas pixels from the upper left. Positive degrees rotate clockwise. Each animated property has its own array of strictly increasing times in seconds. The easing on a key controls arrival at that key. A track overrides the static property, holding the first and last values outside its range.

## Revise and deliver

Use a fresh filename for every PNG and MP4 unless the user explicitly approves replacing that particular output. Only then send `"overwrite": true`. Approval of a scene preview covers the visual revision. File replacement requires separate authorization.

- Use `inspect_scene` with `layer_id` before `edit_scene`. Patches merge objects and replace entire arrays. To change one key, preserve the other keys in the submitted track. Removing a track with `null` restores the static property.
- Check `validate_scene` and resolve errors by field path. Render a `preview_sheet` around the main actions. Use `preview_frame` for exact alignment or clipping checks. Inspect the actual PNGs. A frame at index i appears at i / FPS seconds.
- Check hierarchy, readability, continuity, and the final hold. Revise specific layers, then repeat affected previews. Honor any user request to review before export. Otherwise the agent may accept the preview once it satisfies the brief.
- Supply that preview's `preview_id` as `accepted_preview` in `render_video`. A changed project or SVG requires a fresh preview. Deliver the MP4 and the JSON with its relative assets. Report which outputs were verified.
