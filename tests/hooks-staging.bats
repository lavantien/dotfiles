#!/usr/bin/env bash

load hooks-helpers

skip_unless_tool() {
	command -v "$1" >/dev/null 2>&1 || skip "$1 not installed"
}

write_tool_wrappers() {
	local dir=$1 tool
	shift
	mkdir -p "$dir"
	for tool in "$@"; do
		printf '#!/usr/bin/env bash\nexec "%s" "$@"\n' "$(command -v "$tool")" >"$dir/$tool"
		chmod +x "$dir/$tool"
	done
}

copy_committed() {
	local path="$BATS_TEST_TMPDIR/$1"
	mkdir -p "$(dirname "$path")"
	git -C "$REPO" show "HEAD:$1" >"$path"
}

write_stub() {
	local dir=$1 name=$2
	shift 2
	mkdir -p "$dir"
	printf '#!/usr/bin/env bash\n' >"$dir/$name"
	printf '%s\n' "$@" >>"$dir/$name"
	chmod +x "$dir/$name"
}

write_npx_stub() {
	write_stub "$1" npx \
		'if [ "$3" = --check ] && [ "$4" = . ]; then' \
		'	exit 1' \
		'fi' \
		'if [ "$3" = --write ] && [ "$4" = . ]; then' \
		'	for f in *.js; do' \
		'		printf "prettier = 1\\n" >>"$f"' \
		'	done' \
		'fi' \
		'exit 0'
}

write_scalafmt_stub() {
	write_stub "$1" scalafmt \
		'for f in *.scala; do' \
		'	printf "scalafmt = 1\\n" >>"$f"' \
		'done' \
		'exit 0'
}

stage_php_files_with_unstaged_edit() {
	printf '{}\n' >"$REPO/composer.json"
	printf '<?php\n' >"$REPO/page.php"
	printf '<?php\n' >"$REPO/dirty.php"
	git -C "$REPO" add composer.json page.php dirty.php
	printf '$unstaged = 1;\n' >>"$REPO/dirty.php"
}

@test "shfmt stages only the files it rewrote" {
	skip_unless_tool shfmt
	setup_hook_repo
	printf '#!/usr/bin/env bash\nif true;then echo hi;fi\n' >"$REPO/a.sh"
	printf '#!/usr/bin/env bash\necho hi\n' >"$REPO/b.sh"
	git -C "$REPO" add a.sh b.sh
	printf 'echo UNSTAGED\n' >>"$REPO/b.sh"
	run git -C "$REPO" commit -q -m "fix: add an unformatted script and a formatted script with an unstaged edit"
	[ "$status" -eq 0 ] || { echo "exit $status: $output"; false; }
	copy_committed a.sh
	run shfmt -ln bash -d "$BATS_TEST_TMPDIR/a.sh"
	[ "$status" -eq 0 ] || {
		echo "the committed a.sh is not shfmt clean:"
		printf '%s\n' "$output"
		return 1
	}
	run git -C "$REPO" show HEAD:b.sh
	[ "$output" = "$(printf '#!/usr/bin/env bash\necho hi')" ] || {
		echo "the committed b.sh does not hold its staged content:"
		printf '%s\n' "$output"
		return 1
	}
	run git -C "$REPO" diff --name-only
	[ "$output" = "b.sh" ] || { echo "git diff --name-only printed: $output"; return 1; }
}

@test "a shfmt rewrite over unstaged edits blocks the commit" {
	skip_unless_tool shfmt
	setup_hook_repo
	printf '#!/usr/bin/env bash\nif true;then echo hi;fi\n' >"$REPO/b.sh"
	git -C "$REPO" add b.sh
	printf 'echo UNSTAGED\n' >>"$REPO/b.sh"
	run git -C "$REPO" commit -q -m "fix: add an unformatted script with an unstaged edit"
	[ "$status" -ne 0 ] || { echo "the commit passed although shfmt rewrote a file with unstaged edits"; false; }
	assert_output_holds "$output" "b.sh holds unstaged edits and shfmt rewrote it"
	assert_summary_reached
	run git -C "$REPO" show :b.sh
	[ "$output" = "$(printf '#!/usr/bin/env bash\nif true;then echo hi;fi')" ] || {
		echo "the index does not hold the staged content of b.sh:"
		printf '%s\n' "$output"
		return 1
	}
}

