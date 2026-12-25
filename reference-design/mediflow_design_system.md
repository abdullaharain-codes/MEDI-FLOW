---
name: "MediFlow"
description: "Calm, high-clarity clinical operations design system for an outpatient clinic chain in Pakistan."
---

## Overview

MediFlow is a working clinical operations system used all day by receptionists, cashiers, nurses, doctors, lab staff, clinic managers, and patients across outpatient clinics in Pakistan. The interface is mature, hand-crafted, calm, and fast to scan. It prioritizes legibility, predictable spatial rhythm, and zero visual noise so staff can complete high-frequency tasks accurately without eye strain.

## Colors

The palette is strictly light-mode, anchored by a deep clinical teal (`#0F766E`) reserved exclusively for primary actions and links. Neutral slate surfaces keep the workspace calm and high-contrast, while semantic status colors (`success`, `warning`, `danger`, `info`) are paired with text labels and icons rather than used decoratively.

- **Primary (`#0F766E`)**: Reserved only for main actions, active navigation indicators, and links.
- **Surfaces (`#F8FAFC` page, `#FFFFFF` cards)**: Crisp, quiet separation using thin `#E2E8F0` dividers rather than heavy shadows.
- **Text (`#0F172A` primary, `#475569` secondary)**: High-contrast slate hierarchy meeting WCAG 2.2 AA across all surfaces.
- **Semantic Status**: Success (`#15803D`), Warning (`#92400E`), Danger (`#B91C1C`), and Info (`#1D4ED8`), each paired with a soft tinted container for status badges and banners.

```yaml
colors:
  primary: "#0F766E"
  on-primary: "#FFFFFF"
  primary-container: "#F0FDFA"
  on-primary-container: "#0F766E"
  page: "#F8FAFC"
  on-page: "#0F172A"
  surface: "#FFFFFF"
  on-surface: "#0F172A"
  surface-subtle: "#F1F5F9"
  on-surface-subtle: "#475569"
  secondary-text: "#475569"
  divider: "#E2E8F0"
  input-border: "#64748B"
  success: "#15803D"
  on-success: "#FFFFFF"
  success-container: "#F0FDF4"
  on-success-container: "#15803D"
  warning: "#92400E"
  on-warning: "#FFFFFF"
  warning-container: "#FFFBEB"
  on-warning-container: "#92400E"
  danger: "#B91C1C"
  on-danger: "#FFFFFF"
  danger-container: "#FEF2F2"
  on-danger-container: "#B91C1C"
  info: "#1D4ED8"
  on-info: "#FFFFFF"
  info-container: "#EFF6FF"
  on-info-container: "#1D4ED8"
```

## Typography

All interface copy uses **Inter** for its open counters, crisp tabular numerals (`tabular-nums`), and clarity in dense operational tables. Monospace **JetBrains Mono** is used strictly for clinic branch codes (`LHR01`), 6-digit authenticator codes, and recovery codes.

Icons: Lucide

```yaml
typography:
  headline-lg:
    fontFamily: "Inter"
    fontSize: 24px
    fontWeight: 600
    lineHeight: 32px
    letterSpacing: -0.02em
  headline-md:
    fontFamily: "Inter"
    fontSize: 18px
    fontWeight: 600
    lineHeight: 26px
    letterSpacing: -0.01em
  title-md:
    fontFamily: "Inter"
    fontSize: 16px
    fontWeight: 600
    lineHeight: 24px
    letterSpacing: -0.01em
  title-sm:
    fontFamily: "Inter"
    fontSize: 14px
    fontWeight: 600
    lineHeight: 20px
    letterSpacing: 0px
  body-md:
    fontFamily: "Inter"
    fontSize: 14px
    fontWeight: 400
    lineHeight: 20px
    letterSpacing: 0px
  body-sm:
    fontFamily: "Inter"
    fontSize: 13px
    fontWeight: 400
    lineHeight: 18px
    letterSpacing: 0px
  label-lg:
    fontFamily: "Inter"
    fontSize: 14px
    fontWeight: 500
    lineHeight: 20px
    letterSpacing: 0px
  label-sm:
    fontFamily: "Inter"
    fontSize: 12px
    fontWeight: 500
    lineHeight: 16px
    letterSpacing: 0.01em
  mono-md:
    fontFamily: "JetBrains Mono"
    fontSize: 14px
    fontWeight: 500
    lineHeight: 20px
    letterSpacing: 0.02em
  mono-sm:
    fontFamily: "JetBrains Mono"
    fontSize: 12px
    fontWeight: 500
    lineHeight: 16px
    letterSpacing: 0.02em
```

