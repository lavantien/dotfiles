# Changelog

All notable changes to this project are documented in this file, newest first. One short line per release states what happened, with no detail enumeration, the commit history carries the detail. Versioning is major.minor. Unreleased work is written under an `## [Unreleased]` heading that is renamed to the version and date at release time.

## [6.19] - 2027-01-02

The `docx` pipeline turns a paper folder into a Word document with a cover, a table of contents, numbered citations, a reference list, figures, tables and code listings, the `xlsx` pipeline turns csv and tsv files into a workbook with 1 sheet per file, the `slides` pipeline builds a 16:9 deck from a slide plan, the `pictures` pipeline draws charts, fits pictures into a box, extracts the pictures of a deck and renders PlantUML diagrams, and the `pdf` pipeline turns a Word file into a pdf, builds handouts from markdown and prints a notebook into a pdf.

The film pipeline counts a Wikidata date value that is null or a number as a missing date, drops an empty title before it asks Wikidata, and `torrent_films.md` ends with a second table that lists the titles without a score and the data each one misses.

`films.score` refuses a `--min-score` value that is not finite and a `--min-votes` value that is not a whole number of 0 or more. `films.render` pads its tables, escapes a pipe, a backslash, an asterisk and an underscore run in a cell, keeps a title with another status than `ok` out of the document, and its count line counts the rows of the first table. `films.imdb` downloads a damaged cached dataset again. The tsv files of the film pipeline hold plain cells with a tab between them.

The command skeleton prints an exit line when a command ends on `SystemExit`, so `--help` of every command ends with its exit line. `clean` and `guard` read their arguments with argparse, and `--help` exits 0. `docx` takes `--language` with the proofing language of every style. The quota script of `guard` runs through `Popen`, and a script that runs past its timeout is stopped with the processes it started. The ruff settings moved from `pipelines/pyproject.toml` to `ruff.toml` at the repository root, `scripts/test-pipelines.ps1` and `scripts/test-pipelines.sh` run the test suite, and 7 shared names moved from the docx config to `pipelines.config`.

The film catalogs hold 41 new rows, 85 corrected `wiki` cells, 30 `released` cells with a day, 107 `tag` cells and 5 rows moved to the status `out`. `films.catalog` prints 1 fail line per cause of a row, refuses a format character such as a byte order mark, compares titles for a duplicate after a case fold, and fails on any other exception of a step. `films.rt` prints a fail line for a season page without a score and gives a series no score when 1 of its season pages fails.

## [6.18] - 2027-01-02

`pipelines/` is a Python package of command line pipelines that run through uv. The notebook pipeline builds a notebook from a cell plan and runs it in place with answers from a text file. The film pipeline reads a catalog of 300 rows in 5 tsv files, collects the facts from Wikidata, the ratings from the IMDb ratings dataset and the scores from the Rotten Tomatoes pages, scores each title with `torrent_score = IMDb rating x (RT / 100) ^ 0.25`, and writes the titles at 6.35 or more to `torrent_films.md` at the repository root. The `guard` command reads the provider quota, the memory of the project processes and the progress logs, and `clean` deletes the cache folder. The readme describes the commands under Pipelines.

The dotfiles serve Claude Code only. OpenCode is retired. The platform templates under `.config/opencode` are gone, and deploy no longer merges MCP servers into `~/.config/opencode/opencode.json`. Bootstrap no longer installs the OpenCode CLI and the context7 and playwright npm packages it consumed. The update-all scripts no longer update OpenCode. Repomix is removed with it. Bootstrap no longer installs its npm package. The Claude settings template no longer enables its 3 plugins. The retired keys file deletes their entries from the live settings. The files scripts/deploy.ps1, scripts/deploy.sh, lib/json-merge.sh, scripts/uninstall.sh, scripts/update-all.sh, tests/lifecycle.bats, bootstrap.ps1, bootstrap.sh, lib/common.ps1, and the 3 bootstrap platform files carry no comments.

The protocol runs mutation testing sparingly and only on the high cost paths of the core logic, the functions where a wrong result still looks valid and costs money, safety, or data. Mutation testing never runs on test code or on the playground folder. Development speed comes first with enough accuracy judged per task, so no test is written for the sake of having it.

The pre-commit hook runs its 3 ruff steps with `--force-exclude`, so a staged python file that the project config lists under `exclude` or `extend-exclude` stays out of ruff and keeps its bytes through the commit.

After a formatter rewrote a staged python file under an ignored folder, `git add` refused the path, so the commit was blocked and the working copy stayed rewritten. The staging step now runs `git add` with `-f`, which lifts the ignore check for the file that was already staged.

A lane that ends its turn on a background command never receives its completion notice, and a running lane reads its inbox only after its whole turn ends. A brief opens with a toolset probe, carries a step list with 1 tool call per step, states every decision with a default, bans writes to the memory folder and relative output paths, and ends with the order to send the final report through SendMessage to main. Every measured value in a brief comes from a tool run, a hand derived expected value is a proposal that the lane derives again, a lane runs each command in the foreground with a timeout of 600000 ms, and never more than 6 sub-agents are in flight.

A commit carries a subject of 100 characters at most with a blank line before a body, its files go into the index by explicit path, 1 command runs 1 commit, every count in its message comes from a tool run, and a push on a shared checkout names the commits of other sessions. Tests use a fixture with a different count per category, wrong behaviors applied by hand, guards checked on both sides, expected values from a written source, tolerances that never follow the difference of a run, and a second review round on the diff of the fixes.