@test "stylua stages only the files it rewrote" {
	skip_unless_tool stylua
	setup_hook_repo
	printf 'local x=1\nprint(x)\n' >"$REPO/a.lua"
	printf 'local y = 2\nprint(y)\n' >"$REPO/b.lua"
	git -C "$REPO" add a.lua b.lua
	printf 'print("UNSTAGED")\n' >>"$REPO/b.lua"
	run git -C "$REPO" commit -q -m "fix: add an unformatted lua file and a formatted lua file with an unstaged edit"
	[ "$status" -eq 0 ] || { echo "exit $status: $output"; false; }
	copy_committed a.lua
	run stylua --check "$BATS_TEST_TMPDIR/a.lua"
	[ "$status" -eq 0 ] || {
		echo "the committed a.lua is not stylua clean:"
		printf '%s\n' "$output"
		return 1
	}
	run git -C "$REPO" show HEAD:b.lua
	[ "$output" = "$(printf 'local y = 2\nprint(y)')" ] || {
		echo "the committed b.lua does not hold its staged content:"
		printf '%s\n' "$output"
		return 1
	}
	run git -C "$REPO" diff --name-only
	[ "$output" = "b.lua" ] || { echo "git diff --name-only printed: $output"; return 1; }
}

@test "clang-format stages only the files it rewrote" {
	skip_unless_tool clang-format
	setup_hook_repo
	: >"$REPO/Makefile"
	printf 'int main(){int a=1;return a;}\n' >"$REPO/a.c"
	printf 'int add(int a, int b) { return a + b; }\n' >"$REPO/b.c"
	git -C "$REPO" add Makefile a.c b.c
	printf 'int unstaged = 1;\n' >>"$REPO/b.c"
	run git -C "$REPO" commit -q -m "fix: add an unformatted c file and a formatted c file with an unstaged edit"
	[ "$status" -eq 0 ] || { echo "exit $status: $output"; false; }
	copy_committed a.c
	run clang-format --dry-run --Werror "$BATS_TEST_TMPDIR/a.c"
	[ "$status" -eq 0 ] || {
		echo "the committed a.c is not clang-format clean:"
		printf '%s\n' "$output"
		return 1
	}
	run git -C "$REPO" show HEAD:b.c
	[ "$output" = "int add(int a, int b) { return a + b; }" ] || {
		echo "the committed b.c does not hold its staged content:"
		printf '%s\n' "$output"
		return 1
	}
	run git -C "$REPO" diff --name-only
	[ "$output" = "b.c" ] || { echo "git diff --name-only printed: $output"; return 1; }
}

@test "gofmt stages only the files it rewrote" {
	skip_unless_tool go
	skip_unless_tool gofmt
	setup_hook_repo
	printf 'module probe\n\ngo 1.21\n' >"$REPO/go.mod"
	printf 'package main\n\nimport "fmt"\n\nfunc main(){fmt.Println("hi")}\n' >"$REPO/a.go"
	printf 'package main\n\nfunc add(a int, b int) int {\n\treturn a + b\n}\n' >"$REPO/b.go"
	git -C "$REPO" add go.mod a.go b.go
	printf '\nfunc sub(a int, b int) int {\n\treturn a - b\n}\n' >>"$REPO/b.go"
	local stubbin="$BATS_TEST_TMPDIR/gobin"
	write_tool_wrappers "$stubbin" go gofmt
	run commit_with_stubbed_tools "$stubbin"
	[ "$status" -eq 0 ] || { echo "exit $status: $output"; false; }
	assert_output_holds "$output" "Running go fmt..."
	copy_committed a.go
	run gofmt -l "$BATS_TEST_TMPDIR/a.go"
	[ -z "$output" ] || { echo "the committed a.go is not gofmt clean: $output"; return 1; }
	run git -C "$REPO" show HEAD:b.go
	[ "$output" = "$(printf 'package main\n\nfunc add(a int, b int) int {\n\treturn a + b\n}')" ] || {
		echo "the committed b.go does not hold its staged content:"
		printf '%s\n' "$output"
		return 1
	}
	run git -C "$REPO" diff --name-only
	[ "$output" = "b.go" ] || { echo "git diff --name-only printed: $output"; return 1; }
}

