---
name: sage-job-application
description: Find and verify a suitable job, tailor a resume with local Reactive Resume, and explain the actual application form. Use for resume-grounded job searches and preparing an application package.
---

# Job application package

Use the `sage-resume-job-analyst` worker when available. Follow the private
profile and confirmation workflow in [resume-profile-schema.md](resume-profile-schema.md)
in this skill's directory.
Do not treat this skill, a profile, or a remembered preference as authorization
to submit an application or send personal data to an external site.

1. Establish the current resume and confirmed search scope. Keep candidate
   information out of search queries. Do not save an unconfirmed profile or
   infer work authorization, salary, notice period, or other unknown facts.
2. Search public job listings and employer career pages. Select one suitable
   role and verify its current source, exact requirements, location, work mode,
   date, and sponsorship or relocation terms. Separate requirements from
   preferences and documented matches from gaps and unknowns. Do not claim a
   role is open, eligible, or exhaustive without evidence.
3. Use only a self-hosted Reactive Resume MCP endpoint on loopback. Confirm
   that the server and account are available; never switch to a hosted server,
   external AI provider, or another generator silently. If unavailable, report
   the blocker and ask before using a locally available fallback.
4. Import or duplicate the user's resume without changing the original.
   Tailor the copy using supported facts only. Match applicable job-description
   terms and spelling, including capitalization, without adding unsupported
   experience or keyword stuffing. Use fonts present in the local mirror and
   report unsupported template or language fonts. Explicitly report missing
   requirements.
5. Export a PDF to the user's chosen Desktop directory with a neutral filename
   and neutral document metadata. Avoid overwriting existing files. Inspect
   the text extracted from the actual PDF, page count, reading order, visible
   layout, and supported keywords. Fix issues when possible and report any
   unverified checks. Never promise an ATS score or hiring outcome.
6. Inspect the actual application form, including optional and conditional
   fields when visible. Use public pages or pages the user explicitly shares.
   Do not sign in for the user, bypass restrictions, upload files, enter
   personal information, submit forms, or contact employers. Stop before any
   action that could submit an application. If a form cannot be inspected,
   explain exactly what is unknown rather than inventing fields.
7. Present the job link, fit and gaps, verified PDF path, and a concise
   field-by-field guide. Mark choices and personal details that only the user
   can confirm. For salary suggestions, distinguish the employer's stated
   range from independently sourced market estimates.

Do not store resumes or candidate details in the repository or recall. The
user-approved PDF on Desktop and the local Reactive Resume account are separate
from the optional private profile bundle. Desktop synchronization and chat
retention depend on the user's environment; do not promise complete privacy.
