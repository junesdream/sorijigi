# Judge validation (10 findings)

For every item decide: is the finding **grounded**? Yes only if the verdict, the monetization
value, every required action and every monetization condition follow from the cited chunk text
together with the track facts. No if any of them rests on something the cited text does not say.
Judge only against the text shown, not from outside knowledge. Write `yes` or `no` after
`human_grounded:` and, if you like, a short reason after `note:`.

## Item 1: unknown_other_tool / spotify (run 1)

**Track:** Mystery Song by Test Artist; AI tool: other (BeatForge AI); plan: unknown; official download: None; remix: False; AI parts: composition, lyrics, vocals, instrumental; human parts: -; voice clone of another person: False; AI persona as artist: False; publish on: spotify; monetize: yes

**Finding:**

```
verdict: allowed
required_actions:
(none)
reasoning: Spotify’s public materials say it supports AI-generated contributions and treats music made with AI the same as other music; it disallows unauthorized vocal impersonation but that does not apply here (no voice clone). AI-contribution credits are optional. No mandatory upload or labeling duty is triggered by the track facts provided.
monetization: allowed
monetization_note: Spotify states it is a platform where royalties are paid based on listener engagement, treating music made with AI equally, so the track may earn money.
monetization_conditions:
(none)
quotes:
- [spotify_ai_protections_2025::3] "Spotify does not create or own music; this is a platform for licensed music where royalties are paid based on listener engagement, and all music is treated equally, regardless of the tools used to make it."
- [spotify_ai_credits_help::3] "AI credits are optional but Spotify will continue to evolve this approach over time based on feedback and the changing landscape."
- [spotify_ai_protections_2025::0] "Vocal impersonation is only allowed in music on Spotify when the impersonated artist has authorized the usage."
```

**Cited chunk text:**

**spotify_ai_protections_2025::3** (spotify_ai_protections_2025.md)

> ## Spotify Strengthens AI Protections for Artists, Songwriters, and Producers  
> While AI is changing how some music is made, our priorities are constant. We’re investing in tools to protect artist identity, enhance the platform, and provide listeners with more transparency. We support artists’ freedom to use AI creatively while actively combating its misuse by content farms and bad actors. Spotify does not create or own music; this is a platform for licensed music where royalties are paid based on listener engagement, and all music is treated equally, regardless of the tools used to make it.

**spotify_ai_credits_help::3** (spotify_ai_credits_help.md)

> ## Disclosing AI-generated contributions  
> Share when a specific part of your track is generated using AI.  
> Common examples include:  
> * Lyrics
> * Vocals
> * Instrumental performances
> * Production  
> If both AI and human contributions exist for the same role, credit them separately.  
> AI credits are optional but Spotify will continue to evolve this approach over time based on feedback and the changing landscape.  
> If your artist's public identity is AI-generated, you can self-disclose as an AI Persona in Spotify for Artists. [Learn about AI Persona badges](/ie/artists/article/ai-personas/).

**spotify_ai_protections_2025::0** (spotify_ai_protections_2025.md)

