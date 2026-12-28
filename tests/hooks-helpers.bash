#!/usr/bin/env bash

REPO_ROOT="$(cd "$BATS_TEST_DIRNAME/.." && pwd)"
HOOKS_DIR="$REPO_ROOT/.config/git/hooks"
REPO=""

setup_hook_repo() {
	[ -z "$REPO" ] || rm -rf "$REPO"
	REPO="$(mktemp -d)"
	git -C "$REPO" init -q
	git -C "$REPO" config user.name "Hook Tester"
	git -C "$REPO" config user.email "hook-test@example.invalid"
	if command -v cygpath >/dev/null 2>&1; then
		git -C "$REPO" config core.hooksPath "$(cygpath -m "$HOOKS_DIR")"
	else
		git -C "$REPO" config core.hooksPath "$HOOKS_DIR"
	fi
	echo hi >"$REPO/file.txt"
	git -C "$REPO" add file.txt
}

teardown() {
	[ -z "$REPO" ] || rm -rf "$REPO"
}

skip_unless_pwsh() {
	command -v pwsh >/dev/null 2>&1 || skip "pwsh not installed"
}

skip_unless_windows() {
	case "$(uname -s)" in
	MINGW* | MSYS* | CYGWIN*) return ;;
	*) skip "windows only" ;;
	esac
}

skip_unless_ruff() {
	if command -v ruff >/dev/null 2>&1; then
		return
	fi
	if command -v uvx >/dev/null 2>&1 && uvx --offline ruff --version >/dev/null 2>&1; then
		return
	fi
	skip "ruff not installed and not in the uv cache"
}

assert_summary_reached() {
	[[ "$output" == *"Pre-commit checks failed"* ]] || {
		echo "the hook stopped before its summary:"
		printf '%s\n' "$output"
		return 1
	}
}

assert_output_holds() {
	local text=$1 line
	shift
	for line in "$@"; do
		[[ "$text" == *"$line"* ]] || {
			echo "the hook did not print: $line"
			printf '%s\n' "$text"
			return 1
		}
	done
}

commit_with_stubbed_tools() {
	local gitdir
	gitdir="$(dirname "$(command -v git)")"
	env PATH="$1:/usr/bin:$gitdir" git -C "$REPO" commit -q -m "fix: run the hook with stubbed tools"
}

comment_lines() {
	awk '
		{
			line = $0
			for (i = 1; i <= length(line); i++) {
				c = substr(line, i, 1)
				if (quote == "\047") {
					if (c == "\047") quote = ""
				} else if (quote == "\042") {
					if (c == "\\") i++
					else if (c == "\042") quote = ""
				} else if (c == "\047" || c == "\042") {
					quote = c
				} else if (c == "\\") {
					i++
				} else if (c == "#" && !(FNR == 1 && i == 1 && substr(line, 2, 1) == "!") && (i == 1 || substr(line, i - 1, 1) ~ /[ \t;()&|<>]/)) {
					print FNR ":" line
					next
				}
			}
		}' "$1"
}

write_stub() {
	local dir=$1 name=$2
	shift 2
	mkdir -p "$dir"
	printf '#!/usr/bin/env bash\n' >"$dir/$name"
	printf '%s\n' "$@" >>"$dir/$name"
	chmod +x "$dir/$name"
}

write_formatter_stub() {
	mkdir -p "$1"
	printf '%s\n' \
		'#!/usr/bin/env bash' \
		'name="${0##*/}"' \
		'check=0' \
		'if [ "$name" = ruff ]; then' \
		'	[ "$1" = format ] || exit 0' \
		'	shift' \
		'elif [ "$1" = --check ] || [ "$1" = --check-only ]; then' \
		'	check=1' \
		'fi' \
		'for arg in "$@"; do' \
		'	if [ "$arg" = -- ]; then' \
		'		list=1' \
		'	elif [ -n "$list" ]; then' \
		'		files+=("$arg")' \
		'	elif [ "$arg" != --check ] && [ "$arg" != --check-only ] && { [ "$arg" != --force-exclude ] || [ "$name" = isort ]; }; then' \
		'		echo "stub $name received $arg before --" >&2' \
		'		exit 3' \
		'	fi' \
		'done' \
		'for f in "${files[@]}"; do' \
		'	if [ "$check" = 1 ]; then' \
		'		grep -q "^$name = 1$" "$f" || exit 1' \
		'	else' \
		'		[ -z "$STUB_FAIL" ] || exit 2' \
		'		printf "%s = 1\\n" "$name" >>"$f"' \
		'	fi' \
		'done' \
		>"$1/$2"
	chmod +x "$1/$2"
}
