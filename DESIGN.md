# NEUROBUDDYY.AI — DESIGN SYSTEM

## Visual Identity Lock (Strictly Enforced)
- **Extract existing CSS tokens from `frontend/index.html` as the source of truth** — the following tokens are the exact brand palette already in use; do NOT replace them with exotic colors, gradients, or fonts:
  - **Light mode (`:root`) tokens**: `--nb-bg-primary: #eef4fb`, `--nb-bg-secondary: #ffffff`, `--nb-bg-tertiary: linear-gradient(180deg, #edf4ff 0%, #f5f9ff 100%)`, `--nb-text-primary: #0f172a`, `--nb-text-secondary: #475569`, `--nb-text-muted: #64748b`, `--nb-accent: #2563eb`, `--nb-accent-glow: rgba(37, 99, 235, 0.25)`, `--nb-accent-light: #dbeafe`, `--nb-border: rgba(0,0,0,0.08)`, `--nb-border-strong: rgba(0,0,0,0.15)`, `--nb-glass-bg: rgba(255,255,255,0.72)`, `--nb-glass-border: rgba(255,255,255,0.5)`, `--nb-glass-blur: 16px`, `--nb-glass-shadow: 0 4px 24px rgba(0,0,0,0.06)`, `--nb-topbar-bg: rgba(6,0,0,0.88)`, `--nb-topbar-blur: 20px`, `--nb-topbar-text: #ffffff`, `--nb-sidebar-bg: rgba(212,250,255,0.75)`, `--nb-sidebar-border: rgba(168,235,249,0.6)`, `--nb-bot-bg: linear-gradient(135deg,#2563eb 0%,#1d4ed8 100%)`, `--nb-bot-text: #ffffff`, `--nb-user-bg: linear-gradient(135deg,#dbeafe 0%,#e0f2fe 100%)`, `--nb-user-text: #0f172a`, `--nb-input-bg: rgba(248,250,252,0.9)`, `--nb-input-border: rgba(148,163,184,0.4)`, `--nb-input-focus-border: #3b82f6`, `--nb-input-focus-glow: rgba(59,130,246,0.25)`, `--nb-modal-bg: rgba(255,255,255,0.92)`, `--nb-modal-overlay: rgba(0,0,0,0.5)`, `--nb-rightbar-bg: rgba(255,255,255,0.8)`, `--nb-history-bg: rgba(255,255,255,0.85)`, `--nb-history-item-bg: rgba(249,250,251,0.9)`, `--nb-history-item-hover: rgba(224,242,254,0.9)`.
  - **Dark mode (`[data-theme="dark"]`) tokens**: `--nb-bg-primary: #0a0e1a`, `--nb-bg-secondary: #111827`, `--nb-bg-tertiary: #1e293b`, `--nb-text-primary: #e2e8f0`, `--nb-text-secondary: #94a3b8`, `--nb-text-muted: #64748b`, `--nb-accent: #60a5fa`, `--nb-accent-glow: rgba(96,165,250,0.3)`, `--nb-accent-light: rgba(37,99,235,0.2)`, `--nb-border: rgba(255,255,255,0.08)`, `--nb-border-strong: rgba(255,255,255,0.15)`, `--nb-glass-bg: rgba(17,24,39,0.65)`, `--nb-glass-border: rgba(255,255,255,0.1)`, `--nb-glass-shadow: 0 4px 24px rgba(0,0,0,0.3)`, `--nb-glass-shadow-hover: 0 8px 40px rgba(0,0,0,0.4)`, `--nb-topbar-bg: rgba(6,0,0,0.75)`, `--nb-topbar-blur: 24px`, `--nb-sidebar-bg: rgba(17,24,39,0.8)`, `--nb-sidebar-border: rgba(55,65,81,0.5)`, `--nb-bot-bg: linear-gradient(135deg,#1e40af 0%,#1d4ed8 100%)`, `--nb-user-bg: linear-gradient(135deg,rgba(30,64,175,0.3) 0%,rgba(6,95,70,0.3) 100%)`, `--nb-user-text: #e2e8f0`, `--nb-input-bg: rgba(30,41,59,0.8)`, `--nb-input-border: rgba(100,116,139,0.4)`, `--nb-input-focus-border: #60a5fa`, `--nb-input-focus-glow: rgba(96,165,250,0.3)`, `--nb-modal-bg: rgba(17,24,39,0.92)`, `--nb-modal-overlay: rgba(0,0,0,0.75)`, `--nb-rightbar-bg: rgba(17,24,39,0.8)`, `--nb-history-bg: rgba(17,24,39,0.88)`, `--nb-history-item-bg: rgba(30,41,59,0.7)`, `--nb-history-item-hover: rgba(37,99,235,0.2)`.
  - **Font**: `'Noto Sans', 'Segoe UI', Tahoma, Geneva, Verdana, sans-serif` — do NOT substitute with exotic or decorative fonts.
  - **Border radius**: consistently `8px` or `10px` or `12px` or `15px` or `16px` or `20px` already used throughout the app — do NOT introduce radically different corner radii.
  - **Gradients**: the existing two-stop linear gradients (`#2563eb` → `#1d4ed8`, `#dbeafe` → `#e0f2fe`, etc.) are the approved palette — do NOT introduce new gradient color schemes.