## Layout & Spacing

Desktop staff screens use a persistent left sidebar (`240px`) and a compact top bar (`56px`) containing global patient search, active branch indicator, and signed-in staff member name. Content is left-aligned on a strict `4px`/`8px` spacing grid with dense, scannable tables and generous breathing room around primary forms.

```yaml
spacing:
  xs: 4px
  sm: 8px
  md: 12px
  lg: 16px
  xl: 24px
  2xl: 32px
  3xl: 48px
```

## Elevation & Depth

Flat by default. Hierarchy is established through surface contrast (`#F8FAFC` page vs `#FFFFFF` cards), `1px` `#E2E8F0` borders, and disciplined spacing. Shadows are omitted on cards and tables; only floating overlays (modals or confirmation dialogs) may use a minimal, crisp border with subtle depth.

## Shapes

Controls (buttons, inputs, badges, table row highlights) use `8px` radius. Cards, panels, and dialog containers use `12px` radius.

```yaml
rounded:
  sm: 4px
  DEFAULT: 8px
  control: 8px
  card: 12px
  full: 9999px
```

## Motion & Micro-interaction

Transitions are crisp and functional, limited to color, border, and opacity changes (`120ms ease-out`). No decorative loops, bouncing, or layout-shifting animations.

```yaml
motion:
  state-change:
    duration: 120ms
    delay: 0ms
    timingFunction: ease-out
  surface-enter:
    duration: 180ms
    delay: 0ms
    timingFunction: cubic-bezier(0.2, 0, 0, 1)
```

## Voice & Content Strategy

- **Tone**: Plain-spoken, direct, clinical, respectful. Sentence case for headings, buttons, labels, and navigation items.
- **Regional authenticity**: Pakistani staff and patient names (e.g., Dr. Ayesha Siddiqui, Bilal Tariq, Zainab Raza), clinic branch codes and names (e.g., `LHR01` Gulberg, `LHR02` Johar Town, `KHI01` Clifton, `ISB01` F-7 Markaz), dates formatted as `23 Dec 2026`, currency as `PKR 1,500`.
- **Status indicators**: Always combine text + Lucide outline icon + semantic color.
- **Do's and Don'ts**:
  - **Never use**: gradients, purple or neon, glassmorphism, glowing shapes, emoji, sparkle icons, 3D or cartoon illustrations, giant hero text, slogans, decorative charts, rows of big stat cards, or lorem ipsum.
  - **Use**: Lucide outline icons only where helpful, `1px` borders, left-aligned layouts, WCAG 2.2 AA contrast.

## Components

Component implementations live as individual HTML sticker sheet files in
`components/`. Each file contains the canonical, styled HTML components with
`<!-- COMPONENT: name -->` comment markers. Read each file before use.

- **Alert** → `@components/alert.html` — `alert-info`
- **Badge** → `@components/badge.html` — `badge-numeric`, `badge-dot`
- **Button** → `@components/button.html` — `button-primary`, `button-icon`, `button-with-icon`
- **Card** → `@components/card.html` — `card-elevated`, `card-action`, `card-interactive`, `card-interactive-2`
- **Input Field** → `@components/input-field.html` — `input-field-text`, `input-field-icon`
- **Table** → `@components/table.html` — `table-standard`, `table-interactive`, `table-selectable`
