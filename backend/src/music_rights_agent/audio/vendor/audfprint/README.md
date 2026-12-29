# audfprint (vendored)

Landmark audio fingerprinting after A. Wang (ISMIR 2003), by Dan Ellis.

- Source: https://github.com/dpwe/audfprint, commit `cb03ba99feafd41b8874307f0f4e808a6ce34362`
  (23 September 2019, the last commit of the repository).
- License: MIT, Copyright (c) 2014-5 Dan Ellis, Columbia University, and Google (`LICENSE`).
- Why vendored: the repository has no `setup.py` or `pyproject.toml` and is not on PyPI, so it
  cannot be a dependency. Why not dejavu: `docs/evaluation/audio_landmark_spike.md`.
- Files: `audfprint_analyze.py`, `hash_table.py`, `audfprint_match.py`, `stft.py`, unchanged
  except for these patches (each marked `music_rights_agent patch` in the code):
  1. relative imports instead of top-level ones;
  2. `audio_read` (the ffmpeg reader) is not vendored: waveforms are passed in, so the functions
     that read files (`wavfile2peaks`, `wavfile2hashes`, `ingest`, `illustrate_match`) do not work;
  3. `psutil` is imported inside `process_info()`, and the matplotlib / librosa.display imports
     are dropped.
- Not used on purpose: `HashTable.save` / `load` (pickle). The index is stored by
  `music_rights_agent/audio/landmark.py` as `.npy` arrays and JSON, with no pickle.
- Runs unmodified on Python 3.12 with numpy 2.5 and scipy 1.18 (checked in the spike).