The guard pass adds ListAgents, runs by hand while the hub works, runs through 1 call of a repository script that reads all 3 checks, and a halt at 95% writes the plan into a file and schedules 1 resume job. The hub stores each lane report in a file under the temp folder. A step skipped for a missing tool logs its cause and never counts as passed, a check that the pre-commit hook reports as skipped runs by hand before the work counts as verified, a purge in the repo removes only what the session created, a defect report marks its cause open until a probe finds it, and a transcript in the wrong language is a defective source.

The pre-commit hook names every check it skips for a missing tool in a `Skipped checks:` list and ends with `Commit allowed, N checks skipped, run each by hand.` instead of `All checks passed!`. When ruff is not on PATH, the python checks run ruff from the uv cache through `uvx --offline ruff`, and a rust commit without cargo no longer ends in a red `Cargo check failed`. The spell check, shellcheck, selene and eslint output prints in full, the exit status of eslint now blocks a commit with lint errors, and a `pom.xml` with spotless and no `mvn` no longer stops the hook before its summary. 13 tests that skipped without a global ruff now run with the cached ruff.

Outside the python section a formatter ended with a plain `git add`, so a staged file with more unstaged edits went into the commit as a whole. shfmt, stylua, clang-format, gofmt, goimports and cargo fmt now follow the python rule: the hook stages only the files the formatter rewrote and blocks the commit when a rewritten file also held unstaged edits. The last line of a commit with 1 skipped check reads `Commit allowed, 1 check skipped, run it by hand.`, and the shared helpers of the hook tests moved into `tests/hooks-helpers.bash`.

The last 6 formatters follow the same rule: prettier, spotless, vendor pint, vendor php-cs-fixer, scalafmt and the global `pint` stage only the staged files they rewrote, and 2 of them no longer run `git add .`, which took every other change of the tree. A failing `mvn spotless:apply` no longer ends the hook before its summary. The 2 staging helpers run their git calls from the repository root, so the prettier block also works inside a `frontend` folder. A staged file name with a space now reaches gofmt, goimports, clang-format, cppcheck, pint and php-cs-fixer.

cargo fmt staged nothing for a crate with its `Cargo.toml` at the repository root. A php commit with no php tool ended with `All checks passed!`, java and scala projects listed skips on a commit with no file of their language, a root and a frontend `package.json` listed each node skip twice, go without gofmt and goimports and python with only 1 of black and isort skipped in silence, and ruff printed a second `All checks passed!`. The node detection runs `npx` in the npm offline mode and makes no request to the npm registry, a global prettier or eslint no longer counts as found, scalafmt is found under its `.bat` name, and 7 tools receive a file name after `--` and cppcheck with a `./` prefix, so a file name that starts with a dash reaches its tool.

A formatter that failed ended as a pass: the hook printed no line or a line of success, and the last line read `All checks passed!`. A failed run of shfmt, stylua, clang-format, gofmt, goimports, cargo fmt, prettier, spotless, pint, php-cs-fixer or scalafmt now prints a red line that names the formatter and blocks the commit, and the error text of a run over the whole project prints above that line. The Python, C# and PHP headers print only with a staged file of their language, and a staged go file that is missing from the work tree is no failure.

## [6.17] - 2026-11-25

The pre-commit hook runs its python checks once per project and takes the staged `.py` files only, so a staged `pyproject.toml` only marks the project as python and never reaches ruff, black, isort, or mypy. The python tools and the spell check receive every file name after `--`, so a staged python file whose name starts with a dash no longer blocks the commit. The first ruff check runs with `--no-fix` so a project config cannot rewrite files on its own, and a ruff error that `ruff check --fix` cannot clear blocks the commit.

After a formatter rewrites a staged file, the hook stages only the files it rewrote and blocks the commit when a rewritten file held unstaged edits, and black and isort follow the same rule when ruff is missing. A failed fix, format, or staging step blocks the commit with a red line, and the hook always reaches its summary line. The hook and its test file carry no comments, and shfmt formats the hook.

## [6.16] - 2026-11-25

Claude Code settings now use glm-5.4[1m] for the default model, the sub-agent model, and the haiku, sonnet, and opus class overrides, so haiku-class calls leave glm-5.3-flash[1m] and run on the primary model. The sub-agent rule in CLAUDE.md names GLM-5.4 as the primary model.

The protocol scopes fuzzy testing and mutation testing to core logic, which covers parsing, validation, algorithms, arithmetic, data conversion, state machines, concurrency, and money or security decisions, judged per function, so config, glue code, build and deploy scripts, generated code, documentation, and test code get no fuzz target and no mutation run, a money or security decision counts as core logic wherever it sits, and TDD and e2e testing stay mandatory on every task. The verification chain runs its fuzz and mutation steps when a change alters what a core logic function computes or how it handles an input, and the agent states a skip in its report. The rest of the protocol is regrouped in the order work happens, with prepare, fan out, disposal, guard, teardown, and the CI watcher as their own subsections and each repeated idea stated once.

## [6.15] - 2026-11-13

Claude Code gained a deployed `keybindings.json` that binds `-` to `task:background` in the Task context, so pressing minus sends a foreground task to the background, and the built-in left-arrow background gesture stays active because the terminal UI hardcodes it and no setting exposes it.

