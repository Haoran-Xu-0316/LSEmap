---
name: LSE Campus Explorer
description: A daylight architectural model table for free exploration.
colors:
  canvas: "#e9e8e3"
  surface: "#ffffff"
  ink: "#172c38"
  muted: "#405766"
  accent: "#ae162b"
  action: "#203c4c"
  line: "rgb(33 55 70 / 12%)"
typography:
  body:
    fontFamily: "Roboto, PingFang SC, Microsoft YaHei, sans-serif"
    fontSize: "14px"
    lineHeight: 1.5
rounded:
  control: "999px"
  panel: "24px"
spacing:
  small: "8px"
  medium: "16px"
  large: "24px"
---

## Overview

Experience mode. The user chose free campus exploration. The artifact fills the
first viewport, with a narrow retractable building index and contextual details.
This is a digital architectural model table, not a promotional landing page.

## Colors

Light neutral canvas, blue-black text and slate secondary text. Deep blue
distinguishes active controls. Use red for focus, the building code and north.

## Typography

Use Roboto with Chinese system fallbacks. The desktop directory pairs a 25px
heading with 14px building names and compact codes. On phones, keep form text
at 16px so search and room selection leave the viewport scale unchanged.

## Layout

On desktop, keep the mark at upper left and navigation at upper right. The space
between accepts map gestures. A 292px directory can retract to expand the scene.
On portrait phones, the campus fills the screen. The directory floats over the
map and building details open in a bottom sheet. Keep scrolling inside the panel.

## Elevation & Depth

Use translucent surfaces with a light rim on the navigation, compass and toolbar.
Keep the moving labels free of blur. Respect reduced transparency, increased
contrast and reduced motion. Project the roof positions with the same camera
and viewport dimensions used for the first 3D frame. Check this calculation
against both rendered covers at build time. As soon as the building catalogue
is available, users can select a building on the image. Reuse those same
buttons for the live map to preserve focus and taps during the brief fade.
On high-density displays, a sustained slow orbit can reduce offscreen sampling
to 75% per axis while retaining at least one sample per CSS pixel. Close views
and the final four-sample still retain their normal resolution.

## Shapes

Align directory separators with names. Keep controls rounded and give toolbar
buttons separate 44px targets. Cull overlapping labels and leave the compass clear.

## Components

The masthead uses the original square LSE vector mark at its native aspect ratio.
The full lockup appears in the project information dialog, alongside the independent
project attribution. Preserve the supplied logo artwork and its original red.

Searchable building list. Selection panel with model render and plain-language
scope. Exterior/interior toggle appears only when an interior study exists. Selection
opens an isolated building view, with a toolbar action to restore its surroundings.
A quiet status line reports detail loading and offers retry on failure. The base
model stays interactive during loading. The bottom toolbar controls the camera,
labels and surrounding context. Native dialogs hold
large render images and concise usage/about content. Keyboard actions and visible
focus remain available when canvas interaction is unavailable.

## Do's and Don'ts

Use source-derived model assets. Respect reduced motion. Allow inspection without
an autoplay tour. Keep missing footprints and estimated dimensions explicit. Do
not imply official affiliation, live campus conditions or complete rooms.

## Interactive model presentation

Neutral tone mapping retains brick and stone colour separation. Broad daylight
fill reveals shaded masonry and window surrounds. A shadow camera fitted to
the selected building casts onto its local street geometry. The daylight setup
is for presentation.
Wheel zoom follows the pointer. Button presses accumulate over a short transition;
close inspection permits a 0.15–0.25m orbit radius and campus zoom extends to 2400m.

## Surface finishes

Keep each source material's base colour unless a building-specific photo review documents a correction. Separate glass, warm metals and lead
with material-specific roughness and reflection strength. Stone gets restrained
procedural grain where no source surface descriptor exists. Brick joints receive
a subtle relief treatment; fine grain fades below pixel resolution in the overview.
These browser finish adjustments are artistic approximations, not measured
weathering or a change to the archived Blender geometry.

