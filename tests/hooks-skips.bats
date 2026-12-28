#!/usr/bin/env bash

load hooks-helpers

strip_colors() {
	printf '%s\n' "$1" | sed $'s/\033\\[[0-9;]*m//g'
}

last_line() {
	printf '%s\n' "$1" | tail -n 1
}

line_count() {
	printf '%s\n' "$1" | grep -c -F -x -- "$2" || true
}

skip_line_count() {
	printf '%s\n' "$1" | grep -c '^- ' || true
}

commit_empty_with_stubbed_tools() {
	local gitdir
	gitdir="$(dirname "$(command -v git)")"
	env PATH="$1:/usr/bin:$gitdir" git -C "$REPO" commit -q --allow-empty -m "fix: empty commit"
}

write_quiet_ruff_stub() {
	write_stub "$1" ruff \
		'if [ "$1" != check ]; then' \
		'	exit 0' \
		'fi' \
		'for arg in "$@"; do' \
		'	[ "$arg" != --quiet ] || exit 0' \
		'done' \
		'echo "All checks passed!"' \
		'exit 0'
}

@test "a php file with no php tool lists the 3 php skips" {
	setup_hook_repo
	printf '{}\n' >"$REPO/composer.json"
	printf '<?php\n' >"$REPO/page.php"
	git -C "$REPO" add composer.json page.php
	local stubbin="$BATS_TEST_TMPDIR/nobin"
	mkdir -p "$stubbin"
	write_stub "$stubbin" typos 'exit 0'
	run commit_with_stubbed_tools "$stubbin"
	[ "$status" -eq 0 ] || { echo "exit $status: $output"; false; }
	local plain
	plain="$(strip_colors "$output")"
	local want=$'Skipped checks:\n- pint and php-cs-fixer not found on PATH or in vendor/bin, php format skipped\n- phpstan not found in vendor/bin, php static analysis skipped\n- psalm not found in vendor/bin, php static analysis skipped\nCommit allowed, 3 checks skipped, run each by hand.'
	[ "$(printf '%s\n' "$plain" | tail -n 5 | sort)" = "$(printf '%s\n' "$want" | sort)" ] || {
		echo "the hook did not end with the 3 php skip lines:"
		printf '%s\n' "$plain"
		return 1
	}
	[ "$(skip_line_count "$plain")" = 3 ] || {
		echo "the hook printed another skip line:"
		printf '%s\n' "$plain"
		return 1
	}
}

@test "a php file with the vendor pint prints no format skip" {
	setup_hook_repo
	printf '{}\n' >"$REPO/composer.json"
	printf '<?php\n' >"$REPO/page.php"
	git -C "$REPO" add composer.json page.php
	write_stub "$REPO/vendor/bin" pint 'exit 0'
	local stubbin="$BATS_TEST_TMPDIR/nobin"
	mkdir -p "$stubbin"
	write_stub "$stubbin" typos 'exit 0'
	run commit_with_stubbed_tools "$stubbin"
	[ "$status" -eq 0 ] || { echo "exit $status: $output"; false; }
	local plain
	plain="$(strip_colors "$output")"
	assert_output_holds "$plain" "Running Laravel Pint..." "Commit allowed, 2 checks skipped, run each by hand."
	[[ "$plain" != *"php format skipped"* ]] || {
		echo "the hook printed a format skip beside the vendor pint:"
		printf '%s\n' "$plain"
		return 1
	}
}

@test "a php file with the global pint prints no skip line" {
	setup_hook_repo
	printf '{}\n' >"$REPO/composer.json"
	printf '<?php\n' >"$REPO/page.php"
	git -C "$REPO" add composer.json page.php
	write_stub "$REPO/vendor/bin" phpstan 'exit 0'
	write_stub "$REPO/vendor/bin" psalm 'exit 0'
	local stubbin="$BATS_TEST_TMPDIR/phpbin"
	write_stub "$stubbin" typos 'exit 0'
	write_stub "$stubbin" pint 'exit 0'
	run commit_with_stubbed_tools "$stubbin"
	[ "$status" -eq 0 ] || { echo "exit $status: $output"; false; }
	local plain
	plain="$(strip_colors "$output")"
	assert_output_holds "$plain" "Running PHPStan..." "Running Psalm..." "Running pint..."
	[[ "$plain" != *"skipped"* ]] || {
		echo "the hook printed a skip line beside the global pint:"
		printf '%s\n' "$plain"
		return 1
	}
	[ "$(last_line "$plain")" = "All checks passed!" ] || {
		echo "the hook did not end with its pass line:"
		printf '%s\n' "$plain"
		return 1
	}
}