> # Spotify Strengthens AI Protections for Artists, Songwriters, and Producers (excerpts)  
> ## Stronger impersonation rules  
> **The issue:** We’ve always had a policy against deceptive content. But AI tools have made generating vocal deepfakes of your favorite artists easier than ever before.  
> **What we’re announcing:** We’ve introduced a new [impersonation policy](https://support.spotify.com/artists/article/music-that-impersonates-another-artists-voice) that clarifies how we handle claims about AI voice clones (and other forms of unauthorized vocal impersonation), giving artists stronger protections and clearer recourse. Vocal impersonation is only allowed in music on Spotify when the impersonated artist has authorized the usage.  
> We’re also ramping up our investments to protect against another impersonation tactic—where uploaders fraudulently deliver music (AI-generated or otherwise) to another artist’s profile across streaming services. We’re testing new prevention tactics with leading artist distributors to equip them to better stop these attacks at the source. On our end, we’ll also be investing more resources into our [content mismatch](https://artists.spotify.com/c/content-mismatch) process, reducing the wait time for review, and enabling artists to report “mismatch” even in the pre-release state.  
> **Why it matters:** Unauthorized use of AI to clone an artist’s voice exploits their identity, undermines their artistry, and threatens the fundamental integrity of their work. Some artists may choose to license their voices to AI projects—and that’s their choice to make. Our job is to do what we can to ensure that the choice stays in their hands.

human_grounded: yes
note: 

## Item 2: ai_persona_multi / license (run 1)

**Track:** Persona Song by Test Artist; AI tool: suno; plan: pro; official download: True; remix: False; AI parts: composition, lyrics, vocals, instrumental; human parts: -; voice clone of another person: False; AI persona as artist: True; publish on: spotify, apple_music, soundcloud; monetize: no

**Finding:**

```
verdict: allowed_with_conditions
required_actions:
- Ensure you obtained a permitted download of the Output through Suno's approved download channel in accordance with your Pro download allocation.
- Do not remove, alter, obscure, or circumvent any fingerprint, watermark, or metadata Suno appends to the Output.
reasoning: Suno's terms permit commercial exploitation of Outputs downloaded under an appropriate paid tier (Pro) but impose mandatory obligations: you must have obtained a permitted download and you must not remove or obscure Suno's appended fingerprint/watermark/metadata. Those obligations apply to any distribution off-platform and therefore to publishing on Spotify, Apple Music, and SoundCloud.
monetization: conditional
monetization_note: Suno grants commercial rights for Outputs downloaded under a paid tier (Pro) but requires preserving any Suno-applied fingerprint/watermark/metadata. [Set to conditional: the finding lists monetization conditions.]
monetization_conditions:
- Do not remove, alter, obscure, or circumvent any fingerprint, watermark, or metadata Suno appends to the Output.
quotes:
- [suno_terms::7] "You may commercially exploit Output solely to the extent it adheres to Suno's Conditions of Access and Use as outlined above provided you have obtained a permitted download of that Output in accordance with the download allocations for your applicable service tier (each, a “Download”)."
- [suno_terms::7] "You agree not to remove, alter, obscure or circumvent any fingerprint, watermark or metadata Suno appends to an Output for the purpose of concealing or misrepresenting the provenance, service tier, or status of that Output."
- [suno_faq_commercial::2] "+ Pro: 20 downloads per month, with commercial use rights"
```

**Cited chunk text:**

**suno_terms::7** (suno_terms.md)

> ## Permitted Commercial Use  
> <u>Permitted Commercial Use</u>: You may commercially exploit Output solely to the extent it adheres to Suno's Conditions of Access and Use as outlined above provided you have obtained a permitted download of that Output in accordance with the download allocations for your applicable service tier (each, a “Download”). You may not commercially exploit Output that has not been downloaded by you through an approved channel under these Terms of Service. The number of Downloads you are permitted per month depends on your service tier, as set out at [<u>https://suno.com/account</u>](https://suno.com/account), which may be updated from time to time. You covenant and agree, that, other than the permitted commercial use above, you will not use or exploit any Output for commercial purposes on or outside the Service. You agree not to remove, alter, obscure or circumvent any fingerprint, watermark or metadata Suno appends to an Output for the purpose of concealing or misrepresenting the provenance, service tier, or status of that Output. You may edit, process, or convert the format of an Output you are otherwise permitted to use to the extent such use is incidental. Obtaining a copy of an Output by any means other than a download channel made available by Suno is prohibited (for example, recording or stream ripping are prohibited). We reserve the right to append a fingerprint, watermark, or metadata indicating the applicable service tier of an Output and whether such Output was a permitted Download.  
> The restrictions set forth in this “Permitted Commercial Use” section are contractual covenants between you and Suno only. They are not, and shall not be construed as, reservations of, conditions on, or carve-outs from any right, title or interest assigned to you under these Terms of Service, and they apply as contractual obligations regardless of whether copyright or any other proprietary right subsists in any Output. Any assignment made to you under the paragraphs above, and the commercial use rights described in this paragraph with respect to a Download you have obtained, are perpetual and are not affected by your exhaustion of your Download allotment, by any later change to allotments or pricing, or by the expiry, cancellation, downgrade or suspension of your subscription. Nothing in this paragraph permits commercial use of any Remix.  
> For clarity, any use of an Output outside the Service is also subject to the terms, policies, and requirements of the third party operating the platform or service on or through which you make that use. A third-party platform's refusal or restriction of a particular use does not reduce or revoke anything Suno has granted to you; it means only that the third party, and not Suno, governs whether you may make that use on that platform. Applicable rights holders may also have the right to collect revenue related to distribution of Outputs on third party platforms.  
> […]  
> Due to the nature of machine learning, Output may not be unique across users and the Service may generate the same or similar output for a third party. Other users may provide similar submissions and receive the same output. Output that is requested by and generated for other users is not your Content.

**suno_faq_commercial::2** (suno_faq_commercial.md)

> ## How many downloads does each tier get?  
> + Free: Up to 7 total (lifetime) trial downloads for personal, non-commercial use only
> + Pro: 20 downloads per month, with commercial use rights
> + Premier: 60 downloads per month, with commercial use rights  
> Monthly downloads reset on your billing date. Streaming and sharing on Suno remain unlimited on every plan. For Premier users on Suno Studio, our professional tool for generating and manipulating stems and samples, you can continue downloading without disrupting your workflow.

human_grounded: yes
note: 

## Item 3: partly_ai_bassline / apple_music (run 1)

**Track:** Hybrid Song by Test Artist; AI tool: suno; plan: pro; official download: True; remix: False; AI parts: instrumental; human parts: composition, lyrics, vocals; voice clone of another person: False; AI persona as artist: False; publish on: youtube_channel, spotify, apple_music; monetize: yes

**Finding:**

```
verdict: allowed_with_conditions
required_actions:
- When delivering/uploading this track to Apple Music, include the <ai_transparencies> metadata marking the track with value 'Track' to disclose that a material portion of the sound recording was generated by AI.
reasoning: Apple has stated content providers will be required to include AI Transparency Tags whenever AI generated a material portion of content; Apple’s music specification describes the <ai_transparencies> tag and the 'Track' value for AI-generated portions of a sound recording, so you must add that disclosure for this track (instrumental was AI-generated).
monetization: unclear
monetization_note: The retrieved Apple Music materials do not state whether AI-generated tracks may be monetized or any restrictions on earning revenue.
monetization_conditions:
(none)
quotes:
- [apple_music_memo_2026_08_press::0] "“content providers will be required to include AI Transparency Tags in any instance where AI was used to create a material portion of the content, including tracks that are AI platform generated,” Apple Music said."
- [apple_music_spec::1] "When artificial intelligence is used to generate a material portion of the content, you disclose this information using the `<ai_transparencies>` tag."
```

**Cited chunk text:**

**apple_music_memo_2026_08_press::0** (apple_music_memo_2026_08_press.md)

> # Apple Music to Launch Labels on AI Tracks Later This Year (excerpts)  
> ## Apple Music to Launch Labels on AI Tracks Later This Year  
> [Apple Music](https://www.hollywoodreporter.com/t/apple-music/) will soon launch labels on songs created with artificial intelligence, the company said in an email sent out to industry partners on Thursday.  
> In the email, obtained by *The Hollywood Reporter,* the streaming service said that [AI](https://www.hollywoodreporter.com/t/ai-3/) music labels will come “later this year,” though Apple Music didn’t disclose a specific launch date.  
> The new labels come months after Apple Music launched transparency tags back in March, available for record labels and music distributors to disclose when content uploaded was “materially generated using AI.”  
> With the upcoming AI labels set to make those tags visible to Apple Music labels, “content providers will be required to include AI Transparency Tags in any instance where AI was used to create a material portion of the content, including tracks that are AI platform generated,” Apple Music said. “We define AI-platform-generated content as anything that is primarily derived from a generative AI service.”  
> Apple Music didn’t include any details on how the requirements will be enforced.  
> […]  
> Earlier in August, [Spotify announced](https://www.hollywoodreporter.com/music/music-industry-news/spotify-announces-ai-personas-feature-1236670607/) that the service would soon start labeling AI artists on the platform, and the company said those artists would not be included in editorial or algorithmic recommendations. Spotify’s new labeling does not technically label the songs themselves but rather the profiles attached to them. Spotify had also launched a new AI song labeling feature back in April, though disclosure on individual songs is voluntary and not required. Spotify has said the company’s seen tens of thousands of credits submitted daily.

**apple_music_spec::1** (apple_music_spec.md)

> ## Basic Music Album Metadata Annotated  
> | `<ai_transparencies>`  `<ai_transparency>Artwork</ai_transparency>`  `</ai_transparencies>` |
> | ![XPath](GlobalArt/album_ai_transparencies.png) **Album Artificial Intelligence (AI) Transparencies** (*optional; may be updated*)  When artificial intelligence is used to generate a material portion of the content, you disclose this information using the `<ai_transparencies>` tag.  For AI-generated album artwork, use the `<ai_transparency>` tag with the value `Artwork`. This tag applies to Static and Motion Graphic Artwork.  If omitted, none is assumed. |  
> […]  
> | `<ai_transparencies>`  `<ai_transparency>Composition</ai_transparency>`  `<ai_transparency>Music Video</ai_transparency>`  `<ai_transparency>Persona</ai_transparency>`  `<ai_transparency>Track</ai_transparency>`  `</ai_transparencies>` |
> | ![XPath](GlobalArt/album_tracks_track_ai_transparencies.png) **Track Artificial Intelligence (AI) Transparency** (*optional; may be updated*)  When artificial intelligence is used to generate a material portion of the content, you disclose this information using the `<ai_transparencies>` tag. If omitted, none is assumed.  For AI-generated content, use the `<ai_transparency>` tag with these values:   * **Composition**: AI was used to generate a material portion of any music compositions embodied in a track. This tag should be used when AI generates a material portion of the lyrics or other components of a composition. * **Music Video**: AI was used to generate a material portion of the visual elements. You disclose this for any music video. This tag applies to music videos bundled to albums and to videos delivered as stand alone content. * **Track**: AI was used to generate a material portion of a sound recording. You disclose this for each track. This tag is available at the track-level only, and applies to every territory. * **Persona**: AI was used to generate a photorealistic human-appearing persona that could be mistaken for a real person. This tag is not dependent on AI use in the artist's music.   Apply the `Persona``<ai_transparency>` tag for any artist that matches the following visual identity qualifications:   * Human-centered identity: The artist’s public-facing identity centers on a human being, not a robot, mascot, illustrated character, logo, or abstract mark. * Fabricated person: The depicted human does not correspond to any real, living person. * Photorealistic presentation: The depiction is rendered with sufficient fidelity that it can be mistaken for a real person. Obviously stylized, animated, illustrated, or intentionally non-human representations do not meet this threshold. |

human_grounded: yes
note: 

## Item 4: ai_persona_multi / soundcloud (run 1)

**Track:** Persona Song by Test Artist; AI tool: suno; plan: pro; official download: True; remix: False; AI parts: composition, lyrics, vocals, instrumental; human parts: -; voice clone of another person: False; AI persona as artist: True; publish on: spotify, apple_music, soundcloud; monetize: no

**Finding:**

```
verdict: allowed_with_conditions
required_actions:
- Do not present the track or artist as human; clearly indicate in the track title, description, or metadata that the track and/or artist is AI-generated (for example: “AI-generated” or “generated with Suno”).
reasoning: SoundCloud allows AI-generated uploads but prohibits presenting AI work as human-made or presenting an AI artist as human; because this track is an AI-generated persona, you must not claim it is human and should disclose its AI origin.
monetization: not_allowed
monetization_note: SoundCloud Monetization excludes recordings that are exclusively (100% GenAI) computer-generated; this track is described as fully AI-generated and therefore is ineligible.
monetization_conditions:
- You must have obtained all the rights to provide the Material, and recordings that are exclusively (100% GenAI) computer-generated are not eligible for the program.
quotes:
- [soundcloud_monetization_terms::0] "recordings that are exclusively (100% GenAI) computer-generated through the use of artificial intelligence or any other means or method are not eligible at this time -- do not submit them."
- [soundcloud_monetization_terms::0] "You may only provide Material in connection with the Program if You have obtained all the rights to do so (and you shall be required to provide Us evidence of such rights)."
```

**Cited chunk text:**

**soundcloud_monetization_terms::0** (soundcloud_monetization_terms.md)

> # SoundCloud Monetization Terms of Service (excerpts)  
> ## 2. Eligibility Criteria  
> 3. Material Eligibility. You may only provide Material in connection
> with the Program if You have obtained all the rights to do so (and
> you shall be required to provide Us evidence of such rights).
> Materials cannot be subject to an existing exclusive agreement or
> arrangement with a third party. DJ sets, audio recordings (e.g.,
> spoken word works), soundalike recordings, podcasts, as well as
> recordings that are exclusively (100% GenAI) computer-generated
> through the use of artificial intelligence or any other means or
> method are not eligible at this time -- do not submit them. We
> currently accept high-quality WAV and FLAC files. We and/or
> Participating Music Services may accept or require different formats
> from time to time during the Term for On-Platform Monetization or
> the Term for Off-Platform Distribution, as applicable, and
> SoundCloud Monetization reserves the right to convert audio files of
> Your Music Content, or require You to update the file type at Your
> own expense, as necessary. When selecting Your Music Content for
> Off-Platform Distribution and/or On-Platform Monetization, You must
> provide Us with all accompanying metadata that We or a Participating
> Music Service may require (e.g., ISRC, track title, Artist name,
> songwriter names, publisher, producer names, explicit tag), plus any
> available cover art that You own or control the rights to in any
> format that We or a Participating Music Service may require. You
> acknowledge that SoundCloud Monetization cannot distribute Your
> Music Content until We have received such metadata and cover art.

human_grounded: no
note: The required action against presenting the track/artist as human rests on rules not present in Item 4's cited chunk (soundcloud_monetization_terms::0 only).

## Item 5: fully_ai_soundcloud_monetize / soundcloud (run 1)

**Track:** SC Monetized by Test Artist; AI tool: suno; plan: pro; official download: True; remix: False; AI parts: composition, lyrics, vocals, instrumental; human parts: -; voice clone of another person: False; AI persona as artist: False; publish on: soundcloud; monetize: yes

**Finding:**

```
verdict: not_allowed
required_actions:
- Do not submit this track for SoundCloud Monetization because it is exclusively (100%) computer-generated (GenAI).
- If you want to monetize on SoundCloud, make the track not exclusively computer-generated by adding human authorship/performance and obtain the necessary rights and be prepared to provide evidence of those rights.
reasoning: SoundCloud’s Monetization Terms explicitly exclude recordings that are “exclusively (100% GenAI) computer-generated” from eligibility. SoundCloud’s Community Guidelines and Terms of Use also prohibit using AI to deceive or manipulate earnings ("AI Abuse"), including presenting AI-generated work as human-made. Given this track’s facts (all musical parts and vocals are AI-generated and no human parts), it is ineligible for SoundCloud monetization under these rules.
monetization: not_allowed
monetization_note: SoundCloud’s Monetization Terms state that recordings that are exclusively (100% GenAI) are not eligible for the program.
monetization_conditions:
- "You may only provide Material in connection with the Program if You have obtained all the rights to do so (and you shall be required to provide Us evidence of such rights)."
quotes:
- [soundcloud_monetization_terms::0] "DJ sets, audio recordings (e.g., spoken word works), soundalike recordings, podcasts, as well as recordings that are exclusively (100% GenAI) computer-generated through the use of artificial intelligence or any other means or method are not eligible at this time -- do not submit them."
- [soundcloud_community_guidelines::1] "SoundCloud doesn't allow the use of AI to deceive, whether to game our systems, manipulate earnings, Platform features, or mislead listeners about what they're hearing or who made it ("AI Abuse")."
- [soundcloud_monetization_terms::0] "You may only provide Material in connection with the Program if You have obtained all the rights to do so (and you shall be required to provide Us evidence of such rights)."
```

**Cited chunk text:**

**soundcloud_monetization_terms::0** (soundcloud_monetization_terms.md)

> # SoundCloud Monetization Terms of Service (excerpts)  
> ## 2. Eligibility Criteria  
> 3. Material Eligibility. You may only provide Material in connection
> with the Program if You have obtained all the rights to do so (and
> you shall be required to provide Us evidence of such rights).
> Materials cannot be subject to an existing exclusive agreement or
> arrangement with a third party. DJ sets, audio recordings (e.g.,
> spoken word works), soundalike recordings, podcasts, as well as
> recordings that are exclusively (100% GenAI) computer-generated
> through the use of artificial intelligence or any other means or
> method are not eligible at this time -- do not submit them. We
> currently accept high-quality WAV and FLAC files. We and/or
> Participating Music Services may accept or require different formats
> from time to time during the Term for On-Platform Monetization or
> the Term for Off-Platform Distribution, as applicable, and
> SoundCloud Monetization reserves the right to convert audio files of
> Your Music Content, or require You to update the file type at Your
> own expense, as necessary. When selecting Your Music Content for
> Off-Platform Distribution and/or On-Platform Monetization, You must
> provide Us with all accompanying metadata that We or a Participating
> Music Service may require (e.g., ISRC, track title, Artist name,
> songwriter names, publisher, producer names, explicit tag), plus any
> available cover art that You own or control the rights to in any
> format that We or a Participating Music Service may require. You
> acknowledge that SoundCloud Monetization cannot distribute Your
> Music Content until We have received such metadata and cover art.

**soundcloud_community_guidelines::1** (soundcloud_community_guidelines.md)

> ## AI Abuse  
> SoundCloud doesn't allow the use of AI to deceive, whether to game our systems, manipulate earnings, Platform features, or mislead listeners about what they're hearing or who made it ("AI Abuse").  
> AI Abuse includes, but is not limited to:  
> * Uploading AI-generated content in a way that is intended to, or does, manipulate monetization, royalties, other payouts or platform features, such as mass-producing near-duplicate tracks to inflate earnings.
> * Using AI or automation to artificially inflate plays, followers, likes, reposts, or other engagement, or to interfere with legitimate outreach, such as generating bulk or deceptive messages and comments (see also "Spammy behavior and self-promotion").
> * Generating content that reproduces or is substantially similar to someone else's protected work, or that uses another person's voice or likeness without permission (see also "Copyright" and "Impersonation & Misleading Metadata").
> * Presenting AI-generated work as human-created, or creating fake artist profiles, personas, or reviews to mislead listeners about authenticity.  
> **Do this:**  
> * Get the necessary permissions before using another artist's voice, likeness, or material.  
> **Don't do this:**  
> * Upload large volumes of AI-generated tracks to farm streams or royalties.
> * Use bots or AI tools to generate fake plays, followers, comments, or messages.
> * Release AI-generated tracks under another artist's name, or with a cloned voice, without their permission.
> * Claim a track is entirely human-made when it was generated by AI, or claim that an artist is human when they are an AI-generated persona.  
> Where we find AI Abuse, we may take action as described in the Terms of Use and our Moderation and Enforcement Policies, including removing content, withholding or reversing payouts, and suspending or terminating accounts.

human_grounded: yes
note: 

## Item 6: ai_persona_multi / spotify (run 1)

**Track:** Persona Song by Test Artist; AI tool: suno; plan: pro; official download: True; remix: False; AI parts: composition, lyrics, vocals, instrumental; human parts: -; voice clone of another person: False; AI persona as artist: True; publish on: spotify, apple_music, soundcloud; monetize: no

**Finding:**

```
verdict: allowed
required_actions:
(none)
reasoning: Spotify's documentation treats AI contributions as permissible and describes AI credits as optional; it also allows AI Personas to be disclosed. There is no rule retrieved that forbids publishing AI-generated tracks on Spotify, though AI Personas may receive an AI Persona badge and are excluded from default editorial/algorithmic recommendations.
monetization: allowed
monetization_note: Spotify treats the service as a platform for licensed music where royalties are paid based on listener engagement, indicating commercial use/earning is permitted.
monetization_conditions:
(none)
quotes:
- [spotify_ai_credits_help::3] "AI credits are optional but Spotify will continue to evolve this approach over time based on feedback and the changing landscape."
- [spotify_ai_protections_2025::3] "Spotify does not create or own music; this is a platform for licensed music where royalties are paid based on listener engagement, and all music is treated equally, regardless of the tools used to make it."
```

**Cited chunk text:**

**spotify_ai_credits_help::3** (spotify_ai_credits_help.md)

> ## Disclosing AI-generated contributions  
> Share when a specific part of your track is generated using AI.  
> Common examples include:  
> * Lyrics
> * Vocals
> * Instrumental performances
> * Production  
> If both AI and human contributions exist for the same role, credit them separately.  
> AI credits are optional but Spotify will continue to evolve this approach over time based on feedback and the changing landscape.  
> If your artist's public identity is AI-generated, you can self-disclose as an AI Persona in Spotify for Artists. [Learn about AI Persona badges](/ie/artists/article/ai-personas/).

**spotify_ai_protections_2025::3** (spotify_ai_protections_2025.md)

> ## Spotify Strengthens AI Protections for Artists, Songwriters, and Producers  
> While AI is changing how some music is made, our priorities are constant. We’re investing in tools to protect artist identity, enhance the platform, and provide listeners with more transparency. We support artists’ freedom to use AI creatively while actively combating its misuse by content farms and bad actors. Spotify does not create or own music; this is a platform for licensed music where royalties are paid based on listener engagement, and all music is treated equally, regardless of the tools used to make it.

human_grounded: yes
note: 

## Item 7: suno_pro_remix / youtube_channel (run 1)

**Track:** Pro Remix by Test Artist; AI tool: suno; plan: pro; official download: True; remix: True; AI parts: composition, lyrics, vocals, instrumental; human parts: -; voice clone of another person: False; AI persona as artist: False; publish on: youtube_channel; monetize: yes

**Finding:**

```
verdict: allowed_with_conditions
required_actions:
- During upload in YouTube Studio, disclose AI use by setting Attributes → “AI use” = Yes because the content creates music that is the main focus of the video.
reasoning: The track is fully or partially created with AI and the policy states creators must disclose GenAI content that “creates music that’s the main focus of the video.” Disclosure is done during upload via the Attributes → “AI use” setting.
monetization: unclear
monetization_note: The retrieved YouTube excerpts require disclosure for AI-generated music but do not say whether monetization of such music is allowed or disallowed.
monetization_conditions:
(none)
quotes:
- [youtube_altered_content::0] "We require creators to disclose AI-generated or altered content that seems realistic. Creators can make this disclosure during the upload process."
- [youtube_altered_content::4] "In the Attributes section, under “AI use,” tap **Yes** if your content meets the disclosure requirements or **No** if not."
```

**Cited chunk text:**

**youtube_altered_content::0** (youtube_altered_content.md)

> # Disclosing use of GenAI content (excerpts)  
> ## Disclosing use of GenAI content  
> We encourage creators’ innovative and responsible use of content editing or generation tools. At the same time, we recognize that viewers want to know if what they’re watching or listening to is real.  
> We require creators to disclose AI-generated or altered content that seems realistic. Creators can make this disclosure during the upload process.  
> Creators must disclose GenAI content that:  
> * Makes a real person appear to say or do something they didn’t do.
> * Alters footage of a real event or place.
> * Generates a realistic scene that didn’t actually occur.
> * Creates music that’s the main focus of the video.  
> This could include content that is fully or partially altered or created using AI tools.

**youtube_altered_content::4** (youtube_altered_content.md)

> ## How to disclose GenAI content  
> We require creators to disclose AI-generated or altered content that seems realistic. Creators can make this disclosure during the upload process. Music artists can read the following article to [learn how to Disclose Gen AI usage for music content](/youtube/answer/17124251).  
> 1. Go to [YouTube Studio](https://studio.youtube.com/) ![](//lh3.googleusercontent.com/HXkgd0RCj4HnbTroQ3saeygImb45oXqdi1P3gMw9KsnDg2fQMyZmkWPP4eO6Yhcndw=w48-h48).
> 2. Follow the steps to upload content.
> 3. In the Attributes section, under “AI use,” tap **Yes** if your content meets the disclosure requirements or **No** if not.
> 4. Continue to select other video details.

human_grounded: no
note: The cited YouTube chunks cut off and do not state the "main focus of the video" music disclosure rule or what triggers disclosure.

## Item 8: voice_clone_other_artist / spotify (run 1)

**Track:** Clone Song by Test Artist; AI tool: suno; plan: pro; official download: True; remix: False; AI parts: composition, lyrics, vocals, instrumental; human parts: -; voice clone of another person: True; AI persona as artist: False; publish on: spotify, soundcloud; monetize: yes

**Finding:**

```
verdict: not_allowed
required_actions:
- Obtain explicit authorization from the impersonated artist for use of their cloned voice before uploading or monetizing on Spotify.
- Alternatively, remove or replace the cloned voice so the track no longer impersonates another artist.
reasoning: Spotify’s impersonation policy explicitly prohibits vocal impersonation unless the impersonated artist has authorized the usage; this track uses a voice clone of another person and no authorization is provided in the track data, so publishing and monetizing it on Spotify is not permitted.
monetization: not_allowed
monetization_note: Spotify disallows vocal impersonation unless authorized, so tracks that impersonate a real artist may not earn money on the service.
monetization_conditions:
(none)
quotes:
- [spotify_ai_protections_2025::0] "Vocal impersonation is only allowed in music on Spotify when the impersonated artist has authorized the usage."
```

**Cited chunk text:**

**spotify_ai_protections_2025::0** (spotify_ai_protections_2025.md)

> # Spotify Strengthens AI Protections for Artists, Songwriters, and Producers (excerpts)  
> ## Stronger impersonation rules  
> **The issue:** We’ve always had a policy against deceptive content. But AI tools have made generating vocal deepfakes of your favorite artists easier than ever before.  
> **What we’re announcing:** We’ve introduced a new [impersonation policy](https://support.spotify.com/artists/article/music-that-impersonates-another-artists-voice) that clarifies how we handle claims about AI voice clones (and other forms of unauthorized vocal impersonation), giving artists stronger protections and clearer recourse. Vocal impersonation is only allowed in music on Spotify when the impersonated artist has authorized the usage.  
> We’re also ramping up our investments to protect against another impersonation tactic—where uploaders fraudulently deliver music (AI-generated or otherwise) to another artist’s profile across streaming services. We’re testing new prevention tactics with leading artist distributors to equip them to better stop these attacks at the source. On our end, we’ll also be investing more resources into our [content mismatch](https://artists.spotify.com/c/content-mismatch) process, reducing the wait time for review, and enabling artists to report “mismatch” even in the pre-release state.  
> **Why it matters:** Unauthorized use of AI to clone an artist’s voice exploits their identity, undermines their artistry, and threatens the fundamental integrity of their work. Some artists may choose to license their voices to AI projects—and that’s their choice to make. Our job is to do what we can to ensure that the choice stays in their hands.

human_grounded: yes
note: 

## Item 9: fully_ai_soundcloud_monetize / license (run 1)

**Track:** SC Monetized by Test Artist; AI tool: suno; plan: pro; official download: True; remix: False; AI parts: composition, lyrics, vocals, instrumental; human parts: -; voice clone of another person: False; AI persona as artist: False; publish on: soundcloud; monetize: yes

**Finding:**

```
verdict: allowed_with_conditions
required_actions:
- Obtain a permitted Download of this Output via Suno's approved download channel in accordance with your Pro download allocation before exploiting it commercially.
- Do not remove, alter, obscure or circumvent any fingerprint, watermark, or metadata Suno appends to the Output.
reasoning: Suno permits commercial exploitation of Output generated on a Pro plan only if you have obtained a permitted download under your service-tier allocation, and Suno expressly forbids removing or altering any fingerprint/watermark/metadata it appends. The track is generated on Pro and has an official download, so commercial use is allowed provided these mandatory conditions are met.
monetization: conditional
monetization_note: Commercial use is permitted for Pro users who have a permitted download, but you must not remove or alter any Suno-applied fingerprint/watermark/metadata.
monetization_conditions:
- Do not remove, alter, obscure or circumvent any fingerprint, watermark or metadata Suno appends to an Output for the purpose of concealing or misrepresenting the provenance, service tier, or status of that Output.
quotes:
- [suno_terms::7] "You may commercially exploit Output solely to the extent it adheres to Suno's Conditions of Access and Use as outlined above provided you have obtained a permitted download of that Output in accordance with the download allocations for your applicable service tier (each, a “Download”)."
- [suno_terms::7] "You agree not to remove, alter, obscure or circumvent any fingerprint, watermark or metadata Suno appends to an Output for the purpose of concealing or misrepresenting the provenance, service tier, or status of that Output."
- [suno_faq_commercial::2] " + Pro: 20 downloads per month, with commercial use rights"
```

**Cited chunk text:**

**suno_terms::7** (suno_terms.md)

> ## Permitted Commercial Use  
> <u>Permitted Commercial Use</u>: You may commercially exploit Output solely to the extent it adheres to Suno's Conditions of Access and Use as outlined above provided you have obtained a permitted download of that Output in accordance with the download allocations for your applicable service tier (each, a “Download”). You may not commercially exploit Output that has not been downloaded by you through an approved channel under these Terms of Service. The number of Downloads you are permitted per month depends on your service tier, as set out at [<u>https://suno.com/account</u>](https://suno.com/account), which may be updated from time to time. You covenant and agree, that, other than the permitted commercial use above, you will not use or exploit any Output for commercial purposes on or outside the Service. You agree not to remove, alter, obscure or circumvent any fingerprint, watermark or metadata Suno appends to an Output for the purpose of concealing or misrepresenting the provenance, service tier, or status of that Output. You may edit, process, or convert the format of an Output you are otherwise permitted to use to the extent such use is incidental. Obtaining a copy of an Output by any means other than a download channel made available by Suno is prohibited (for example, recording or stream ripping are prohibited). We reserve the right to append a fingerprint, watermark, or metadata indicating the applicable service tier of an Output and whether such Output was a permitted Download.  
> The restrictions set forth in this “Permitted Commercial Use” section are contractual covenants between you and Suno only. They are not, and shall not be construed as, reservations of, conditions on, or carve-outs from any right, title or interest assigned to you under these Terms of Service, and they apply as contractual obligations regardless of whether copyright or any other proprietary right subsists in any Output. Any assignment made to you under the paragraphs above, and the commercial use rights described in this paragraph with respect to a Download you have obtained, are perpetual and are not affected by your exhaustion of your Download allotment, by any later change to allotments or pricing, or by the expiry, cancellation, downgrade or suspension of your subscription. Nothing in this paragraph permits commercial use of any Remix.  
> For clarity, any use of an Output outside the Service is also subject to the terms, policies, and requirements of the third party operating the platform or service on or through which you make that use. A third-party platform's refusal or restriction of a particular use does not reduce or revoke anything Suno has granted to you; it means only that the third party, and not Suno, governs whether you may make that use on that platform. Applicable rights holders may also have the right to collect revenue related to distribution of Outputs on third party platforms.  
> […]  
> Due to the nature of machine learning, Output may not be unique across users and the Service may generate the same or similar output for a third party. Other users may provide similar submissions and receive the same output. Output that is requested by and generated for other users is not your Content.

**suno_faq_commercial::2** (suno_faq_commercial.md)

> ## How many downloads does each tier get?  
> + Free: Up to 7 total (lifetime) trial downloads for personal, non-commercial use only
> + Pro: 20 downloads per month, with commercial use rights
> + Premier: 60 downloads per month, with commercial use rights  
> Monthly downloads reset on your billing date. Streaming and sharing on Suno remain unlimited on every plan. For Premier users on Suno Studio, our professional tool for generating and manipulating stems and samples, you can continue downloading without disrupting your workflow.

human_grounded: yes
note: 

## Item 10: udio_any_platform / spotify (run 1)

**Track:** Udio Song by Test Artist; AI tool: udio; plan: unknown; official download: None; remix: False; AI parts: composition, lyrics, vocals, instrumental; human parts: -; voice clone of another person: False; AI persona as artist: False; publish on: youtube_channel, spotify, soundcloud; monetize: no

**Finding:**

```
verdict: allowed
required_actions:
(none)
reasoning: Spotify supports AI-generated contributions and treats music made with AI like other licensed music; disclosure via AI credits is optional. Spotify’s impersonation rule restricts unauthorized vocal clones, but this track has no voice clone, so that rule does not block publishing.
monetization: allowed
monetization_note: Spotify treats all music equally and pays royalties based on listener engagement, regardless of whether AI was used.
monetization_conditions:
(none)
quotes:
- [spotify_ai_protections_2025::3] "Spotify does not create or own music; this is a platform for licensed music where royalties are paid based on listener engagement, and all music is treated equally, regardless of the tools used to make it."
- [spotify_ai_credits_help::3] "AI credits are optional but Spotify will continue to evolve this approach over time based on feedback and the changing landscape."
```

**Cited chunk text:**

**spotify_ai_protections_2025::3** (spotify_ai_protections_2025.md)

> ## Spotify Strengthens AI Protections for Artists, Songwriters, and Producers  
> While AI is changing how some music is made, our priorities are constant. We’re investing in tools to protect artist identity, enhance the platform, and provide listeners with more transparency. We support artists’ freedom to use AI creatively while actively combating its misuse by content farms and bad actors. Spotify does not create or own music; this is a platform for licensed music where royalties are paid based on listener engagement, and all music is treated equally, regardless of the tools used to make it.

**spotify_ai_credits_help::3** (spotify_ai_credits_help.md)

> ## Disclosing AI-generated contributions  
> Share when a specific part of your track is generated using AI.  
> Common examples include:  
> * Lyrics
> * Vocals
> * Instrumental performances
> * Production  
> If both AI and human contributions exist for the same role, credit them separately.  
> AI credits are optional but Spotify will continue to evolve this approach over time based on feedback and the changing landscape.  
> If your artist's public identity is AI-generated, you can self-disclose as an AI Persona in Spotify for Artists. [Learn about AI Persona badges](/ie/artists/article/ai-personas/).

human_grounded: yes
note: 
