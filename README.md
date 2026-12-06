# Music Academy OS
coming soon

![Music Academy OS — Sahar Nayeri](music-academy-os-banner.png)

**A Windows-first, offline workspace for running an independent music academy.** Designed by Sahar Nayeri, Music Academy OS brings daily schedules, student records, payment review, academy operations and a bounded local operations copilot into one desktop application.

> A portfolio project and source release. It is not a hosted service or a student portal.

## What it helps an academy manager do

- Review the day’s class timeline, openings, closures and attendance-related workflow.
- Maintain student and teacher records, schedules, lesson outcomes and fee snapshots.
- Review reported receipts, confirm actual payments and track credits, debts and corrections with an audit history.
- Export operational reports and work with locally stored academy records.
- Ask the optional local copilot for bounded, database-backed summaries and reviewed multi-step actions.
- Choose English or French interface text and switch between included visual themes.

## Product decisions

The application is built around a local desktop workflow: academy records stay in the local database, and routine operations do not require a cloud account. The assistant is an optional local model, not a source of truth; financial writes use explicit review and permission checks. Time and reminders do not silently mark attendance or settle a balance.

## Source and setup

The repository contains the tracked Python application source, tests, build and installer scripts, user guides, validation notes, and third-party notices. Model/runtime payloads, signing keys, customer records and release installers are not included in this source archive.

Requirements: Windows x64, Python 3.12. To run the source:

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -r requirements.lock
python run_app.py --demo
```

See `START_HERE.txt`, `USER_GUIDE_FA.md`, `MANAGER_GUIDE_EN.md`, `CONDUCTOR_GUIDE_EN.md`, and `VALIDATION.md` for setup, operations and verified boundaries.

## Current scope and limitations

This is a local manager application; it does not provide a student web portal, multi-branch synchronization, or live bank verification. The local language model can make mistakes and may run slowly on modest hardware. The included installer is unsigned. Validation is documented for the development machine and isolated test databases; it does not establish compatibility with every Windows device or concurrent multi-branch use.

## Project

**Product:** Music Academy OS 1.13.0  
**Creator:** Sahar Nayeri  
**Repository:** [SAHARNAYERI/music-academy-os](https://github.com/SAHARNAYERI/music-academy-os)

See [LinkedIn launch copy](social/LINKEDIN-LAUNCH-POST.md) and [Upwork portfolio copy](social/UPWORK-PORTFOLIO.md).

