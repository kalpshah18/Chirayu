# Decisions log (finale)

Format: `YYYY-MM-DD HH:MM · task · decision · reason · effect on what we say`

- 2026-12-14 12:12 · Phase 0 · Use Python 3.13.4 (3.12.4 also installed; CI pins 3.11) · the plan asks for 3.11 or 3.12; 3.13 is what the working environment has and every dependency installs on it; CI keeps testing 3.11 · none
- 2026-12-14 12:12 · Phase 0 · `make` is GNU Make run as `mingw32-make` on the Windows dev laptop; the Makefile uses only `python -m …` and `npm` recipes so it runs from cmd, PowerShell or Git Bash · `make` is not on PATH on Windows; MinGW's GNU Make is · on Windows type `mingw32-make finale` (or alias it to `make`)
- 2026-12-14 12:12 · Phase 0 / prereq 5 · Proceed without `HF_TOKEN` · `HfApi().dataset_info("MachaParfait/ClusterWise")` reports `gated=False, private=False`, and anonymous listing and downloads work; the token's only other purpose in §6 is higher rate limits. Scripts read `HF_TOKEN` from `.env` when the team adds one · none
- 2026-12-14 12:12 · Phase 0 / prereq 1 · Proceed with 48 GB free disk (plan asks ≥ 50 GB) · A1 downloads 4 daily files (~6.7 GB) and keeps only the reduced extract; A2 caps at 15 GB · none
- 2026-12-14 12:12 · Phase 0 / prereq 4 · Branch `finale` created from `main`; plan saved as `docs/finale/PLAN.md`; checkpoints pushed to `origin/finale` · the team asked for GitHub checkpoints · none
- 2026-12-14 12:12 · A1 · Summit days 2020-08-09 … 2020-08-12 (folder 202008) · plan prefers 202008/202102 and ≥ 72 contiguous hours; 2020-08-17 is an almost-empty file (16 kB), so a window before it is used; 4 days give margin over 72 h · none