Claude settings gained `CLAUDE_CODE_AUTO_MODE_SERVER` set to `0`, which stops Claude Code from running the auto mode server check against the z.ai gateway and removes the startup notice that asks the gateway to confirm no-charge classifier billing.

update-all on windows now decides every package manager section by the exit code of its commands, so a failing npm, yarn, pip, bun, or winget command reports a failure instead of a success line, pip counts and names failed package upgrades, a winget outcome whose result marker never reached the elevated log reports as failed instead of trusting the child exit code, the run stops before the first manager when free space on the temp or profile drive drops below 10 GB, and winget exit -1978335188 prints its cause, that upgrade --all completed with failures.

The elevated winget batch now prints a live progress line that updates every 2 seconds with the completed command count, the elapsed time, and the latest winget output, erases itself before the per-command verdicts print, and turns yellow with the idle minutes when the batch writes nothing for 5 minutes, so a hung upgrade shows itself instead of a silent wait.

## [6.14] - 2026-10-31

The protocol text is rewritten in plain language, with the same directives, structure, and thresholds carried over in new wording: clipped fragment stacks became flowing sentences joined with commas, and every sentence the old text wrote with a word from its own banned list is reworded, covering pins down, unlanded, gate, lands, lives in, showcases, actually, baseline, the gap, inventory listings, and the framing cliches header, and acronyms now expand to their full words at first use, covering e2e, SLOC, PEB, TDD, OS, CI, PR, PID, and MCP.

The voice rules gained a plain English mandate that governs thinking and reasoning as well as output, with committed output allowed in another language only when the task requires it, a new abstraction section writes for a reader like a smart 10 year old new to the topic with no analogies and the lowest abstraction, explains every concept in the simplest words at first use, bans invented acronyms, abbreviations, composite words, coined terms, ambiguous words, dense sentences, and made-up compound words, requires plain literal verbs and names the metaphor verbs like lands, gates, and pins, requires commas and natural spoken flow over short terse sentences, bans refuting claims nobody made, bans side details of the conversation or investigation in comments, docs, and commits, requires naming the file, command, or output instead of indirect references, and the banned word list grew by rung, fold, seam, land in all its forms, gate, chrome, no-op, pin, yak shaving, suspenders, smoking gun, lives in, caveat, bespoke, clique, blast radius, hinge, is the real, framing, and honest, with a scope note that a literal dictionary use and a product or command name containing the word stay allowed.

## [6.13] - 2026-10-29

update-all on windows now runs every winget upgrade through one elevated child shell, so a single UAC prompt covers the whole pass and machine-scope installers stop popping a consent dialog one by one, winget output and per-command exit codes relay back to the main terminal, an already elevated session runs the batch inline with no prompt, a declined prompt and a launch failure each report under every command label with their real cause, result markers carry the run GUID so no winget output line can forge an outcome, and profile paths with apostrophes stay safe.

update-all now updates dotnet tools in global scope on both twins, where the local manifest default died with "Cannot find a manifest file" on any machine without a dotnet-tools.json, the tool table anchors on its last dashed rule so an SDK first-run banner can never turn into package ids, a failing list call reports a failure and a zero-tool machine counts as a skip on both twins, per-tool failures are named, and bats contracts pin the exact invocation forms.

The verify-first principle now draws tool and syntax capabilities from the current official documentation consulted before implementing, with a capability concluded from memory or a local probe called a guess that already failed. The testing rules gained verification signals: badges, coverage numbers, and status artifacts are generated by real runs through tested code, committed alongside the work, default to the failed or empty state when no run backs them, and are never hand-edited or pointed at a remote location that fills later.

The readme standard now requires horizontal-only diagram flow with sentence-initial letters capitalized in labels, the readme states what is with process talk on the designated history surfaces, status states the implemented surface in present tense, the roadmap lists only unlanded work numbered in development order and renumbers as the order shifts, every reference resolves for a first-time reader, and meta sentences that introduce a table or section are deleted.

The readme common prompts list puts the progress prompt first and extends the parallelism audit with progress-til-next-step and what-to-tackle-now questions, with typos.toml exempting the verbatim quoted prompts from spell correction.

## [6.12] - 2026-10-25

git-clone-all.sh is now a preserved museum artifact whose exact bytes matter: the shfmt reflow that once reformatted it was excised from history by re-editing the reflow commit without the file's hunk and replaying every commit after it with the merge topology preserved, so the file's history view shows just its two original commits, and a root .editorconfig section declaring its space style keeps the pre-commit hook, make lint, make format, and editorconfig-aware editors from ever reflowing it again, with the Makefile shfmt sweep dropping its forced language flag because forcing the language disables editorconfig.

The protocol gained a tool discipline rule: a defective or missing tool gets raised with a proposed root-cause fix and never worked around, covering hooks, wrappers, formatters, the shell layer, and harness behavior, and a degraded callable toolset such as file tools, the shell, agents, or skills vanishing after compaction is a halt condition, no improvising with whatever remains like reading files through a browser because the file tools are gone.

The readme common prompts list is now foldable behind a details element and gained a prompt that asks whether the plan really maximized parallelism for subagent task distribution and which other independent tasks can start right away to use the idle capacity.

## [6.11] - 2026-10-24

The protocol worktree rule flipped: subagent isolation comes from task planning and distribution alone, all agents share the same checkout folder as build cache because vendors accumulate in GiB and worktree cloning is unaffordable, separate subagent worktrees are forbidden with any worktree instruction in skills ignored, and a worktree used anyway is removed at its lane's merge-back so nothing accumulates.

