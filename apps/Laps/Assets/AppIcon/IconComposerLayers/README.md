# Icon Composer Layers

These SVGs are generated from `geometry/running-line-1m-visual-candidate.geojson`.

Suggested Icon Composer setup:

- Background: use the matching `background-*.svg`, or recreate the same
  gradient directly in Icon Composer.
- Foreground group: `route-glass-fill.svg` plus `route-specular.svg`.
- Tinted variants: use `route-tint-mask.svg` as the stable monochrome glyph.
- Keep the route shape consistent across default, dark, clear, and tinted
  appearances; only adjust material, opacity, and background tone.

The flattened `.icns` in the parent folder is only the deploy fallback for this
SwiftPM-built macOS app bundle.
