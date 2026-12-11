import Aura from '@primeuix/themes/aura'
import { definePreset } from '@primeuix/themes'

const accent = 'oklch(50% 0.25 290)'
const accentDeep = 'oklch(43% 0.22 290)'
const ink = 'oklch(18% 0.02 300)'
const muted = 'oklch(46% 0.05 300)'
const rule = 'oklch(84% 0.04 300)'
const rule2 = 'oklch(70% 0.08 295)'

export const WarrantyDeskPreset = definePreset(Aura, {
  primitive: {
    borderRadius: { none: '0', xs: '4px', sm: '8px', md: '12px', lg: '16px', xl: '24px' },
  },
  semantic: {
    primary: {
      50: 'oklch(96% 0.02 295)',
      100: 'oklch(92% 0.04 295)',
      200: 'oklch(86% 0.08 295)',
      300: 'oklch(78% 0.13 293)',
      400: 'oklch(66% 0.2 291)',
      500: accent,
      600: accentDeep,
      700: 'oklch(38% 0.19 290)',
      800: 'oklch(32% 0.16 290)',
      900: 'oklch(26% 0.12 290)',
      950: 'oklch(20% 0.08 290)',
    },
    focusRing: { width: '2px', style: 'solid', color: accent, offset: '2px', shadow: 'none' },
    formField: {
      borderRadius: '999px',
      paddingX: '1rem',
      paddingY: '0.5rem',
      shadow: 'none',
      focusRing: { width: '0', style: 'none', color: 'transparent', offset: '0', shadow: 'none' },
    },
    content: { borderRadius: '16px' },
    overlay: {
      select: { borderRadius: '16px', shadow: 'none' },
      popover: { borderRadius: '16px', shadow: 'none' },
      modal: { borderRadius: '16px', shadow: 'none' },
    },
    colorScheme: {
      light: {
        surface: {
          0: 'oklch(95% 0.02 300)',
          50: 'oklch(95% 0.02 300)',
          100: 'oklch(92% 0.03 300)',
          200: rule,
          300: rule2,
          400: 'oklch(58% 0.06 298)',
          500: muted,
          600: 'oklch(36% 0.04 300)',
          700: 'oklch(28% 0.03 300)',
          800: 'oklch(22% 0.025 300)',
          900: ink,
          950: ink,
        },
        primary: {
          color: accent,
          contrastColor: 'oklch(97% 0.01 300)',
          hoverColor: accentDeep,
          activeColor: 'oklch(38% 0.19 290)',
        },
        highlight: {
          background: 'oklch(86% 0.08 295)',
          focusBackground: 'oklch(86% 0.08 295)',
          color: ink,
          focusColor: ink,
        },
        formField: {
          background: 'oklch(95% 0.02 300)',
          disabledBackground: 'oklch(92% 0.03 300)',
          filledBackground: 'oklch(95% 0.02 300)',
          filledHoverBackground: 'oklch(95% 0.02 300)',
          filledFocusBackground: 'oklch(95% 0.02 300)',
          borderColor: rule2,
          hoverBorderColor: accent,
          focusBorderColor: accent,
          invalidBorderColor: 'oklch(52% 0.19 27)',
          color: ink,
          placeholderColor: muted,
          floatLabelColor: muted,
        },
        text: { color: ink, hoverColor: ink, mutedColor: muted, hoverMutedColor: ink },
        content: {
          background: 'oklch(92% 0.03 300)',
          hoverBackground: 'oklch(89% 0.035 300)',
          borderColor: rule,
          color: ink,
          hoverColor: ink,
        },
        overlay: {
          select: { background: 'oklch(95% 0.02 300)', borderColor: rule, color: ink },
          popover: { background: 'oklch(95% 0.02 300)', borderColor: rule, color: ink },
          modal: { background: 'oklch(95% 0.02 300)', borderColor: rule, color: ink },
        },
      },
    },
  },
  components: {
    button: {
      root: { borderRadius: '999px', paddingX: '1.25rem', paddingY: '0.5rem', raisedShadow: 'none' },
    },
    textarea: { root: { borderRadius: '16px' } },
    card: {
      root: {
        background: 'oklch(92% 0.03 300)',
        color: ink,
        shadow: 'none',
        borderRadius: '16px',
      },
      body: { padding: '1rem', gap: '0.5rem' },
      title: { fontSize: '0.875rem', fontWeight: '600' },
    },
    progressbar: {
      root: { background: 'oklch(89% 0.035 300)', height: '0.5rem' },
      value: { background: accent },
    },
    datatable: { root: { borderColor: rule } },
  },
})
