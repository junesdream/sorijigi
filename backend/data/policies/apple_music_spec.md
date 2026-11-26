---
source: apple_music
source_type: platform
authority: official
title: "Apple Music Specification 5.3.27.1"
url: https://help.apple.com/itc/musicspec/en.lproj/static.html
revised: 2026-10
as_of: 2026-11-26
---

# Apple Music Specification 5.3.27.1 (excerpts)

## What’s New in Apple Music Specification 5.3.27.1

**Persona AI Transparency**

Added information about the `Persona` value for the `<ai_transparency>` tag, used for disclosing when an artist presents as a photorealistic depiction of a human being who does not exist. See [Basic Music Album Metadata Annotated](#itccdd938379).

## Basic Music Album Metadata Annotated

| `<ai_transparencies>`  `<ai_transparency>Artwork</ai_transparency>`  `</ai_transparencies>` |
| ![XPath](GlobalArt/album_ai_transparencies.png) **Album Artificial Intelligence (AI) Transparencies** (*optional; may be updated*)  When artificial intelligence is used to generate a material portion of the content, you disclose this information using the `<ai_transparencies>` tag.  For AI-generated album artwork, use the `<ai_transparency>` tag with the value `Artwork`. This tag applies to Static and Motion Graphic Artwork.  If omitted, none is assumed. |

[…]

| `<ai_transparencies>`  `<ai_transparency>Composition</ai_transparency>`  `<ai_transparency>Music Video</ai_transparency>`  `<ai_transparency>Persona</ai_transparency>`  `<ai_transparency>Track</ai_transparency>`  `</ai_transparencies>` |
| ![XPath](GlobalArt/album_tracks_track_ai_transparencies.png) **Track Artificial Intelligence (AI) Transparency** (*optional; may be updated*)  When artificial intelligence is used to generate a material portion of the content, you disclose this information using the `<ai_transparencies>` tag. If omitted, none is assumed.  For AI-generated content, use the `<ai_transparency>` tag with these values:   * **Composition**: AI was used to generate a material portion of any music compositions embodied in a track. This tag should be used when AI generates a material portion of the lyrics or other components of a composition. * **Music Video**: AI was used to generate a material portion of the visual elements. You disclose this for any music video. This tag applies to music videos bundled to albums and to videos delivered as stand alone content. * **Track**: AI was used to generate a material portion of a sound recording. You disclose this for each track. This tag is available at the track-level only, and applies to every territory. * **Persona**: AI was used to generate a photorealistic human-appearing persona that could be mistaken for a real person. This tag is not dependent on AI use in the artist's music.   Apply the `Persona` `<ai_transparency>` tag for any artist that matches the following visual identity qualifications:   * Human-centered identity: The artist’s public-facing identity centers on a human being, not a robot, mascot, illustrated character, logo, or abstract mark. * Fabricated person: The depicted human does not correspond to any real, living person. * Photorealistic presentation: The depiction is rendered with sufficient fidelity that it can be mistaken for a real person. Obviously stylized, animated, illustrated, or intentionally non-human representations do not meet this threshold. |

## Music Video Single Metadata Annotations

| `<ai_transparencies>`  `<ai_transparency>Music Video</ai_transparency>`  `</ai_transparencies>` |
| ![XPath](GlobalArt/video_ai_transparencies.png) **Video Artificial Intelligence (AI) Transparency** (*optional; may be updated*)  When artificial intelligence is used to generate a material portion of the content, you disclose this information using the `<ai_transparencies>` tag.  For AI-generated content, use the `<ai_transparency>` tag with the value `Music Video`.  This indicates that AI was used to generate a material portion of the visual elements. You disclose this for any music video. This tag applies to music videos bundled to albums and to videos delivered as standalone content.  If omitted, none is assumed. |