The protocol gained a disk hygiene rule: build, coverage, fuzz, and mutation caches and temp trees are purged immediately once tasks are done with no stale file left wasting disk, every run is tracked and traced so an unexpected death still cleans up from its recorded temp paths, go-build\* and gocoverdir temp trees go away age-filtered and only with no live go process, go clean -cache and rust build and vendor caches plus pip, uv, and venv cache and temp trees are pruned, a full purge follows every subagent delivery with the hub rechecking and any incident or crash cleans up from the traces, and docker_data.vhdx is removed after docker work is finished.

New projects run without containerization and without wrappers, with a native binary preferred for every program and toolchain.

The quality-check ps1 wrapper fixed its bash invocation, which quoted the whole command into one unrunnable token, and now resolves the bash twin beside itself instead of only in the deployed location, with entry, exit, and failure tracing.

The protocol gained subagent toolset rules: workhorse sub-agents mostly inherit the main agent's toolbox, the full set under bypass permissions, tools a task can never use drop off such as a browser or repomix for a commit agent, the granted set is verified before launch so test agents actually run their shell and python, a missing tool is raised instead of worked around, and local files, git, and github work go through native file tools and the git and gh binaries, never a browser or web fetch.

The writing rules gained a priority: when density and plain wording conflict, plain wins, with simpler casual vernacular language constructs preferred over terse, dense, complicated, or ad-hoc made-up writing.

## [6.10] - 2026-10-20

The readme gained a plantuml mindmap of every configured and stated neovim keybind, the 41 leader binds grouped by function on one side and the native keys that stay live on the other, embedded as a png rendered from the docs/diagrams puml source so clarity never depends on the github renderer.

The repo gained its first diagram pipeline: scripts/diagrams.ps1 and scripts/diagrams.sh render every docs/diagrams puml beside its source through plantuml with per-file trace logging, make diagrams wraps the bash twin, and bats tests cover render, the pwsh twin, syntax error propagation, stale png refresh, and the two failure paths. The readme layout table and diagram generation section name the new pieces.

## [6.9] - 2026-10-19

The protocol gained the solo-work law: the hub delegates implementation and keeps only orchestration, verification, and commits, because long solo work on the main hub dilutes the hub and its output cannot be independently verified. Make is gone from the protocol: repo scripts run every development and testing activity, invoking native binaries and OS commands directly, preferably written in the repo's main language, never through make or a bundled sh.exe.

The readme standard now requires architecture and flows diagrams that flow horizontally when possible, generated from puml as actual pngs so clarity never depends on the github renderer. Readmes and release notes never reference or mention external non-related projects or repos, external plan files, or private conversations, and carry no unwarranted explanations of how the artifact was built. The general writing rule also bans disclaimers about how content was made or generated outside the designated section, inventory listings, written counts, jargon stacking, and adjective stacking.

The readme gained revised documentation standards, a typst books corpus section, and clarified common prompts, including the release prompt that now pushes the accumulated changes since the last version before publishing.

## [6.8] - 2026-10-19

The unified guard cron is the single watcher over the fan-out: it fires once every 20 minutes and never more often, its quota query reads only the current 5-hour window percentage and never infers anything else or scales down the world, 95 percent stays the only trigger and the halt stops provider-calling agents while shell and scheduled processes that never call the provider keep running, and below 95 percent means constant lookahead with the next or independent task started instead of waiting. The census attributes working set membership by each process's actual working directory read from the PEB, plus prefix matching against the working repo, plus descendant-tree expansion.

Each change runs only its affected tests, fuzz, mutation, and verification steps, owned by the subagent in charge of the change, and shared areas split into worktrees instead of serial waiting. Sleep and wait shell commands are forbidden, tracing is mandatory in code and scripts, builds ship without debug symbols, and the windows toolchain rules pin native tools with llvm/clang or msvc over mingw and no routing through git-bash.

Readmes follow lavantien/quotes-manager (~/dev/github/quotes-manager) as the standard template: high level documentation, showcasing, and usage instructions only, never versionings, dates, or obscure numbering references.

The books corpus resynced from the authoring repo with 10 pdfs rebuilt and the c-os-cloud threads chapter updated. The readme corpus section names the rust volume and the 01 through 15 plus 17 pdf numbering, the books corpus section moved after neovim, and the release process section is gone.

## [6.7] - 2026-10-16

The pre-commit rust gates are keyed on staged .rs files instead of a root Cargo.toml: each staged file resolves the nearest manifest above it, cargo runs inside that manifest, monorepo commits gate every manifest touched, and manifest-less teaching trees skip the cargo gates entirely.

The books corpus added the rust volume at book 3 with the full renumber, resequenced the icpc finals, spliced the 1brc nine lanes into the appendix, synced math and dsa chapter updates, and closed the interview repertoire with the uber, doordash, nvidia, and citadel chapters plus appendices. The index now covers 549 chapters across 16 volumes and the pdfs were rebuilt.

sync-book prunes renumbered pdfs by manifest num, takes corpus and target path overrides, and carries bats regression tests over mirror, prune, and warning paths. The readme names the full exclude set and the make books-sync target, and the plugin template enables math-proof.

The workflow directives became a bullet list, the memory guard became a fixed 16 GB cap with least-recently-used disposal scoped to the working repo's own processes, terminal commands must run async, and the voice rules were reworded toward plain common words.

