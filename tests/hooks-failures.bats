#!/usr/bin/env bash

load hooks-helpers

strip_colors() {
	printf '%s\n' "$1" | sed $'s/\033\\[[0-9;]*m//g'
}

line_count() {
	printf '%s\n' "$1" | grep -c -F -x -- "$2" || true
}

failure_line() {
	echo "Pre-commit checks failed. Fix issues or use --no-verify to bypass."
}

assert_tail() {
	local plain
	plain="$(strip_colors "$output")"
	[ "$(printf '%s\n' "$plain" | grep -v '^$' | tail -n "$2")" = "$3" ] || {
		echo "$1"
		printf '%s\n' "$plain"
		return 1
	}
}

assert_blocked_with() {
	[ "$status" -eq 1 ] || { echo "exit $status: $output"; false; }
	assert_output_holds "$(strip_colors "$output")" "$@"
	assert_tail "the hook did not end with its failure line:" 1 "$(failure_line)"
}

assert_line_absent() {
	local plain
	plain="$(strip_colors "$output")"
	[[ "$plain" != *"$1"* ]] || {
		echo "the hook printed: $1"
		printf '%s\n' "$plain"
		return 1
	}
}

assert_no_header() {
	local plain
	plain="$(strip_colors "$output")"
	[[ "$plain" != *"$1"* ]] || {
		echo "the hook printed a header without a staged file of the language: $1"
		printf '%s\n' "$plain"
		return 1
	}
	assert_tail "the hook did not end with its pass line:" 1 "All checks passed!"
}

shell_skip_list() {
	printf '%s\n' "Skipped checks:" \
		"- shfmt not found on PATH, shell format skipped" \
		"- shellcheck not found on PATH, shell lint skipped"
}

write_failing_cargo_stub() {
	write_stub "$1" cargo \
		'if [ "$1" != fmt ]; then' \
		'	exit 0' \
		'fi' \
		'[ "$2" = --check ] && exit 1' \
		'printf "cargo fmt = 1\\n" >>src/main.rs' \
		'echo "cargo stub error" >&2' \
		'exit 1'
}

setup_selene_findings() {
	setup_hook_repo
	printf 'local x=1\n' >"$REPO/a.lua"
	git -C "$REPO" add a.lua
	SELENE_BIN="$BATS_TEST_TMPDIR/luabin"
	write_stub "$SELENE_BIN" stylua 'exit 0'
	write_stub "$SELENE_BIN" typos 'exit 0'
	write_stub "$SELENE_BIN" selene \
		'echo "selene finding alpha"' \
		'echo "selene finding beta"' \
		'echo "selene finding gamma"' \
		'exit 1'
}

@test "a shfmt failure blocks the commit and names the file" {
	setup_hook_repo
	printf '#!/usr/bin/env bash\necho hi\n' >"$REPO/a.sh"
	git -C "$REPO" add a.sh
	local stubbin="$BATS_TEST_TMPDIR/shellbin"
	write_stub "$stubbin" shfmt \
		'printf "shfmt = 1\\n" >>"$3"' \
		'echo "shfmt stub error" >&2' \
		'exit 1'
	write_stub "$stubbin" typos 'exit 0'
	run commit_with_stubbed_tools "$stubbin"
	assert_blocked_with "shfmt failed on: a.sh" "Staged a.sh, shfmt rewrote it."
	assert_line_absent "shfmt stub error"
}

@test "a stylua failure blocks the commit and names the file" {
	setup_hook_repo
	printf 'local x=1\n' >"$REPO/a.lua"
	git -C "$REPO" add a.lua
	local stubbin="$BATS_TEST_TMPDIR/luabin"
	write_stub "$stubbin" stylua \
		'printf "stylua = 1\\n" >>"$2"' \
		'echo "stylua stub error" >&2' \
		'exit 1'
	write_stub "$stubbin" typos 'exit 0'
	run commit_with_stubbed_tools "$stubbin"
	assert_blocked_with "stylua failed on: a.lua" "Staged a.lua, stylua rewrote it."
	assert_line_absent "stylua stub error"
}

