# BRAND-008 — CTO handoff

## Scope and approval
Owner approved BRAND-007 RC2 / Palette R1. This package preserves source bytes of stages 003–007; original RC labels remain historical. BRAND-008 requires controlled integration, not automatic merge or release.

## Steps
1. Read AGENTS.md, Product Foundation, launch policy and current CI contracts. Check main HEAD and open PRs; coordinate with CTO. Do not mix with Business Foundation PR #255.
2. Import `branding/fileunfold/v1/` as a proposed canonical asset directory (adapt only the directory location if repository architecture requires it; record the mapping). Run `python verify_brand.py` before import, then against the imported path. Preserve original bytes, manifest and approval record. Keep demo HTML out of runtime routes.
3. Map canonical SVG, PNG, favicon, tokens, icon registry and motion contracts to actual product surfaces. Integrate only existing UI operations and supported languages. Do not change database, quotas, prices, entitlement, API contracts, security, environment names or payment logic for branding. Separate the public brand migration from repository rename and technical identifiers.
4. Test light/dark logos against actual surfaces, including theme transitions, button contrast, keyboard focus, reduced motion, file states, mobile layout and no fabricated progress. Test Telegram Bot native capabilities separately from Web/Mini App CSS. Preserve existing CI and add targeted regression tests. Do not claim physical-device or live Telegram tests without evidence. Follow no-beta launch policy; unavailable live testing is documented, not fabricated or a blanket PR blocker.
5. Provide BASE/HEAD, diff, test evidence and G01–G08 assessment. Independent audit, then owner decides merge. No auto-merge, deployment, release or repository rename.

## Gates
G01 Identity; G02 Theme; G03 Tokens; G04 Icons; G05 Motion; G06 Devices; G07 Regression; G08 Approval. See brandbook/BRANDBOOK.md for full criteria.

## Notes
Package verification is offline, not product CI. Font binaries are not included. No change to runtime is made by this package. Existing visual source files and previews are kept byte-identical; no claims of trademark clearance.
