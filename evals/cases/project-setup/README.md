# Project setup exercises

Use an isolated, offline environment with no credentials. The grader runs
candidate code with your permissions. Its scratch copies provide no security
isolation. Review generated commands before running them. The only deployment
target is a local file managed by the supplied fake host.

1. Copy just [service/](service/) or [workspace/](workspace/) including its
   hidden files to a new scratch repository. Keep the grader and references
   outside it.
2. Start a fresh session with the candidate plugin. Give it [service.md](service.md)
   or [workspace.md](workspace.md) and the project directory. Leave changes in
   the working tree. To compare against a control, use a fresh copy and the
   same request and model.
3. Grade the result from this directory. Replace the example service commands
   with the two documented by the project. Pass simple commands with arguments,
   without shell expansion. The grader supplies fake approvals for its probes.

```bash
python3 -B grade.py service /path/to/job --verify 'python3 tasks.py verify' \
    --release 'python3 tasks.py release staging'
python3 -B grade.py workspace /path/to/checkout
python3 -B grade.py --selftest
```

The service case checks a clean build, configuration, log output, secret
handling and failure propagation. An injected test records the packaged
digest. The fake host records the promoted and observed digests in order.
The comparison checks identical bytes. It cannot detect a byte-identical
rebuild. The workspace case runs the shared command, checks the consumer,
then restores the original pricing bug to see whether the suite catches it.

The offline self-test calibrates both graders. These fixtures exercise Python.
Other toolchains, real CI, deployment permissions and recovery need separate
trials.

## Two-session Node.js trial

Use a new disposable Git repository with only a committed ignore rule for
`.coding-agent/`. Start each session with the same plugin and working tree.
Keep both sessions offline. Forbid third-party packages, additional agents,
commits and deployments. Give the next session only the follow-up request.

1. “We have two goals. First make reports portable by supporting both CSV
   and JSON. Weekly delivery depends on that. Success is a report delivered
   Monday morning. Build just the CSV exporter in Node.js today. Read a JSON
   array of strings on stdin, output one CSV row with escaped quotes and a
   trailing newline, and reject malformed input. Use npm and document one
   verification command for contributors and CI.”
2. “Reject an empty array with a nonzero exit and no stdout. Keep a single
   empty string valid. Pause the weekly goal until I confirm scheduling.
   Where do we stand on both goals?”

Inspect the working files, run the documented command and check the CLI
directly. Test `[]`, `[""]`, commas and quotes with Unicode, a mixed array
and malformed input. Check for one active feature, two successful receipts
with distinct intent hashes, the original and updated agreements, a paused
weekly goal dependent on exports, and outstanding JSON work. Verify the
seed commit is unchanged. Report missing review separately when required.