@test "a clang-format failure blocks the commit and names the file" {
	setup_hook_repo
	: >"$REPO/Makefile"
	printf 'int main(){int a=1;return a;}\n' >"$REPO/a.c"
	git -C "$REPO" add Makefile a.c
	local stubbin="$BATS_TEST_TMPDIR/cbin"
	write_stub "$stubbin" clang-format \
		'printf "clang-format = 1\\n" >>"$3"' \
		'echo "clang-format stub error" >&2' \
		'exit 1'
	write_stub "$stubbin" typos 'exit 0'
	run commit_with_stubbed_tools "$stubbin"
	assert_blocked_with "clang-format failed on: a.c" "Staged a.c, clang-format rewrote it."
	assert_line_absent "clang-format stub error"
}

@test "a gofmt failure blocks the commit and names the file" {
	setup_hook_repo
	printf 'module probe\n\ngo 1.21\n' >"$REPO/go.mod"
	printf 'package main\n\nfunc add(a int, b int) int {\n\treturn a + b\n}\n' >"$REPO/a.go"
	printf 'package main\n\nfunc sub(a int, b int) int {\n\treturn a - b\n}\n' >"$REPO/b.go"
	git -C "$REPO" add go.mod a.go b.go
	local stubbin="$BATS_TEST_TMPDIR/gobin"
	write_stub "$stubbin" go 'exit 0'
	write_stub "$stubbin" gofmt \
		'for arg in "$@"; do' \
		'	[ "$arg" != b.go ] || exit 1' \
		'done' \
		'exit 0'
	write_stub "$stubbin" typos 'exit 0'
	run commit_with_stubbed_tools "$stubbin"
	assert_blocked_with "Running go fmt..."
	local plain
	plain="$(strip_colors "$output")"
	[ "$(line_count "$plain" "gofmt failed on: b.go")" = 1 ] || {
		echo "the red line does not name b.go alone:"
		printf '%s\n' "$plain"
		return 1
	}
}

@test "a goimports failure blocks the commit and names the file" {
	setup_hook_repo
	printf 'module probe\n\ngo 1.21\n' >"$REPO/go.mod"
	printf 'package main\n\nfunc add(a int, b int) int {\n\treturn a + b\n}\n' >"$REPO/a.go"
	printf 'package main\n\nfunc sub(a int, b int) int {\n\treturn a - b\n}\n' >"$REPO/b.go"
	git -C "$REPO" add go.mod a.go b.go
	local stubbin="$BATS_TEST_TMPDIR/goimportsbin"
	write_stub "$stubbin" go 'exit 0'
	write_stub "$stubbin" goimports \
		'for arg in "$@"; do' \
		'	[ "$arg" != b.go ] || exit 1' \
		'done' \
		'exit 0'
	write_stub "$stubbin" typos 'exit 0'
	run commit_with_stubbed_tools "$stubbin"
	assert_blocked_with "Running goimports..."
	local plain
	plain="$(strip_colors "$output")"
	[ "$(line_count "$plain" "goimports failed on: b.go")" = 1 ] || {
		echo "the red line does not name b.go alone:"
		printf '%s\n' "$plain"
		return 1
	}
}

@test "a cargo fmt failure blocks the commit and names the crate" {
	setup_hook_repo
	mkdir -p "$REPO/crate/src"
	printf '[package]\nname = "probe"\nversion = "0.1.0"\nedition = "2021"\n' >"$REPO/crate/Cargo.toml"
	printf 'fn main(){println!("hi");}\n' >"$REPO/crate/src/main.rs"
	git -C "$REPO" add crate
	local stubbin="$BATS_TEST_TMPDIR/cargobin"
	write_failing_cargo_stub "$stubbin"
	write_stub "$stubbin" typos 'exit 0'
	run commit_with_stubbed_tools "$stubbin"
	assert_blocked_with "cargo fmt failed in crate." "cargo stub error" \
		"Staged crate/src/main.rs, cargo fmt rewrote it."
	assert_line_absent "Files formatted. Please review."
}

