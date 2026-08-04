# Minimal Examples

## Full visual click flow (preferred)

```json
1. {"tool": "start_task", "args": {"goal": "Open settings panel"}}
2. {"tool": "screenshot", "args": {"monitor": 1, "include_image": true, "task_id": "<task_id>"}}
   → returns one budgeted inline image plus saved_path and coordinate metadata; do not re-read saved_path
3. {"tool": "click_on_screenshot", "args": {"screenshot_path": "<saved_path>", "image_x": 213, "image_y": 48, "task_id": "<task_id>"}}
   → maps image pixels to screen coordinates, runs safety chain, clicks
4. {"tool": "screenshot", "args": {"monitor": 1, "include_image": true, "task_id": "<task_id>"}}
   → verify state change via red cursor marker
5. {"tool": "review_task_session", "args": {"task_id": "<task_id>", "summary_only": true}}
6. {"tool": "finish_task", "args": {"task_id": "<task_id>", "summary": "Opened settings"}}
```

## Small target: crop then click

```json
1. {"tool": "start_task", "args": {"goal": "Click a small visual target"}}
2. {"tool": "screenshot", "args": {"monitor": 1, "include_image": true, "task_id": "<task_id>"}}
3. {"tool": "crop_screenshot", "args": {"screenshot_path": "<path>", "x": 180, "y": 30, "width": 120, "height": 50, "task_id": "<task_id>"}}
4. Read only the small `<crop_path>` if the inline orientation frame is insufficient.
5. {"tool": "click_on_screenshot", "args": {"screenshot_path": "<crop_path>", "image_x": 33, "image_y": 18, "task_id": "<task_id>"}}
```

## Verifying crop region before relying on cropped content

When a crop returns unreadable content (uniform color, looks like desktop background, doesn't match expected UI element), do not blindly retry with a different region estimate. Instead:

1. Read the `annotated_source_path` returned by `crop_screenshot`.
2. Confirm the red L-brackets in that annotated image actually surround the intended control.
3. If brackets miss the target, re-measure from the source screenshot, then call `crop_screenshot` again with corrected coordinates.

The annotated image is non-destructive — the original source PNG is never overwritten, so the agent can repeatedly crop from the same source and inspect each annotation. Set `annotate: false` to skip the sidecar write when not needed (e.g. when cropping in tight performance-sensitive loops).

`annotated_source_path` is the canonical one-image verification artifact. When the source is an MCP screenshot, it contains both visual layers: the red cursor crosshair from the screenshot and the red crop-region marker from `crop_screenshot`. Use it to answer both questions at once: "where was the mouse?" and "what region did I crop?"

The `annotation_layers` field in the `crop_screenshot` response provides structured coordinates for programmatic verification: `cursor` (`screen_x`, `screen_y`, `image_x`, `image_y`, `present`, `style`) and `crop_region` (`x`, `y`, `width`, `height`, `style`). Use these to verify alignment without re-reading the image.

## Mechanical batch (after target confirmed)

```json
{
  "tool": "batch",
  "args": {
    "actions": [
      {"tool": "click", "args": {"target_name": "File"}},
      {"tool": "sleep", "args": {"duration": 0.5}},
      {"tool": "click", "args": {"target_name": "Save"}}
    ],
    "task_id": "<task_id>"
  }
}
```