MAR's exterior palette is separately corrected against the archived Nick Kane
north-elevation photographs, MAR_mar_kane_01 and MAR_mar_kane_02. Use a lighter
neutral precast-concrete tone and deeper blue-grey window panes; these visual
estimates do not imply calibrated reflectance or alter the separate interior model.
Reference: https://nickkane.co.uk/portfolio_page/marshall-building-lse-london-grafton-architects/

Exterior shadow maps use a 0.04m normal bias and -0.0002 depth bias.
MAR roof review at desktop and phone sizes confirmed this removes self-shadow
striping while retaining facade recess and ground shadows.

## Edition 26 exterior palette

CBG follows the user's explicit red-dominant, orange-secondary direction. Broad
solar-blade faces are red; narrow returns are orange. Pale structural members
and glass retain distinct finishes. This palette is stored in the native model
and exported into both campus and detailed assets, not applied only on selection.
MAR warm concrete and blue-grey glazing, and SAW restrained red brick with
neutral mortar, are now stored in source materials as photo-guided visual estimates.
Reference photos: MAR Kane 01/02; SAW Photography909 01/02. No measured colour
calibration or complete architectural reconstruction is claimed.

## Gallery consistency

Website stills are captured from CampusViewer with the same exported models,
lighting, tone mapping, shadows and material shaders as the interactive scene.
The native Cycles gallery is an offline reference only. The renderer signature
includes camera presets and shared shader code; the model signature includes the
catalogue and base campus. Build rejects either mismatch. Thumbnail and enlarged
image URLs use each image's own content digest, including renderer-only changes.

## Interface refinement

Use neutral translucent surfaces for the navigation and map controls, with restrained blur and charcoal selected states. No pink UI fills. Keep Roboto. The directory presents all buildings through search and names; omit model-quality filters, progress labels and secondary promotional copy. Preserve load-error recovery and keep source limitations in the collapsed detail note.

## Immersive map navigation

Experience mode: the architectural model occupies the full desktop height.
The masthead and directory use bounded neutral translucent surfaces. An open
desktop directory reserves its own horizontal space, keeping close-up geometry
clear of the panel; closing it restores the full viewport. Layout changes are
immediate and use the viewer's existing resize path, without animating WebGL sizes. Building selection is
the focal motion, using a620ms decelerating camera move and a brief detail
arrival. Control feedback is140–160ms. No automatic orbit, perpetual UI loop,
new postprocessing pass or animation dependency. Mobile retains the compact
bottom sheet. The north arrow follows the actual orbit bearing, updating only on rendered
camera changes. Reduced motion removes both camera and panel transitions.

Orbit inertia follows elapsed time, including input-event updates, so the same
gesture has consistent decay across display rates. Camera change events reserve
the navigation frame through the damping tail. Background model attachment
waits for200ms of stillness and rechecks late input in its idle callback; explicit
building selections retain priority. Canvas sampling and rotation limits stay unchanged.

Wheel bursts use the same one-scene-draw budget as dragging. Refine once after
the quiet interval, without redrawing a held pose. Clear only the subpixel
inertia tail while preserving its visible camera pose, preventing repeated
sharp/moving switches and background attachments during residual movement.

Final four-sample refinement is accumulated one scene draw per animation frame.
Keep the last displayed frame until all four samples are ready; input, scene
changes and resize discard unfinished samples. The gallery retains synchronous
four-sample capture and the same final pixels. Canvas resolution stays fixed.

For distant orbits, draw the matching campus facade in place of a cached
close-up. Keep the full facade near the camera, while selected, and at rest.
Restore visibility before picking or placing labels, even if a draw fails.

Background exterior downloads may finish while the camera moves. Defer GLTF
parsing as well as scene attachment until navigation has been quiet for 200ms.
An explicitly selected building bypasses that wait. Waiting does not consume
the transfer or decoding timeout, and disposing the viewer cancels queued parsing.

Selected-building titles remain in the detail panel or mobile bottom sheet.
The duplicate floating scene heading stays hidden at all widths so roofs and
facades remain inspectable; gallery captures and renderer sampling are unchanged.