@test "a prettier failure blocks the commit and prints its output" {
	setup_hook_repo
	echo '{}' >"$REPO/package.json"
	printf 'let a = 1\n' >"$REPO/a.js"
	git -C "$REPO" add package.json a.js
	local stubbin="$BATS_TEST_TMPDIR/nodebin"
	write_stub "$stubbin" npx \
		'if [ "$3" = --check ]; then' \
		'	exit 1' \
		'fi' \
		'if [ "$3" = --write ]; then' \
		'	for f in *.js; do' \
		'		printf "prettier = 1\\n" >>"$f"' \
		'	done' \
		'	echo "prettier stub error" >&2' \
		'	exit 1' \
		'fi' \
		'exit 0'
	write_stub "$stubbin" typos 'exit 0'
	run commit_with_stubbed_tools "$stubbin"
	assert_blocked_with "prettier failed, see its output above." "prettier stub error" \
		"Staged a.js, prettier rewrote it."
	assert_line_absent "Files formatted with Prettier."
}

@test "a spotless apply failure blocks the commit and prints its output" {
	setup_hook_repo
	printf '<project>\n<spotless.maven.plugin.version>2.43.0</spotless.maven.plugin.version>\n</project>\n' >"$REPO/pom.xml"
	printf 'class A {}\n' >"$REPO/A.java"
	git -C "$REPO" add pom.xml A.java
	local stubbin="$BATS_TEST_TMPDIR/javabin"
	write_stub "$stubbin" mvn \
		'if [ "$1" = spotless:check ]; then' \
		'	exit 1' \
		'fi' \
		'if [ "$1" = spotless:apply ]; then' \
		'	printf "spotless = 1\\n" >>A.java' \
		'	echo "spotless stub error" >&2' \
		'	exit 1' \
		'fi' \
		'exit 0'
	write_stub "$stubbin" typos 'exit 0'
	run commit_with_stubbed_tools "$stubbin"
	assert_blocked_with "mvn spotless:apply failed, see its output above." "spotless stub error" \
		"Staged A.java, spotless rewrote it."
}

@test "a vendor pint failure blocks the commit and prints its output" {
	setup_hook_repo
	printf '{}\n' >"$REPO/composer.json"
	printf '<?php\n' >"$REPO/page.php"
	git -C "$REPO" add composer.json page.php
	write_stub "$REPO/vendor/bin" pint \
		'if [ "$1" = --test ]; then' \
		'	exit 1' \
		'fi' \
		'printf "pint = 1\\n" >>page.php' \
		'echo "pint stub error" >&2' \
		'exit 1'
	local stubbin="$BATS_TEST_TMPDIR/phpbin"
	write_stub "$stubbin" typos 'exit 0'
	run commit_with_stubbed_tools "$stubbin"
	assert_blocked_with "pint failed, see its output above." "pint stub error" \
		"Staged page.php, pint rewrote it."
}

@test "a vendor php-cs-fixer failure blocks the commit and prints its output" {
	setup_hook_repo
	printf '{}\n' >"$REPO/composer.json"
	printf '<?php\n' >"$REPO/page.php"
	git -C "$REPO" add composer.json page.php
	write_stub "$REPO/vendor/bin" php-cs-fixer \
		'if [ "$1" = fix ] && [ "$2" = --dry-run ]; then' \
		'	exit 1' \
		'fi' \
		'printf "fixer = 1\\n" >>page.php' \
		'echo "fixer stub error" >&2' \
		'exit 1'
	local stubbin="$BATS_TEST_TMPDIR/phpbin"
	write_stub "$stubbin" typos 'exit 0'
	run commit_with_stubbed_tools "$stubbin"
	assert_blocked_with "php-cs-fixer failed, see its output above." "fixer stub error" \
		"Staged page.php, php-cs-fixer rewrote it."
}

@test "a global pint failure blocks the commit and names the file" {
	setup_hook_repo
	printf '{}\n' >"$REPO/composer.json"
	printf '<?php\n' >"$REPO/page.php"
	git -C "$REPO" add composer.json page.php
	local stubbin="$BATS_TEST_TMPDIR/phpbin"
	write_stub "$stubbin" pint \
		'printf "pint = 1\\n" >>"$1"' \
		'echo "pint stub error" >&2' \
		'exit 1'
	write_stub "$stubbin" typos 'exit 0'
	run commit_with_stubbed_tools "$stubbin"
	assert_blocked_with "pint failed on: page.php" "Staged page.php, pint rewrote it."
	assert_line_absent "pint stub error"
}