@test "cargo fmt stages only the files it rewrote" {
	skip_unless_tool cargo
	setup_hook_repo
	mkdir -p "$REPO/crate/src"
	printf '[package]\nname = "probe"\nversion = "0.1.0"\nedition = "2021"\n' >"$REPO/crate/Cargo.toml"
	printf 'fn main(){println!("hi");}\n' >"$REPO/crate/src/main.rs"
	printf 'fn other() {\n    println!("other");\n}\n' >"$REPO/crate/src/other.rs"
	git -C "$REPO" add crate
	printf '\nfn unstaged() {}\n' >>"$REPO/crate/src/other.rs"
	run git -C "$REPO" commit -q -m "fix: add a crate with an unformatted file and a formatted file with an unstaged edit"
	[ "$status" -eq 0 ] || { echo "exit $status: $output"; false; }
	copy_committed crate/Cargo.toml
	copy_committed crate/src/main.rs
	run cargo fmt --check --manifest-path "$BATS_TEST_TMPDIR/crate/Cargo.toml"
	[ "$status" -eq 0 ] || {
		echo "the committed main.rs is not cargo fmt clean:"
		printf '%s\n' "$output"
		return 1
	}
	run git -C "$REPO" show HEAD:crate/src/other.rs
	[ "$output" = "$(printf 'fn other() {\n    println!("other");\n}')" ] || {
		echo "the committed other.rs does not hold its staged content:"
		printf '%s\n' "$output"
		return 1
	}
	run git -C "$REPO" diff --name-only
	[ "$output" = "crate/src/other.rs" ] || { echo "git diff --name-only printed: $output"; return 1; }
}

@test "pre-commit names 1 skipped check in the singular" {
	setup_hook_repo
	printf '#!/usr/bin/env bash\ncat $@\n' >"$REPO/bad.sh"
	git -C "$REPO" add bad.sh
	local stubbin="$BATS_TEST_TMPDIR/fmtbin"
	write_formatter_stub "$stubbin" shfmt
	printf '%s\n' '#!/usr/bin/env bash' 'exit 0' >"$stubbin/typos"
	chmod +x "$stubbin/typos"
	run commit_with_stubbed_tools "$stubbin"
	[ "$status" -eq 0 ] || { echo "exit $status: $output"; false; }
	assert_output_holds "$output" "- shellcheck not found on PATH, shell lint skipped" "Commit allowed, 1 check skipped, run it by hand."
	[[ "$output" != *"checks skipped"* ]] || { echo "the hook named 1 skipped check in the plural: $output"; return 1; }
}

@test "pre-commit names a missing golangci-lint" {
	skip_unless_tool go
	setup_hook_repo
	printf 'module probe\n\ngo 1.21\n' >"$REPO/go.mod"
	printf 'package main\n\nfunc main() {}\n' >"$REPO/a.go"
	git -C "$REPO" add go.mod a.go
	local stubbin="$BATS_TEST_TMPDIR/gobin"
	write_tool_wrappers "$stubbin" go gofmt
	run commit_with_stubbed_tools "$stubbin"
	[ "$status" -eq 0 ] || { echo "exit $status: $output"; false; }
	assert_output_holds "$output" "- golangci-lint not found on PATH, go lint skipped"
}