@test "java skip lines print only with a staged java file" {
	setup_hook_repo
	printf '<project>\n</project>\n' >"$REPO/pom.xml"
	git -C "$REPO" add pom.xml
	local stubbin="$BATS_TEST_TMPDIR/nobin"
	mkdir -p "$stubbin"
	write_stub "$stubbin" typos 'exit 0'
	run commit_with_stubbed_tools "$stubbin"
	[ "$status" -eq 0 ] || { echo "exit $status: $output"; false; }
	local plain
	plain="$(strip_colors "$output")"
	[[ "$plain" != *"java format skipped"* && "$plain" != *"maven checks skipped"* ]] || {
		echo "the hook printed a java skip line without a staged java file:"
		printf '%s\n' "$plain"
		return 1
	}
	[[ "$plain" != *"=== Java ==="* ]] || {
		echo "the hook printed the Java header without a staged java file:"
		printf '%s\n' "$plain"
		return 1
	}
	[ "$(last_line "$plain")" = "All checks passed!" ] || {
		echo "the hook did not end with its pass line:"
		printf '%s\n' "$plain"
		return 1
	}
}

@test "a scala skip line prints only with a staged scala file" {
	setup_hook_repo
	printf 'name := "probe"\n' >"$REPO/build.sbt"
	git -C "$REPO" add build.sbt
	local stubbin="$BATS_TEST_TMPDIR/nobin"
	mkdir -p "$stubbin"
	write_stub "$stubbin" typos 'exit 0'
	run commit_with_stubbed_tools "$stubbin"
	[ "$status" -eq 0 ] || { echo "exit $status: $output"; false; }
	local plain
	plain="$(strip_colors "$output")"
	[[ "$plain" != *"scala compile check skipped"* ]] || {
		echo "the hook printed a scala skip line without a staged scala file:"
		printf '%s\n' "$plain"
		return 1
	}
	[[ "$plain" != *"=== Scala ==="* ]] || {
		echo "the hook printed the Scala header without a staged scala file:"
		printf '%s\n' "$plain"
		return 1
	}
	[ "$(last_line "$plain")" = "All checks passed!" ] || {
		echo "the hook did not end with its pass line:"
		printf '%s\n' "$plain"
		return 1
	}
}

@test "an empty commit in a node project prints no skip line" {
	setup_hook_repo
	echo '{}' >"$REPO/package.json"
	git -C "$REPO" add package.json
	local stubbin="$BATS_TEST_TMPDIR/nobin"
	mkdir -p "$stubbin"
	write_stub "$stubbin" typos 'exit 0'
	run commit_with_stubbed_tools "$stubbin"
	[ "$status" -eq 0 ] || { echo "exit $status: $output"; false; }
	run commit_empty_with_stubbed_tools "$stubbin"
	[ "$status" -eq 0 ] || { echo "exit $status: $output"; false; }
	local plain
	plain="$(strip_colors "$output")"
	[[ "$plain" != *"skipped"* ]] || {
		echo "the hook printed a skip line on an empty commit:"
		printf '%s\n' "$plain"
		return 1
	}
	[ "$(last_line "$plain")" = "All checks passed!" ] || {
		echo "the hook did not end with its pass line:"
		printf '%s\n' "$plain"
		return 1
	}
}

