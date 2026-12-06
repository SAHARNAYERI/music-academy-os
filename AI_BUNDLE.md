# Built-in offline Copilot — 1.13.0

The Windows installer contains Python/Qt, the model and the CPU runtime. Customers
do not install Ollama, Python, a GPU driver or a model. The app does not download
models or send academy data to a cloud planner.

## Pinned assets

- Text-only Qwen3.5-2B, Q4_K_M GGUF, 1,280,835,840 bytes.
- [Upstream model](https://huggingface.co/Qwen/Qwen3.5-2B).
- [Quantization artifact](https://huggingface.co/unsloth/Qwen3.5-2B-GGUF/tree/f6d5376be1edb4d416d56da11e5397a961aca8ae).
- SHA-256: `aaf42c8b7c3cab2bf3d69c355048d4a0ee9973d48f16c731c0520ee914699223`.
- [llama.cpp b11418 CPU runtime](https://github.com/ggml-org/llama.cpp/releases/tag/b11418).
- Runtime ZIP SHA-256: `19e10fed024c3c173e67141dcaf8fd595264d6e626d7b11f959a79df96a1fe03`.
- Apache-2.0 model and MIT runtime notices are bundled in `ai/`.

The app-local runtime is lazy, hidden, CPU-only, limited to four threads, one slot
and an 8192-token context. It uses a random loopback port, ephemeral API key,
offline mode and disabled Web UI. Thinking mode is disabled for bounded planner
responses. It exits after roughly two idle minutes or app shutdown. Cancel affects
only the owned bundled runtime. There is no telemetry or external model endpoint.

## Application adaptation

Relevant records are selected before context compaction. Profiles can be found
beyond the first hundred, using exact/partial names, accent normalization, known
contacts or student IDs. Ambiguous names require identification. Recent class IDs,
per-day opening periods, closures and relative dates are supplied as local data.
Bounded conversation context lasts for the current page session and New conversation
clears it. Relevant names, fee metadata and receipt references remain on this computer.

Curated task examples, tool instructions, typed dependencies and deterministic
literal checks adapt the planner to academy work. These are NOT weight fine-tuning;
no customer records were used for weight training. Structured output is validated,
dry-run in SQLite, reviewed by the manager and rechecked before an atomic commit.
Business-field changes still invalidate a plan; only known generated bookkeeping
timestamps are excluded from semantic effect comparison.

## Performance and boundaries

Direct database questions and built-in help skip model generation. Free-form
planning takes seconds, can misunderstand intent and requires review. Synthetic
model comparisons and installed-runtime checks are recorded in release-validation-v23.json;
they do not establish general accuracy or performance on every device. The larger
model can be slower than the previous model. No image inference, internet browsing,
bank connection, student web portal or automatic publisher licensing is added.

Windows x64 and a modern CPU are required for this runtime. 16 GB RAM is preferable;
8 GB operation is not verified on a clean device. Keep several GB free for the app,
installer, backups and data. No discrete GPU is required. Source-only installs use
direct commands unless the verified model/runtime assets are supplied separately.
