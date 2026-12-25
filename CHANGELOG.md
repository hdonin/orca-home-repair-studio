# Changelog

## [1.6.1] - 2026-12-25
### Fixed
- **Windows 11 / OrcaSlicer 2.5.4 Activation Reliability**: Replaced the legacy `rectpack` sdist-only dependency with a built-in pure-Python **MaxRects-BSSF** 2D plate nesting engine (same packing algorithm, rotation + multi-plate support, zero build step during `uv` activation).
- Pinned `manifold3d<4` for forward compatibility.

All notable changes to **Orca Home Repair & Spare Parts Studio** are documented in this file.

## [1.6.0] - 2026-12-23
### Added
- **Automatic Filament Colors & Bed Centering:** Exported `.3mf` projects now land centered on your active printer bed with your selected filament colors automatically mapped in OrcaSlicer.
- **Light & Dark Theme Switcher + Auto Language:** Added a one-click Light/Dark theme toggle in the top bar alongside automatic detection of your OrcaSlicer theme and interface language.
- **Prompt-Free Export:** Streamlined `.3mf` export so OrcaSlicer generates your spare parts smoothly without extra permission pop-ups.

### Fixed
- **Cleaner Hollow Letters & Icons:** Fixed contour handling on Embossed, Debossed, and Flush Multicolor text/icons so hollow characters (such as `O`, `A`, `B`, `R`, `8`, `0`) always extrude cleanly with zero mesh artifacts.

## v1.5.0 (2026-12-13)
- Added interactive real 3D shaded orbit viewport (`Orbit`, `Top`, `Front`, `Bottom`, scroll zoom, `Z = 0` PEI grid), live `X × Y × Z mm` dimensions, `PLA/PETG/TPU/ABS` gram estimator, and thin-wall (`< 1.2 mm`) warning.
- Added **Fit & Tolerance Pro** (`Press -0.1`, `Snug 0.0`, `Slide +0.25`, custom tolerance, wall, chamfer, ribs) and **1-Click Test Fit Ring** (`3.2 mm` calibration gauge).
- Added direct **Part Personalization** (`Off`, `Embossed`, `Debossed`, `Flush Multicolor AMS`) on compatible studios with full accented Latin text, 12 built-in geometric Home Icons, and `PNG / JPG / SVG` image upload with threshold & invert controls.
- Expanded per-part engineering controls for Appliance Knobs (`D-Shaft`, `Half-Moon`, `Splined 12T`, `Round`; `Knurled`, `Wing`, `Smooth`), Leg Caps (`Round`, `Square`, `Rectangular` + TPU grooves), Door Stops (`TPU Anti-Slip Grooved`), Cabinet Handles (`64/96/128/160 mm`, `M4 Through` / `Recessed` / `Solid`, `Chamfered`), and Vacuum / Cup Adapters.
- Added **Visual Repair Plate Kit Builder** modal with live 2D bed nesting preview (`10 mm` safe margin) and independent per-item multicolor `.3MF` assemblies.
- Added **1-Click Home Fixes** recipe strip, named `localStorage` Projects gallery, `.JSON` Export/Import, and prominent export toast notifications.

## v1.0.0 (2026-12-12)
- Initial release with 16 watertight parametric household repair studios, `rectpack` Auto-Nest Plate Kit Builder, universal Plate Qty (1–12×), and 7 languages.