@test "a root and a frontend package list each skip line once" {
	setup_hook_repo
	echo '{}' >"$REPO/package.json"
	mkdir -p "$REPO/frontend"
	echo '{}' >"$REPO/frontend/package.json"
	echo 'const a = 1' >"$REPO/a.js"
	echo 'const b = 2' >"$REPO/frontend/b.js"
	git -C "$REPO" add package.json a.js frontend/package.json frontend/b.js
	local stubbin="$BATS_TEST_TMPDIR/nobin"
	mkdir -p "$stubbin"
	write_stub "$stubbin" typos 'exit 0'
	run commit_with_stubbed_tools "$stubbin"
	[ "$status" -eq 0 ] || { echo "exit $status: $output"; false; }
	local plain text n
	plain="$(strip_colors "$output")"
	for text in "prettier not found in the project, javascript and typescript format skipped" \
		"eslint not found in the project, javascript and typescript lint skipped"; do
		n="$(printf '%s\n' "$plain" | grep -o -F -- "$text" | wc -l)"
		[ "$n" -eq 1 ] || {
			echo "the hook printed the skip line $n times: $text"
			printf '%s\n' "$plain"
			return 1
		}
	done
	[ "$(skip_line_count "$plain")" = 2 ] || {
		echo "the hook printed another skip line:"
		printf '%s\n' "$plain"
		return 1
	}
	[ "$(last_line "$plain")" = "Commit allowed, 2 checks skipped, run each by hand." ] || {
		echo "the hook did not end with its summary for 2 skips:"
		printf '%s\n' "$plain"
		return 1
	}
}

@test "the node checks run once in each package folder" {
	setup_hook_repo
	echo '{}' >"$REPO/package.json"
	mkdir -p "$REPO/frontend"
	echo '{}' >"$REPO/frontend/package.json"
	echo 'const a = 1' >"$REPO/a.js"
	echo 'const b = 2' >"$REPO/frontend/b.js"
	git -C "$REPO" add package.json a.js frontend/package.json frontend/b.js
	local stubbin="$BATS_TEST_TMPDIR/nodebin" log="$BATS_TEST_TMPDIR/npx.log" root
	write_stub "$stubbin" npx 'printf "%s %s\\n" "$PWD" "$*" >>"$NPX_LOG"' 'exit 0'
	write_stub "$stubbin" typos 'exit 0'
	: >"$log"
	export NPX_LOG="$log"
	run commit_with_stubbed_tools "$stubbin"
	[ "$status" -eq 0 ] || { echo "exit $status: $output"; false; }
	root="$(cd "$(git -C "$REPO" rev-parse --show-toplevel)" && pwd)"
	[ "$(grep -c -F -- ' prettier --version' "$log")" = 2 ] || {
		echo "the hook did not look for prettier once per package folder:"
		cat "$log"
		return 1
	}
	grep -q -x -F -- "$root --no-install prettier --version" "$log" || {
		echo "npx never ran in the root folder $root:"
		cat "$log"
		return 1
	}
	grep -q -x -F -- "$root/frontend --no-install prettier --version" "$log" || {
		echo "npx never ran in the frontend folder $root/frontend:"
		cat "$log"
		return 1
	}
}

@test "every npx call runs in the npm offline mode" {
	setup_hook_repo
	echo '{}' >"$REPO/package.json"
	echo '{}' >"$REPO/tsconfig.json"
	echo 'const a = 1' >"$REPO/a.js"
	git -C "$REPO" add package.json tsconfig.json a.js
	local stubbin="$BATS_TEST_TMPDIR/nodebin" log="$BATS_TEST_TMPDIR/npx.log" line bad="" call
	write_stub "$stubbin" npx \
		'printf "offline=%s %s\\n" "$npm_config_offline" "$*" >>"$NPX_LOG"' \
		'[ "$*" != "--no-install prettier --check ." ] || exit 1' \
		'exit 0'
	: >"$log"
	export NPX_LOG="$log"
	run commit_with_stubbed_tools "$stubbin"
	[ "$status" -eq 0 ] || { echo "exit $status: $output"; false; }
	assert_output_holds "$output" "Running Prettier..." "Files formatted with Prettier." "Running ESLint..."
	while IFS= read -r line; do
		case "$line" in
		offline=true\ --no-install\ *) ;;
		*) bad="$bad [$line]" ;;
		esac
	done <"$log"
	[ -z "$bad" ] || { echo "npx ran outside the npm offline mode:$bad"; return 1; }
	for call in "prettier --version" "prettier --check ." "prettier --write ." "eslint --version" "eslint ." "tsc --version" "tsc --noEmit"; do
		grep -q -x -F -- "offline=true --no-install $call" "$log" || {
			echo "npx never got the call $call in the npm offline mode:"
			cat "$log"
			return 1
		}
	done
}