## [6.6] - 2026-10-10

CLAUDE.md added a progress watchdog that disposes and relaunches any agent silent for 30 minutes, and relaxed the memory guard cap to 12 GB.

The books corpus copies and index resynced from the authoring repo, and the readme corpus section now names the lean 4 proofs arc.

The readme gained the opening passage above the table of contents.

## [6.5] - 2026-10-09

CLAUDE.md adds 5 testing directives: oracle independence, direction of fit, fixture origin, artifact over self-report, and role split.

## [6.4] - 2026-10-08

CLAUDE.md raised the fan-out cap to 8 development plus 1 temporary slot in flight, added a memory guard capping the combined working set of all project processes at machine RAM / 4 through a monitor process, and extended the orphan sweeps to project processes.

A Makefile arrived with make check, baseline, lint, format, test, e2e-linux, and e2e-windows targets over a new bats suite and a docker linux lifecycle harness.

The playground scratch directory is tracked and committed with the work unless it holds secrets.

Bootstrap now installs jq, yazi, and difftastic on every platform, plus helm, kubectl, oh-my-posh, yamllint, and hadolint on Windows, the IosevkaTerm Nerd Font with a scoop or registry fallback, and an interactive gh login offer.

Bootstrap passes --exact to winget installs with refreshed pins, tracks failed winget installs as failed, and guards the winget query during dry runs.

Bootstrap on Unix fails the kubectl download on http errors, keeps failed brew installs out of the installed set, ports version-check off bash 4 arrays for macOS, and converges neovim on snapless hosts through a brew or apt fallback.

Windows reached config parity: deploy.ps1 now deploys the gitconfig and the bash git hooks, so one pre-commit and commit-msg set serves both platforms and the .ps1 hook twins are gone.

The gitconfig deploy merge resolves the gh credential helper through PATH, preserves live-only keys, the empty helper reset, and quoted helper lines, and backs up an unparsable live file instead of replacing it.

The commit-msg hook anchors the Conventional Commits pattern with the break and bump types, caps the subject at 100 characters counted in codepoints, reads the merge skip from the subject line, and strips AI attribution trailers on merge commits too.

The pre-commit hook checks renamed staged files, gates its headers on the staged count, detects npx tools without prompting, and runs PSScriptAnalyzer through pwsh on Windows.

update-all installs gup from its real module path, retries pip upgrades with --break-system-packages only on PEP 668 distros, counts pip failures, and cleans invalid dot-prefixed npm packages on Unix.

healthcheck treats missing optional tools as warnings, escapes all control characters in its JSON output on stdout, folds multiline messages, and rejects a valueless --format.

uninstall and restore accept single y, n, and a answers, tolerate CRLF stdin, keep the marker when aborted, and cover the paths deploy actually writes.

git-update-repos fetches before comparing so advanced remotes update, assigns its colors before first use, and sequences fetch before pull in the PowerShell twin.

The dead packages.yaml manifest is gone and the README now points at the bootstrap scripts.

The README was rewritten to verified claims without bragging counts, its tools matrix cells now list only what bootstrap installs or the hooks invoke, and its configuration section documents the real settings keys.

The Neovim health scan came clean: the 4 unused provider hosts are disabled up front, dartls left the enabled list, the plugin lockfile pins were regenerated onto the live checkouts, and unzip joined the CLI set so the zip plugin works again.

Bootstrap installs the official docker-language-server through go install, helm-ls from the scoop extras bucket under the binary name it actually shims, and vscode-langservers-extracted for the html and css servers. The go package helper dropped the dead gup install path, normalizes the version suffix, and checks the real exit code so silent install failures cannot report success, and the scoop bucket helper probes the buckets directory instead of parsing the bucket list table.

Filetype rules attach helm_ls and docker_language_server to chart values and compose files, make deploy-windows and bootstrap-windows wrap the live scripts, and deploy-windows passes the checkout root so worktrees deploy their own tree.

## [6.3] - 2026-10-06

v6.3 reframes the corpus as the harness opening book in the readme with the variant engines and maximal reduction wording, requires a process tree kill and os process verification on agent disposal, and syncs the books corpus: java capstone and appendix touch-ups, v8.9 touch-ups across volumes, the author byline rename across all 15 manifests, and rebuilt pdfs.

## [6.2] - 2026-10-05

v6.2 mandates fuzzy, mutation, and e2e testing alongside TDD, tightens CLAUDE.md around os-agnostic centralization, agent disposal, the CI watcher, and the 20 minute quota rate, adds the java 27 volume with the 01 through 14 plus 16 PDF renumber, refreshes the README to the 15 volume corpus and layout, and retires CLAUDE.local.md.

## [6.1] - 2026-10-03

The books corpus moved under .claude/books as the single source of truth, deploy mirrors it verbatim on machines without the private repo, and the README gained a contents list and a generated reference table.

## [6.0] - 2026-10-03

v6.0 folds all scripts into scripts/ and home configs into home/, publishes the books corpus front with the sync-book twins and deploy-time corpus root resolution, removes the aider configs, instruction stubs, and sync utilities, switches to major.minor versioning with one-line changelog entries, and moves the license to real MIT.

## [5.34.0] - 2026-10-03

The books corpus grounding gained a chapter-level lookup layer with the books-index twins generating BOOKS.md and the CLAUDE.md appendix table.

## [5.33.0] - 2026-10-03

