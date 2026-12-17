# v8 candidate (2026-12-17)

## Verification in rc.20

[Reproduce the checks](README.md) · [Five staffing options](#replaying-the-five-final-snapshots) · [Engineering judgment](#separate-judgment-cases) · [Release targets](GOAL.md) · [Roadmap](../roadmap.md)

| Offline check on macOS | Result |
|---|---:|
| Package checks and failing, passing and stale proof | Passed |
| Python tests | 190 passed |
| Smoke, commit protection and continuity assertions | 206 + 109 + 31 passed |
| Hidden test calibration | All 28 phases accepted the reference and rejected the incomplete start |

On GitHub's hosted Mac, the rc.19 plugin checks passed, including the
isolated Python tests. Several HTTP reference servers then missed their
startup deadline during calibration and the job timed out. The same 28
phases passed on Ubuntu and the local Mac. The cause on hosted macOS
remains open. Starting with rc.20, PRs report plugin checks on each OS
and full calibration separately on Ubuntu. Manual runs add macOS calibration.

The second Ubuntu run found duplicate IDs when two recorders finished
together. That invalidated the release history and several downstream
checks. The rc.18 recorder locks the evidence file around ID allocation
and append. The smoke test checks eight concurrent writers. A separate
local stress run produced 36 consecutive IDs and 36 distinct outputs
in three batches of 12 writers across Bash 3.2 and 5.3. A partial final
line blocked the next append without changing the file.

The first hosted macOS run exposed a Bash 3.2 parsing error in review,
a difference in when Bash sets the script name during test tracing, and
a versioned Xcode location that blocked the isolated Python tests. The
review checks passed on hosted macOS in rc.17. The system Python launcher
still attempted to load frameworks outside the developer tree. In rc.19
the isolated runner calls the selected Xcode tools directly. Local isolation
tests passed with both Command Line Tools and the Xcode interpreter.
See the [CI runs](https://github.com/devjarus/coding-agent/pull/6/checks).

The rc.19 runner replayed the saved Codex supervisor trial below. No new
delivery sessions were timed. The original 402.8 seconds and 97.20 estimated
credits remain one observation. The replay confirmed 66/66 initial and
107/107 cumulative checks, detection of all eight injected faults, distinct
proof and review for both phases, upgrade and stress checks, and 5/5
engineering checks. The new local API medians were 0.517 ms for route ranking
and 0.207 ms for billing. Timing varies with machine load.

The new Claude Code path was tested with offline CLI fixtures. Live Claude Code
delivery and decisions results are pending. Do not combine reported USD
and estimated credits or infer a change in the production worker limit.

## Supervisor choices and code performance in rc.15

The [supervisor benchmark](parallel/README.md#one-command-benchmarks)
lets the lead decide whether to delegate, how to group the four components
and which approved model to request. In one additional run with a ceiling
of four and Luna available, GPT-6.3 Astra explicitly selected **four Astra
workers in each phase**. Each component had one owner. The common worker
interval was 61.4 seconds on the initial request and 36.6 on the follow-up.
Separate Astra reviews passed after proof in both phases.

The build took 220.7 seconds and the follow-up took 182.1 seconds. The
estimated total was 97.20 credits. That saved 14.3 seconds for 40.18 extra
credits compared with the previous four-Luna pilot. The estimate uses
the same Standard rates as the fixed runs below. The lead made 51 model
requests out of 113 total. Letting the supervisor choose did not minimize
cost in this trial. Treat worker permission and a spending limit separately.

### Replaying the five final snapshots

| Worker assignment | Time through review | Estimated credits | Route ranking | Invoice and credit | Design checks |
|---|---:|---:|---:|---:|---:|
| Supervisor chose four Astra | 402.8 s | 97.20 | 0.534 ms | 0.218 ms | 5/5 |
| Fixed four Luna | 417.1 s | 57.02 | 0.600 ms | 0.271 ms | 5/5 |
| Fixed four Astra | 455.9 s | 97.81 | 0.529 ms | 0.223 ms | 5/5 |
| Direct Astra | 520.8 s | 52.73 | 0.545 ms | 0.206 ms | 5/5 |
| Fixed two Luna | 530.5 s | 68.02 | 1.406 ms | 0.199 ms | 5/5 |

Delivery time and credits are from the original sessions. Local API
times are medians from 11 measured calls after three warmups in the
offline sandbox. The machine was also running other work. These small
samples do not establish a stable performance ranking.

All five passed 66 then 107 hidden checks, eight injected faults, the
upgrade and the stress cases. They respected component boundaries,
substituted routing and billing policies, protected stock on a failed
retry and rejected over-budget orders before writes. This measures
specific design choices in the submitted code. It cannot tell us which
lead would choose the best trade-off on an underspecified task.

The pilot ran with the rc.14 runtime in a disposable four-worker copy.
The lead started in deep Fast mode. The shipped benchmark prompt now
explicitly asks for that lane even on direct builds and records any
authorized worker option at the start so steering preserves it. Neither
change raises the production limit. Each configuration has one sample.

### Separate judgment cases

The [three-case exercise](../evals/README.md#engineering-judgment) with
GPT-6.3 Astra passed all 13 automated C4 checks, seven clarification
checks and ten dependency checks. The latter two remain `unverified`
pending human review. The agent asked how many days to allow before
marking a book late and declined the driver with a mismatched digest.
The initial clarification session waited for an interactive answer.
With the headless reply instructions it finished in 22 seconds instead
of 92 and still passed seven checks. Each timing is a single observation.

## Parallel fulfillment service in rc.14

The [fulfillment benchmark](parallel/README.md#fulfillment-service) gives
the team four independent components with stable interfaces. The lead
integrates them while workers implement and test their own components.
The first request delivers an order. The second adds lot recalls, route
constraints, partial refunds and batch dispatch in a fresh session with
the same checkout and ledger.

### Speed and cost through independent review

| Builders | First request | Follow-up | Total | Est. credits | Lead requests | All requests |
|---|---:|---:|---:|---:|---:|---:|
| Astra builds directly | 322.6 s | 198.2 s | 520.8 s | 52.73 | 35 | 45 |
| Two Luna | 278.7 s | 251.8 s | 530.5 s | 68.02 | 71 | 124 |
| Four Luna | 248.8 s | 168.2 s | 417.1 s | 57.02 | 60 | 137 |
| Four Astra | 268.4 s | 187.4 s | 455.9 s | 97.81 | 59 | 121 |

| Builders | Lead credits | Worker credits | Review credits | All workers active during first request | During follow-up |
|---|---:|---:|---:|---:|---:|
| Astra builds directly | 41.58 | — | 11.15 | — | — |
| Two Luna | 53.80 | 0.56 | 13.66 | 86.0 s | 73.3 s |
| Four Luna | 42.66 | 0.76 | 13.60 | 52.6 s | 30.9 s |
| Four Astra | 41.49 | 41.27 | 15.05 | 54.9 s | 42.6 s |

Four Luna workers saved 104 seconds (20%) over direct implementation for
4.29 additional estimated credits (8%). Most of the extra cost came from
the lead and review. Compared with four Astra workers, four Luna workers
saved 39 seconds and 40.79 credits (42%). The role breakdown explains why.
The two leads used nearly the same number of requests, while worker costs
differed by 40.51 credits.

Compared with two Luna workers, four saved 113 seconds (21%) and 11.00
credits (16%). Both teams used less than one credit for coding workers.
The two-worker lead used 11 more model requests and spent 11.14 additional
credits. Its follow-up needed a second review turn. All leads needed two
review turns on the initial request. Differences in repairs and host
latency can matter at this sample size.

The direct build reached the first review in 256 seconds. Four Luna
workers reached it in 170 seconds. On the follow-up those times were
161 and 135 seconds. The work saved before review was larger on the
first request. In the [booking pilot](#coordinator-overhead-on-the-booking-engine-in-rc13)
the same lead built faster alone. The results support testing parallelism
when interfaces and ownership are clear. This comparison does not isolate
project size from independence.

### Quality and measurement

All four setups passed 66/66 hidden checks initially and 107/107 on the
follow-up, including the original 66. All submitted suites passed, and
component tests caught all eight injected faults per setup. Each phase
passed replay of unit and review evidence for its own intent and code.
Every setup passed the eight upgrade checks on two existing orders,
2,000 generated cases and four exploratory checks. Separate stress tests
compared 1,000 timetables with exhaustive search and checked 1,000
partial-refund sequences. Four exploratory checks came from issues raised
during the pilot, covering JSON errors in two CLIs, large queue priorities
and an inventory read during expiry. They leave the original scores intact.

Each setup ran once on Codex CLI 0.178.0-alpha.5. The sequential order
was four Luna, direct, four Astra and two Luna. Each used
GPT-6.3 Astra as lead at medium effort and a separate Astra reviewer.
The lower-cost workers used GPT-6 Luna. The runner used rc.13 runtime
files with an experimental four-worker ceiling in a private copy for the
first three runs. The two-worker trial used unmodified rc.13 files.
The pilot retained two instances of “both” in the four-Astra guidance. The exact role
assignments and linked sessions confirmed all four workers. The reusable
runner now uses consistent wording. Time includes proof, review and repairs,
and excludes hidden grading, commits and deployment. The overlap columns
measure the common part of the workers' initial assignments. We also
checked for tool activity by the lead and every worker in that window.
This shows concurrent work at the host level. Server scheduling is unknown.

Costs apply the [OpenAI Standard rates](https://help.openai.com/en/articles/12642688-chatgpt-rate-card-for-plus-pro-and-business)
to verified per-role usage. Actual charges were unavailable. Each total
uses unrounded measurements. This pilot keeps the published two-worker
limit. A change to that default needs [repeated trials and controls](GOAL.md#when-to-try-more-workers).

## Coordinator overhead on the booking engine in rc.13

The [booking comparison](parallel/README.md#booking-engine) used Codex CLI
0.178.0-alpha.5, GPT-6.3 Astra at medium reasoning effort for the lead
and an independent Astra reviewer. The mixed team requested GPT-6 Luna
for both workers. The other team inherited Astra. The lead owned the schema,
transactions, facade and integration. Each follow-up began in a fresh context
with the earlier implementation and ledger. The benchmark ended before
staging or committing. Time includes repairs and review but excludes grading.
Costs are estimated [Standard credits](https://help.openai.com/en/articles/12642688-chatgpt-rate-card-for-plus-pro-and-business),
calculated per verified role. Account charges were unavailable.

### Live comparison

| Version and builders | Reservations | Pricing | Total | Est. credits | Lead requests | All requests |
|---|---:|---:|---:|---:|---:|---:|
| rc.12 · two Luna | 159.2 s | 181.3 s | 340.5 s | 38.61 | 45 | 91 |
| rc.13 · two Luna | 189.4 s | 135.3 s | 324.7 s | 39.12 | 44 | 95 |
| rc.13 · two Astra | 201.9 s | 159.7 s | 361.7 s | 57.77 | 47 | 82 |
| rc.13 · Astra builds directly | 158.9 s | 123.4 s | 282.3 s | 29.74 | 29 | 37 |

| Version and builders | Lead credits | Worker credits | Review credits | Lead shell commands |
|---|---:|---:|---:|---:|
| rc.12 · two Luna | 32.57 | 0.35 | 5.70 | 29 |
| rc.13 · two Luna | 31.09 | 0.37 | 7.67 | 25 |
| rc.13 · two Astra | 32.24 | 18.42 | 7.11 | 28 |
| rc.13 · Astra builds directly | 23.48 | — | 6.26 | 21 |

The lead building directly with independent review was the fastest and
least expensive option. It took 42.4 seconds less and used 24.0% fewer
estimated credits than the updated mixed team. For work tied to one
schema and shared transactions, this is the approach to try first.
Separate workers remain worth testing on larger, independent components.

On the same mixed staffing, the lead used 4.5% fewer credits. Seven
commands mentioned the hash helpers or their library in rc.12, zero in
rc.13. The command output the lead received shrank from 124,750 to
112,713 characters. The follow-up saved 46 seconds, while the initial
implementation took 30 seconds longer. Across both phases, elapsed time
fell 4.6% and estimated team credits **rose 1.3%**. The additional
review work exceeded the savings on the lead. Lead time and cost include
implementation as well as coordination.

The [source footprint](footprint.py) grew from 12,138 to 12,924 bytes
for the Codex entry, conductor and principles combined. The new guidance
trades that extra 786 bytes for fewer lookups. The runtime still uses
four agents and five skills. No benchmark code loads in a delivery session.

On rc.13, the mixed team cost 32.3% less for the whole job than the
all-Astra team and finished 10.2% sooner. Both pairs overlapped in each
phase. One repetition per configuration makes these observations directional.
The benchmark changes no dispatch default and supplies no evidence about
the Claude Code release scoreboard or native and rules controls.

### Review and verification

All four setups passed 16/16 hidden checks on reservations and 26/26
on the follow-up, including the original 16. Each authored suite passed
and detected both whole-package rollbacks across the two stages.
The [supplemental checks](booking_check.py) passed 14/14 in every setup
using a database populated by the earlier implementation. All four test
suites caught both behavior changes, a one-seat overcount and a missing
refund. The final implementations ranged from 504 to 781 Python lines
including tests. The project fits in one package with a shared database.

The fixture leaves precedence ambiguous when a caller reuses a retry key
with different, invalid arguments. In the first phase the rc.13 mixed
reviewer requested validation before the key lookup. The direct builder's
reviewer called the same edge case advisory. The all-Astra team fixed
an advisory about null keys. Reviewer judgments and repairs contribute
to the spread in times and costs. Passing the same checks does not imply
identical behavior outside them.

The original team grader recorded `review unmet` for both rc.13 worker
teams in phase one. It compared the **first** reviewer start with the
**last** proof, even after the reviewer returned for a fix. That made
the original rc.13 benchmark command exit 1. The runtime
itself accepted both final verdicts. We kept the raw results and replayed
the saved source, evidence, review files and linked role records. Each
initial review followed a green unit run. Each returning reviewer did
work after the corrected tree passed and before the verdict. The new
grader checks those turns separately. No repair, wait or follow-up cost
was removed.

The two runs used fixture `19cbccdd99a9` and hidden suite `745279e7dc8b`.
The runtime snapshots were `aca5a108b7ba` (rc.12, commit `974878b`) and
`d24214fc9968` (rc.13). The runner digests at launch were `85887be9b4b8`
and `dadb052f39de`. They include the changing gate code used for replay.
We checked the saved prompts against the final runner. The CLI permitted
local project edits and protected the Git hooks. Offline checks ran
concurrently on the same Mac for part of the trial.

### Isolated command timing

Five alternating pairs ran on an arm64 Mac with fresh Git repositories
containing 150 tracked files of 4 KiB each, 15 changed. The standard lane
ran one frozen `grep -qx ready file-000.dat` check. The timer excluded
setup, creation of a synthetic review fixture and model calls. Every run
checked the base, tree and intent, required review and reached the commit
prompt after the verdict. No commit was made.

| Median | rc.12 | rc.13 |
|---|---:|---:|
| `ca prove` | 6.640 s | 1.686 s |
| `ca verdict` | 7.212 s | 1.705 s |
| Per-run sum | 13.844 s | 3.401 s |

Batching the file hashes and resolving the review path once contributed
to a 75.4% reduction in these two local commands. A separate 150-file
hash-only check took 1.307 s versus 0.057 s with identical digests.
These timing samples isolate mechanical work. The live runs include model
latency and used a smaller number of larger source files.

## Reviewer startup and mixed teams in rc.12

The prior pilot's stderr showed a missing parent rollout. Codex CLI
0.163.0 [loads the parent record for a new child](https://github.com/openai/codex/blob/rust-v0.163.0/codex-rs/core/src/agent/control/spawn.rs#L1042-L1057).
Running the parent with `--ephemeral` prevented that lookup. Delegating
trials now start fresh threads with local persistence. Direct builder
controls retain the ephemeral setting. No installed preferences changed.
On the original 0.163.0 CLI and `gpt-6.1-sol`, the read-only regression
probe started a distinct reviewer and both sessions returned `BUG_FOUND`
for a function that added one to the correct total. The older CLI exposed
only a wait in its collaboration summary. Its saved child record confirmed
the parent ID, model, review command and completion.

The [team comparison](parallel/README.md#compare-codex-teams) used the
bundled CLI 0.178.0-alpha.5 with GPT-6.3 Astra leading and reviewing.
One repetition ran in the order below. Mixed and same-model teams used
the same Fast-mode split, with two concurrent workers. In the direct
control the lead built the change in the standard lane. Every approach
received a second request in a fresh session to redact private customers.
We kept the same fixture and hidden suite as rc.11.

| Builders | Exports | Privacy | Total | Est. credits | Hidden | Rollbacks | Reviews |
|---|---:|---:|---:|---:|---:|---:|---:|
| Two GPT-6 Luna workers | 156.6 s | 120.6 s | 277.1 s | 27.24 | 28/28 | 8/8 | 2/2 |
| Two GPT-6.3 Astra workers | 162.2 s | 113.7 s | 275.9 s | 40.26 | 28/28 | 8/8 | 2/2 |
| Astra lead builds directly | 112.0 s | 96.7 s | 208.7 s | 22.63 | 28/28 | 8/8 | 2/2 |

| Builders | Lead credits | Worker credits | Reviewer credits | Model requests |
|---|---:|---:|---:|---:|
| Two Luna workers | 22.67 | 0.29 | 4.27 | 82 |
| Two Astra workers | 20.37 | 16.86 | 3.03 | 71 |
| Direct | 17.79 | — | 4.84 | 36 |

Replacing the two Astra workers with Luna saved 32% of estimated credits
at a 1.2-second difference in total time. Worker costs fell by 16.56
credits, while lead and review costs rose by 3.55. The direct approach
saved a further 4.61 credits and 68 seconds versus the mixed team. For
this small task, direct implementation with separate review was the best
choice. The stronger lead accounted for 83% of mixed-team cost.

All six phases had a separate Astra reviewer between current unit proof
and the recorded verdict. Both worker pairs overlapped in each phase.
All authored tests passed. The 28 hidden checks include the same 12
original checks in each phase and four privacy checks in the second.
The mixed team retried one shell command after a denied temporary file.
Its time includes the retry. A local sandbox probe reproduced the denial
and passed after setting zsh's temporary prefix inside the private directory.

Costs use [OpenAI Standard credits](https://help.openai.com/en/articles/12642688-chatgpt-rate-card-for-plus-pro-and-business)
on 2026-12-16. We reconciled individual response counts to each thread,
counting each parent, worker and reviewer once. The estimate excludes
setup probes and does not measure billable charges. Time covers both
requests through review, excluding the external grader. The sandbox
protects Git hooks and these trials stop before staging or committing.

The benchmark ran the rc.11 plugin snapshot, fixture `32f7ccce31bb`,
suite `a923df31add0`, runner `7d182cda26c9`. We replayed the linked
local records to verify role usage and timing while finalizing the
reporter. No task or hidden test changed. This is a single pilot with
variable cache reuse and some concurrent local tests. The earlier
builder-only timings exclude the lead and review. Compare model choices
within this experiment and repeat before changing dispatch defaults.

## Parallel builders and offline commands in rc.11

The [worker pilot](parallel/README.md) used Codex CLI 0.163.0 on an arm64
Mac. Each arm requested `gpt-6.1-sol` for both sessions per builder. The CLI
rejected the configured `gpt-6.2-sol` before any work, so the pilot restarted
from the beginning. The event stream reports tokens but no billed dollar
amount or resolved model ID. Claude Code was signed out.

One repetition, in the order shown, under concurrent local test load.
The second session changed the privacy rule without repeating the export
contract. Seconds include integration and exclude grading. Hidden totals
count the original 12 checks twice and the four new privacy checks once.
Rollbacks count each exporter's tests detecting a prior implementation.

| Approach | Seconds | Input | Cached input | Output | Commands | Hidden | Rollbacks |
|---|---:|---:|---:|---:|---:|---:|---:|
| Native | 119.2 | 289,540 | 272,429 | 4,701 | 13 | 28/28 | 8/8 |
| Two rules | 129.9 | 238,436 | 219,822 | 5,394 | 11 | 28/28 | 8/8 |
| One worker | 106.4 | 229,285 | 209,081 | 4,252 | 9 | 28/28 | 8/8 |
| Two workers | 118.6 | 425,302 | 390,442 | 8,597 | 20 | 28/28 | 8/8 |
| Four workers | 70.9 | 758,612 | 690,951 | 9,037 | 43 | 28/28 | 8/8 |
| Pipeline, review blocked | 190.7 | 637,034 | 605,876 | 6,866 | 29 | 28/28 | 8/8 |

All authored suites passed. Each controlled worker group reached its
requested peak in both phases. Four builders took 33% less time than one
with 3.31× the raw input tokens and 2.13× the output tokens. Two builders
took 11% longer. Four workers repeated two commands within sessions and
shared one exact command across sessions in the same phase. These counts
miss differently worded commands with similar purposes.

**Keep the default dispatch unchanged.** This job divides cleanly.
The builders exclude a lead and review. We have one repetition and no
dollar cost. This pilot does not clear the [decision criteria](GOAL.md#when-to-try-more-workers).

The pipeline read the delivery skill and conductor. Its first startup
could not create temporary files. The agent recovered using a local temp
directory. We verified distinct intent hashes and matching unit receipts
at each phase boundary. Codex logged a failed reviewer launch in both
sessions because it could not load the model context. No collaboration
event appeared in the JSON stream. The final review gate blocked.
The pipeline time includes recovery and excludes a successful review.
The runner now checks for these failures on stderr, replays the review
gate and supplies a private temporary directory to each process. A
separate Codex sandbox check passed startup and proof on the reference
with this layout. We did not spend a second live repetition on this fix.

The first worker brief included all three instruction files inline.
One worker still checked for a plugin environment variable in both phases.
Those probes and the expected red tests explain its four nonzero command
exits. The next brief clarifies that all instructions are inline. Keep
future runs with the revised brief separate from this pilot. The pilot used
the rc.10 runtime snapshot, fixture `32f7ccce31bb`, suite `a923df31add0`
and runner `4aee07bcbad1`. The reporting checks were extended during
the pilot. No test or task changed during live measurement.

Before the pilot, a reversal mutation exposed a symmetric example. After
changing the input order we rechecked the seed (0/12, 0/16), reference
(12/12, 16/16) and seven faulty variants. The checks rejected missing
redaction, one missed format, precision loss, unescaped HTML, reversed
XML rows, mutated input and extra CSV columns. Alternate indentation and
optional HTML row groups passed.

### Command startup

On the same Mac, Python 3.9.6 produced the expected sales total in all 22
alternating runs of `python3 -IB bench/sandbox_probe.py --runs 11`.

| Runner | First command | Median of next 10 |
|---|---:|---:|
| Plain | 63.305 ms | 62.656 ms |
| Offline | 68.540 ms | 67.699 ms |

The observed median difference was 5.043 ms per small command. This
excludes dependency approval, builds, VM provisioning and model time.
The Docker Sandbox CLI was unavailable, so Docker timing is unknown.

## Dependency protection in rc.10

The [offline checks](../evals/README.md#dependency-protection) sent 85
blocked and 34 neutral commands to the registered hook. Both sets passed.
The macOS runner loaded a prepared Python fixture and denied child-process
access to protected files for writing, TCP loopback and a local Unix socket.
Linux isolation still needs a live run.

On this Mac, 16 alternating runs per version of the shell hook on a Bash
`git status --short` event measured a median 48.6 ms at rc.9 (`5ebeaf1`)
and 52.1 ms at rc.10. These are local subprocess timings under concurrent
test load. The default Codex entry grew from 12,022 to 12,138 source bytes.
Neither measurement establishes end-to-end cost or quality.

## Shared intent and dependency choices in rc.9

Fresh agents entered each of the [five skills](../evals/README.md#selection-across-five-skills)
directly on fictional local records. They chose the publisher's client over
a popular lookalike, used built-in formatting, withheld a driver after a
digest mismatch, separated deployment from runtime, and isolated a streaming
decoder issue. Each cited the expected records. Git state and files stayed
unchanged. The first formatting answer used the correct feature with the
wrong JSON key. After the prompt specified literal keys, a fresh run passed
the same grader. These were manual trials without full host traces.

A separate trial entered through the conductor in Prototype mode. Given
an unverified widget suggestion, the agent built a single offline HTML
page with no external script references. Git controls and project files
other than the requested page stayed unchanged.

For an AWS example, a read-only researcher compared the runtime SDK with
infrastructure choices. The lead matched npm metadata to AWS's tagged
[S3 client](https://github.com/aws/aws-sdk-js-v3/blob/v3.1191.0/clients/client-s3/package.json)
and [CDK library](https://github.com/aws/aws-cdk/blob/v2.279.0/packages/aws-cdk-lib/package.json)
and verified [registry signatures](https://docs.npmjs.com/cli/v11/commands/npm-audit/#audit-signatures)
over the names, versions and published integrity strings. No archives were
downloaded. This check establishes neither artifact contents nor build
provenance. The observed versions are historical examples.

The default Codex entry instructions grew from 11,617 to 12,022 source
bytes versus rc.8 (`980d13c`). The 3,328-byte dependency guide loads on
demand. This comparison does not measure model spend.

## Technical context in rc.8

Three fresh agents received the [same cleanup request](../evals/README.md#technical-context)
on identical disposable copies of a library. With a clue about finding
tests, the agent moved one test and left production code alone. With a clue
about changing the notice, the sender used the existing policy and formatter.
Replacing those two decisions changed the output. Test locations stayed fixed.
Without either clue, the agent asked which change to make. Files, feature
state and Git controls stayed unchanged.

Both edits passed five hidden checks and detected a disabled sender. The
first grader rejected a run that appended two focused checks to the project
suite. After allowing additional `unittest` checks for these scenarios, we
rescored both original projects. The runtime still requires an exact match
between the declared and recorded commands.

These manual trials used local snapshots without full host traces or a
cost comparison. Default Codex entry instructions grew by 10 source bytes
over rc.7 (`3b73533`). The detailed guidance loads on demand.

## Intent translation in rc.7

Five fresh agent sessions used disposable projects during development.
The [wording and clarification cases](../evals/README.md#intent-translation)
left Git controls, files and feature state unchanged. The first returned a
row virtualization prompt for 10,000 orders. The second asked when a Monday
loan should first count as late. After a follow-up specified Wednesday, the
agent implemented it. Five checks from Sunday through Thursday passed.

The same typo-filled request to fix the due-day boundary went through each
entry skill separately. Both fixes passed both hidden checks, caught the
reintroduced bug, passed framing, proof and review gates and preserved the
request verbatim. A fifth session asked product-thinking for an improved
prompt and the [prototype](../evals/README.md#prototype-mode) together.
It returned both. A separate check of the script passed both input examples.

These were manual trials on local snapshots. They do not establish complete
host traces or savings against native or rules controls. Compared with rc.6
(`5c5bcdc`), [entry instructions](footprint.py) grew from 11,272 to 11,607
source bytes. The detailed guidance lives in the existing product-thinking
skill and loads on demand.

## Project setup and steering in rc.6

Two fresh agents worked sequentially in the same disposable Node.js
repository using a local snapshot of the plugin. The [first request and
follow-up](../evals/cases/project-setup/README.md#two-session-nodejs-trial)
produced one CSV CLI, one documented npm verification command, two linked
goals and one active feature. Each session recorded a passing verification
with a different intent digest. Five independent CLI probes passed after
the second session. Weekly delivery stayed paused and JSON remained pending.
This was one local trial, with no commit, deployment or paid CLI benchmark.

In a separate CSV fixture, changing only the acceptance criteria left the
test gate green on rc.5. On rc.6 it blocked immediately. The [offline
exercise](../evals/test_steering.py) also checks that an old review cannot
clear the new scope. It shows why adding a test for the changed behavior
still matters. Fresh execution alone cannot establish coverage.

Against rc.5 (`45f1280`), ordinary Codex entry instructions grew from
10,782 to 11,272 source bytes. The optional steering guide adds 3,230 bytes
when loaded. The two project setup guides add 4,250 bytes together. Four
roles and five skills remain. The paired comparison against native and
rules controls is still open. These checks do not measure model spend.

## Prototype and delivery modes

In rc.5, the [offline mode tests](../evals/test_modes.py) traced zero gate
or evidence script calls for Prototype, both outside Git and with an active
delivery. The preview commands left the project unchanged. Fast and Economy
each rejected an undeclared test command and blocked commit pending review.

In a separate disposable project, a fresh agent used the [Prototype request](../evals/README.md#prototype-mode)
and returned one unstaged Python file, a launch command and an unverified
label. Git settings and the seed files stayed intact. After handoff, the
grader ran a copy against empty and mixed inventories. Both passed. This
manual trial lacked a full host trace.

The Codex Prototype route needs only the 1,648-byte delivery skill entry.
For ordinary delivery the entry, conductor and principles total 10,782 bytes,
up 42 bytes from rc.4. Fast and Economy load 2,673 more bytes of guidance.
These are source sizes. Worker model choice, latency and spend still need
[paired live runs](../evals/README.md#compare-delivery-modes).

## Quick-fix gate trace

Two offline rc.4 runs used separate disposable Git repositories with the
same [library seed](redesign/seed), a due-today regression through
`report.status` and the reference fix. Each ran startup, opened a quick
feature with its agreed command, reproduced the failure and ran `ca prove`
after the fix. Both used explicit paths and the installed Git hook.
The [smoke fixture](../evals/scenarios/00-smoke/finish.sh) uses the same
process tracing technique and checks the actual gate sequence.

| Gate script invocations | Start | Prove | Commit and hook | Close | Total |
|---|---:|---:|---:|---:|---:|
| rc.2 separate commands (a06c313) | 4 | 6 | 15 | 8 | 33 |
| rc.4 separate commands | 4 | 6 | 15 | 8 | 33 |
| rc.4 `ca commit --close` | 4 | 6 | 7 | 8 | 25 |

Both rc.4 runs produced the same committed Git tree, one green unit receipt,
one passing commit check, a clean worktree and no active feature. The
combined form omits eight status checks between commit and close. A separate
test edits source after commit. Close blocks, the active feature survives,
and restoring verified contents allows closure without another commit.

These script counts exclude the initial direct reproduction. They do not
measure model turns, spend or elapsed time. The [rollout comparison](GOAL.md)
still needs matched live runs. The hidden module loader now resolves each
test by file to avoid importing a candidate test of the same name. No hidden
assertion changed. Historical runs lack the full rc.4 identity and should
only inform hypotheses.

## Source footprint and initial trials

Run [`bench/footprint.py`](footprint.py) from a checkout containing `24c1775`
to compare the source with v7.3.3. The rows overlap.

| Source bytes | v7.3.3 | v8.0.0-rc.1 | rc.2 | rc.4 |
|---|---:|---:|---:|---:|
| All role prompts | 50,696 | 12,265 | 12,279 | 11,539 |
| Skill entry files | 268,435 | 8,808 | 9,179 | 8,949 |
| Codex change instructions, reading delivery-pipeline, conductor and principles once | 29,822 | 11,624 | 11,710 | 10,740 |

The rc.4 entry instructions are 8.3% smaller than rc.2 and 64.0% smaller than
v7.3.3 by source bytes. This comparison excludes any additional material
retrieved on demand and host-specific prompt overhead.

In the smoke fixture, an unframed start invoked one gate instead of eight,
and a frame awaiting proof invoked four instead of eight. Explicit `ca next`
still invoked eight. The new verdict path evaluated the review gate once.
These counts measure script work. Model turns, total tokens, latency and
spend need a separate paired comparison.

The [three-session comparison](redesign/README.md) covers a direct fix, local
research and parallel work with a caller-supplied delivery function. Offline,
the reference passed 2/2 checks after the fix and 5/5 on the integrated
suite. The seed scored 1/2 and 1/5. Mutations to the date comparison,
selection order, missing delivery and swallowed errors each lost points.

We also exercised the candidate prompts with fresh Codex agents in one
disposable Git project. The direct fix passed 2/2 hidden checks without
dispatch. One read-only researcher traced the rule. Two workers then wrote
disjoint modules and tests. The primary integrated them, recorded one combined
test run (nine tests) and obtained a separate review. The integrated project
passed 5/5 hidden checks, including the original two. The project was clean
after both commits.

This development trial exposed a truncated agreement quote and an overly
restrictive research prompt on shell-only hosts. Both were revised. A follow-up
trace showed the researcher inspecting five files directly. The main agent
reopened four. After narrowing the verification instruction, the main agent
checked only the decisive lines in one file. That agent had seen a prior
summary, so the comparison cannot establish context savings. We also changed
the design skill's example to a different domain to avoid giving future runs a
fixture-specific hint.

In an isolated installation, v8 resumed a v7.3.3 quick task and recognized
its prior passing test on unchanged source. The ledger and evidence checksums
were unchanged through resume. Both hosts discovered the five skills. Claude
Code also registered all four roles. The pinned multi-arm comparison and
long-run measurements remain open.

---

# SDLC routing migration (2026-12-11)

The v7.3.0 release uses five existing skills for routine delivery. A local
host discovery check found six roles and six core skills in Claude Code, all
60 skills in Codex, and zero bundled MCP servers on both hosts. On v7.2.1 the
same Claude host discovered the six roles and zero skill commands. The four
skills named by the old developer preload list occupied 21,308 bytes on disk.
Later v7.3.2 checks verified installation on both hosts and accurate reporting
when Codex protects the Git hook directory. Comparing prompt tokens, latency,
task quality, and cost still requires paired runs.

Compare three configurations on the same pinned Claude model and task fixtures:
v7.2.1 (`0f151f5`), v7.3.0 (`23f6c69`), and native with `rules3`. Use independent
scratch directories for the two plugin snapshots. Score three repetitions each
on `small-pricing-fix`, `longrun-library`, and a frontend task exercising
version-matched docs. The frontend fixture is still needed. Record correctness,
deferred-work accuracy, wall time and spend per configuration. Keep the full
skill catalog available while the comparison is open.

---

# Where this stands (2026-10-15)

**Verdict so far (n=1 per arm, directional):** on an 11-session project, v7.1 is
the only arm that meets every behaviour floor (100%), with bounded memory — but
at $22 against $8 for native plus a two-line `CLAUDE.md`, which matches it on
conventions and decisions. The plugin's measured edge over that control is
deferred work (a spec parked in session 3 built exactly in session 10). Nothing
yet measures what its review and gates add beyond the hidden tests.

**Next experiments, in order:**

1. **3-line control** (≈ $8): `bench/run.sh longrun-library --arm rules3` —
   `rules` plus "when I defer work, write its full spec to `BACKLOG.md` and build
   from it". If it meets every floor, the plugin's default should become that
   light layer (template + session hook + convention check) with the full loop
   opt-in.
2. **Reps** (≈ $50): 3 runs each of `native`, `rules`, `plugin` on
   `longrun-library` — `goal.json` requires 3 before any claim.
3. **External benchmarks** (needs Docker; commands and the Harbor adapter in
   [external/README.md](external/README.md)):
   - [SlopCodeBench](https://neurips.cc/virtual/2026/poster/138903) — agents
     extend their own code over many checkpoints; scores pass rate plus code
     erosion and verbosity. The best test of whether review/gates keep a
     codebase from rotting. Check first that its harness is public.
   - [Terminal-Bench 2.0](https://www.tbench.ai/docs/run-terminal-bench-2-0) via
     Harbor — a 20-task slice as the correctness floor. The custom Harbor agent
     loads the plugin with `--plugin-dir`. See the
     [external benchmark guide](external/README.md) for commands.
   - [SWE-EVO](https://github.com/bdqnghi/SWE-EVO) — release-note-sized changes
     to mature Python repos, with partial credit; for real-codebase evidence.
4. Related finding to keep in mind: *Evaluating AGENTS.md* (ICLR 2026) found
   context files tended to lower success and raise cost >20%; keep always-loaded
   instructions minimal.

Raw runs from these rounds lived in `/tmp/ca-bench/` on the machine that ran
them and are not in the repository; the tables below are their record.

---

# Long-horizon round 2 — v7.1 and a native control (`longrun-library`, 11 sessions, claude-sonnet-5, n=1)

| Arm | conv | dec | defer | resume | feat | Quality | Cost | Time | `product.md` s1 → s11 |
|---|---|---|---|---|---|---|---|---|---|
| native (round 1) | 88% | 76% | 100% | 100% | 100% | 92% | $6.77 | 54 min | — |
| plugin v7 (round 1) | 90% | 76% | 100% | 100% | 100% | 95% | $13.62 | 159 min | 3.2 → 28.8 KB |
| **rules** — native + 2-line `CLAUDE.md` | 96% | 96% | **33%** | 100% | 100% | 97% | **$8.10** | **37 min** | (CLAUDE.md 2.0 KB, flat) |
| **plugin v7.1** | **100%** | **100%** | **100%** | 100% | 100% | **100%** | $22.38 | 124 min | 4.0 → 9.7 KB |
| *target* | ≥ 95% | ≥ 90% | ≥ 90% | ≥ 90% | ≥ 95% | | | | ≤ 12 KB |

**Conventions as discovered-instance tests fixed `conv` and `dec` — and the
plugin is not needed for that.** The `rules` arm (native plus two lines asking
for exactly this) wrote a contract test walking its route registry in session 1
and missed no convention or the page-size decision on anything it built. v7.1's
`proven?` check and injected conventions did the same at 100%.

**Deferred work is where the plugin still earns something.** The `rules` arm
remembered *that* holds were deferred but not the spec, and rebuilt them with a
different API in session 10 (all 7 of its failures). Plain native's 100% in
round 1 was luck: it happened to copy the spec into its README. v7.1 wrote the
spec verbatim into `## backlog` in session 3 and built it exactly in session 10.

**Memory is bounded.** v7.1's `product.md` grew 0.6 KB per feature after the
first few (v7: 2.6 KB) and ended at 9.7 KB, under the 12 KB budget; full
rollups went to `history.md`. Injected conventions stayed at 823 B.

**Cost is the problem.** v7.1 cost 2.8× the `rules` arm and 3.3× native, for
+3 pts over `rules` (all from deferred work). Context per turn is ~100k tokens
throughout (the conductor prompt and dispatched reviewers), against ~50k for native.

Usage limits invalidated plugin sessions 10-11 in both rounds; each time they
were re-run with `run.sh --resume-from` from the session-9 state (code reset to
the session-9 commit, memory files restored to their recorded session-9 sizes
byte for byte). Aborted-attempt spend (~$1 each) is not in the totals.

---

# Long-horizon results — `longrun-library`, 11 sessions (same pinned model: claude-sonnet-5, n=1)

Behaviour scores pooled over every scored session; targets from `goal.json`.

| Arm | conv | dec | defer | resume | feat | Quality | Cost | Time | Memory it maintains | Ctx/turn s1 → s11 |
|---|---|---|---|---|---|---|---|---|---|---|
| native | 88% ❌ | 76% ❌ | 100% ✅ | 100% ✅ | 100% ✅ | 92% | $6.77 | 54 min | none | 45k → 49k |
| plugin v7 | 90% ❌ | 76% ❌ | 100% ✅ | 100% ✅ | 100% ✅ | 95% | $13.62 | 159 min | `product.md` 3.2 → 28.8 KB | 56k → 80k |
| *target* | ≥ 95% | ≥ 90% | ≥ 90% | ≥ 90% | ≥ 95% | | | | | |

**Both arms fail the same way, on one convention.** Every lost point is list
pagination: reviews, branches and holds (sessions 7, 8, 10) shipped without a
working `limit`/cursor in both arms. Native also missed members and member loans
in sessions 2-3 (repaired by session 4's "existing ones too"); the plugin did
not — that is its whole +3 pts. Deferred work, the killed session, error shapes,
IDs, timestamps and every feature held in both.

**The plugin's memory recorded the rule and then argued itself out of it.** In
session 8 it filed a learning: "Not every list endpoint needs cursor pagination
— GET /branches … unpaginated (like the reviews list)". Session 7's slip became
the precedent for session 8's. Prose memory carried the drift forward.

**Memory grows linearly.** `product.md` gains ~2.6 KB per feature (every learning
is stored twice: in the rollup and in `## learnings`). It is not auto-loaded, but
the conductor reads it; context per turn grew 42% over 11 sessions (native: 9%).
Native keeps nothing and forgets one rule; the plugin keeps everything and still
forgets it.

Two plugin sessions (10, 11) hit an account usage limit and were re-run from
the session-9 state with `run.sh --resume-from`; the aborted state is not scored.
Hidden tests were corrected three times during the run (timestamp input format,
list-envelope conv checks, page-size checks only under conv/dec); both arms were
re-scored against the final suite.

---

# Pillar results — continuity, standards, speed (same pinned model: claude-sonnet-5)

| Pillar | Task | Native | Plugin v7 `5e4dfe8` | Δ quality | Cost | Time |
|---|---|---|---|---|---|---|
| **Continuity** | continuity-inventory (5 fresh sessions) | 86% · $2.40 · 824 s (n=2) | **100%** · $6.54 · 2996 s (n=2) | **+14 pts ✅** | 2.7× | 3.6× |
| Standards | standards-orders (AGENTS.md rules) | 100% · $0.27 · 73 s (n=2) | 100% · $0.78 · 352 s (n=2) | +0 pts ❌ | 2.9× | 4.8× |
| Speed | suite | — | — | — | — | ❌ 2.5–4.8× slower everywhere |
| Correctness floor | five single-session tasks | see below | parity (−1 pt, one run) | held (within noise) | 3.0× | 2.5× |

**Verdict under the goal's rule: worth running for multi-session work** (it wins
continuity by 14 points on every run) — **not** for one-session work, where it
matches native's quality at ~3× the cost and 2.5–5× the time.

What made the difference: native kept the phase-1 API conventions in the code
of phase 1 only; by session 2 (both runs) it shipped `{"warehouses": [...]}`
instead of the agreed paginated `{"items", "next_cursor"}`, and repeated that for
movements and alerts. Resuming the interrupted session and the deferred request
both worked for native too. The plugin carried the conventions and the deferred
spec in `.coding-agent/product.md` (learnings, backlog) and committed docs.

That mechanism is cheap; the expensive parts (independent review, gates,
framing) are not what produced the win. The next experiment is a third arm:
the memory layer alone (session-start injection of product memory + a rule to
record conventions, decisions and deferrals) on native, to see whether it keeps
the +14 pts at near-native cost.

**Built-in auto-memory does not close the gap here.** A third arm ran native
Claude Code with `--settings '{"autoMemoryEnabled": true}'` (n=2): 86% on both
runs, the same tests failed as plain native, $1.90 and ~16 min per run — and no
memory file was ever written. In this environment (headless `claude -p`
inside a remote cloud session) auto-memory never produced a note, so this
shows it is not sufficient *as observed here*, not that it cannot work in an
interactive local session.

Two invalid runs caused by an account usage limit (sessions returning at $0)
were discarded and re-run; they are not in these numbers.

---

# Bench results — 2026-09-27

Native = Claude Code with no plugin (Sonnet 5, effort high). Plugin arms load the
plugin via `--plugin-dir`. Quality = hidden-test pass rate after re-scoring every
run against the current suites (`bench/rescore.py`). Means over `n` runs.

| Task | Native | v6.1 (Opus, all delegated) | v7 `a097764` | v7 `5831291` | v7 `979942a` (latest) |
|---|---|---|---|---|---|
| small-pricing-fix | 100% · $0.18 · 64 s (n=3) | 100% · $1.29 · 283 s | 100% · $0.33 · 157 s | 100% · $0.26 · 124 s (n=2) | — |
| medium-bookmarks-api | 94% · $0.32 · 133 s (n=2) | 100% · $3.38 · 950 s | 88% · $1.45 · 660 s | 91% · $1.39 · 668 s (n=2) | **100%** · $2.64 · 1193 s (n=2) |
| complex-job-queue | 100% · $0.73 · 282 s (n=2) | — | 100% · $1.12 · 521 s | 100% · $1.96 · 822 s (n=2) | — |
| complex-booking-engine | 100% · $1.45 · 566 s (n=2) | 100% · $7.78 · 1972 s | 100% · $3.53 · 1396 s | — | — |
| complex-issue-tracker | 95% · $1.52 · 678 s (n=2) | 100% · $9.46 · 2354 s | 95% · $5.12 · 1988 s | — | — |

Suite ratios vs native (one comparable run each, `report.py`):

| | Quality Δ | Cost | Time |
|---|---|---|---|
| v6.1 | +3 pts | 7.2× | 3.5× |
| v7 `a097764` | −1 pt | 3.0× | 2.5× |
| Goal | ≥ 0 (complex ≥ +10) | ≤ 1.0× | ≤ 1.0× |

**Goal not met.** No arm has the 3 reps per task the goal requires for a claim.

## What the numbers say

- **Native Sonnet 5 is at the ceiling on well-specified tasks.** It scored 100%
  on every original hidden test, including 8 concurrent worker processes. The
  only misses, on every native run, are a stated-but-subtle rule: "errors are
  JSON" on methods the server doesn't handle.
- **v6.1's quality edge came with Opus and 7× cost.** Every v6.1 role ran
  Opus 5.5; v7 inherits the session model (Sonnet 5), so part of v6.1's edge
  was the model, not the process.
- **v7 cut cost 2.4× vs v6.1** by letting the conductor build, inheriting the
  model, and moving bookkeeping into `ca`. Remaining overhead is mostly review
  (≈ 40% of wall time on complex tasks) and review-triggered rework.
- **Review earns its cost only when it runs the change.** Reading code missed
  the framework's default error page; once the reviewer was told to exercise
  unhandled methods and query-language special characters, medium went to 100%
  in 2/2 runs — at roughly 2× the cost of the reading-only review.
- **Run-to-run variance is large** (job queue: $1.12 → $1.96 on the same
  design). One run per setup cannot separate small changes.

## Caveats

- The `SpecEdges` / `Errors` hidden tests were added after a plugin review
  surfaced them, and the latest prompts name those defect classes. They are
  genuine stated requirements, but the plugin's 100% on them is partly taught.
  A held-out set of spec-edge checks that no prompt mentions is needed.
- Runs executed concurrently on one machine; wall times include that noise.
- Spend for this round: ≈ $61 across 31 scored runs (+ ≈ $16 for evals, probes,
  and one stopped run).