@test "the prettier and eslint skip lines name the project" {
	setup_hook_repo
	echo '{}' >"$REPO/package.json"
	echo 'const a = 1' >"$REPO/a.js"
	git -C "$REPO" add package.json a.js
	local stubbin="$BATS_TEST_TMPDIR/nobin"
	mkdir -p "$stubbin"
	write_stub "$stubbin" typos 'exit 0'
	run commit_with_stubbed_tools "$stubbin"
	[ "$status" -eq 0 ] || { echo "exit $status: $output"; false; }
	local plain
	plain="$(strip_colors "$output")"
	assert_output_holds "$plain" \
		"- prettier not found in the project, javascript and typescript format skipped" \
		"- eslint not found in the project, javascript and typescript lint skipped" \
		"Commit allowed, 2 checks skipped, run each by hand."
	[[ "$plain" != *"or on PATH, javascript"* ]] || {
		echo "a skip line still names the PATH for a tool that only counts inside the project:"
		printf '%s\n' "$plain"
		return 1
	}
}

@test "ruff prints no pass line of its own" {
	setup_hook_repo
	: >"$REPO/requirements.txt"
	printf 'print("hi")\n' >"$REPO/app.py"
	printf 'print("bye")\n' >"$REPO/b.py"
	git -C "$REPO" add requirements.txt app.py
	local ruffbin="$BATS_TEST_TMPDIR/ruffbin" nobin="$BATS_TEST_TMPDIR/nobin" mypybin="$BATS_TEST_TMPDIR/mypybin"
	mkdir -p "$nobin" "$mypybin"
	write_stub "$nobin" typos 'exit 0'
	write_quiet_ruff_stub "$ruffbin"
	write_stub "$mypybin" mypy 'exit 0'
	run commit_with_stubbed_tools "$ruffbin:$nobin"
	[ "$status" -eq 0 ] || { echo "exit $status: $output"; false; }
	local plain
	plain="$(strip_colors "$output")"
	assert_output_holds "$plain" "Running ruff check..." "Running ruff format..." \
		"- mypy not found on PATH, python type check skipped" \
		"Commit allowed, 1 check skipped, run it by hand."
	[[ "$plain" != *"All checks passed!"* ]] || {
		echo "the hook printed a pass line over a skipped check:"
		printf '%s\n' "$plain"
		return 1
	}
	git -C "$REPO" add b.py
	run commit_with_stubbed_tools "$ruffbin:$mypybin:$nobin"
	[ "$status" -eq 0 ] || { echo "exit $status: $output"; false; }
	plain="$(strip_colors "$output")"
	[ "$(line_count "$plain" 'All checks passed!')" = 1 ] || {
		echo "the hook did not print its pass line exactly once:"
		printf '%s\n' "$plain"
		return 1
	}
	[ "$(last_line "$plain")" = "All checks passed!" ]
}

@test "go without gofmt and goimports prints a format skip line" {
	setup_hook_repo
	printf 'module probe\n\ngo 1.21\n' >"$REPO/go.mod"
	printf 'package main\n\nfunc main() {}\n' >"$REPO/a.go"
	git -C "$REPO" add go.mod a.go
	local stubbin="$BATS_TEST_TMPDIR/gobin"
	write_stub "$stubbin" go 'exit 0'
	write_stub "$stubbin" typos 'exit 0'
	run commit_with_stubbed_tools "$stubbin"
	[ "$status" -eq 0 ] || { echo "exit $status: $output"; false; }
	local plain
	plain="$(strip_colors "$output")"
	assert_output_holds "$plain" "- gofmt and goimports not found on PATH, go format skipped" \
		"- golangci-lint not found on PATH, go lint skipped" \
		"Commit allowed, 2 checks skipped, run each by hand."
	[[ "$plain" != *"Running go fmt..."* ]] || {
		echo "the hook announced a format run without a formatter:"
		printf '%s\n' "$plain"
		return 1
	}
}

