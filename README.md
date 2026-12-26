# Sevora Voice

**Real-time, local voice conversion for Windows.**

Sevora Voice is a desktop speech-to-speech conversion application built on MeanVC 2, ONNX Runtime, and PySide6. It converts live microphone input into a selected target voice while retaining the spoken content, supporting personal voice customization, live monitoring, and routing into voice chat or other audio applications.

![Sevora Voice desktop interface](source/Interface.png)

## Features

- Real-time male-to-female voice conversion with three built-in synthetic Mandarin voice presets.
- Custom voice enrollment from WAV or MP3 reference recordings.
- Persistent local voice library with naming, deletion, and live voice switching.
- Three processing modes for different latency and quality requirements.
- Independent microphone, output device, and optional headphone monitoring selection.
- Adjustable output gain, brightness, noise gate, and mute controls.
- Five-second microphone preview and built-in conversion examples.
- Offline CPU inference without requiring a cloud service or a dedicated GPU.

## Architecture

```mermaid
flowchart TD
    A[Microphone] --> B[Resampling and log-Mel features]
    B --> C[Fast-U2++ content encoder]
    C --> D[DiT voice conversion]
    D --> E[Vocos synthesis]
    E --> F[Output smoothing and resampling]
    F --> G[Playback or virtual audio device]
    H[WAV or MP3 reference] --> I[WavLM and ECAPA-TDNN]
    I --> J[Local voice library]
    J --> D
```

Live microphone samples are resampled to 16 kHz and transformed into acoustic features. The content encoder extracts speech representations, which the DiT model combines with a selected speaker embedding. Vocos reconstructs the waveform, and post-processing smooths the output before routing it to the selected device.

Reference enrollment runs locally and produces a 256-dimensional speaker embedding stored in SQLite. The streaming converter uses the selected embedding without repeatedly running the reference encoder. Original reference recordings remain at their selected file locations.

## Processing modes

| Mode | Input chunk | Intended use |
| --- | ---: | --- |
| Fast | 40 ms | Interactive voice chat |
| Balanced | 80 ms | Everyday conversion |
| Quality | 160 ms | Speech where additional latency is acceptable |

## Installation

### Windows distribution

A complete Windows distribution includes the application, Python runtime, and required model files. Extract the entire archive into a local directory and launch `Sevora.exe`. Apply the import dependency patch if using the original v2.0 distribution.

### Run from source

Requirements include Windows x64, Python 3.12, an audio input device, and the matching ONNX models.

Open PowerShell in the repository root and create a virtual environment.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r source/requirements.txt
```

The repository excludes model weights, preset vectors, the bundled runtime, and virtual audio driver installers. Copy the matching `models/` directory from an authorized Sevora Voice distribution into the repository root. For the current source version, use the v2 model set, which includes the speaker encoder. The upstream model sources and optimization details are listed in [the third-party notices](licenses/NOTICES.txt) and [research notes](source/RESEARCH.md).

Run diagnostics and launch the application.

```powershell
.\.venv\Scripts\python.exe -B app/main.py --check
.\.venv\Scripts\python.exe -B app/main.py
```

## Usage

1. Select a physical microphone and an output device.
2. Choose a built-in voice or import a reference recording into the voice library.
3. Use the five-second preview to evaluate the conversion.
4. Select a processing mode and adjust the output controls.
5. Start conversion.

For voice chat or recording software, an optional virtual audio cable can connect Sevora's output to another application's microphone input. [VB-CABLE](https://vb-audio.com/Cable/) is one compatible routing option. Use headphones when monitoring to prevent acoustic feedback.

### Custom voices

Import a clean, single-speaker WAV or MP3 recording. A natural reference of roughly 10–20 seconds without music or heavy noise processing is recommended. After enrollment, select the saved voice directly from the voice library. Use only recordings you own or have permission to use.

## Performance and validation

The original v1 conversion engine was evaluated with ONNX Runtime 1.24.4 on a Linux x86-64 virtual CPU, using repeated synthesized Mandarin speech. Each inference session used one CPU thread.

| Mode | Mean processing time | P95 processing time | Real-time factor | Estimated simulated routing latency |
| --- | ---: | ---: | ---: | ---: |
| Fast | 15.41 ms | 18.30 ms | 0.385 | ~210 ms |
| Balanced | 30.41 ms | 49.89 ms | 0.380 | ~260 ms |
| Quality | 38.45 ms | 53.18 ms | 0.240 | ~440–460 ms |

A real-time factor below 1 indicates that processing kept pace with the input in that benchmark. Routing latency was estimated separately using simulated audio devices. These figures do not include real Windows audio hardware, driver delays, voice-chat processing, or network latency. Occasional buffer underruns were observed. The v2 custom-voice tests verified reference import, persistence, switching, preview, and deletion in the development environment.

Actual sound quality and latency depend on the input, voice reference, hardware, and system load. Full physical-device testing on Windows remains outstanding. See [research notes](source/RESEARCH.md) for methods and limitations.

## Project structure

| Path | Purpose |
| --- | --- |
| `app/main.py` | Application entry point and diagnostics |
| `app/voice.py` | Neural inference and waveform processing |
| `app/audio.py` | Audio capture, streaming, routing, and playback |
| `app/window.py` | PySide6 desktop interface |
| `app/visual.py` | Interface visual components |
| `app/timbres.py` | Reference decoding, speaker embeddings, and voice library |
| `source/` | Tests, build helpers, research notes, and dependencies |
| `samples/` | Synthetic speech used for diagnostics and examples |
| `licenses/` | Third-party licenses and attribution |
| `docs/` | Additional development and troubleshooting notes |

## Version history

| Version | Changes |
| --- | --- |
| 1.0 | Streaming conversion engine, built-in voices, desktop interface, and audio routing |
| 2.0 | WAV/MP3 enrollment, local speaker embeddings, voice library, and real-time switching |
| 2.0.1 | Missing `typing_extensions` dependency fix for SoundFile import |

The repository's initial commit sequence was organized retrospectively from the original Windows distribution snapshots and the subsequent dependency fix. The commit dates reflect when the source files were uploaded.

## References and acknowledgments

- [MeanVC 2](https://github.com/ASLP-lab/MeanVC2) — pretrained streaming voice conversion.
- [Moonbox MeanVC2-ONNX](https://huggingface.co/moonbox-dev/MeanVC2-ONNX) — ONNX model distribution.
- [Microsoft UniSpeech](https://github.com/microsoft/UniSpeech) — WavLM and speaker-embedding research.
- [Vocos](https://github.com/gemelo-ai/vocos) — neural waveform synthesis.
- [ONNX Runtime](https://onnxruntime.ai/) — model inference.
- [PySide6](https://doc.qt.io/qtforpython-6/) — desktop interface.
- [python-sounddevice](https://python-sounddevice.readthedocs.io/) and [SoundFile](https://python-soundfile.readthedocs.io/) — audio input, output, and file decoding.

## Licensing

Third-party components and pretrained models retain their respective licenses. Refer to [licenses/NOTICES.txt](licenses/NOTICES.txt) and the accompanying license files for attribution, model origins, and distribution details. The repository's own code license should be specified separately by its maintainer. The complete distribution checksum manifest includes files omitted from the source repository.

Sevora Voice is intended for authorized voice customization, research, entertainment, and creative applications. Do not use it to impersonate others without consent or facilitate deception.