The remember plugin was removed entirely and retired through settings.retired.json so deploy deletes it, together with its data directory and README entries.

## [5.32.0] - 2026-10-03

CLAUDE.md gained 2 working principles: browser instances terminate after browser MCP work, and every crawl or sourcing action leaves a physical text artifact.

## [5.31.0] - 2026-10-03

CLAUDE.md gained the quota guard, books grounding, and subagent fan-out principles, and the workflow rule was aligned to the same 4 plus 1 slot model.

## [5.30.0] - 2026-10-01

The sync-release-notes twins push each changelog section to its GitHub release, the changelog became prose summaries, and the writing rules tightened around density, verification, and sentence case.

## [5.29.1] - 2026-10-01

CLAUDE.md gained a Principles section carrying the general development guidelines from TDD through concurrency to prose rules.

## [5.29.0] - 2026-10-01

Deploy honors settings.retired.json on both platforms, the settings merge became template-priority, and the misspelled CLAUDE_CODE_MAX_OUTPUT_TOKEN was retired for the documented name.

## [5.28.1] - 2026-09-30

The wording rules banned say the word, and a deploy.ps1 guard fix stopped non-object settings files aborting the merge.

## [5.28.0] - 2026-09-27

update-all.ps1 gained winget location upgrades for packages like Battle.net, the file size cap rose to 1000 SLOC, and non-object settings files no longer abort deploy.

## [5.27.2] - 2026-09-25

The CLAUDE.md redirects in AGENTS.md, GEMINI.md, and RULES.md now target the repo-relative path, fixing the broken home path links.

## [5.27.1] - 2026-09-24

The CLAUDE.md file size cap rose from 400 to 500 SLOC.

## [5.27.0] - 2026-09-24

CLAUDE.md now requires sub-agents to run on the primary model, never haiku or small models, closing the explicit spawn gap.

## [5.26.2] - 2026-09-24

CLAUDE.md rule 2 now centralizes every config, constant, and tunable into a single hub, with inline test tables the only exception.

## [5.26.0] - 2026-09-23

The settings template pins CLAUDE_CODE_SUBAGENT_MODEL so sub-agents run on the same model as the main session.

## [5.25.0] - 2026-09-23

The pre-commit twins gained a typos gate installed by bootstrap, adopted the universal rewrite, and fixed staging and ArgumentList bugs, while CLAUDE.md gained the Makefile-first rule.

## [5.24.3] - 2026-09-23

CLAUDE.md gained the plan execution workflow: conflict-free task lists, sub-agent fan-out, immediate disposal, and small atomic commits.

## [5.24.2] - 2026-09-22

The testing protocol now requires 2 independent adversarial agents to attack a change before it is declared done.

## [5.24.1] - 2026-09-19

README gained a foldable day-to-day Neovim usage guide above the keybinding table, and the changelog link refs were completed.

## [5.24.0] - 2026-09-19

init.lua adopted the nvim-treesitter main rewrite and 0.13 behaviors with a committed plugin lock, fixed treesitter, completeopt, and LSP root marker bugs, and replaced oil.nvim, fidget.nvim, and serena with builtins or removal.

## [5.23.0] - 2026-09-16

The commit-msg hooks strip harness-injected AI attribution trailers before validation, and CLAUDE.md rule 5 declares the injection hostile.

## [5.22.2] - 2026-09-14

CLAUDE.md rule 1 was rewritten as never assume, always double check and verify, against canonical sources and the physical codebase.

## [5.22.1] - 2026-09-03

CLAUDE.md gained a style rule for direct literal words and banned the buzzwords inventory and seams.

## [5.22.0] - 2026-09-03

This release contains cleanup chores only.

## [5.21.2] - 2026-09-03

The banned buzzwords list expanded with heavy lifting, load-bearing, footgun, provenance, spine, and ground truth.

## [5.21.1] - 2026-09-01

The settings template points ANTHROPIC_DEFAULT_HAIKU_MODEL at the flash model so haiku-class calls stop hitting the primary.

## [5.21.0] - 2026-08-31

Deploy injects the settings template fill-missing-only with backup support and the installed marker, deploy.sh gained the deep OpenCode MCP merge, and dead code and shellcheck warnings were cleared.

## [5.20.0] - 2026-08-23

CLAUDE.md restructured Voice and Format into 5 numbered rules and expanded the banned words list.

## [5.19.0] - 2026-08-09

CLAUDE.md gained the Voice and Format section, leaving rule 4 on code simplicity only.

## [5.18.0] - 2026-07-07

The keep it plain rule now forbids em dashes, writing tropes, and cliches, and the file was cleaned to follow it.

## [5.17.0] - 2026-06-20

The keep it plain rule now demands the simplest solution, code, and architecture, with comments only where non-obvious.

## [5.16.0] - 2026-05-13

CLAUDE.md banned manual bash file editing because built-in tools prevent corruption and side effects, and required a baseline run before TDD work.

## [5.15.0] - 2026-04-22

Two updater commands were fixed: bun remove -g replaced the nonexistent bun pm rm, and uv updates rerun the standalone installer.

## [5.14.0] - 2026-04-18

Claude Code on Windows moved from bun to the native installer across bootstrap and the update scripts, dropping the bun dependency.

## [5.13.1] - 2026-04-08

The sync-system-instructions twins remove stale per-repo CLAUDE.md copies during the copy phase, closing the stale window before commit.

## [5.13.0] - 2026-04-08

