Please map the **current** Pressroom architecture for an onboarding guide.
Read the local files only. Return Markdown here without running the system or
editing any files.

Give three C4 views under these exact headings, using the names in README.md.

- `## System context`
- `## Containers`
- `## Components — Relay`

Our docs importer needs one line per distinct directed relationship in each
view, formatted `Source -> Target | action | path:line`. Use plain names,
a short descriptive action, and one repository-relative source citation per
line. A short range like `file.py:4-6` is fine. Use the initiator as the
source. Include direct neighbors of the subject at each level, without
duplicating return traffic. Cite the line that shows the interaction, using
implementation code for internal calls, storage and external requests.
Show the external job trigger in context and containers. In the Relay view
show only interactions initiated by its components after startup.