@test "an isort without black prints a line for black" {
	setup_hook_repo
	: >"$REPO/requirements.txt"
	printf 'print("hi")\n' >"$REPO/app.py"
	git -C "$REPO" add requirements.txt app.py
	local stubbin="$BATS_TEST_TMPDIR/isortbin"
	write_formatter_stub "$stubbin" isort
	write_stub "$stubbin" typos 'exit 0'
	run commit_with_stubbed_tools "$stubbin"
	[ "$status" -eq 0 ] || { echo "exit $status: $output"; false; }
	local plain
	plain="$(strip_colors "$output")"
	assert_output_holds "$plain" "Running isort..." "Staged app.py, isort rewrote it." \
		"- ruff not found on PATH or in the uv cache, python lint skipped" \
		"- black not found on PATH, python format with black skipped" \
		"- mypy not found on PATH, python type check skipped" \
		"Commit allowed, 3 checks skipped, run each by hand."
	[[ "$plain" != *"black and isort not found"* ]] || {
		echo "the hook named isort as missing beside a run of isort:"
		printf '%s\n' "$plain"
		return 1
	}
}

@test "a black without isort prints a line for isort" {
	setup_hook_repo
	: >"$REPO/requirements.txt"
	printf 'print("hi")\n' >"$REPO/app.py"
	git -C "$REPO" add requirements.txt app.py
	local stubbin="$BATS_TEST_TMPDIR/blackbin"
	write_formatter_stub "$stubbin" black
	write_stub "$stubbin" typos 'exit 0'
	run commit_with_stubbed_tools "$stubbin"
	[ "$status" -eq 0 ] || { echo "exit $status: $output"; false; }
	local plain
	plain="$(strip_colors "$output")"
	assert_output_holds "$plain" "Running black..." "Staged app.py, black rewrote it." \
		"- ruff not found on PATH or in the uv cache, python lint skipped" \
		"- isort not found on PATH, python import sort skipped" \
		"- mypy not found on PATH, python type check skipped" \
		"Commit allowed, 3 checks skipped, run each by hand."
	[[ "$plain" != *"black and isort not found"* ]] || {
		echo "the hook named black as missing beside a run of black:"
		printf '%s\n' "$plain"
		return 1
	}
}

@test "black and isort stay off when ruff comes from the uv cache" {
	setup_hook_repo
	: >"$REPO/requirements.txt"
	printf 'print("hi")\n' >"$REPO/app.py"
	git -C "$REPO" add requirements.txt app.py
	local uvxbin="$BATS_TEST_TMPDIR/uvxbin" ruffbin="$BATS_TEST_TMPDIR/ruffbin" toolbin="$BATS_TEST_TMPDIR/toolbin"
	local uvxlog="$BATS_TEST_TMPDIR/uvx.log" blacklog="$BATS_TEST_TMPDIR/black.log" isortlog="$BATS_TEST_TMPDIR/isort.log"
	mkdir -p "$uvxbin" "$toolbin"
	write_stub "$ruffbin" ruff 'exit 0'
	write_stub "$uvxbin" uvx \
		'printf "%s\n" "$*" >>"$UVX_LOG"' \
		'[ "${@: -1}" != --version ] || exit 0' \
		'shift' \
		'exec "$RUFF_STUB/$1" "${@:2}"'
	write_stub "$toolbin" black 'printf "%s\n" "$*" >>"$BLACK_LOG"' 'exit 0'
	write_stub "$toolbin" isort 'printf "%s\n" "$*" >>"$ISORT_LOG"' 'exit 0'
	write_stub "$toolbin" typos 'exit 0'
	: >"$uvxlog"
	export UVX_LOG="$uvxlog" RUFF_STUB="$ruffbin" BLACK_LOG="$blacklog" ISORT_LOG="$isortlog"
	run commit_with_stubbed_tools "$uvxbin:$toolbin"
	[ "$status" -eq 0 ] || { echo "exit $status: $output"; false; }
	assert_output_holds "$output" "ruff from the uv cache" "Running ruff check..." "Running ruff format..."
	local toollog
	for toollog in "$blacklog" "$isortlog"; do
		[ ! -s "$toollog" ] || {
			echo "black or isort ran although ruff came from the uv cache:"
			cat "$toollog"
			return 1
		}
	done
}

