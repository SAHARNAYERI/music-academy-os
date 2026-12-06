# Phase 7 files and extension points

- src/academy_os/assistant.py: registered read/write actions, dry-run preview,
  atomic apply, exact-effects/stale/replay checks and deterministic shortcuts.
- src/academy_os/transactions.py: one shared transaction across existing services.
- src/academy_os/bundled_ai.py: lazy owned CPU runtime, authenticated loopback,
  structured planner, compact lookups, name grounding and idle release.
- src/academy_os/local_ai.py: optional advanced Ollama adapter and planner contract.
- src/academy_os/assistant_ui.py: guided actions, responsive worker, review/apply.
- src/academy_os/scheduling.py: recurring lessons and available-slot suggestions.
- src/academy_os/data_tools.py: CSV validation/import and portable backup/restore.
- src/academy_os/data_ui.py: guided data tools and daily backup while app is open.
- src/academy_os/personalization.py: live preview in the real dashboard style.
- src/academy_os/phase7_locale.py: complete new EN/FR message catalog.
- src/academy_os/assets/app.ico: Windows executable icon.
- tests/test_phase7.py: meaningful transaction, model, data and GUI regression tests.
- tools/build_portable.py: checked-asset Windows packaging with dependency isolation.
- AI_BUNDLE.md, VALIDATION.md, THIRD_PARTY_NOTICES.md: model, testing and distribution details.

Modified modules include app/ui/style/models/storage/operations_ui/visuals/icons and
migration tests. SQLite schema is v7. Existing business services remain the source
of validation; adding an assistant action must use those services and their journal.
The model cannot execute arbitrary SQL or code.

Delivery:
- MusicAcademyOS-Phase7-Windows-x64.zip: complete end-user executable plus model/runtime.
- music-academy-os-phase7-source.zip: editable Python source, tests, docs and previews;
  excludes the large model and compiled dependencies.
- music_academy_os-0.7.0-py3-none-any.whl: developer Python wheel, excludes AI binaries/model.
