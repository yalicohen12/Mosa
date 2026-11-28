---
version: alpha
name: <Product name>
colors:
  primary: "oklch(0.488 0.083 178.1)"
  light:
    canvas: "oklch(0.984 0.002 95)"
    surface: "oklch(1 0 0)"
    surface-2: "oklch(0.968 0.002 95)"
    surface-3: "oklch(0.926 0.004 95)"
    border: "oklch(0.872 0.005 95)"
    border-strong: "oklch(0.584 0.007 95)"
    text: "oklch(0.206 0.012 95)"
    text-muted: "oklch(0.48 0.01 95)"
    accent: "oklch(0.488 0.083 178.1)"
    danger-fg: "oklch(0.52 0.19 27)"
    warning-fg: "oklch(0.51 0.11 65)"
    success-fg: "oklch(0.49 0.13 150)"
    info-fg: "oklch(0.5 0.14 250)"
    on-accent: "oklch(1 0 0)"
  dark:
    canvas: "oklch(0.178 0.004 95)"
    surface: "oklch(0.215 0.005 95)"
    surface-2: "oklch(0.252 0.005 95)"
    surface-3: "oklch(0.294 0.006 95)"
    border: "oklch(0.358 0.007 95)"
    border-strong: "oklch(0.601 0.008 95)"
    text: "oklch(0.958 0.004 95)"
    text-muted: "oklch(0.786 0.008 95)"
    accent: "oklch(0.777 0.063 178.1)"
    danger-fg: "oklch(0.808 0.109 25)"
    warning-fg: "oklch(0.828 0.14 80)"
    success-fg: "oklch(0.778 0.15 150)"
    info-fg: "oklch(0.793 0.109 250)"
    on-accent: "oklch(0.178 0.004 95)"
typography:
  title:
    fontFamily: Inter
    fontSize: 1.25rem
    fontWeight: 600
    lineHeight: 1.3
  body:
    fontFamily: Inter
    fontSize: 0.875rem
    fontWeight: 400
    lineHeight: 1.45
  meta:
    fontFamily: Inter
    fontSize: 0.75rem
    fontWeight: 400
    lineHeight: 1.35
    letterSpacing: 0.01em
rounded:
  xs: 4px
  sm: 6px
  md: 8px
  lg: 12px
  xl: 16px
spacing:
  "1": 4px
  "2": 8px
  "3": 12px
  "4": 16px
  "5": 24px
  "6": 32px
  "7": 48px
  "8": 64px
components:
  button-primary:
    backgroundColor: "{colors.light.accent}"
    textColor: "{colors.light.on-accent}"
    rounded: "{rounded.md}"
  card:
    backgroundColor: "{colors.light.surface}"
    textColor: "{colors.light.text}"
    rounded: "{rounded.lg}"
---