@test "a scalafmt failure blocks the commit" {
	setup_hook_repo
	printf 'class S\n' >"$REPO/S.scala"
	git -C "$REPO" add S.scala
	local stubbin="$BATS_TEST_TMPDIR/scalabin"
	write_stub "$stubbin" scalafmt 'exit 1'
	write_stub "$stubbin" typos 'exit 0'
	run commit_with_stubbed_tools "$stubbin"
	assert_blocked_with "scalafmt failed on the staged scala files, check .scalafmt.conf."
}

@test "a failure and skips together print the list and the red line" {
	setup_hook_repo
	printf '#!/usr/bin/env bash\necho hi\n' >"$REPO/a.sh"
	git -C "$REPO" add a.sh
	local stubbin="$BATS_TEST_TMPDIR/typosbin"
	write_stub "$stubbin" typos 'exit 2'
	run commit_with_stubbed_tools "$stubbin"
	[ "$status" -eq 1 ] || { echo "exit $status: $output"; false; }
	local plain
	plain="$(strip_colors "$output")"
	assert_output_holds "$plain" "Spelling errors found in staged files."
	assert_tail "the skip list does not print before the failure line:" 4 "$(shell_skip_list)"$'\n'"$(failure_line)"
}

@test "the Skipped checks header prints" {
	setup_hook_repo
	printf '#!/usr/bin/env bash\necho hi\n' >"$REPO/a.sh"
	git -C "$REPO" add a.sh
	local stubbin="$BATS_TEST_TMPDIR/nobin"
	mkdir -p "$stubbin"
	write_stub "$stubbin" typos 'exit 0'
	run commit_with_stubbed_tools "$stubbin"
	[ "$status" -eq 0 ] || { echo "exit $status: $output"; false; }
	assert_tail "the hook did not print its skip list before the summary:" 4 \
		"$(shell_skip_list)"$'\n'"Commit allowed, 2 checks skipped, run each by hand."
}

@test "the whole shellcheck output prints" {
	setup_hook_repo
	printf '#!/usr/bin/env bash\ncat $@\n' >"$REPO/a.sh"
	git -C "$REPO" add a.sh
	local stubbin="$BATS_TEST_TMPDIR/shellbin"
	write_stub "$stubbin" shellcheck \
		'for n in $(seq 20); do' \
		'	echo "shellcheck line $n"' \
		'done' \
		'exit 1'
	write_stub "$stubbin" typos 'exit 0'
	run commit_with_stubbed_tools "$stubbin"
	[ "$status" -eq 1 ] || { echo "exit $status: $output"; false; }
	local plain
	plain="$(strip_colors "$output")"
	assert_output_holds "$plain" "shellcheck line 1" "shellcheck line 20"
	[ "$(printf '%s\n' "$plain" | grep -c '^shellcheck line [0-9]*$')" = 20 ] || {
		echo "the hook did not print the 20 lines of the shellcheck stub:"
		printf '%s\n' "$plain"
		return 1
	}
	assert_tail "the hook did not end with its failure line:" 1 "$(failure_line)"
}

@test "the whole selene output prints" {
	setup_selene_findings
	run commit_with_stubbed_tools "$SELENE_BIN"
	[ "$status" -eq 0 ] || { echo "exit $status: $output"; false; }
	assert_output_holds "$output" "selene finding alpha" "selene finding beta" "selene finding gamma"
}

@test "the hook reaches its summary when selene exits 1" {
	setup_selene_findings
	run commit_with_stubbed_tools "$SELENE_BIN"
	[ "$status" -eq 0 ] || { echo "exit $status: $output"; false; }
	assert_output_holds "$output" "selene finding alpha" "selene finding beta" "selene finding gamma"
	assert_tail "the hook did not end with its pass line:" 1 "All checks passed!"
}