@test "pre-commit names a missing PSScriptAnalyzer module" {
	skip_unless_pwsh
	pwsh -NoProfile -Command 'exit [int](-not (Get-Module -ListAvailable PSScriptAnalyzer))' && skip "PSScriptAnalyzer is installed"
	setup_hook_repo
	printf 'Write-Host "ok"\n' >"$REPO/s.ps1"
	git -C "$REPO" add s.ps1
	run git -C "$REPO" commit -q -m "fix: add ps1"
	[ "$status" -eq 0 ] || { echo "exit $status: $output"; false; }
	assert_output_holds "$output" "- PSScriptAnalyzer not installed, PowerShell lint skipped"
}

@test "prettier stages only the staged files it rewrote" {
	setup_hook_repo
	echo '{}' >"$REPO/package.json"
	printf 'let a = 1\n' >"$REPO/a.js"
	git -C "$REPO" add package.json a.js
	printf 'let c = 3\n' >"$REPO/c.js"
	local stubbin="$BATS_TEST_TMPDIR/nodebin"
	write_npx_stub "$stubbin"
	run commit_with_stubbed_tools "$stubbin"
	[ "$status" -eq 0 ] || { echo "exit $status: $output"; false; }
	run git -C "$REPO" show HEAD:a.js
	[ "$output" = "$(printf 'let a = 1\nprettier = 1')" ] || {
		echo "the committed a.js does not hold the prettier marker:"
		printf '%s\n' "$output"
		return 1
	}
	run git -C "$REPO" ls-files c.js
	[ -z "$output" ] || { echo "git ls-files printed: $output"; return 1; }
	run git -C "$REPO" status --porcelain
	[ "$output" = "?? c.js" ] || { echo "git status --porcelain printed: $output"; return 1; }
}

@test "a prettier rewrite over unstaged edits blocks the commit" {
	setup_hook_repo
	echo '{}' >"$REPO/package.json"
	printf 'let b = 2\n' >"$REPO/b.js"
	git -C "$REPO" add package.json b.js
	printf 'let unstaged = 1\n' >>"$REPO/b.js"
	local stubbin="$BATS_TEST_TMPDIR/nodebin"
	write_npx_stub "$stubbin"
	run commit_with_stubbed_tools "$stubbin"
	[ "$status" -ne 0 ] || { echo "the commit passed although prettier rewrote a file with unstaged edits"; false; }
	assert_output_holds "$output" "b.js holds unstaged edits and prettier rewrote it"
	assert_summary_reached
	run git -C "$REPO" show :b.js
	[ "$output" = "let b = 2" ] || {
		echo "the index does not hold the staged content of b.js:"
		printf '%s\n' "$output"
		return 1
	}
}

@test "spotless stages only the staged files it rewrote" {
	setup_hook_repo
	printf '<project>\n<spotless.maven.plugin.version>2.43.0</spotless.maven.plugin.version>\n</project>\n' >"$REPO/pom.xml"
	printf 'class A {}\n' >"$REPO/A.java"
	git -C "$REPO" add pom.xml A.java
	printf 'class Z {}\n' >"$REPO/Z.java"
	local stubbin="$BATS_TEST_TMPDIR/javabin"
	write_stub "$stubbin" mvn \
		'if [ "$1" = spotless:check ]; then' \
		'	exit 1' \
		'fi' \
		'if [ "$1" = spotless:apply ]; then' \
		'	for f in *.java; do' \
		'		printf "spotless = 1\\n" >>"$f"' \
		'	done' \
		'fi' \
		'exit 0'
	run commit_with_stubbed_tools "$stubbin"
	[ "$status" -eq 0 ] || { echo "exit $status: $output"; false; }
	run git -C "$REPO" show HEAD:A.java
	[ "$output" = "$(printf 'class A {}\nspotless = 1')" ] || {
		echo "the committed A.java does not hold the spotless marker:"
		printf '%s\n' "$output"
		return 1
	}
	run git -C "$REPO" ls-files Z.java
	[ -z "$output" ] || { echo "git ls-files printed: $output"; return 1; }
}