@test "the ruff fix from the uv cache runs offline" {
	setup_hook_repo
	: >"$REPO/requirements.txt"
	printf 'import os\nprint("hi")\n' >"$REPO/app.py"
	git -C "$REPO" add requirements.txt app.py
	local uvxbin="$BATS_TEST_TMPDIR/uvxbin" ruffbin="$BATS_TEST_TMPDIR/ruffbin" log="$BATS_TEST_TMPDIR/uvx.log"
	mkdir -p "$uvxbin"
	write_stub "$ruffbin" ruff \
		'if [ "$1" = check ] && [ "$2" = --no-fix ]; then' \
		'	grep -q "^import os$" app.py && exit 1' \
		'fi' \
		'if [ "$1" = check ] && [ "$2" = --fix ]; then' \
		'	sed -i "/^import os$/d" app.py' \
		'fi' \
		'exit 0'
	write_stub "$uvxbin" uvx \
		'printf "%s\n" "$*" >>"$UVX_LOG"' \
		'[ "${@: -1}" != --version ] || exit 0' \
		'shift' \
		'exec "$RUFF_STUB/$1" "${@:2}"'
	: >"$log"
	export UVX_LOG="$log" RUFF_STUB="$ruffbin"
	run commit_with_stubbed_tools "$uvxbin"
	[ "$status" -eq 0 ] || { echo "exit $status: $output"; false; }
	grep -q -x -F -- "--offline ruff check --fix --force-exclude -- app.py" "$log" || {
		echo "uvx never got the offline fix call:"
		cat "$log"
		return 1
	}
	grep -q -x -F -- "--offline ruff --version" "$log" || {
		echo "uvx never got the offline version probe:"
		cat "$log"
		return 1
	}
	assert_output_holds "$output" "Staged app.py, ruff check --fix rewrote it."
	run git -C "$REPO" show HEAD:app.py
	[ "$output" = 'print("hi")' ] || {
		echo "the committed app.py does not hold the fixed content:"
		printf '%s\n' "$output"
		return 1
	}
}

@test "scalafmt runs through its .bat name on windows" {
	skip_unless_windows
	setup_hook_repo
	printf 'class S\n' >"$REPO/S.scala"
	printf 'class S\nscalafmt = 1\n' >"$REPO/formatted.scala"
	git -C "$REPO" add S.scala
	local stubbin="$BATS_TEST_TMPDIR/scalabin"
	mkdir -p "$stubbin"
	printf '@echo off\r\necho %%*>>"%%SCALAFMT_LOG%%"\r\ncopy /y "%%SCALAFMT_FILE%%" "%%CD%%\\S.scala" >nul\r\nexit /b 0\r\n' >"$stubbin/scalafmt.bat"
	chmod +x "$stubbin/scalafmt.bat"
	write_stub "$stubbin" typos 'exit 0'
	export SCALAFMT_LOG="$(cygpath -w "$REPO/scalafmt.log")" SCALAFMT_FILE="$(cygpath -w "$REPO/formatted.scala")"
	run commit_with_stubbed_tools "$stubbin"
	[ "$status" -eq 0 ] || { echo "exit $status: $output"; false; }
	[ -f "$REPO/scalafmt.log" ] || {
		echo "scalafmt.bat never wrote its arguments:"
		printf '%s\n' "$output"
		return 1
	}
	[ "$(tr -d '\r' <"$REPO/scalafmt.log")" = "--non-interactive" ] || {
		echo "scalafmt.bat received other arguments: $(tr -d '\r' <"$REPO/scalafmt.log")"
		return 1
	}
	assert_output_holds "$output" "Staged S.scala, scalafmt rewrote it."
	run git -C "$REPO" show HEAD:S.scala
	[ "$output" = "$(printf 'class S\nscalafmt = 1')" ] || {
		echo "the committed S.scala does not hold the formatted content:"
		printf '%s\n' "$output"
		return 1
	}
}

