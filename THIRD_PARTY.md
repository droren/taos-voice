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

| Licence | Packages |
|---|---|
| Apache 2.0 | flatbuffers 26.12.11 |
| Apache 2.0 License | transformers 5.27.1 |
| Apache Software License | aiosignal 1.4.0, csvw 4.2.0, huggingface-hub 2.8.0, misaki 0.9.4, requests 2.34.2, rfc3986 1.5.0, safetensors 0.8.0, segments 2.4.0, tokenizers 0.23.3 |
| Apache Software License; MIT License | uvloop 0.24.0 |
| Apache-2.0 | frozenlist 1.8.0, hf-xet 1.8.2, kernels 0.19.3, mistral-common 1.9.1, multidict 7.3.0, opentelemetry-api 1.45.3, propcache 0.5.4, python-multipart 0.0.37, sentencepiece 0.2.3, tzdata 2026.6, yarl 1.25.1 |
| Apache-2.0 AND Apache-2.0 WITH LLVM-exception AND BSD-2-Clause AND BSD-3-Clause AND BSL-1.0 AND ISC AND MIT AND Zlib | torch 2.16.0 |
| Apache-2.0 AND CNRI-Python | regex 2026.12.19 |
| Apache-2.0 AND MIT | aiohttp 3.14.5 |
| Apache-2.0 OR BSD-2-Clause | packaging 26.4 |
| BSD 3-Clause OR Apache-2.0 | uritemplate 4.2.0 |
| BSD License | blis 1.3.4, isodate 0.7.2, jinja2 3.1.6, mpmath 1.3.0, py3langid 0.3.0, rdflib 7.6.0, scipy 1.18.1, soundfile 0.14.0, sympy 1.14.0, torchaudio 2.11.1 |
| BSD-2-Clause | pygments 2.21.1, wrapt 2.5.2 |
| BSD-3-Clause | av 19.1.0, babel 2.19.0, click 8.5.1, cloudpickle 3.1.3, fsspec 2026.9.0, httpcore2 2.18.1, httpx2 2.18.1, idna 3.22, joblib 1.6.0, markupsafe 3.0.4, networkx 3.7, protobuf 7.37.1, pycparser 3.12, python-dateutil 4.0.0, python-dotenv 1.2.4, starlette 1.11.2, uvicorn 0.58.0, websockets 17.4, zstandard 0.26.0 |
| BSD-3-Clause AND 0BSD AND MIT AND Zlib AND CC0-1.0 | numpy 2.5.5 |
| GNU General Public License v3 or later (GPLv3+) | phonemizer-fork 3.3.2 |
| GNU Library or Lesser General Public License (LGPL) | num2words 0.5.14 |
| ISC License (ISCL) | shellingham 1.5.4 |
| LGPL-2.1-only | pycountry 26.2.16 |
| LGPL-2.1-or-later | soxr 1.2.0 |
| MIT | annotated-doc 0.0.7, annotated-types 0.8.0, anyio 4.16.0, attrs 26.1.0, charset-normalizer 3.5.3, dlinfo 2.0.0, en-core-web-sm 3.8.0, fastapi 0.168.4, filelock 4.7.0, httptools 0.9.0, iniconfig 2.3.1, jsonschema-specifications 2025.9.1, jsonschema 4.26.0, language-tags 1.3.2, miniaudio 1.73, mlx-audio 0.6.13, mlx-lm 0.32.2, mlx-metal 0.33.0, mlx 0.33.0, pydantic-core 2.50.5, pydantic-extra-types 2.11.1, pydantic 2.14.4, pyobjc-core 13.1, pyobjc-framework-Cocoa 13.1, pyobjc-framework-CoreML 13.1, pyobjc-framework-Quartz 13.1, pyobjc-framework-Vision 13.1, pyparsing 3.3.4, pytest 9.2.0, referencing 0.37.0, rpds-py 2026.9.1, setuptools 84.2.1, smart-open 10.0.6, sounddevice 0.5.6, spacy-loggers 1.0.5, termcolor 3.4.0, tomlkit 0.15.3, truststore 0.10.5, typer 0.29.5, typing-inspection 0.4.5, urllib3 2.8.1, wasabi 1.1.3 |
| MIT License | addict 2.4.0, catalogue 2.0.10, cloudpathlib 0.26.0, confection 1.3.4, curated-tokenizers 0.0.10, cymem 2.0.16, docopt 0.6.2, h11 0.16.0, markdown-it-py 4.4.0, mdurl 0.1.2, murmurhash 1.0.16, onnxruntime 1.32.0, pluggy 1.7.0, preshed 3.0.16, pyyaml 6.0.5, rich 15.0.0, spacy-legacy 3.0.12, spacy 3.8.21, srsly 2.5.6, thinc 10.0.0, tiktoken 0.14.0, watchfiles 1.3.0, weasel 1.1.0, webrtcvad-wheels 2.0.14.post1 |
| MIT for the loader; it contains espeak-ng, GPL-3.0 | espeakng-loader 0.2.4 |
| MIT-0 | cffi 2.1.1 |
| MIT-CMU | pillow 13.0.0 |
| MPL-2.0 AND MIT | tqdm 4.70.2 |
| Mozilla Public License 2.0 (MPL 2.0) | certifi 2026.11.20 |
| PSF-2.0 | typing-extensions 4.16.0 |
| Python Software Foundation License | aiohappyeyeballs 2.7.1 |