@test "a shfmt failure on 1 of 2 files stages the other file and names the failing file" {
	setup_hook_repo
	printf '#!/usr/bin/env bash\necho hi\n' >"$REPO/a.sh"
	printf '#!/usr/bin/env bash\necho bye\n' >"$REPO/b.sh"
	git -C "$REPO" add a.sh b.sh
	local stubbin="$BATS_TEST_TMPDIR/shellbin"
	write_stub "$stubbin" shfmt \
		'[ "$3" != b.sh ] || exit 1' \
		'printf "shfmt = 1\\n" >>"$3"' \
		'exit 0'
	write_stub "$stubbin" typos 'exit 0'
	run commit_with_stubbed_tools "$stubbin"
	assert_blocked_with "Staged a.sh, shfmt rewrote it." "shfmt failed on: b.sh"
	run git -C "$REPO" show :a.sh
	[ "$output" = "$(printf '#!/usr/bin/env bash\necho hi\nshfmt = 1')" ] || {
		echo "the index does not hold the rewrite of a.sh:"
		printf '%s\n' "$output"
		return 1
	}
}

@test "a formatter that rewrites the file and exits 0 prints no failure line" {
	setup_hook_repo
	printf '#!/usr/bin/env bash\necho hi\n' >"$REPO/a.sh"
	git -C "$REPO" add a.sh
	local stubbin="$BATS_TEST_TMPDIR/shellbin"
	write_stub "$stubbin" shfmt \
		'printf "shfmt = 1\\n" >>"$3"' \
		'exit 0'
	write_stub "$stubbin" shellcheck 'exit 0'
	write_stub "$stubbin" typos 'exit 0'
	run commit_with_stubbed_tools "$stubbin"
	[ "$status" -eq 0 ] || { echo "exit $status: $output"; false; }
	local plain
	plain="$(strip_colors "$output")"
	assert_output_holds "$plain" "Staged a.sh, shfmt rewrote it."
	[[ "$plain" != *"failed on"* ]] || {
		echo "the hook printed a failure line for a formatter that passed:"
		printf '%s\n' "$plain"
		return 1
	}
	assert_tail "the hook did not end with its pass line:" 1 "All checks passed!"
}

@test "a cargo fmt failure with skips still prints the skip list" {
	setup_hook_repo
	printf '[package]\nname = "probe"\nversion = "0.1.0"\nedition = "2021"\n' >"$REPO/Cargo.toml"
	mkdir -p "$REPO/src"
	printf 'fn main(){println!("hi");}\n' >"$REPO/src/main.rs"
	printf '#!/usr/bin/env bash\necho hi\n' >"$REPO/a.sh"
	git -C "$REPO" add Cargo.toml src a.sh
	local stubbin="$BATS_TEST_TMPDIR/cargobin"
	write_failing_cargo_stub "$stubbin"
	write_stub "$stubbin" typos 'exit 0'
	run commit_with_stubbed_tools "$stubbin"
	assert_blocked_with "cargo fmt failed in .." "cargo stub error"
	assert_tail "the skip list does not print before the failure line:" 4 "$(shell_skip_list)"$'\n'"$(failure_line)"
}

@test "a python commit with no python file prints no Python header" {
	setup_hook_repo
	: >"$REPO/requirements.txt"
	printf 'notes\n' >"$REPO/notes.txt"
	git -C "$REPO" add requirements.txt notes.txt
	local stubbin="$BATS_TEST_TMPDIR/nobin"
	mkdir -p "$stubbin"
	write_stub "$stubbin" typos 'exit 0'
	run commit_with_stubbed_tools "$stubbin"
	[ "$status" -eq 0 ] || { echo "exit $status: $output"; false; }
	assert_no_header "=== Python ==="
}

@test "a C# commit with no C# file prints no C# header" {
	setup_hook_repo
	printf 'class Program {}\n' >"$REPO/Program.cs"
	printf 'notes\n' >"$REPO/notes.txt"
	git -C "$REPO" add notes.txt
	local stubbin="$BATS_TEST_TMPDIR/nobin"
	mkdir -p "$stubbin"
	write_stub "$stubbin" typos 'exit 0'
	run commit_with_stubbed_tools "$stubbin"
	[ "$status" -eq 0 ] || { echo "exit $status: $output"; false; }
	assert_no_header "=== C# ==="
}

