# CareerPilot AI — Soft Pink & White Design System

Compact, mature commercial SaaS interface pairing ~75% white/off-white surfaces, ~15% soft blush pink accents, ~5% dark charcoal primary accents, and ~5% pastel semantic status pills.

## Exact Colour Tokens

| Token | CSS Variable | Light | Dark |
|---|---|---|---|
| Main Background | `--bg-main` | `#FCF8F9` | `#141214` |
| Secondary Background | `--bg-secondary` | `#FFF5F7` | `#1B171A` |
| Card / Sidebar / Topbar | `--bg-card` | `#FFFFFF` | `#1E1A1D` |
| Primary Blush Pink | `--pink-primary` | `#F5E1E6` | `#3A252D` |
| Secondary Pink | `--pink-secondary` | `#FBECEF` | `#2B1E23` |
| Active Navigation | `--pink-active` | `#F9E4EA` | `#3F2730` |
| Hover Background | `--pink-hover` | `#FFF0F4` | `#2E2226` |
| Strong Pink Accent | `--pink-accent` | `#B84468` | `#E28AA5` |
| Primary Button | `--btn-primary-bg` | `#182421` (hover `#2B3B36`) | `#F5E1E6` |
| Primary Text | `--text-primary` | `#17231F` | `#F7F2F4` |
| Secondary Text | `--text-secondary` | `#52605B` | `#C8BEC2` |
| Muted Text | `--text-muted` | `#68716E` | `#9A8F94` |
| Borders / Dividers | `--border-color` / `--divider-color` | `#EDE4E7` / `#F0E8EB` | `#322A2E` / `#2B2427` |

### Semantic Pastel Status Badges
- **Verified**: `#E6F7EE` / `#176B45`
- **Needs Verification**: `#FFF3D8` / `#875A08`
- **Suspicious / High Risk**: `#FDE7EA` / `#AB3048`
- **Applied**: `#E8F0FF` / `#315EA8`
- **AI Recommended**: `#F0EAFE` / `#6941A5`

## Compact Typography & Sizing (`Inter`)
- Logo: `19px / 700`
- Page heading: `20px / 650`
- Section heading: `16px / 600`
- Card / Job title: `14px / 600`
- Body / Nav / Buttons / Inputs / Table: `13px`
- Metadata / Badges: `12px`
- Statistics numbers: `24px / 650`
- Heights: Button `36px` (sm `32px`), Input `38px`, Nav item `36–38px`, Sidebar `215px` expanded / `64px` collapsed, Top navbar `56px`, Main padding `20px`, Gaps `16px`, Card radius `12px`, Button radius `9px`.

## Theme Modes
Default light theme is **Soft Pink & White** (`light`). Users can cycle between **Light**, **Dark**, and **System Preference** from the top navigation bar; preference persists in `localStorage`.
