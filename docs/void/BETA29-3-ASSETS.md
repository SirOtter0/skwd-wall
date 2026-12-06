# beta29_3 asset and license review

The six Roboto Condensed UI and locale faces are exact upstream beta.29 files.
Their name records declare SIL OFL 1.1 and credit the Roboto Project Authors.
The Roboto notice asserts no reserved family name. The Noto contributors'
notices accompany the faces. The shipped primary family uses no reserved Noto
name. The exact upstream Noto input revisions remain unverified. No concrete
name or notice incompatibility was found.

The build retains both beta29_2 Tabler Icons 3.31.0 faces byte for byte. All 34
positions have pinned mappings, provenance and an MIT notice. Zero positions
were restored from the combined original icon fonts. The source archive and
Wall executable exclude both full original icon TTFs. Flower-3.webp and
Tori-Jade.webp remain excluded. No new preview images were added.

## Icon decisions

- **MDI.** Nerd Fonts names the Material Design collection and gives Apache 2.0
  for its font. Its notice also allows for separately licensed inputs. The
  evidence reviewed does not resolve the exact contours and applicable terms
  for this release's 26 active slots independently of the combined font.
- **Codicons.** The versioned input carries CC BY 4.0. The independent contour
  and change record for the exact combined output was not established.
- **FA.** The Fontello map traces the source glyphs to Font Awesome 4.7.0 under
  SIL OFL 1.1. Mixing them into the retained MIT font would require a separately
  reviewed OFL-compatible combination and notices.
- **Iced logo.** PR #2902 identifies the source. The existing project MIT notice
  does not establish licensing of the logo independently in the combined font.
- **Iced scroll.** The source and terms for the four exact scrolling glyphs
  remain unverified.