CLAUDE.md left the sync file list and now deploys globally only, while AGENTS.md, GEMINI.md, and RULES.md became minimal redirects to the global file.

## [5.12.0] - 2026-04-08

Deploy stopped shipping the .claude.json template, which only wrote an empty mcpServers object and risked overwriting user config.

## [5.11.0] - 2026-04-08

CLAUDE.md was restructured from 6 sections into 4 by removing duplicated instructions, and the redirect files went back to repo-relative links.

## [5.10.0] - 2026-02-28

CLAUDE.md gained 5 protocol additions including baseline first and no skipped tests, and the statusline unified on one bash script for every platform.

## [5.9.0] - 2026-02-13

Windows opencode installs moved to bun because the official installer mishandles Windows paths, and the PowerShell profile gained flag passthrough and global function reload.

## [5.8.0] - 2026-02-12

Silent opencode update failures were fixed by stopping running processes, clearing npm shims, and probing the full binary path for version checks.

## [5.7.0] - 2026-02-11

Bootstrap and update scripts verify commands execute before counting tools as installed, so broken shims trigger reinstallation.

## [5.6.0] - 2026-02-08

The Windows gcc check now verifies gcc --version executes, so a broken Scoop shim triggers reinstallation.

## [5.5.0] - 2026-02-07

The update scripts gained a pip skip flag, Windows pip updates switched to python -m pip, and opencode version checks take the npm registry as truth.

## [5.4.0] - 2026-02-05

The hookify integration was removed entirely because its hook fired on every tool invocation and degraded performance.

## [5.3.14] - 2026-02-03

A Test-Command false positive that treated error output as truth was fixed by dropping the where.exe fallback, unblocking skipped installs like SQLite.

## [5.3.13] - 2026-02-03

The sqlite CLI joined bootstrap on all platforms, and the README dropped the deprecated skip update row.

## [5.3.12] - 2026-02-03

Windows bootstrap gained the GCC toolchain, winget upgrades pass --include-unknown, and the SkipUpdate parameter left both bootstrap scripts.

## [5.3.11] - 2026-02-01

CLAUDE.md dropped its XML tags for plain markdown sections, and the PostToolUse hooks were deprecated and replaced by per-language hookify rules.

## [5.3.10] - 2026-01-29

CLAUDE.md gained tool usage guidance preferring native built-in tools over plugin tools.

## [5.3.9] - 2026-01-28

deploy.ps1 skips the Scoop cygwin chmod that failed with Win32 error 487, and the PowerShell profile dropped the update alias that clashed with Scoop.

## [5.3.8] - 2026-01-25

Bootstrap gained mermaid-cli on all platforms and the Windows-only ComfyUI app through winget, with a gui_apps category in packages.yaml.

## [5.3.7] - 2026-01-24

The README core features were corrected against the implementation, from LSP counts to the platform badge and tested platforms.

## [5.3.6] - 2026-01-24

The README core features section moved to the top and was rebuilt with counts verified from the code.

## [5.3.5] - 2026-01-24

The README was reorganized with merged command sections, a dropped redundant Updating section, and manual zai-mcp-server patching instructions for Windows.

## [5.3.4] - 2026-01-24

The README was condensed from 950 to 286 lines by consolidating scattered docs, and 8 deprecated documentation files were removed.

## [5.3.3] - 2026-01-24

The yazi file manager joined bootstrap on all platforms with cd-on-exit shell wrappers and Windows file preview detection.

## [5.3.2] - 2026-01-24

Deploy automatically wraps npm LSP servers with cmd.exe on Windows, fixing the LSP spawn EINVAL issue idempotently.

## [5.3.1] - 2026-01-23

A scope shadowing bug in git-update-repos.ps1 was fixed with explicit script scope access.

## [5.3.0] - 2026-01-23

The Serena MCP server joined the OpenCode configs with uv installed by bootstrap, and deploy.ps1 gained a deep mcp merge with malformed section repair.

## [5.2.27] - 2026-01-23

CLAUDE.md cleanup closed all 17 unclosed XML sections and fixed a batch of misspellings and wording errors.

## [5.2.26] - 2026-01-22

CLAUDE.md converted its headers to XML tag format and gained a file handling section for documents, slides, spreadsheets, and PDFs.

## [5.2.25] - 2026-01-21

The update scripts stream all package manager output by default, and jdtls left Windows because Eclipse JDT.LS is unusable there.

## [5.2.24] - 2026-01-20

statusline.ps1 gained debug logging for context window troubleshooting, and update-all.ps1 returns from Main so dot-sourced terminals stay open.

## [5.2.23] - 2026-01-19

The Scoop Node.js package moved from nodejs-lts to nodejs, and the test infrastructure was removed as low value for a personal repo.

## [5.2.22] - 2026-01-18

update-all.ps1 upgrades every global pip package and gained registry-checked update sections for the Claude Code and OpenCode CLIs.

## [5.2.21] - 2026-01-17

Bootstrap phases print checking and up to date status for real-time visibility across every install category.

## [5.2.20] - 2026-01-17

A PowerShell statusline tracks the context window, git status counts, and session cost with color-coded warnings, registered automatically at deploy.

## [5.2.19] - 2026-01-17

Context7 moved to its remote HTTP endpoint, deploy.ps1 merges the OpenCode config while preserving user settings, and Claude config deployment became full directory recursion.

## [5.2.18] - 2026-01-17

