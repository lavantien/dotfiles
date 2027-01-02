# dotfiles

[![Linux](https://img.shields.io/badge/Linux-FCC624?logo=linux&logoColor=black)](https://github.com/lavantien/dotfiles) [![Windows](https://img.shields.io/badge/Windows-0078D6?logo=windows&logoColor=white)](https://github.com/lavantien/dotfiles) [![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)

The repo deploys a Universal SWE dotfiles for both linux/windows. Neovim, wezterm/winterm, zsh/pwsh, git hooks, claudecode. Preconfig dev env bootstrap/deploy, 1 single command to update all packages, healthcheck, backup/restore, the maintenance scripts, and a typst books corpus used for offline grounding and as the opening book for the meta-harness. The supported platforms are Ubuntu 26.04+ and Windows 11 with pwsh7+. Bootstrap and deploy are idempotent, rerunning them converges the machine, this repo is the source of truth.

Here are some quick common prompts ready for yanking:

<details>
<summary>common prompts</summary>

> what's the progress? what's in flight? what's remaining? the current estimated time remaining to full finish in one number?
>
> ===
>
> the opening books corpus contain chapters that might be useful to our endeavor. now let build the task list for this plan and fan out subagents and start the development loop according to the prime directives and principles
>
> ===
>
> did our grand plan really maximize parallelism for subagent task distribution and minimize downtime? what are the other independent tasks that can start right away alongside and utilize the full to-be-wasted horse power? what's the progress til next step? and is there anything next based on the current state of the codebase and the roadmap that we can parallely tackling right now instead of idling and waiting?
>
> ===
>
> let push the accumulate changes so far since last version and publish as new github sub minor version. update remote repo's description and tags if needed
>
> ===
>
> audit the repo against our prime directives and universal principles and writing style
>
> add human-onboarding.md with full diagrams of systems and table of the logical evolution of the project and what/why/how/where/when tables of all points of interested. the goal is to most optimally and condensely transfer knowledge of the codebase, language features/libraries usages, techniques, and all the business logic to a human developer, so that they can have an accurate and comprehensive mental model of the project and how to actually adding or removing or improving features.

</details>

## Contents

- [Core features](#core-features)
- [Quick start](#quick-start)
- [Repo layout](#repo-layout)
- [Available commands](#available-commands)
- [Pipelines](#pipelines)
- [Tools matrix](#tools-matrix)
- [Hooks and config merging](#hooks-and-config-merging)
- [Neovim](#neovim)
- [Books corpus](#books-corpus)
- [Changelog](#changelog)
- [License](#license)

## Core features

The editor stack pairs Neovim 0.13+ with WezTerm. Neovim uses the builtin vim.pack manager with a committed lockfile, LSP and Treesitter setup, native completion, and the builtin directory browser. Bootstrap installs Neovim through the snap edge channel, which delivers the 0.13 nightlies, with a brew or apt fallback on hosts without snap. WezTerm runs the IosevkaTerm Nerd Font, which bootstrap installs on both platforms. The Rose Pine theme colors nvim, WezTerm, and the bat previews inside nvim.

Language tooling covers the servers and parsers enabled in `.config/nvim/init.lua` plus a CLI toolset installed by the bootstrap scripts: fzf, yazi, zoxide, bat, eza, lazygit, gh, ripgrep, fd, sqlite, tokei, btop, docker-compose, helm, and kubectl.

AI-native development covers Claude Code. The settings template enables the context7 and playwright plugins. One git pre-commit and commit-msg hook set serves both platforms and is described under hooks below. A statusline hook runs from one bash script on both platforms and is registered by the settings injection. Sessions ground offline on the books corpus described below.

Automation keeps safety: bootstrap and update-all are idempotent and safe to run multiple times, they auto-detect the environment and skip cleanly when a tool is unavailable, and timestamped backup and restore wrap major changes.

![neovim keybind map](docs/diagrams/01-neovim-keybinds.png)

## Quick start

> Required clone location: this repository must be cloned to `~/dev/github/dotfiles`.
>
> For Docker/Kubernetes setup, see [DOCKER_K8S.md](DOCKER_K8S.md).

### Linux

```bash
git clone https://github.com/lavantien/dotfiles.git ~/dev/github/dotfiles
cd ~/dev/github/dotfiles
chmod +x scripts/allow.sh && ./scripts/allow.sh
./bootstrap/bootstrap.sh
chsh -s $(which zsh)
exec zsh
```

### macOS

```bash
git clone https://github.com/lavantien/dotfiles.git ~/dev/github/dotfiles
cd ~/dev/github/dotfiles
chmod +x scripts/allow.sh && ./scripts/allow.sh
./bootstrap/bootstrap.sh
exec zsh
```

### Windows (PowerShell 7+)

```powershell
git clone https://github.com/lavantien/dotfiles.git $HOME/dev/github/dotfiles
cd $HOME/dev/github/dotfiles
.\bootstrap\bootstrap.ps1
. $PROFILE
```

### Verify installation

```bash
which n  # Should point to nvim
which lg  # Should point to lazygit
up  # Runs update-all
```

## Repo layout

| Entry         | Holds                                                                                                                                                                      |
| ------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `.claude/`    | Claude Code config: CLAUDE.md, BOOKS.md, settings templates, keybindings.json, statusline.sh, quality-check twins, tdd-guard, and books/ holding the typst corpus          |
| `.config/`    | Tool configs deployed to the XDG config dir: nvim (init.lua plus lockfile), wezterm, git hooks                                                                             |
| `.vscode/`    | VS Code settings                                                                                                                                                           |
| `assets/`     | WezTerm background wallpapers, deployed to ~/assets                                                                                                                        |
| `bootstrap/`  | bootstrap.sh and bootstrap.ps1, per-platform install scripts, and lib/ helpers                                                                                             |
| `books/`      | The published corpus volumes as PDFs, numbered 01 through 15 plus 17                                                                                                       |
| `data/`       | The film catalog in 5 tsv files, the collected ratings and the scores                                                                                                      |
| `docs/`       | puml sources with rendered pngs for the readme diagrams                                                                                                                    |
| `home/`       | Home-level configs: .bash_aliases, .zshrc, .gitconfig, Microsoft.PowerShell_profile.ps1, .dotfiles.config.yaml.example                                                     |
| `lib/`        | Shared script libraries: config parsing and JSON merge                                                                                                                     |
| `playground/` | Scratch space for one-off programs, committed with the work unless it holds secrets                                                                                        |
| `pipelines/`  | Python command pipelines run through uv: notebooks, the film list, documents, workbooks, slides, pictures, pdf files, the guard and the cache clean                        |
| `scripts/`    | Every maintenance script: allow, deploy, update, update-all, git-update-repos, sync-book, books-index, diagrams, healthcheck, backup, restore, uninstall, cleanup one-offs |

The root also carries README.md, CHANGELOG.md, DOCKER_K8S.md, LICENSE, the Makefile, the lint configs ruff.toml, selene.toml, typos.toml and vim.yml, git-clone-all.sh, a vendored gh utility kept at the root, and torrent_films.md, the film list that `films.render` writes.

## Available commands

`scripts/allow.sh` runs once after cloning and makes every tracked shell script executable. `bootstrap/bootstrap.sh` and `bootstrap/bootstrap.ps1` are the entry point for initial setup: they install package managers, SDKs, LSPs, and tools, then deploy configs. `scripts/deploy.sh` and `scripts/deploy.ps1` handle config and script deployment (Neovim, git hooks, gitconfig, shell, Claude Code settings, ~/dev scripts, books grounding), with their options listed under deploy options below. Deploy also migrates a legacy `~/.wezterm.lua` into `~/.config/wezterm/`.

Maintenance goes through `scripts/update-all.sh` and `scripts/update-all.ps1`, aliased `up`. They update the system package managers (apt, dnf, pacman, zypper, brew, snap, flatpak), the language managers (npm, yarn, pnpm, bun, gup, rustup, cargo, dotnet tools, pip, poetry, uv, composer, spin), and the AI CLIs (Neovim plugins and parsers, Claude Code). On Unix the npm step also removes invalid dot-prefixed global packages that npm cannot uninstall itself, and on Windows every manager section reports success only when all of its commands exit with code 0, the run stops before updating when free space on the temp or profile drive drops below 10 GB, and the elevated winget batch prints a live progress line with the completed command count, the elapsed time, and the latest winget output, and the line turns yellow when the batch makes no progress for 5 minutes. `scripts/update.sh` pulls the live configs (bash aliases, zshrc, gitconfig, wezterm config) back into the repo. `scripts/git-update-repos.sh` and `scripts/git-update-repos.ps1` clone or update every GitHub repo through the gh CLI, with `-u` for the username, `-d` for the base dir, and `-s` for SSH. `git-clone-all.sh` clones every repo of a GitHub user or org and is re-runnable to collect new repos and pull updates. `scripts/healthcheck.sh` and `scripts/healthcheck.ps1` verify tools, configs, and git hooks, with `--format json` emitting machine-readable results on stdout. `scripts/backup.sh` and `scripts/backup.ps1` create a timestamped backup before major changes and `scripts/restore.sh` and `scripts/restore.ps1` roll one back. `scripts/uninstall.sh` and `scripts/uninstall.ps1` remove deployed configs and keep installed packages.

Two Windows one-offs clean up package manager damage: `scripts/cleanup-npm-trash.ps1` removes invalid dot-prefixed npm global packages that npm cannot uninstall itself, and `scripts/cleanup-scoop-path.ps1` strips redundant scoop app paths from the user PATH while keeping the shims and nodejs.

Windows uses `.ps1` scripts. Linux/macOS uses `.sh` scripts.

Development gates run through make: `make check` runs the lint gate plus the bats suite, `make e2e-linux` runs the docker lifecycle harness and skips with a message when the docker daemon is down, and `make e2e-windows` runs the bootstrap dry run, a deploy against an isolated HOME, and the PSScriptAnalyzer pass. `make deploy-windows` runs `scripts/deploy.ps1` against the live HOME and `make bootstrap-windows` runs `bootstrap/bootstrap.ps1 -Y` against the live machine, both idempotent. `KNOWN_SHELLCHECK_ERRORS` in the Makefile carves known shellcheck debt out of the lint gate, format `file:SC code`, and each entry must be deleted when its owning fix lands so the gate never hides new errors.

### Bootstrap options

| Option          | Bash               | PowerShell        | Default                 |
| --------------- | ------------------ | ----------------- | ----------------------- |
| Non-interactive | `-y`, `--yes`      | `-Y`              | Prompt for confirmation |
| Dry-run         | `--dry-run`        | `-DryRun`         | Install everything      |
| Categories      | `--categories sdk` | `-Categories sdk` | full                    |
| Verbose         | `--verbose`        | `-VerboseMode`    | Show detailed output    |

### Update-all options

`--skip-pip` (bash) or `-SkipPip` (PowerShell) skips pip package updates to speed up the run. Use it through the alias as `up --skip-pip` or `up -SkipPip`.

### Deploy options

| Option                 | Bash            | PowerShell    | Purpose                                                             |
| ---------------------- | --------------- | ------------- | ------------------------------------------------------------------- |
| Skip config deployment | `--skip-config` | `-SkipConfig` | Deploy ~/dev scripts only, skip all config deployment               |
| Verbose file logging   | `--verbose`     | (always on)   | Log each copied file                                                |
| Pre-deploy backup      | `--backup`      | `-Backup`     | Force backup before deploy (also via `backup_before_deploy` config) |
| Help                   | `--help`        | (Get-Help)    | Show usage                                                          |

Both deploys write a `~/.dotfiles-installed` marker (timestamp, version, OS) read by uninstall. `-DotfilesDir` is a Windows-only parameter and `POWERSHELL_PROFILE_CONFIG` is a Windows-only environment variable. Bash derives the repo location from the script path and honors `XDG_CONFIG_HOME`.

### Installation categories

The categories are cumulative tiers. minimal covers package managers, git, and CLI tools only. sdk adds programming language SDKs. full adds all LSPs plus linters and formatters, and it is the default.

### Configuration (optional)

All scripts use hardcoded defaults by default (`categories: full`, interactive prompts).

```bash
cp home/.dotfiles.config.yaml.example ~/.dotfiles.config.yaml
vim ~/.dotfiles.config.yaml
./bootstrap/bootstrap.sh  # Auto-detects config
```

Configuration priority: command-line flags override the config file, and the config file overrides the hardcoded defaults.

| Setting                 | Values                                    | Default                              |
| ----------------------- | ----------------------------------------- | ------------------------------------ |
| categories              | minimal, sdk, full                        | full                                 |
| editor                  | nvim, vim, code, nano                     | (none)                               |
| terminal                | wezterm, alacritty, kitty                 | (none)                               |
| theme                   | rose-pine, rose-pine-dawn, rose-pine-moon | (none)                               |
| github_username         | your github username                      | git config user.name, else lavantien |
| base_dir                | path to git repos                         | ~/dev/github                         |
| auto_commit_changes     | true, false                               | false                                |
| auto_update_repos       | true, false                               | false                                |
| backup_before_deploy    | true, false                               | false                                |
| sign_commits            | true, false                               | false                                |
| default_branch          | branch name for new repos                 | main                                 |
| skip_packages           | comma or space separated package list     | (empty)                              |
| linux.package_manager   | auto, apt, dnf, pacman, zypper            | auto                                 |
| linux.display_server    | x11, wayland                              | (none)                               |
| windows.package_manager | scoop, winget, choco                      | scoop                                |
| macos.package_manager   | brew                                      | brew                                 |

### Health and troubleshooting

```bash
./scripts/healthcheck.sh

# JSON output (for CI/CD)
./scripts/healthcheck.sh --format json
```

If git hooks are not running, set `git config --global core.hooksPath ~/.config/git/hooks`. If the PowerShell execution policy blocks the scripts, run `Set-ExecutionPolicy -ExecutionPolicy RemoteSigned -Scope CurrentUser`. If Neovim plugins are not installing, run `:lua vim.pack.update()` in Neovim or press `<leader>u`. If zoxide is not jumping, use directories normally for a few days to let it learn.

## Pipelines

`pipelines/` is a Python 3.14 package of command line pipelines. A command runs through uv as `uv run --project pipelines python -m pipelines <command>`, and the first run creates `pipelines/.venv/` with the dependencies. The name of a command names its pipeline and often its step, as in `films.score`, and `pdf` and `pictures` take their step as a positional subcommand, as in `pictures chart`. Every command prints an entry line and an exit line with its exit code, and a failed step prints a line that names its cause.

| Command            | Input                                                                                            | Output                                                                          |
| ------------------ | ------------------------------------------------------------------------------------------------ | ------------------------------------------------------------------------------- |
| `clean`            | none                                                                                             | deletes the `pipelines-cache` folder in the temp folder of the operating system |
| `guard`            | the quota of the 5 hour plan window, the working set of the project processes, the progress logs | the 3 readings and the names of the triggers that fire                          |
| `notebook build`   | a cell plan, a Python file that lists the cells of a notebook as markdown or code                | an `.ipynb` file                                                                |
| `notebook run`     | an `.ipynb` file and an optional text file of answers                                            | the same notebook with the outputs of its cells                                 |
| `films.catalog`    | the 5 catalog files                                                                              | 1 count line per group                                                          |
| `films.facts`      | the 5 catalog files and Wikidata                                                                 | a tsv file with the facts of each row                                           |
| `films.imdb`       | the facts file and the IMDb ratings dataset                                                      | a tsv file with the rating and the votes of each row                            |
| `films.rt`         | the ratings file and the Rotten Tomatoes pages                                                   | a tsv file with the critics and audience scores                                 |
| `films.collect`    | `films.facts`, `films.imdb` and `films.rt` in 1 run                                              | `data/films/ratings.tsv`                                                        |
| `films.score`      | the ratings file                                                                                 | `data/films/scores.tsv`                                                         |
| `films.render`     | the scores file                                                                                  | `torrent_films.md`                                                              |
| `docx`             | a paper folder with `cover.md`, `references.md` and the section files under `sections/`          | a `.docx` file, a `.pdf` file and 1 png file per page                           |
| `xlsx`             | csv or tsv files                                                                                 | 1 workbook with 1 sheet per file                                                |
| `slides`           | a slide plan, a Python file that holds `slides`, a list with 1 dict per slide                    | a `.pptx` deck                                                                  |
| `pictures chart`   | a chart plan, a Python file that holds `charts`, a chart dict or a list of chart dicts           | 1 png file with 1 panel per chart                                               |
| `pictures fit`     | a picture and a box of pixels                                                                    | the same picture scaled down into the box                                       |
| `pictures extract` | a `.pptx` deck and slide numbers                                                                 | 1 file per embedded picture of the given slides                                 |
| `pictures diagram` | a PlantUML source file                                                                           | a png file                                                                      |
| `pdf export`       | a `.docx` file                                                                                   | a `.pdf` file                                                                   |
| `pdf handout`      | markdown files                                                                                   | 1 handout `.pdf` file per markdown file                                         |
| `pdf notebook`     | an `.ipynb` file                                                                                 | a `.pdf` file                                                                   |

`clean` takes `--cache-root` with another parent folder of the cache. `guard` takes `--progress-dir` with the folder of the progress logs and `--active` with the log file names to watch.

The notebook pipeline turns a cell plan into a notebook and runs it in place. `notebook run` takes `--answers` with a text file that feeds the `input` calls of the run, and `--timeout` with a limit in seconds, 600 by default.

The film pipeline keeps a catalog of science fiction and fantasy titles in `data/films/catalog/`, 1 tsv file per group: live action films, animated films, Japanese animated films, live action series and animated series. A row holds a title with its season, release date, outlet, IMDb id, Rotten Tomatoes id and status. A row without ids takes them from the Wikidata item of its title. `films.collect` reads the facts of each row from Wikidata, the rating and the vote count from the IMDb ratings dataset, and the critics and audience scores from the Rotten Tomatoes pages. `films.score` computes `torrent_score = IMDb rating x (RT / 100) ^ 0.25` with RT the critics score, or the audience score when no critics score exists, and a title passes at 6.35 or more. A title under 10,000 votes passes with the mark `few`. `--alpha`, `--audience-weight` and `--runtime-exponent` change the formula, and `--min-score` takes a finite number and `--min-votes` a whole number of 0 or more, so another value exits 2. `films.render` writes the passing titles in falling order of score, a title with another status than `ok` stays out of the document, then a second table follows with the titles that have no score and the data each one misses. The pipeline writes its tsv files with a tab between the cells and no quotes, and `films.imdb` downloads a damaged cached dataset again.

The docs pipeline turns a paper folder into a Word document. The folder holds `cover.md` with a `key: value` line per cover line, `references.md` with a `- key: entry` line per reference, and the section files under `sections/` in file name order. A section file holds headings of 1 to 3 marks, paragraphs with `"..."` for italic text and `**...**` for bold text, `[@key]` for a citation, `\newpage` before a heading that starts a new page, and `\figure{file|caption}`, `\table{file|caption}` and `\code{file|function|caption}` for a picture, a csv or tsv table and a function of a Python file. The command writes the document into the paper folder under the folder name, then updates the fields and the table of contents in Word and exports the pdf. `--out` names the document file, `--no-word` stops after the document file, and `--pages-dir` names a folder that receives 1 png per page, and `--language` sets the proofing language of every style, `vi-VN` by default. The Word step needs pwsh and Word, and a missing one stops the command with a line that names it.

The workbook pipeline turns csv or tsv files into 1 workbook with 1 sheet per file. A sheet carries the name of its file, a bold header row with a fill color, a frozen header row and a column width that fits the longest cell. A cell that holds an integer or a decimal becomes a number. `--out` names the workbook file, `tables.xlsx` beside the first file by default.

`slides` turns a slide plan into a `.pptx` deck with black slides in the Inter font. The plan is a Python file that holds `slides`, a list with 1 dict per slide. A slide holds `kind`, `title` and the content of its kind: `title`, `section`, `bullets`, `columns`, `table` and `picture`. The plan is checked before the first slide is built, a bad slide exits 2 and names the slide, and a missing picture exits 1 and names the path.

`pictures chart` draws the bar and line charts of a plan module into 1 png file, with 1 panel per chart. A chart holds `kind`, `title`, `labels`, `series` and an optional `ylabel`, and a series holds `name` and `values`. `pictures fit` scales a picture down until it fits inside the box of `--width` and an optional `--height`, keeps its ratio and never scales up. `pictures extract` writes the embedded pictures of the slides that `--slide` names into `--out-dir`, 1 file per picture, named after the deck, the slide and the position of the picture on the slide. `pictures diagram` renders a PlantUML source into a png file with the `plantuml` binary, and a missing binary stops the command with a line that names it.

`pdf` has 3 subcommands, and each needs Word. `pdf export` turns a `.docx` file into a pdf file through Word, which opens the file read only. `pdf handout` turns markdown files into handout pdf files through pandoc and Word, on A4 pages with 20 mm side margins and 5 mm top and bottom margins, and the header row of a table stays with the next row. `pdf notebook` prints a Jupyter notebook into a pdf file through pandoc and typst: a markdown cell as text, a code cell as a code block, a text output under the code and a png output as a picture. The title is `--title` or the first heading of the notebook. A missing tool stops the command with a line that names it.

The tests of the package run with `scripts/test-pipelines.ps1` or `scripts/test-pipelines.sh`, and each runs `uv run --project pipelines python -B -m unittest discover -s tests -t .` from the repository root. Ruff reads its settings from `ruff.toml` at the repository root.

## Tools matrix

Cells list what the bootstrap scripts install, what the git hooks invoke, and what ships with the SDKs the bootstrap installs. A dash means nothing installs or invokes it.

| Language              | LSP                      | Tester               | Formatter        | Linter                   | Type Check       |
| --------------------- | ------------------------ | -------------------- | ---------------- | ------------------------ | ---------------- |
| Bash                  | bashls                   | bats                 | shfmt            | shellcheck               | -                |
| PowerShell            | -                        | Pester               | Invoke-Formatter | PSScriptAnalyzer         | PSScriptAnalyzer |
| Go                    | gopls                    | go test              | gofmt, goimports | golangci-lint            | go vet           |
| Rust                  | rust-analyzer            | cargo test           | rustfmt          | clippy                   | cargo check      |
| Python                | pyright                  | pytest               | ruff, black      | ruff                     | mypy             |
| JavaScript/TypeScript | ts_ls                    | -                    | prettier         | eslint                   | tsc              |
| HTML                  | html                     | -                    | prettier         | -                        | -                |
| CSS/SCSS/SASS         | cssls                    | -                    | prettier         | stylelint                | -                |
| Svelte                | svelte                   | -                    | prettier         | -                        | svelte-check     |
| C/C++                 | clangd                   | Catch2 (Linux/macOS) | clang-format     | clang-tidy, cppcheck     | compiler         |
| C#                    | csharp_ls                | dotnet test          | dotnet format    | Roslyn analyzers         | dotnet build     |
| Java                  | jdtls (Linux/macOS only) | -                    | -                | checkstyle (Linux/macOS) | javac            |
| PHP                   | intelephense             | php                  | pint             | -                        | -                |
| Scala                 | metals                   | -                    | scalafmt         | scalafix                 | -                |
| Lua                   | lua_ls                   | busted (Linux/macOS) | stylua           | selene                   | -                |
| Typst                 | tinymist                 | built-in             | tinymist         | tinymist                 | -                |
| Dockerfile            | docker_language_server   | -                    | -                | hadolint                 | -                |
| Docker Compose        | docker_language_server   | -                    | prettier         | -                        | -                |
| Helm                  | helm_ls                  | -                    | prettier         | -                        | -                |
| Kubernetes YAML       | yamlls                   | kubectl              | prettier         | yamllint                 | -                |
| YAML                  | yamlls                   | -                    | prettier         | yamllint                 | -                |
| TOML                  | tombi                    | -                    | -                | -                        | -                |

The enabled servers and parsers are listed in `.config/nvim/init.lua`, which is the source of truth for the Neovim side.

### CLI tools

The everyday CLI set is fzf, yazi, zoxide, bat, eza, lazygit, gh, ripgrep, fd, sqlite, tokei, btop, docker-compose, helm, and kubectl. The install set also covers difftastic, jq, bats, unzip, oh-my-posh, and mermaid-cli, with the per-platform install lists living in `bootstrap/bootstrap.sh`, `bootstrap/platforms/`, and `bootstrap/bootstrap.ps1`. docker-compose on Windows comes with Docker Desktop, see [DOCKER_K8S.md](DOCKER_K8S.md).

### Diagram generation

mermaid-cli ships the `mmdc` command to generate Mermaid diagrams from the command line. plantuml renders the readme diagrams from the `docs/diagrams/` puml sources through `scripts/diagrams.sh` and `scripts/diagrams.ps1`, `make diagrams` refreshes the committed pngs.

### AI applications (Windows)

ComfyUI Desktop covers AI image generation and needs `comfy install` after bootstrap.

## Hooks and config merging

### Git hooks

One bash hook set serves both platforms: `.config/git/hooks/pre-commit` and `.config/git/hooks/commit-msg`. Deploy copies them to `~/.config/git/hooks`, sets `core.hooksPath` and `init.templatedir`, and prunes the retired `.ps1` twins from the deployed directory. Git for Windows runs the bash hooks through its bundled sh.

The pre-commit hook detects the project type from marker files (go.mod, Cargo.toml, package.json, and friends), formats, lints, and type checks the staged files, and re-stages what the formatters fixed.

The python checks run once per project on the staged `.py` files, and each tool receives the file names after `--`. The spell check also passes its file names after `--`, so a staged python file whose name starts with a dash reaches ruff, black, isort, and mypy. A staged `pyproject.toml` marks the project as python and stays out of the tool calls. The first ruff check runs with `--no-fix` so a project config cannot rewrite files on its own, and a ruff error that `ruff check --fix` cannot clear blocks the commit. The 3 ruff steps run with `--force-exclude`, so a staged file that the ruff config excludes keeps its bytes. When ruff is missing, black and isort do not read the ruff excludes. When ruff is not on PATH and the uv cache holds it, the hook runs ruff from the cache through `uvx --offline ruff` and downloads nothing at commit time. After a formatter rewrites a staged file, the hook stages only the files it rewrote and blocks the commit when a rewritten file also holds unstaged edits, and black and isort follow the same rule when ruff is neither on PATH nor in the uv cache. A failed fix, format, or staging step blocks the commit with a red line.

Rust checks resolve each staged `.rs` file to the nearest `Cargo.toml` above it and skip a file with no manifest. The C# check verifies the format and builds only the project above each staged file, because a whole tree `dotnet format` run stalls for tens of minutes on large monorepos. Extension-keyed checks run regardless of project type: shfmt and shellcheck on staged shell files, stylua and selene on lua, scalafmt on scala, pint on php, and a PSScriptAnalyzer pass through pwsh on Windows. Every formatter follows the rule of the python formatters and stages only the files it rewrote: shfmt, stylua, clang-format, gofmt, goimports, cargo fmt, prettier, spotless, pint, php-cs-fixer and scalafmt. A formatter that fails blocks the commit with a red line that names it and the failing files, the error text of a run over the whole project prints above that line, and a staged file that is missing from the work tree is no failure. Every check whose tool is missing goes into a `Skipped checks:` list, the last line reads `Commit allowed, N checks skipped, run each by hand.`, or `1 check skipped, run it by hand` for 1 entry, and `All checks passed!` prints only when no check was skipped. The spell check, shellcheck, selene and eslint output prints in full, and an eslint error blocks the commit. ruff prints its diagnostics and its fix count, never its own pass line, so `All checks passed!` comes from the hook alone. A skip line prints only with a staged file of the language, the node checks run once for the root and once for a `frontend` folder, and the skip list holds each line once. prettier, eslint and tsc resolve through `npx` inside the project in the npm offline mode, so a commit makes no request to the npm registry and a global install does not count. On Windows a tool installed as a `.bat` file only, such as scalafmt from coursier, is found under that name. shfmt, stylua, clang-format, gofmt, goimports, shellcheck and selene receive every file name after `--`, and cppcheck receives it with a `./` prefix, so a staged file whose name starts with a dash reaches its tool.

The commit-msg hook enforces Conventional Commits (feat, fix, docs, style, refactor, perf, test, build, ci, chore, revert, break, bump) with the subject capped at 100 characters, counted in codepoints so multibyte subjects measure correctly. The merge and revert skip reads the subject line only. The hook strips AI attribution trailers (Co-Authored-By and Generated with lines from Claude, Copilot, Cursor, and friends) before the merge skip, so merge commits get the strip too.

### Claude Code hooks

The statusline uses a unified bash script (`statusline.sh`) on both Linux and Windows (via Git Bash), registered in `~/.claude/settings.json` by the settings injection below.

Quality checks can be configured per-project using project-specific hooks or MCP servers.

### Claude Code settings injection

Deploy merges the committed `.claude/settings.template.json` into `~/.claude/settings.json` on every run, on both platforms:

The template is the source of truth: template values win for shared keys recursively at every level, live-only keys survive the merge, and a missing `settings.json` is created from the template. `env.ANTHROPIC_AUTH_TOKEN` is deliberately absent from the template so the live value survives. Linux/macOS uses jq with a python3 fallback and Windows uses native PowerShell JSON. Keys listed in `.claude/settings.retired.json` are deleted from the live file on every deploy. Each entry maps a dotted path to the reason and reference for its retirement, and entries should target leaf keys: retiring a parent path also removes live-only keys beneath it.

Deploy also copies `.claude/keybindings.json` to `~/.claude/keybindings.json` on both platforms. It binds `-` to `task:background` in the Task context, so pressing minus sends a foreground task to the background. Claude Code's built-in left-arrow background gesture is hardcoded in the terminal UI and cannot be rebound or disabled through the keybindings file, so it stays active next to the minus binding.

Injected top-level fields:

| Field                               | Template value                     | Purpose                                     |
| ----------------------------------- | ---------------------------------- | ------------------------------------------- |
| `env`                               | the variables in the table below   | API endpoint, models, limits, feature flags |
| `model`                             | `glm-5.4[1m]`                      | Default model                               |
| `statusLine`                        | `bash ~/.claude/statusline.sh`     | Statusline command                          |
| `enabledPlugins`                    | the plugins listed in the template | Plugin enablement                           |
| `alwaysThinkingEnabled`             | `true`                             | Extended thinking by default                |
| `autoUpdatesChannel`                | `latest`                           | Update channel                              |
| `tui`                               | `fullscreen`                       | Terminal UI mode                            |
| `skipDangerousModePermissionPrompt` | `true`                             | Skip dangerous-mode prompt                  |
| `teammateMode`                      | `auto`                             | Agent teams mode                            |
| `attribution`                       | `{commit: "", pr: ""}`             | No attribution lines in commits and PRs     |

Injected `env` variables:

| Variable                                   | Value                            | Purpose                                                               |
| ------------------------------------------ | -------------------------------- | --------------------------------------------------------------------- |
| `ANTHROPIC_BASE_URL`                       | `https://api.z.ai/api/anthropic` | API endpoint                                                          |
| `API_TIMEOUT_MS`                           | `3000000`                        | Request timeout                                                       |
| `CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC` | `1`                              | Disable telemetry traffic                                             |
| `CLAUDE_CODE_EXPERIMENTAL_AGENT_TEAMS`     | `1`                              | Enable agent teams                                                    |
| `CLAUDE_CODE_ENABLE_AUTO_MODE`             | `1`                              | Enable auto mode                                                      |
| `CLAUDE_CODE_AUTO_MODE_SERVER`             | `0`                              | Skip auto mode server eligibility checks                              |
| `CLAUDE_CODE_MAX_OUTPUT_TOKENS`            | `131072`                         | Max output tokens                                                     |
| `CLAUDE_AUTOCOMPACT_PCT_OVERRIDE`          | `48.5`                           | Autocompact trigger percentage (48.5% of the 1M window = 485k tokens) |
| `CLAUDE_CODE_AUTO_COMPACT_WINDOW`          | `1000000`                        | Autocompact context window                                            |
| `ANTHROPIC_DEFAULT_HAIKU_MODEL`            | `glm-5.4[1m]`                    | Haiku-class model override                                            |
| `ANTHROPIC_DEFAULT_SONNET_MODEL`           | `glm-5.4[1m]`                    | Sonnet-class model override                                           |
| `ANTHROPIC_DEFAULT_OPUS_MODEL`             | `glm-5.4[1m]`                    | Opus-class model override                                             |
| `CLAUDE_CODE_EFFORT_LEVEL`                 | `max`                            | Reasoning effort                                                      |
| `CLAUDE_CODE_SUBAGENT_MODEL`               | `glm-5.4[1m]`                    | Sub-agent model override                                              |

`enabledPlugins` enables the plugins listed in `.claude/settings.template.json`: the official LSP plugins and the workflow plugins such as feature-dev, code-review, superpowers, and claude-security.

Retired settings, deleted from the live file on deploy via `.claude/settings.retired.json`:

| Retired key                                       | Reason                                                                                                                                 | Reference                                                                |
| ------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------ |
| `env.CLAUDE_CODE_MAX_OUTPUT_TOKEN`                | Misspelling of the documented `CLAUDE_CODE_MAX_OUTPUT_TOKENS`, which the template now sets                                             | [env vars reference](https://code.claude.com/docs/en/env-vars)           |
| `enabledPlugins.remember@claude-plugins-official` | Unused plugin that only appeared in /plugin because a v5.28.1 template sync copied the live disable flag in                            | [plugins reference](https://code.claude.com/docs/en/plugins)             |
| `enabledPlugins.repomix-commands@repomix`         | Retired with the removal of repomix from the dotfiles tool set, so the next deploy deletes the entry that the template no longer holds | [settings reference](https://code.claude.com/docs/en/settings-reference) |
| `enabledPlugins.repomix-explorer@repomix`         | Retired with the removal of repomix from the dotfiles tool set, so the next deploy deletes the entry that the template no longer holds | [settings reference](https://code.claude.com/docs/en/settings-reference) |
| `enabledPlugins.repomix-mcp@repomix`              | Retired with the removal of repomix from the dotfiles tool set, so the next deploy deletes the entry that the template no longer holds | [settings reference](https://code.claude.com/docs/en/settings-reference) |

### Winget location-pinned upgrades (Windows)

Packages whose winget manifest requires an install location (`InstallLocationRequired`, currently `Blizzard.BattleNet`) are upgraded by `update-all.ps1` before `winget upgrade --all`. Each entry in the `$WingetLocationUpgrades` table at the top of `update-all.ps1` is upgraded with `--location`, which winget passes to the installer verbatim (`C:\Program Files (x86)\Battle.net` for Battle.net). The package also gets a non-blocking pin, so `winget upgrade --all` skips it and never prompts interactively for an install root. `installBehavior.defaultInstallRoot` is deliberately not used: winget appends the package ID to that root (`C:\...\Battle.net\Blizzard.BattleNet`), so no value can produce the real product folder. Entries that are not installed are skipped.

### Claude Code Windows LSP patching

npm-installed LSPs (typescript-language-server, pyright-langserver, intelephense) need `cmd.exe /c` wrapper. Auto-patches marketplace.json to fix `spawn EINVAL` errors. On Linux/macOS, deploy strips the same `cmd.exe` wrappers if a marketplace.json was carried over from a Windows machine.

### MCP server manual patching (Windows)

On Windows, MCP servers that use `npx` (like `zai-mcp-server`) also need the `cmd.exe /c` wrapper in `~/.claude.json`:

```json
"mcpServers": {
  "zai-mcp-server": {
    "command": "cmd.exe",
    "args": ["/c", "npx", "-y", "@z_ai/mcp-server"]
  }
}
```

This fixes the "Windows requires 'cmd /c' wrapper to execute npx" warning in MCP diagnostics.

### GUI applications post-installation

After bootstrap installs ComfyUI Desktop via winget on Windows, run `comfy install` to complete setup:

```powershell
comfy install
```

This installs required models and dependencies for AI image generation.

## Neovim

Leader key is Space.

Unmapped native keys stay live: `Q` toggles a multicursor (`[count]Q` places one per search match, `q=` follow mode, `gQ` restore, CTRL-L clears), `gc` and `gcc` comment, `v_an` and `v_in` grow or shrink the treesitter selection, `v_]N` and `v_[N` jump to sibling nodes, `v_al` and `v_il` select the buffer or line, and the LSP defaults `K`, `grn`, `gra`, `grr`, `gri`, `gO`, `grt`, `grx`, `[d`, `]d`, and `<C-W>d` work without any plugin.

<details>
<summary>Day-to-day usage guide</summary>

### Big picture

The config leans on the builtins. Neovim 0.13 itself does editing, completion, LSP, diagnostics, folding, commenting, multicursor, and file browsing. The small plugin set only fills gaps: fzf-lua for pickers, treesitter for parser installs, lspconfig for server definitions, rose-pine for color, the two preview plugins for documents, devicons for icons.

2 options change the daily rhythm more than any keybinding. Autosave is always on (`autowriteall` plus a `TextChanged` autocmd), files write themselves while you type, so you almost never run `:w` and `:q` is safe. Autoread with the 0.13 fs watcher reloads files changed underneath you by formatters, code generators, or another pane. Between the 2, buffer state and disk state stay in sync without manual saves.

### Getting around

`<leader>f` finds files, `<leader>z` live-greps the project as you type, `<leader>/` greps the current buffer. `<leader>e` and `<leader>n` are the catch-all pickers when you do not remember which specific one you need. Previews render through bat in the rose-pine theme. `-` opens the parent directory in the builtin dir browser, Enter edits, `-` again goes up. For heavier file management drop to yazi with `y` in the shell, which cd's on exit. `<leader>'` flips to the alternate file for the edit/test or header/impl ping-pong, `<leader>h` searches help tags, `<leader>k` lists every keymap.

### The edit loop

Completion is native and autotriggered: on an attached LSP buffer the menu pops as you type, nothing is preselected, typing fuzzy-filters in place. Walk entries with `C-n`/`C-p` and accept with `Enter`.

Renaming many spots is the 0.13 multicursor: `Q` adds a cursor on the word under the cursor, `Q` in visual mode cursors the selection, `[count]Q` drops a cursor on the next count matches, `CTRL-L` clears, `gQ` restores the last set. Edits on any cursor replicate everywhere. For a semantic rename prefer `grn`, which goes through LSP and catches references the parser understands.

Structural selection uses the treesitter text objects: `v_an` grows the selection to the next node up, `v_in` shrinks it, `v_]N`/`v_[N` jump between sibling nodes. `gc` comments lines or selections, `za`/`zR`/`zM` work folds since every filetype with a parser folds by syntax tree. `inccommand=split` gives live preview: type `:%s/old/new` and the split shows each match rewritten before you press Enter.

### The LSP loop

Enabled servers attach by filetype automatically, no `:LspStart`. Native keys handle the quick moves: `K` hover, `grn` rename, `gra` code action, `grr` references, `gri` implementations, `gO` symbol outline, `[d` and `]d` jump diagnostics, `<C-W>d` pops the diagnostic under the cursor. Leader pickers handle the rest with fzf previews: `<leader>j` definitions, `<leader>v` declarations, `<leader>r` references, `<leader>i` implementations, `<leader>s` document symbols, `<leader>w` live workspace symbols, `<leader>\` the all-in-one finder on the symbol under the cursor, `<leader>,` and `<leader>.` call hierarchy, `<leader>a` code actions, `<leader>b` format the buffer.

Diagnostics stay quiet: pause on a line for 1 second and its message expands underneath as virtual text, then collapses when you move. That is `updatetime` 1000 plus `virtual_lines.current_line`. For the backlog, `<leader>dd` lists document diagnostics, `<leader>dw` the workspace. YAML gets schema-aware completion and validation for kubernetes manifests, docker-compose files, and GitHub workflows. Values files under a `Chart.yaml` attach `helm_ls` on top of `yamlls`, and compose files attach `docker_language_server` the same way.

### The git loop

Read-only inspection lives in nvim: `<leader>gs` status, `<leader>gd` diff, `<leader>gl` blame, `<leader>gc` commits, `<leader>gh` hunks. Anything that mutates belongs to lazygit (`lg` in the shell). The split keeps nvim buffers from fighting the index state.

### Writing and documents

Typst: `<leader>pt` toggles the live preview, which re-renders in a browser pane on each keystroke. Markdown, HTML, and CSV use live-preview.nvim: `<leader>ps` starts, `<leader>pc` closes, `<leader>;` picks which preview to attach. Autosave writes, the preview re-renders, you never save manually.

### Upkeep

`<leader>u` updates all plugins and rewrites the deployed lockfile. After an intentional bump, copy the deployed `nvim-pack-lock.json` from nvim's config dir back to `.config/nvim/` in the repo and commit, the lockfile is the pin mechanism, there are no version pins in `init.lua`. `up` in the shell covers everything else including nvim itself and treesitter parsers. `<leader>x` after any config tweak re-sources in place.

</details>

| Keybinding   | Action                          |
| ------------ | ------------------------------- |
| `-`          | Open parent directory (builtin) |
| `<leader>q`  | Quit                            |
| `<leader>x`  | Write and source                |
| `<leader>'`  | Alternate file                  |
| `<leader>pt` | Toggle Typst preview            |
| `<leader>ps` | Start live preview              |
| `<leader>pc` | Close live preview              |
| `<leader>;`  | Pick live preview               |
| `<leader>b`  | LSP format                      |
| `<leader>u`  | Pack update                     |
| `<leader>e`  | FzfLua global                   |
| `<leader>n`  | FzfLua combine                  |
| `<leader>/`  | Grep current buffer             |
| `<leader>z`  | Live grep native                |
| `<leader>f`  | Files                           |
| `<leader>h`  | Help tags                       |
| `<leader>k`  | Keymaps                         |
| `<leader>l`  | Loclist                         |
| `<leader>m`  | Marks                           |
| `<leader>t`  | Quickfix                        |
| `<leader>gf` | Git files                       |
| `<leader>gs` | Git status                      |
| `<leader>gd` | Git diff                        |
| `<leader>gh` | Git hunks                       |
| `<leader>gc` | Git commits                     |
| `<leader>gl` | Git blame                       |
| `<leader>gb` | Git branches                    |
| `<leader>gt` | Git tags                        |
| `<leader>gk` | Git stash                       |
| `<leader>\`  | LSP finder                      |
| `<leader>dd` | LSP document diagnostics        |
| `<leader>dw` | LSP workspace diagnostics       |
| `<leader>,`  | LSP incoming calls              |
| `<leader>.`  | LSP outgoing calls              |
| `<leader>a`  | LSP code actions                |
| `<leader>s`  | LSP document symbols            |
| `<leader>w`  | LSP workspace symbols           |
| `<leader>r`  | LSP references                  |
| `<leader>i`  | LSP implementations             |
| `<leader>o`  | LSP type definitions            |
| `<leader>j`  | LSP definitions                 |
| `<leader>v`  | LSP declarations                |

## Books corpus

The corpus volumes are c-os-cloud, math, rust, go, java, csharp-net, javascript, python, lua, dsa, icpc, patterns-concurrency-distributed, infrastructure, kdd, game-systems, and interview-repertoire. `.claude/books/` carries each volume's typst sources (manifest.typ, book.typ, chapters, coverage), and the typst files are the source of truth. `books/` holds each volume as a published PDF under the authoring repo's NN-name numbering, so the set runs 01 through 15 plus 17, with 16 held by defense-cookbook. The exclude list in `scripts/books-index.json` keeps analysis, defense-cookbook, theme, and theme-demo out of the corpus. The math volume's proof chapter grounds proofs as machine-checkable data against the lean 4 formalization share of published research results, and the infrastructure testing arc names where every expected value comes from.

`scripts/sync-book.sh` and `scripts/sync-book.ps1` refresh `.claude/books/` from the private authoring repo at `~/dev/github/resume` when it exists and skip otherwise. Deploy follows the same split: with `~/dev/github/resume` present, the deployed CLAUDE.md grounds directly on it, without it, deploy mirrors `.claude/books/` into `~/.claude/books` as is and CLAUDE.md grounds there. Implementation code behind the books (samples, capstones, api projects) falls back to the private repo.

`scripts/books-index.sh` and `scripts/books-index.ps1` regenerate `.claude/BOOKS.md`, the appendix table inside `.claude/CLAUDE.md`, and the reference table below from the corpus manifests plus `scripts/books-index.json`. `make books-sync` runs the corpus mirror and the index regen in one step through the bash twins, run it after corpus or annotation changes, then redeploy.

<!-- BEGIN books readme table -->

| book                                                                                     | scope                                                                            | capstone                                 | walkthroughs                                                                                                                                                                                                                                                  |
| ---------------------------------------------------------------------------------------- | -------------------------------------------------------------------------------- | ---------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| c23: the language, the machine, and the cloud (c-os-cloud)                               | llvm/clang 23, the operating system, terraform, aws, gcp, and a service          | particle kernel and row cruncher (ch 21) | cloud model through multi-cloud practice (ch 22 to 27), one service build: http kernel, auth, store, cache, limits, observability, ship, test suite (ch 28 to 40)                                                                                             |
| mathematics for programmers (math)                                                       | trigonometry to monads in c23, with a physics game capstone                      | the arena game in 3 parts                | sparse matrix systems, iterative solvers and conditioning (ch 23)                                                                                                                                                                                             |
| rust 1.99 (rust)                                                                         | a complete language manual                                                       | async runtime from scratch               | http service build kernel to suite (ch 19 to 31), async runtime capstone (ch 32), appendices: keywords, stdlib, sources (ch 33)                                                                                                                               |
| go 1.27 (go)                                                                             | a complete language manual                                                       | concurrent crawler, indexer, and web ui  | http kernel service build (ch 18 to 29) with its test suite (ch 30), numerical statistics, fitting, and the offline engine with its js twin (ch 31 to 33)                                                                                                     |
| java 27 (java)                                                                           | a complete language manual                                                       | the line clone                           | the version ladder from java 8 to java 27 (ch 2), http service build kernel to suite (ch 19 to 31), the line clone capstone (ch 32)                                                                                                                           |
| c# 15, f# 11, and .net 11 (csharp-net)                                                   | a complete c# manual with an f# tour                                             | a small language interpreter             | f# 11 tour (ch 19 to 21), api service build: kernel through ship it and test suite (ch 22 to 34)                                                                                                                                                              |
| javascript es2026 and typescript 7 (javascript)                                          | a complete manual for two layers                                                 | the query engine, microfrontend          | web service, kernel to test suite (ch 23 to 35), typed service layer and suite (ch 36 to 37)                                                                                                                                                                  |
| python 3.14 (python)                                                                     | a complete language manual                                                       | ingest and analysis pipeline in 2 parts  | data stack (ch 23 to 26), http service kernel to suite (ch 27 to 39)                                                                                                                                                                                          |
| lua 5.5 (lua)                                                                            | a complete language manual                                                       | auto chess, human versus bot             | stdlib tour (ch 11 to 13), c embedding with ffi and allegro (ch 17 to 18), http service kernel to suite (ch 19 to 31)                                                                                                                                         |
| practical data structures and algorithms (dsa)                                           | an engineering handbook in eight languages                                       | storage engine toolkit                   | geometry and lattices (ch 23 to 24), interpreter build (ch 26 to 27), big arithmetic (ch 28 to 29), fine-grained speedups via sparse matrix multiplication (ch 43)                                                                                            |
| the icpc world finals (icpc)                                                             | six finals, eight languages, first principles                                    | none: six world finals walkthroughs      | language toolboxes (ch 3 to 9), six world finals walkthroughs (ch 10 to 15)                                                                                                                                                                                   |
| design patterns, concurrency, and distributed systems (patterns-concurrency-distributed) | an engineering handbook                                                          | raft replicated configuration service    | go pattern catalog (ch 2 to 5), concurrency arc (ch 6 to 9), distributed arc (ch 10 to 15)                                                                                                                                                                    |
| infrastructure: docker, databases, and testing (infrastructure)                          | an engineering handbook                                                          | chat and notifications stack in 2 parts  | docker arc (ch 1 to 5), sqlite arc (ch 6 to 10), duckdb engine pair (ch 11 to 12), messaging arc (ch 14 to 15), testing arc (ch 16 to 18)                                                                                                                     |
| knowledge discovery (kdd)                                                                | from preprocessing to self-organizing maps in c23, with a go and duckdb capstone | go and duckdb kdd pipeline               | preprocessing arc (ch 2 to 10), classifier arc (ch 13 to 24), association rules arc (ch 25 to 30), clustering arc (ch 31 to 36), rough sets (ch 41 to 43), som (ch 44 to 46)                                                                                  |
| game systems and architecture (game-systems)                                             | an engineering handbook                                                          | the battle engine in 4 parts             | campaign content arc (ch 14 to 17), ecs theory into a c# implementation (ch 2 to 3)                                                                                                                                                                           |
| the interview repertoire (interview-repertoire)                                          | working answers for frequent questions                                           | none: worked interview builds            | react arc (ch 11 to 14), go build arc: rest apis, storefront, jetstream pipelines (ch 20 to 22), classics (ch 5 to 6), algorithms (ch 3 to 4 and 23 to 24), 1 billion row handling: the 1brc in 9 stdlib lanes from c to sqlite, 24 measured variants (ch 41) |

<!-- END books readme table -->

## Changelog

See [CHANGELOG.md](CHANGELOG.md) for version history and changes.

## License

MIT