@test "a go commit with no go file prints no Go header" {
	setup_hook_repo
	printf 'module probe\n\ngo 1.21\n' >"$REPO/go.mod"
	git -C "$REPO" add go.mod
	local stubbin="$BATS_TEST_TMPDIR/nobin"
	mkdir -p "$stubbin"
	write_stub "$stubbin" typos 'exit 0'
	run commit_with_stubbed_tools "$stubbin"
	[ "$status" -eq 0 ] || { echo "exit $status: $output"; false; }
	local plain
	plain="$(strip_colors "$output")"
	[[ "$plain" != *"=== Go ==="* ]] || {
		echo "the hook printed the Go header without a staged go file:"
		printf '%s\n' "$plain"
		return 1
	}
	[ "$(last_line "$plain")" = "All checks passed!" ]
}

@test "a C commit with no C file prints no C header" {
	setup_hook_repo
	: >"$REPO/Makefile"
	printf 'int main() { return 0; }\n' >"$REPO/a.c"
	git -C "$REPO" add Makefile
	local stubbin="$BATS_TEST_TMPDIR/nobin"
	mkdir -p "$stubbin"
	write_stub "$stubbin" typos 'exit 0'
	run commit_with_stubbed_tools "$stubbin"
	[ "$status" -eq 0 ] || { echo "exit $status: $output"; false; }
	local plain
	plain="$(strip_colors "$output")"
	[[ "$plain" != *"=== C/C++ ==="* ]] || {
		echo "the hook printed the C header without a staged C file:"
		printf '%s\n' "$plain"
		return 1
	}
	[ "$(last_line "$plain")" = "All checks passed!" ]
}

@test "an empty commit prints no skip line for the spell check" {
	setup_hook_repo
	local stubbin="$BATS_TEST_TMPDIR/nobin"
	mkdir -p "$stubbin"
	run commit_with_stubbed_tools "$stubbin"
	[ "$status" -eq 0 ] || { echo "exit $status: $output"; false; }
	assert_output_holds "$output" "- typos not found on PATH, spell check skipped"
	run commit_empty_with_stubbed_tools "$stubbin"
	[ "$status" -eq 0 ] || { echo "exit $status: $output"; false; }
	local plain
	plain="$(strip_colors "$output")"
	[[ "$plain" != *"spell check skipped"* ]] || {
		echo "the hook printed a spell skip line on an empty commit:"
		printf '%s\n' "$plain"
		return 1
	}
	[ "$(last_line "$plain")" = "All checks passed!" ]
}

@test "no clang-tidy skip line prints without compile_commands.json" {
	setup_hook_repo
	: >"$REPO/Makefile"
	printf 'int main() { return 0; }\n' >"$REPO/a.c"
	git -C "$REPO" add Makefile a.c
	local stubbin="$BATS_TEST_TMPDIR/nobin"
	mkdir -p "$stubbin"
	write_stub "$stubbin" typos 'exit 0'
	run commit_with_stubbed_tools "$stubbin"
	[ "$status" -eq 0 ] || { echo "exit $status: $output"; false; }
	local plain
	plain="$(strip_colors "$output")"
	assert_output_holds "$plain" "- clang-format not found on PATH, C and C++ format skipped" \
		"- cppcheck not found on PATH, C and C++ static analysis skipped" \
		"Commit allowed, 2 checks skipped, run each by hand."
	[[ "$plain" != *"clang-tidy"* ]] || {
		echo "the hook printed a clang-tidy skip line without a compile database:"
		printf '%s\n' "$plain"
		return 1
	}
}
