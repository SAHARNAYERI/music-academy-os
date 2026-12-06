# Third-party notices · Release 1.13.0

The portable edition dynamically includes unmodified Python 3.12.14, PySide6/Qt
6.11.2 and Shiboken, Babel 2.18.0, pycountry 26.2.16, tzdata 2026.5, cryptography
50.0.1 and cffi 2.1.1. Installed distribution metadata and available license texts
are retained in `licenses/`. Windows app-local MSVC redistributable DLLs originate
from the packaged Qt/Python runtime; LLVM OpenMP's notice is in `ai/runtime/`.

The bundled Qwen3.5-2B Q4_K_M model is Apache-2.0; its full license is
`ai/QWEN-LICENSE.txt`. The llama.cpp CPU runtime is MIT; its full license is
`ai/LLAMA-LICENSE.txt`. Pinned versions, checksums and source links are in AI_BUNDLE.md
and `ai/manifest.json`.

Qt/PySide6/Shiboken are used under their open-source LGPL/GPL alternatives. The
LGPL-3.0, GPL-3.0 and Qt exception texts are included. Qt libraries remain separate
DLLs in `_internal` and may be replaced with compatible rebuilt libraries. No
restriction is imposed on reverse engineering for debugging modifications to
these libraries. The app does not modify Qt or PySide6.

Corresponding upstream sources and build instructions:

- [Qt 6.11.2 sources](https://download.qt.io/archive/qt/6.11/6.11.2/submodules/)
- [Qt for Python 6.11.2](https://code.qt.io/cgit/pyside/pyside-setup.git/tree/?h=v6.11.2)
- [Qt for Python third-party notices](https://doc.qt.io/qtforpython-6/licenses.html)
- [llama.cpp b11418 source](https://github.com/ggml-org/llama.cpp/tree/b11418)
- [Qwen model repository](https://huggingface.co/Qwen/Qwen3.5-2B-GGUF)

The Windows installer uses NSIS 3.11; its COPYING file is included under
licenses/NSIS-COPYING.txt. The app is an unsigned presentation release. The
publisher's commercial terms and payment provider were not supplied. Offline
licensing and the separate private publisher desk are described in LICENSING.md.

Openpyxl 3.1.5 and et_xmlfile 2.0.0 are included for XLSX import under their MIT
licences, with distribution licence texts retained in licenses/.

The text-only Qwen3.5-2B GGUF quantization is distributed by Unsloth under the upstream Apache-2.0 license. Its exact revision and SHA-256 are in AI_BUNDLE.md. No vision projection file or image inference is included.