- **Override rule**: Any external design skill (`frontend-design`, `mobile-ux-audit`, etc.) that suggests radical redesigns, new color schemes, exotic fonts, or experimental layouts must be **rejected** unless the change is a strict refinement (lighter/sharper spacing, clearer hierarchy) that preserves every listed token exactly.
- **Future beautification**: All refinements must feel like a cleaner, sharper, better-aligned version of the **current** NEUROBUDDYY.AI interface — same dark-navy/blue aesthetic, same brand personality, just cleaner spacing, zero overflow, and clearer hierarchy. No rebranding.

## Modular CSS Strategy
- **All new beautification styles MUST live in `frontend/css/polish.css`**
- Link from `frontend/index.html` and pre-cache in `sw.js` when first created
- **Never** add inline `<style>` blocks or bloated `<script>` into `frontend/index.html`
- Reference `polish.css` via `<link rel="stylesheet">` in `index.html` head

## Smartphone-First Budget (`360×800`)
- >= 70% vertical viewport reserved for chat/primary content
- **Zero horizontal page overflow**: `scrollWidth <= innerWidth` at all breakpoints
- `box-sizing: border-box` and `min-width: 0` on all flex/grid items
- Minimum **44×44px** tap targets on all touch-interactive elements
- `overflow: hidden` on `body, html` for mobile modal containment
- `height: 100dvh` with `--vvh` fallback variable

## Control Placement Standards
- **Close (✕) buttons**: ALWAYS top-right of modal/panel headers
- **Primary actions** (Sync, Ask AI, Save): In dedicated action rows — never scattered randomly between tabs
- Secondary actions: In overflow menus or bottom sheets

## Global Z-Index Ladder (Zero Stuck Blur Guarantee)
| Layer | Z-Index Range | Description |
|-------|--------------|-------------|
| Base UI | 1–100 | Global page elements, default styling |
| Sticky Compact Bars | 200 | Topbar, search bar, breadcrumbs |
| Sidebar Backdrop | 900 | Static backdrop behind drawer |
| Sidebar Drawer | 1000 | Off-canvas navigation panels |
| Modal Blur Backdrop | 1900 | Fixed blur behind modals |
| **Active Modals** | **2000** | All active dialogs/overlays |
| DPDP Consent | 9500 | Data privacy / legal consent |
| **Official Legal Modal / Emergency SOS & Demo Dispatch** | **10000+** | Highest priority — never blur ancestor containing this modal |

**Rule**: Never blur an ancestor that contains the active modal. The `modal-overlay` `backdrop-filter` must never propagate to parents that clip the modal.

## Two-Pass Visual Self-Review Checklist
1. **Z-Index Audit**: Verify all modals/panels respect the z-index ladder above
2. **Blur Ancestor Audit**: Confirm no ancestor of an active modal has `backdrop-filter` or `filter` that could "stick"
3. **Overflow Audit**: `scrollWidth <= innerWidth` on `body` and all layout containers
4. **Tap Target Audit**: All interactive elements have >= 44px hit area
5. **Mobile Viewport Audit**: 360×800 layout has >= 70% content height, no horizontal overflow