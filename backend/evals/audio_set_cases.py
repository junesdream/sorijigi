"""The case list of the audio eval set: one row per (query, transform, expectation).

Everything that a stage will be asked is written down here before any stage sees it, so counts
and bars can be fixed first. Deterministic: same manifest and seed, same cases.
"""

import hashlib

from audio_set_schema import (
    ALTERED_COPIES,
    CODECS_FOR_F_AI,
    CODECS_FOR_F_HUMAN,
    EXACT_COPIES,
    MIXES,
    SPLICE,
    Case,
    Manifest,
    SetItem,
)

HUMAN_CODEC_SAMPLE = 150  # human tracks that also get the codec variants (stage F)


def _order(item_id: str, seed: int) -> str:
    return hashlib.sha256(f"{seed}:cases:{item_id}".encode()).hexdigest()


def _partners(items: list[SetItem], seed: int) -> dict[str, list[SetItem]]:
    """Other tracks to mix a reference under or to splice it into: human queries, per partition."""
    pool: dict[str, list[SetItem]] = {"dev": [], "heldout": []}
    for item in sorted(items, key=lambda i: _order(i.id, seed)):
        if item.source == "fma" and item.role == "query":
            pool[item.partition].append(item)
    return pool


def build_cases(manifest: Manifest, seed: int) -> list[Case]:
    items = manifest.items
    refs = [i for i in items if i.role == "reference" and i.source == "fma"]
    ref_artists = {i.artist_id for i in items if i.role == "reference"}
    partners = _partners(items, seed)
    cases: list[Case] = []

    def add(kind, partition, query, expected, transform="", partner="", stratum="") -> None:
        cases.append(Case(case_id=f"{kind}:{query}:{transform or 'orig'}", partition=partition,
                          kind=kind, query=query, transform=transform, partner=partner,
                          expected=expected, stratum=stratum))

    # Positives made from a reference (plan classes 1, 2, 6 and the 10 s sample in a new song).
    for n, ref in enumerate(sorted(refs, key=lambda i: _order(i.id, seed))):
        pool = partners[ref.partition]
        stratum = ref.genre or ""
        for name in EXACT_COPIES:
            add("exact_copy", ref.partition, ref.id, ref.id, name, stratum=stratum)
        for name in ALTERED_COPIES:
            add("altered_copy", ref.partition, ref.id, ref.id, name, stratum=stratum)
        for k, name in enumerate((*MIXES, *SPLICE)):
            host = pool[(n + k) % len(pool)] if pool else None
            if host is None or host.artist_id == ref.artist_id:
                continue
            kind = "splice" if name in SPLICE else "mixed"
            add(kind, ref.partition, ref.id, ref.id, name, host.id, stratum)

    # Positives with a known parent (ccMixter's own source links).
    by_id = manifest.by_id()
    for rel in manifest.relations:
        child = by_id[rel.child]
        kind = "acappella" if rel.kind == "acappella_of" else "remix"
        add(kind, child.partition, child.id, rel.parent)

    # SYNTHETIC items (audio_set_synthetic.py): never a reference or a negative of their own.
    # Covers and remixes have a known parent; partly-AI tracks contain Suno audio ("ai_part").
    # The stratum is the variant, so every way of making them is reported on its own.
    for item in items:
        syn = item.synthetic
        if syn is None:
            continue
        if syn.kind == "partly_ai":
            for name in ("", "pack_like"):  # the pack's format, so that format is no giveaway
                add("partly_ai_synth", item.partition, item.id, "ai_part", name,
                    stratum=syn.variant)
        else:
            add(f"{syn.kind}_synth", item.partition, item.id, syn.parents[0], stratum=syn.variant)

    # Negatives: nothing in the collection is the same recording.
    for item in items:
        if item.source != "fma" or item.role != "query":
            continue
        kind = "negative_same_artist" if item.artist_id in ref_artists else "negative"
        add(kind, item.partition, item.id, "none", stratum=item.genre or "")

    # Stage F: the AI side is the Suno tracks, the human side every FMA track and the ccMixter
    # remixes (not the a cappellas: a voice alone is not a song). Codec variants for a sample.
    humans = [i for i in items if not i.is_ai and i.source in ("fma", "ccmixter")
              and not (i.source == "ccmixter" and i.role == "reference")]
    for item in items:
        if item.is_ai:
            add("f_ai", item.partition, item.id, "ai", stratum=item.ai_tool or "")
            for name in CODECS_FOR_F_AI:
                add("f_ai_codec", item.partition, item.id, "ai", name, stratum=item.ai_tool or "")
    for item in humans:
        add("f_human", item.partition, item.id, "human", stratum=item.genre or item.source)
    for part in ("dev", "heldout"):
        sample = [i for i in sorted(humans, key=lambda i: _order(i.id, seed))
                  if i.partition == part][:HUMAN_CODEC_SAMPLE]
        for item in sample:
            for name in CODECS_FOR_F_HUMAN:
                add("f_human_codec", part, item.id, "human", name,
                    stratum=item.genre or item.source)

    ids = [c.case_id for c in cases]
    assert len(ids) == len(set(ids)), "case ids must be unique"
    return cases