| Position | Original glyph | Original evidence | Final glyph | Final origin and license |
|---|---|---|---|---|
| wall U+EAE7 | `cod-eye_closed` | Codicons — CC BY 4.0 input | `eye-off` | Tabler 3.31.0 — MIT |
| wall U+F00F0 | `md-calendar_clock` | MDI — Apache 2.0 font with per-icon caveat | `calendar-time` | Tabler 3.31.0 — MIT |
| wall U+F0141 | `md-chevron_left` | MDI — Apache 2.0 font with per-icon caveat | `chevron-left` | Tabler 3.31.0 — MIT |
| wall U+F0142 | `md-chevron_right` | MDI — Apache 2.0 font with per-icon caveat | `chevron-right` | Tabler 3.31.0 — MIT |
| wall U+F0156 | `md-close` | MDI — Apache 2.0 font with per-icon caveat | `x` | Tabler 3.31.0 — MIT |
| wall U+F01DA | `md-download` | MDI — Apache 2.0 font with per-icon caveat | `download` | Tabler 3.31.0 — MIT |
| wall U+F0238 | `md-fire` | MDI — Apache 2.0 font with per-icon caveat | `flame-filled` | Tabler 3.31.0 — MIT |
| wall U+F024B | `md-folder` | MDI — Apache 2.0 font with per-icon caveat | `folder-filled` | Tabler 3.31.0 — MIT |
| wall U+F02D1 | `md-heart` | MDI — Apache 2.0 font with per-icon caveat | `heart-filled` | Tabler 3.31.0 — MIT |
| wall U+F02D5 | `md-heart_outline` | MDI — Apache 2.0 font with per-icon caveat | `heart` | Tabler 3.31.0 — MIT |
| wall U+F02DA | `md-history` | MDI — Apache 2.0 font with per-icon caveat | `history` | Tabler 3.31.0 — MIT |
| wall U+F0349 | `md-magnify` | MDI — Apache 2.0 font with per-icon caveat | `search` | Tabler 3.31.0 — MIT |
| wall U+F03D8 | `md-palette` | MDI — Apache 2.0 font with per-icon caveat | `palette-filled` | Tabler 3.31.0 — MIT |
| wall U+F040A | `md-play` | MDI — Apache 2.0 font with per-icon caveat | `player-play-filled` | Tabler 3.31.0 — MIT |
| wall U+F0493 | `md-cog` | MDI — Apache 2.0 font with per-icon caveat | `settings-filled` | Tabler 3.31.0 — MIT |
| wall U+F04FB | `md-tag_multiple` | MDI — Apache 2.0 font with per-icon caveat | `tags` | Tabler 3.31.0 — MIT |
| wall U+F051F | `md-timer_sand` | MDI — Apache 2.0 font with per-icon caveat | `hourglass` | Tabler 3.31.0 — MIT |
| wall U+F057E | `md-volume_high` | MDI — Apache 2.0 font with per-icon caveat | `volume` | Tabler 3.31.0 — MIT |
| wall U+F05F9 | `md-incognito` | MDI — Apache 2.0 font with per-icon caveat | `spy` | Tabler 3.31.0 — MIT |
| wall U+F062E | `md-tune` | MDI — Apache 2.0 font with per-icon caveat | `adjustments-horizontal` | Tabler 3.31.0 — MIT |
| wall U+F072C | `md-widgets` | MDI — Apache 2.0 font with per-icon caveat | `layout-grid-filled` | Tabler 3.31.0 — MIT |
| wall U+F075F | `md-volume_mute` | MDI — Apache 2.0 font with per-icon caveat | `volume-off` | Tabler 3.31.0 — MIT |
| wall U+F0764 | `md-square` | MDI — Apache 2.0 font with per-icon caveat | `square-filled` | Tabler 3.31.0 — MIT |
| wall U+F076E | `md-dice_multiple` | MDI — Apache 2.0 font with per-icon caveat | `dice-5-filled` | Tabler 3.31.0 — MIT |
| wall U+F0A24 | `md-aspect_ratio` | MDI — Apache 2.0 font with per-icon caveat | `aspect-ratio` | Tabler 3.31.0 — MIT |
| wall U+F0B74 | `md-card_bulleted_settings` | MDI — Apache 2.0 font with per-icon caveat | `list-details` | Tabler 3.31.0 — MIT |
| wall U+F0CB8 | `md-playlist_music` | MDI — Apache 2.0 font with per-icon caveat | `playlist` | Tabler 3.31.0 — MIT |
| iced U+E800 | `down-dir` | FA 4.7.0 — OFL 1.1 | `caret-down-filled` | Tabler 3.31.0 — MIT |
| iced U+E801 | `iced` | Iced logo — separate glyph terms unresolved | `snowflake` | Tabler 3.31.0 — MIT |
| iced U+E802 | `uniE802` | Iced scroll — source and terms unresolved | `chevron-up` | Tabler 3.31.0 — MIT |
| iced U+E803 | `uniE803` | Iced scroll — source and terms unresolved | `chevron-down` | Tabler 3.31.0 — MIT |
| iced U+E804 | `uniE804` | Iced scroll — source and terms unresolved | `chevron-left` | Tabler 3.31.0 — MIT |
| iced U+E805 | `uniE805` | Iced scroll — source and terms unresolved | `chevron-right` | Tabler 3.31.0 — MIT |
| iced U+F00C | `ok` | FA 4.7.0 — OFL 1.1 | `check` | Tabler 3.31.0 — MIT |

[Upstream beta.29](https://github.com/liixini/skwd-wall/releases/tag/v1.0.0-beta.29)
· [Skwd-wall maintainer clarification](https://github.com/liixini/skwd-wall/issues/155#issuecomment-7440970876)
· [Nerd Fonts Material Design notice](https://github.com/ryanoasis/nerd-fonts/blob/v3.4.0/src/glyphs/materialdesign/LICENSE)
· [Nerd Fonts Codicons notice](https://github.com/ryanoasis/nerd-fonts/blob/v3.4.0/src/glyphs/codicons/LICENSE.txt)
· [Font Awesome 4.7.0](https://fontawesome.com/v4/license/)
· [Iced logo pull request](https://github.com/iced-rs/iced/pull/2902)
· [Tabler Icons MIT notice](https://github.com/tabler/tabler-icons/blob/v3.31.0/LICENSE)
· [OFL 1.1](https://openfontlicense.org/open-font-license-official-text/).
