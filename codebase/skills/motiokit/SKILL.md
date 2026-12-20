---
name: motiokit
description: Create or revise editable 2D motion graphics with Motiokit. Use for editable titles, animated SVG logos, audio-backed clips, shape loops, chart reveals, short social reels, and preview or MP4 requests involving a Motiokit JSON scene.
---

# Motiokit

Use Motiokit for layered 2D compositions. Prefer editable text for copy and outlined SVGs for exact lettering across machines. For text, groups, paths, effects, media layers or animated styles, check `extended_renderer.ready` and run setup with Python 3.10+ if needed. Check FFmpeg for audio, video clips, WebM and multiple sizes.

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

## Scene fields

- Text example: `{"id":"title","type":"text","text":"Night Shift","font":"Helvetica","fontSize":80,"weight":700,"align":"middle","fill":"#FFFFFF"}`. Use installed fonts. Set `align` to start, middle or end. Insert explicit line breaks. Review line widths and glyph coverage on the rendering host.
- Give `path` an SVG `d` string plus width and height. Its origin is the top left of that box. Shape and text paint accepts `stroke`, `strokeWidth`, and a horizontal `gradient` array of 2–16 colors in place of fill. Effects include `blur` in pixels, `shadow` with x, y, blur, opacity and color, and a `mask` path in local coordinates relative to the layer anchor.
- Use `import_asset` with a direct public HTTPS `url` and fresh workspace `output` for PNG, JPEG or self-contained SVG up to 8 MiB. Use the final URL without redirects. Keep local copies beside the project. For `image` and `video` provide relative source, width and height. Video accepts MP4, MOV or WebM. Set `trim` for the source offset and `delay` for the entrance. Clips are sampled frame by frame and disappear at end of stream.
- A `group` has transforms and no geometry. Set a child's `parent` to its parent's ID. Child positions default to local [0,0]. A parent's children render above it as one branch. Store reusable arrays of layers in `scene.components`. A layer with `"type":"instance","component":"pulse"` renders that array with its own transform and clock.
- Set `scene.bpm` (default 120). Key time, layer delay, loop period and stagger accept seconds or `{"beat":2}`. A delay hides the layer until its clock starts. A loop restarts local time. For six copies try `"repeat":{"count":6,"offset":[35,0],"stagger":{"beat":0.25}}`. Optional rotation adds degrees per copy. Numeric keys accept `timeStep` in seconds and `valueStep` per copy. Inspect the source ID for shared edits or a generated ID like `bars-2/stem` for an individual override. The expanded limit is 256 layers.
- Track `fill` for solid color, `width` and `height` for shapes and images, `radius` for rectangles, `fontSize` for text and `scaleX` or `scaleY` for axis multipliers. For path motion, give `motionPath` two, three or four [x,y] points and animate `progress` from 0 to 1. This replaces position along a line, quadratic or cubic curve. Custom arrival easing accepts `{"bezier":[0.2,0.8,0.2,1]}` or `{"spring":[6,1]}` for decay and cycles.
- Mix up to 16 tracks in `scene.audio`. For example, `[{"source":"bed.wav","volume":0.25},{"source":"voice.mp3","start":1,"trim":0.2,"duration":3}]`. Timing is in seconds. To include a clip's sound, add its MP4 or MOV as a separate track. Check levels in the exported movie. A PNG preview is silent.
- Choose an MP4 or WebM master by extension. Optional `deliveries` takes up to six objects such as `{"output":"square.mp4","resolution":[1080,1080],"fit":"contain"}`. Use even dimensions up to 4096. Contain pads, cover center-crops. Check important content in the destination framing.

## Review and revise

1. Inspect the saved scene and run `validate_scene`. Fix errors by field path. Render a `preview_sheet` at the opening, each main pose, before and after transitions, and the last displayed frame. Inspect the actual PNG. Use `preview_frame` at adjacent frames around uncertain overlaps or jumps.
2. Judge the intended focal point at thumbnail size, then check edges, contrast, alignment and occlusion at full size. Compare successive poses for changes of direction, dead time and readable holds. Rank missing information and clipping above cosmetic polish.
3. Write each finding as time, layer ID, visible problem and correction. For example, at 1.0 s the mark touches the rim, so reduce its width and height proportionally. Inspect that layer, then `edit_scene` by ID. Objects merge, arrays replace entire tracks and null removes a property. Preserve unaffected keys.
4. Inspect and validate again. Re-render the same timestamps and compare. Repeat until the brief is met. If the user requested review, wait for their acceptance. Otherwise accept only after inspecting the revised frames.
5. Pass the current `preview_id` as `accepted_preview` to `render_video`. Scene or SVG edits require a new preview. Choose fresh output paths unless the user approved replacing that specific file with `overwrite: true`. Deliver the editable JSON, relative assets and exported videos, distinguishing verified output from planned work.

## Terminal fallback

Prefer connected MCP tools. If the workspace differs, use `python3 ENTRY --workspace PATH TOOL 'JSON_ARGUMENTS'` with `../../motion.py` in the plugin or `scripts/motion.py` in the standalone skill, relative to this file. The npm launcher is `motiokit`. Run `python3 ENTRY setup` if dependencies are missing. Use `-` for JSON on stdin.