@test "a failing spotless apply still reaches the summary" {
	setup_hook_repo
	printf '<project>\n<spotless.maven.plugin.version>2.43.0</spotless.maven.plugin.version>\n</project>\n' >"$REPO/pom.xml"
	printf 'class A {}\n' >"$REPO/A.java"
	git -C "$REPO" add pom.xml A.java
	local stubbin="$BATS_TEST_TMPDIR/javabin"
	write_stub "$stubbin" mvn \
		'if [ "$1" = spotless:check ] || [ "$1" = spotless:apply ]; then' \
		'	exit 1' \
		'fi' \
		'exit 0'
	write_stub "$stubbin" typos 'exit 0'
	write_stub "$stubbin" google-java-format 'exit 0'
	run commit_with_stubbed_tools "$stubbin"
	[ "$status" -eq 0 ] || { echo "exit $status: $output"; false; }
	assert_output_holds "$output" "All checks passed!"
}

@test "scalafmt stages only the staged files it rewrote" {
	setup_hook_repo
	mkdir -p "$REPO/src"
	printf 'class S\n' >"$REPO/S.scala"
	printf 'class T\n' >"$REPO/src/T.scala"
	git -C "$REPO" add S.scala src/T.scala
	printf 'class Unstaged\n' >>"$REPO/src/T.scala"
	printf 'class N\n' >"$REPO/N.scala"
	local stubbin="$BATS_TEST_TMPDIR/scalabin"
	write_scalafmt_stub "$stubbin"
	run commit_with_stubbed_tools "$stubbin"
	[ "$status" -eq 0 ] || { echo "exit $status: $output"; false; }
	run git -C "$REPO" show HEAD:S.scala
	[ "$output" = "$(printf 'class S\nscalafmt = 1')" ] || {
		echo "the committed S.scala does not hold the scalafmt marker:"
		printf '%s\n' "$output"
		return 1
	}
	run git -C "$REPO" ls-files N.scala
	[ -z "$output" ] || { echo "git ls-files printed: $output"; return 1; }
	run git -C "$REPO" show HEAD:src/T.scala
	[ "$output" = "class T" ] || {
		echo "the committed src/T.scala does not hold its staged content:"
		printf '%s\n' "$output"
		return 1
	}
}

@test "a scalafmt rewrite over unstaged edits blocks the commit" {
	setup_hook_repo
	printf 'class U\n' >"$REPO/U.scala"
	git -C "$REPO" add U.scala
	printf 'class Unstaged\n' >>"$REPO/U.scala"
	local stubbin="$BATS_TEST_TMPDIR/scalabin"
	write_scalafmt_stub "$stubbin"
	run commit_with_stubbed_tools "$stubbin"
	[ "$status" -ne 0 ] || { echo "the commit passed although scalafmt rewrote a file with unstaged edits"; false; }
	assert_output_holds "$output" "U.scala holds unstaged edits and scalafmt rewrote it"
	assert_summary_reached
	run git -C "$REPO" show :U.scala
	[ "$output" = "class U" ] || {
		echo "the index does not hold the staged content of U.scala:"
		printf '%s\n' "$output"
		return 1
	}
}

@test "vendor pint stages only the files it rewrote" {
	setup_hook_repo
	stage_php_files_with_unstaged_edit
	write_stub "$REPO/vendor/bin" pint \
		'if [ "$1" = --test ]; then' \
		'	exit 1' \
		'fi' \
		'for f in *.php; do' \
		'	printf "pint = 1\\n" >>"$f"' \
		'done' \
		'exit 0'
	local stubbin="$BATS_TEST_TMPDIR/phpbin"
	write_stub "$stubbin" typos 'exit 0'
	run commit_with_stubbed_tools "$stubbin"
	[ "$status" -ne 0 ] || { echo "the commit passed although pint rewrote a file with unstaged edits"; false; }
	assert_output_holds "$output" "dirty.php holds unstaged edits and pint rewrote it"
	assert_summary_reached
	run git -C "$REPO" show :dirty.php
	[ "$output" = '<?php' ] || {
		echo "the index does not hold the staged content of dirty.php:"
		printf '%s\n' "$output"
		return 1
	}
}

