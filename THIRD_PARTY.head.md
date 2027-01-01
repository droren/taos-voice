# Licences of everything Taos voice uses

The source code in this repository is under the MIT licence (`LICENSE`). It uses the work of others, listed here. Models and Python packages are **not** part of this repository: they are downloaded by you, under their own terms.

**The icon** (`app/Taos.icns`, `docs/icon.png`) is the logo of [velvetguy.se](https://velvetguy.se), © 2026 droren. You are welcome to use it; please credit velvetguy.se.

## Read this before you redistribute

- **GPL-3.0:** the speech synthesis uses `phonemizer-fork` and the `espeak-ng` library inside `espeakng-loader`. This repository does not contain them. If you ship an app or image that bundles them, GPL-3.0 applies to that distribution.
- **LGPL:** `num2words`, `pycountry` and `soxr` are used as unmodified, replaceable packages.
- **CC-BY-4.0:** Parakeet requires attribution: *parakeet-tdt-0.6b-v3 by NVIDIA, converted to MLX by mlx-community.*

## Models

| Model | Used for | Licence |
|---|---|---|
| [NVIDIA Parakeet TDT 0.6B v3](https://huggingface.co/nvidia/parakeet-tdt-0.6b-v3) ([MLX](https://huggingface.co/mlx-community/parakeet-tdt-0.6b-v3)) | Hearing | CC-BY-4.0 |
| [Silero VAD](https://github.com/snakers4/silero-vad) ([MLX](https://huggingface.co/mlx-community/silero-vad)) | Knowing when someone speaks | MIT |
| [WeSpeaker ResNet34-LM](https://huggingface.co/hbredin/wespeaker-voxceleb-resnet34-LM) | Knowing whose voice is his (ONNX, onnxruntime) | Apache-2.0 |
| [Kokoro 82M](https://huggingface.co/hexgrad/Kokoro-82M) ([MLX](https://huggingface.co/mlx-community/Kokoro-82M-bf16)) | Voice (default) | Apache-2.0 |
| [ZONOS3 Mini](https://huggingface.co/Zyphra/ZONOS3-Mini) ([MLX](https://huggingface.co/mlx-community/ZONOS3-Mini)) | Voice (optional) | Apache-2.0 |
| [Qwen4 35B A3B](https://huggingface.co/Qwen/Qwen4-35B-A3B) ([MLX](https://huggingface.co/mlx-community/Qwen4-35B-A3B-oQ4e-mtp)) | Thinking. Any model behind an OpenAI-compatible server works | Apache-2.0 |

## Included in this repository (`ui/lib`)

| Library | Licence |
|---|---|
| Chart.js 4.6.3 | MIT, `ui/lib/LICENSE.chart.txt` |
| Mermaid 11.17.2, with the libraries bundled in its release | MIT, `ui/lib/LICENSE.mermaid.txt`. Contains DOMPurify 3.4.12, (c) Cure53, Apache-2.0 or MPL-2.0; other notices are inside the file |
| three.js 0.159.0 | MIT, `ui/lib/LICENSE.three.txt` |

## Programs it can talk to (not included)

| Program | Needed | Licence |
|---|---|---|
| [oMLX](https://github.com/jundot/omlx) or another OpenAI-compatible server | Yes | Apache-2.0 |
| Google Chrome | For drawings | Proprietary, free of charge |
| Hermes Agent, SearXNG, Hindsight | Optional | See each project |

News headlines come from the RSS feeds you choose; BBC News is the default. The terms of the publisher apply.

## Python packages (from `requirements.lock`)
