---
title: Match the installed worker startup when checking native imports under containment
scope: local
proposed_surface: test
source: kickoff
slug: ultra-kraken
status: candidate
filed: '2026-12-18'
occurrences:
- date: '2026-12-18'
  ref: Networkless Linux arm64 qualification before the 1.0.0 tag, installed wheel
    at 543b755
---

A check for NumPy loading after resource limits and syscall filtering failed before the worker started. The check imported the whole package in its fresh child. That imported the spreadsheet reader, which can eagerly load NumPy when installed. The actual presentation worker starts as its own file.

Resolve the installed worker path in the parent and load only that file in the fresh probe child. Keep the assertion that NumPy is initially absent, invoke the real entry point with its limits and filter, and check the ready frame and conversion. Exercise an ordinary command-line presentation job in the same environment to cover the uninstrumented path.