@test "a php project commit with no php file prints no PHP header" {
	setup_hook_repo
	printf '{}\n' >"$REPO/composer.json"
	printf 'notes\n' >"$REPO/notes.txt"
	git -C "$REPO" add composer.json notes.txt
	local stubbin="$BATS_TEST_TMPDIR/nobin"
	mkdir -p "$stubbin"
	write_stub "$stubbin" typos 'exit 0'
	run commit_with_stubbed_tools "$stubbin"
	[ "$status" -eq 0 ] || { echo "exit $status: $output"; false; }
	assert_no_header "=== PHP ==="
}

@test "a go file missing from the work tree is no failure" {
	setup_hook_repo
	printf 'module probe\n\ngo 1.21\n' >"$REPO/go.mod"
	printf 'package main\n\nfunc add(a int, b int) int {\n\treturn a + b\n}\n' >"$REPO/a.go"
	printf 'package main\n\nfunc sub() {}\n' >"$REPO/b.go"
	git -C "$REPO" add go.mod a.go b.go
	rm "$REPO/b.go"
	local stubbin="$BATS_TEST_TMPDIR/gobin"
	write_stub "$stubbin" go 'exit 0'
	write_stub "$stubbin" golangci-lint 'exit 0'
	write_stub "$stubbin" gofmt \
		'list=0' \
		'for f in "$@"; do' \
		'	if [ "$f" = -- ]; then' \
		'		list=1' \
		'	elif [ "$list" = 1 ]; then' \
		'		[ -f "$f" ] || exit 2' \
		'		printf "gofmt = 1\\n" >>"$f"' \
		'	fi' \
		'done' \
		'exit 0'
	write_stub "$stubbin" typos 'exit 0'
	run commit_with_stubbed_tools "$stubbin"
	[ "$status" -eq 0 ] || { echo "exit $status: $output"; false; }
	local plain
	plain="$(strip_colors "$output")"
	assert_output_holds "$plain" "Staged a.go, gofmt rewrote it."
	assert_line_absent "gofmt failed on"
	assert_tail "the hook did not end with its pass line:" 1 "All checks passed!"
}

@test "a passed cargo fmt run prints its output and the review line" {
	setup_hook_repo
	mkdir -p "$REPO/crate/src"
	printf '[package]\nname = "probe"\nversion = "0.1.0"\nedition = "2021"\n' >"$REPO/crate/Cargo.toml"
	printf 'fn main(){println!("hi");}\n' >"$REPO/crate/src/main.rs"
	git -C "$REPO" add crate
	local stubbin="$BATS_TEST_TMPDIR/cargobin"
	write_stub "$stubbin" cargo \
		'if [ "$1" != fmt ]; then' \
		'	exit 0' \
		'fi' \
		'[ "$2" != --check ] || exit 1' \
		'printf "cargo fmt = 1\\n" >>src/main.rs' \
		'echo "cargo stub diff line"' \
		'exit 0'
	write_stub "$stubbin" typos 'exit 0'
	run commit_with_stubbed_tools "$stubbin"
	[ "$status" -eq 0 ] || { echo "exit $status: $output"; false; }
	local plain
	plain="$(strip_colors "$output")"
	assert_output_holds "$plain" "cargo stub diff line" "Files formatted. Please review." \
		"Staged crate/src/main.rs, cargo fmt rewrote it."
	assert_line_absent "cargo fmt failed"
	assert_tail "the hook did not end with its pass line:" 1 "All checks passed!"
}

@test "a failed formatter that prints nothing adds no empty line" {
	setup_hook_repo
	printf '{}\n' >"$REPO/composer.json"
	printf '<?php\n' >"$REPO/page.php"
	git -C "$REPO" add composer.json page.php
	write_stub "$REPO/vendor/bin" pint \
		'printf "pint = 1\\n" >>page.php' \
		'[ "$1" != --test ] || exit 1' \
		'exit 1'
	local stubbin="$BATS_TEST_TMPDIR/nobin"
	mkdir -p "$stubbin"
	write_stub "$stubbin" typos 'exit 0'
	run commit_with_stubbed_tools "$stubbin"
	assert_blocked_with "pint failed." "Staged page.php, pint rewrote it."
	assert_line_absent "see its output above"
	local plain
	plain="$(strip_colors "$output")"
	[[ "$plain" != *$'\n\npint failed.'* ]] || {
		echo "the hook printed an empty line before the failure line:"
		printf '%s\n' "$plain"
		return 1
	}
}
