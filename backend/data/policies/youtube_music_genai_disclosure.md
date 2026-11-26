---
source: youtube_music
source_type: platform
authority: official
title: "Disclose Gen AI usage for music content"
url: https://support.google.com/youtube/answer/17124251?hl=en
revised: unknown
as_of: 2026-11-26
---

# Disclose Gen AI usage for music content (excerpts)

## Disclose Gen AI usage for music content

Music partners should disclose the use of generative AI (Gen AI) in their content to help YouTube accurately treat and label media that contains Gen AI.

**Note:** YouTube may use additional signals to augment partner declarations. If partners do not include any Gen AI information for a piece of content, YouTube will rely solely on those signals and may designate content as fully or partly Gen AI.

## Disclose Gen AI content

You can provide information about Gen AI use when you deliver content to YouTube through DDEX ERN 4.3.2+ or CSV delivery templates pursuant to the terms in your SRAV. If you don’t upload through DDEX or CSV and instead upload via YouTube Studio, you can mark disclosures in the attribute section of YouTube Studio.

When you deliver your metadata, you can choose from the following affirmative designations:

* **Fully Gen AI**: All content was created using Generative AI.
* **Partly Gen AI**: Part of the content was created using Generative AI.
* **No Gen AI**: No content was created using Generative AI.

If you do not provide a value, YouTube will interpret it as unknown unless we are able to make a determination based on other signals.

It is up to partners to interpret the Gen AI definitions provided by DDEX in relation to their content. That said, here are some common scenarios and suggestions for how to classify content in those cases:

**Full Gen AI:**

* A user enters a text prompt into an AI music generator and downloads the resulting track.
* An artist uses a GenAI model to completely generate the composition, instrumental performance, and vocals for a song, using multiple prompts to iterate and refine the output to their liking before downloading the track.

**Partly Gen AI:**

* An artist uses a GenAI tool to generate one or more specific structural layers (e.g., a bassline or string section) and records their own live vocals and instruments over it.
* An artist uses GenAI tools to brainstorm lyrical themes, co-write verses, or generate and iterate on melodies, then records the audio in the studio.
* An artist produces a song using 100% human-performed audio, but generates the accompanying music video visuals using a text-to-video AI model.

**No Gen AI:**

* An engineer uses standard pitch-correction software (e.g., Auto-Tune) to correct minor tuning mistakes in a live vocal performance.
* A producer uses automated AI mastering software to adjust the final equalization, compression, and sonic balance of a track.

## Disclose Gen AI using DDEX

To signal Gen AI using DDEX, check these resources:

* The [DDEX reference resources article](/youtube/answer/3506749) includes an XML example demonstrating how to signal AI contribution for individual tracks in an album.
* The [DDEX 4 Composites article](/youtube/answer/16250494) includes "AI contributor composite" examples within its "Contributor composite" section.

## Disclose Gen AI with CSV

You can disclose GenAI usage via CSV with the GenAiDeclarationCsvTemplate, available in Studio Content Manager (CMS) ![and then](//lh3.googleusercontent.com/_KZw6iFLPOiYyWMg4YA4SL-ec-Eitj91jD29eyhArvOWBOlmDYcgi9Dj973hpW0oDEA=w48-h48) Content updates ![and then](//lh3.googleusercontent.com/_KZw6iFLPOiYyWMg4YA4SL-ec-Eitj91jD29eyhArvOWBOlmDYcgi9Dj973hpW0oDEA=w48-h48) Templates.

This CSV requires two columns:

**genai\_declaration\_asset\_id:** specifying any YouTube Asset ID where the Content Owner holds ownership, including Sound Recordings, Art Tracks, Music Videos, and Web Videos.

**contains\_ai:** partners specify one of the following values:

* “all” (100% AI-generated)
* “partly” (partially AI-generated)
* “none” (no GenAI material)
* “unknown” to clear and reset a previously misdeclared value

For new content deliveries or full metadata updates, partners can download YouTube's standard CSV delivery templates from the same Content updates ![and then](//lh3.googleusercontent.com/_KZw6iFLPOiYyWMg4YA4SL-ec-Eitj91jD29eyhArvOWBOlmDYcgi9Dj973hpW0oDEA=w48-h48) Templates section in CMS and signal GenAI usage directly via the optional “contains\_ai” column.

This column is supported across the Asset Update, Audio-Art Tracks, Audio-Sound Recording Upload/Update, Music Video (upload, Reference Only, and Update), and Web Video (upload, Reference Only, and Update) templates, accepting the same all, partly, none, and unknown values alongside the asset's standard delivery metadata.
