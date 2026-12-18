# Design System Master File — AI Token Radar (Vercel DESIGN.md Edition)

> **SOURCE OF TRUTH:** Root [`DESIGN.md`](../../DESIGN.md) (sourced from `VoltAgent/awesome-design-md/design-md/vercel/DESIGN.md`).
> All UI surfaces in `templates/index.html` follow the Vercel Geist developer-platform design system.

---

## Core Visual Principles

1. **Stark Ink & Canvas Ladder**:
   - Light mode: `#fafafa` (`--canvas-soft`) page body, `#ffffff` (`--canvas`) cards and inputs, `#f5f5f5` (`--canvas-soft-2`) subtle inset states, `#171717` (`--ink` / `--primary`) primary text and primary CTAs, `#ebebeb` (`--hairline`) `1px` architectural grid borders.
   - Dark mode (`[data-theme="dark"]`): `#000000` (`--canvas-soft`) pure black page body, `#0a0a0a` (`--canvas`) card surfaces, `#141414` (`--canvas-soft-2`) inset controls, `#ededed` (`--ink` / `--primary`) primary text & inverted white primary CTAs with `#0a0a0a` (`--on-primary`) label ink, `#242424` (`--hairline`) `1px` grid borders.
2. **Hero-Scale Mesh Gradient Only**:
   - Multi-stop atmospheric mesh (`#007cf0` → `#00dfd8` → `#7928ca` → `#ff0080` → `#ff4d4d` → `#f9cb28`) appears exclusively as a soft atmospheric backdrop in the hero band — never miniaturized into icons, logos, or card buttons.
3. **Typography (`Geist` + `Geist Mono` + `Noto Sans SC`)**:
   - Display weight ceiling is **`600`** (never `700` or `800`).
   - Negative tracking (`-0.035em` to `-0.02em`) on display and card titles.
   - `Geist Mono` (`12px`–`13px`, weight `400`, `tabular-nums`) reserved strictly for technical metadata, timestamps, deadlines, counts, and domain labels.
4. **Structural Grid & Stacked Elevation**:
   - Architectural `1px` vertical rails with geometric `+` crosshair markers at section intersections.
   - Stacked subtle shadows (`0 1px 1px rgba(0,0,0,0.02), 0 2px 4px rgba(0,0,0,0.04)`) paired with crisp `1px` hairline rings — zero heavy drop shadows, zero nested cards inside cards.
5. **Consistent Radius Vocabulary**:
   - `6px` (`--radius-sm`) for in-app buttons and form inputs; `8px` (`--radius-md`) for directory cards; `12px` (`--radius-lg`) for modal dialog; `64px` / `9999px` for `tab-ghost` filter pills and inline status badges.