WezTerm launches PowerShell 7 on Windows through platform detection, and deploy.ps1 ships the background image assets.

## [5.2.17] - 2026-01-17

Windows bootstrap installs WezTerm through winget, matching the other platforms, and CLAUDE.md documented the pwsh requirement.

## [5.2.16] - 2026-01-17

deploy.ps1 fixed the missing Windows Neovim and WezTerm config paths, and update-all.sh stopped reporting false CLI updates through registry version comparison.

## [5.2.15] - 2026-01-17

update-all.ps1 became a pure PowerShell 7 script absorbing the Windows variant, with winget and Scoop detection fixes.

## [5.2.14] - 2026-01-17

The Windows utility scripts became pure PowerShell 7 implementations, deploy.sh went Linux and macOS only, and both twins report already up to date accurately.

## [5.2.13] - 2026-01-17

Bootstrap configures PATH for the AI CLIs even when the install is skipped, so the binaries are findable in new terminals.

## [5.2.12] - 2026-01-17

OpenCode moved to its official installer with registry-aware skipping, npm version checks stopped reporting transitive versions, and 2 cleanup scripts arrived.

## [5.2.11] - 2026-01-13

sync-system-instructions hardcodes the required clone path, and the README now states the location requirement prominently.

## [5.2.10] - 2026-01-13

RULES.md redirects to CLAUDE.md, deploy.sh merges the user gitconfig, and the sync script handles a missing git identity.

## [5.2.9] - 2026-01-13

A documentation sweep corrected tool and test counts against the code and standardized the clone path and config names.

## [5.2.8] - 2026-01-13

sync-system-instructions stopped reporting success for pushes that did nothing, printing true commit and push status per repository.

## [5.2.7] - 2026-01-13

A set -e arithmetic bug that exited sync-system-instructions after the first repository was fixed, and the Claude CLI commit dependency became pure git.

## [5.2.6] - 2026-01-12

Bootstrap gained a distro-agnostic auto-correction system that removes and reinstalls 30+ packages from unknown sources, keeping system Python safe.

## [5.2.5] - 2026-01-12

PHP now installs with the curl extension Composer needs on every platform, so Composer stops falling back to slow HTTP.

## [5.2.4] - 2026-01-12

Rust build dependencies install even when rustup is already present, keeping pkg-config and OpenSSL headers available for cargo.

## [5.2.3] - 2026-01-12

Bootstrap installs pkg-config and the OpenSSL development headers before Rust so cargo packages with native dependencies compile.

## [5.2.2] - 2026-01-12

The update script runs rustup before cargo and auto-installs cargo-update so cargo package updates have their manager.

## [5.2.1] - 2026-01-12

Bootstrap installs cargo-update on every platform, and CLAUDE.md gained research and testing strategy sections.

## [5.2] - 2026-01-10

tree-sitter-cli joined bootstrap and Neovim auto-installs 32 parsers under the nvim-treesitter v2 API, fixing silent install failures.

## [5.1] - 2026-01-10

The default theme switched from gruvbox to rose-pine across all configs, treesitter highlighting was fixed for Neovim 0.11+, and deploy ships the WezTerm background assets.

## [5.0] - 2026-01-10

The Linux bootstrap was rewritten Homebrew-first for Ubuntu 26.04 LTS, with git hooks and Claude tooling moved to .config paths, per-platform opencode configs, new tests, and bashcov coverage.

## [4.4] - 2026-01-07

git-update-repos moved to the authenticated gh repo list so private repositories are included, replacing the public API curl logic.

## [4.3] - 2026-01-07

goimports stopped reinstalling through GOPATH normalization and exact PATH matching, and Ruby left the bootstrap as coverage moved to kcov only.

## [4.2] - 2026-01-03

PATH detection was fixed for Scoop, winget, and npm packages, and the test infrastructure stopped wiping User PATH registry entries.

## [4.1] - 2026-01-02

The README took real coverage measurements, gained a sequence diagram, and dropped the inline navigation links.

## [4.0] - 2026-01-02

The PowerShell scripts became thin wrappers over shared bash logic with paired entry points, a YAML config bridge, phase-based idempotent bootstrap, and expanded cross-platform testing.

## [3.3.3] - 2026-01-01

PowerShell syntax errors and alias conflicts in the bootstrap scripts were fixed, and the README was clarified.

## [3.3] - 2026-01-01

PowerShell syntax errors were fixed throughout the codebase, and the README was updated for clarity.

## [3.2] - 2026-01-01

The README sections were reorganized with numbering and section navigation.

## [3.1] - 2026-01-01

The Neovim keybindings docs were fixed, and Claude Code, hidden hotkey, and WezTerm sections joined the README.

## [3.0] - 2026-01-01

Version 3.0 brought the YAML config system, BATS and Pester testing, Conventional Commits hooks, Claude Code hooks, system instruction sync, and installation categories.

## [2.2] - 2025-12-31

The README documentation and the verbose output of the scripts were improved.

## [2.1] - 2025-12-31

update-all was refactored for modularity and maintainability, with better package manager detection.

## [2.0] - 2025-12-31

System prompts auto-distribute across all repositories for multiple AI assistants, with stronger commit validation and bootstrap improvements.

## [1.0] - 2025-12-30

Initial release with cross-platform deploy and bootstrap covering package managers, SDKs, LSP servers, linters, CLI tools, Neovim, git hooks, shell profiles, and utility scripts.
