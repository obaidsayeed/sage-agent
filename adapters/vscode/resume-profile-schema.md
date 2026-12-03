# Resume profile bundle

This guide defines the private, per-user OKF-style bundle used by the VS Code
resume and job analyst. OKF is a portable Markdown format with YAML
frontmatter; it is a storage format, not a resume parser, identity system, or
permission mechanism.

## Storage and privacy

Use this default directory in the current operating-system user's home
directory, independent of the open workspace:

```text
~/.sage/resume-job-analyst/
```

The user may choose another local directory. Do not key profiles by name,
email, workspace, or a shared account. Never create the bundle inside a
repository, shared cloud folder, or recall database. On POSIX systems, keep the
directory owner-only (`0700`) and files owner-only (`0600`). On other systems,
use and verify equivalent user-only access controls where available. If the
host cannot access or verify the location, say so; do not claim the bundle is
private or saved.

Do not retain the source PDF/DOCX, email, phone number, street address, date of
birth, photo, or other application-only personal details. Do not save an
unconfirmed draft. Chat retention and indexing are controlled by the host, so
the worker must not promise that the conversation itself is private or
unretained.

## Bundle layout

```text
resume-job-analyst/
├── candidate/
│   ├── profile.md
│   ├── skills.md
│   ├── education.md
│   └── experience/
│       └── <organization>-<role>.md
└── search-preferences.md
```

Use stable, lowercase, hyphenated filenames for experience entries. Keep one
file per distinct role. The profile and experience documents contain
resume-derived facts; `search-preferences.md` contains only preferences the
user explicitly confirmed. Unknown values stay unknown and are never silently
filled from a guess.

Every document starts with YAML frontmatter:

```yaml
---
type: "candidate-profile"
title: "Candidate profile"
schema_version: 1
updated_at: "YYYY-MM-DD"
status: "confirmed"
---
```

Use the corresponding type and title for each file, for example
`candidate-skills`, `candidate-education`, `candidate-experience`, and
`job-search-preferences`. Keep frontmatter valid YAML and the body readable
Markdown. Do not put contact details or the original resume path in metadata.

## Document contents

### `candidate/profile.md`

Include:

- Name only, when present in the resume.
- A concise professional summary.
- Confirmed experience range and relevant role chronology.
- Target role families as **inferred**, unless separately confirmed by the
  user.
- Relevant industries, domain experience, and credentials.
- A short list of open questions or unknowns that could change job matching.

Do not convert an inference into a resume fact. For calculated tenure, explain
the calculation and its source dates; do not round up or imply more experience
than the dates support.

### `candidate/experience/<organization>-<role>.md`

Record employer, title, location if relevant, dates, and concise
resume-supported accomplishments. For each meaningful claim, record its
evidence location (for example, `resume, page 2, Experience`) and classify it
as `explicit`, `derived`, or `inferred`. Do not preserve long verbatim resume
passages.

### `candidate/skills.md`

Group skills by category. For each skill, include evidence and classification.
Only include proficiency or years of use when the resume states them or they
can be calculated from dated evidence; otherwise leave proficiency unspecified.

### `candidate/education.md`

Record education and credentials relevant to matching. Include evidence and
classification. Omit irrelevant personal identifiers.

### `search-preferences.md`

Store only user-confirmed values for:

- Target titles and role families.
- Locations and acceptable commute/relocation scope.
- Work mode (remote, hybrid, onsite).
- Seniority and experience constraints.
- Job boards and employer-site scope.
- Search freshness window and exclusions.
- Work authorization or sponsorship constraints, only if volunteered or
  explicitly answered because the user chose to discuss them.

Keep this file separate from the resume-derived profile. Mark any unanswered
preference as `not specified`; ask before treating a preference inferred from
the resume as a search constraint.

## Fact provenance

For resume-derived facts, clearly distinguish:

- **explicit** — stated directly in the resume;
- **derived** — calculated from explicit evidence, with the calculation
  described;
- **inferred** — a reasonable interpretation, explicitly labeled as uncertain.

Attach evidence to claims, not just to the document as a whole. Use short
section/page references rather than copying sensitive or lengthy passages.
Never invent facts to complete a field.

## State machine

### A. No confirmed profile

1. Ask for the resume if it is not already available.
2. Parse it for this task without saving the original document.
3. Build a complete draft in the bundle schema and identify explicit,
   derived, inferred, and unknown details.
4. Show the full draft to the user and ask for corrections and confirmation.
5. Ask separately for search preferences; allow the user to skip any field.
6. Save the profile only after the user explicitly approves it. Save
   preferences only after their separate confirmation.
7. Verify the written files and access controls where the host allows it.
   Report exactly what was saved. If storage is unavailable, do not write to
   the workspace as a fallback.

### B. Confirmed profile exists

1. Ask whether the resume has changed since the profile was confirmed.
2. If unchanged, reuse the stored profile without parsing the resume again.
   Show the saved preferences and ask whether they still apply or need edits.
3. If changed, or if the user is unsure, ask for the current resume, parse it,
   and prepare a full proposed profile plus a diff against the confirmed one.
4. Ask for confirmation of the changed profile. Do not overwrite the existing
   confirmed files before approval. Preserve the old profile if the user
   declines.
5. Update search preferences only when the user approves the changes.

### C. Search and results

1. Search only after the user confirms the relevant profile assumptions and
   search scope. A user may request a one-time search without saving either.
2. Search accessible listings posted within the requested freshness window
   (default 30 days), from selected public boards and relevant employer career
   pages. Never claim exhaustive coverage.
3. Deduplicate by canonical posting URL or employer, role, and location.
4. Explain each fit tier using job requirements and specific profile evidence;
   separate required and preferred qualifications, gaps, and unknowns.
5. Keep roles that exceed experience by more than two years in `stretch` or
   `exclude`, never `strong` or `good`. Separate overseas opportunities with
   unresolved authorization, sponsorship, or relocation requirements as
   uncertain.
6. Report sources searched, date checked, listing links, access limitations,
   and any unverified posting status.

## Example frontmatter

This is a schema example, not a candidate record:

```yaml
---
type: "candidate-experience"
title: "Example organization - Example role"
schema_version: 1
updated_at: "YYYY-MM-DD"
status: "confirmed"
---
```