@test "vendor php-cs-fixer stages only the files it rewrote" {
	setup_hook_repo
	stage_php_files_with_unstaged_edit
	write_stub "$REPO/vendor/bin" php-cs-fixer \
		'if [ "$1" = fix ] && [ "$2" = --dry-run ]; then' \
		'	exit 1' \
		'fi' \
		'for f in *.php; do' \
		'	printf "fixer = 1\\n" >>"$f"' \
		'done' \
		'exit 0'
	local stubbin="$BATS_TEST_TMPDIR/phpbin"
	write_stub "$stubbin" typos 'exit 0'
	run commit_with_stubbed_tools "$stubbin"
	[ "$status" -ne 0 ] || { echo "the commit passed although php-cs-fixer rewrote a file with unstaged edits"; false; }
	assert_output_holds "$output" "dirty.php holds unstaged edits and php-cs-fixer rewrote it"
	assert_summary_reached
	run git -C "$REPO" show :dirty.php
	[ "$output" = '<?php' ] || {
		echo "the index does not hold the staged content of dirty.php:"
		printf '%s\n' "$output"
		return 1
	}
}

@test "the global pint stages only the files it rewrote" {
	setup_hook_repo
	stage_php_files_with_unstaged_edit
	local stubbin="$BATS_TEST_TMPDIR/phpbin"
	write_stub "$stubbin" pint \
		'printf "pint = 1\\n" >>"$1"' \
		'exit 0'
	write_stub "$stubbin" typos 'exit 0'
	run commit_with_stubbed_tools "$stubbin"
	[ "$status" -ne 0 ] || { echo "the commit passed although pint rewrote a file with unstaged edits"; false; }
	assert_output_holds "$output" "dirty.php holds unstaged edits and pint rewrote it"
	assert_summary_reached
	run git -C "$REPO" show :dirty.php
	[ "$output" = '<?php' ] || {
		echo "the index does not hold the staged content of dirty.php:"
		printf '%s\n' "$output"
		return 1
	}
}

@test "prettier stages and blocks rewritten files inside a frontend folder" {
	setup_hook_repo
	echo '{}' >"$REPO/package.json"
	mkdir -p "$REPO/frontend"
	echo '{}' >"$REPO/frontend/package.json"
	printf 'let a = 1\n' >"$REPO/frontend/a.js"
	printf 'let b = 2\n' >"$REPO/frontend/b.js"
	git -C "$REPO" add package.json frontend/package.json frontend/a.js frontend/b.js
	printf 'let unstaged = 1\n' >>"$REPO/frontend/b.js"
	local stubbin="$BATS_TEST_TMPDIR/nodebin"
	write_npx_stub "$stubbin"
	run commit_with_stubbed_tools "$stubbin"
	[ "$status" -ne 0 ] || { echo "the commit passed although prettier rewrote a file with unstaged edits"; false; }
	assert_output_holds "$output" "Staged frontend/a.js, prettier rewrote it." "frontend/b.js holds unstaged edits and prettier rewrote it"
	assert_summary_reached
	run git -C "$REPO" show :frontend/a.js
	[[ "$output" == *"prettier = 1"* ]] || { echo "the index does not hold the rewrite of frontend/a.js"; return 1; }
	run git -C "$REPO" show :frontend/b.js
	[ "$output" = "let b = 2" ] || {
		echo "the index does not hold the staged content of frontend/b.js:"
		printf '%s\n' "$output"
		return 1
	}
}
