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

write_dash_stub() {
	local dir=$1 name=$2
	shift 2
	mkdir -p "$dir"
	{
		printf '%s\n' '#!/usr/bin/env bash' 'name="${0##*/}"' 'list=0'
		printf 'flags=(%s)\n' "$(printf '"%s" ' "$@")"
		printf '%s\n' \
			'printf "%s\n" "$*" >>"${DASH_LOG:?}_$name"' \
			'for arg in "$@"; do' \
			'	if [ "$arg" = -- ]; then' \
			'		list=1' \
			'	elif [ -n "$list" ]; then' \
			'		files+=("$arg")' \
			'	else' \
			'		known=0' \
			'		for flag in "${flags[@]}"; do' \
			'			[ "$flag" != "$arg" ] || known=1' \
			'		done' \
			'		if [ "$known" = 0 ]; then' \
			'			echo "stub $name received $arg before --" >&2' \
			'			exit 3' \
			'		fi' \
			'	fi' \
			'done' \
			'for f in "${files[@]}"; do' \
			'	printf "%s = 1\\n" "$name" >>"$f"' \
			'done' \
			'exit 0'
	} >"$dir/$name"
	chmod +x "$dir/$name"
}

write_cppcheck_stub() {
	local dir=$1
	mkdir -p "$dir"
	printf '%s\n' \
		'#!/usr/bin/env bash' \
		'printf "%s\n" "$*" >>"${DASH_LOG:?}_cppcheck"' \
		'for arg in "$@"; do' \
		'	case "$arg" in' \
		'	--enable=all | --error-exitcode=1) ;;' \
		'	./*) printf "cppcheck = 1\\n" >>"$arg" ;;' \
		'	*)' \
		'		echo "stub cppcheck received $arg without the ./ prefix" >&2' \
		'		exit 3' \
		'		;;' \
		'	esac' \
		'done' \
		'exit 0' >"$dir/cppcheck"
	chmod +x "$dir/cppcheck"
}

setup_root_crate() {
	printf '[package]\nname = "probe"\nversion = "0.1.0"\nedition = "2021"\n' >"$REPO/Cargo.toml"
	mkdir -p "$REPO/src"
	printf 'fn main(){println!("hi");}\n' >"$REPO/src/main.rs"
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
	write_stub "$stubbin" shfmt 'exit 0'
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
	[ "$status" -eq 1 ] || { echo "exit $status: $output"; false; }
	assert_output_holds "$output" "mvn spotless:apply failed."
	[[ "$output" == *$'Pre-commit checks failed. Fix issues or use --no-verify to bypass.\033[0m' ]] || {
		echo "the hook did not end with its failure line:"
		printf '%s\n' "$output"
		return 1
	}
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
	run git -C "$REPO" show :page.php
	[ "$output" = "$(printf '<?php\npint = 1')" ] || {
		echo "the index does not hold the rewrite of page.php:"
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
	run git -C "$REPO" show :page.php
	[ "$output" = "$(printf '<?php\nfixer = 1')" ] || {
		echo "the index does not hold the rewrite of page.php:"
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
	run git -C "$REPO" show :page.php
	[ "$output" = "$(printf '<?php\npint = 1')" ] || {
		echo "the index does not hold the rewrite of page.php:"
		printf '%s\n' "$output"
		return 1
	}
}

@test "a php file with the vendor php-cs-fixer prints no format skip" {
	setup_hook_repo
	printf '{}\n' >"$REPO/composer.json"
	printf '<?php\n' >"$REPO/page.php"
	git -C "$REPO" add composer.json page.php
	write_stub "$REPO/vendor/bin" php-cs-fixer 'exit 0'
	local stubbin="$BATS_TEST_TMPDIR/phpbin"
	mkdir -p "$stubbin"
	write_stub "$stubbin" typos 'exit 0'
	run commit_with_stubbed_tools "$stubbin"
	[ "$status" -eq 0 ] || { echo "exit $status: $output"; false; }
	assert_output_holds "$output" "Running php-cs-fixer..."
	[[ "$output" != *"php format skipped"* ]] || {
		echo "the hook printed a format skip beside the vendor php-cs-fixer:"
		printf '%s\n' "$output"
		return 1
	}
}

@test "cargo fmt stages the files of a crate at the repository root" {
	skip_unless_tool cargo
	setup_hook_repo
	setup_root_crate
	git -C "$REPO" add Cargo.toml src/main.rs
	run git -C "$REPO" commit -q -m "fix: add a crate at the repository root with an unformatted file"
	[ "$status" -eq 0 ] || { echo "exit $status: $output"; false; }
	assert_output_holds "$output" "Running cargo fmt in ...." "Staged src/main.rs, cargo fmt rewrote it."
	copy_committed Cargo.toml
	copy_committed src/main.rs
	run cargo fmt --check --manifest-path "$BATS_TEST_TMPDIR/Cargo.toml"
	[ "$status" -eq 0 ] || {
		echo "the committed main.rs is not cargo fmt clean:"
		printf '%s\n' "$output"
		return 1
	}
	run git -C "$REPO" diff --name-only
	[ -z "$output" ] || { echo "git diff --name-only printed: $output"; return 1; }
}

@test "a root crate rewrite over unstaged edits blocks the commit" {
	skip_unless_tool cargo
	setup_hook_repo
	setup_root_crate
	git -C "$REPO" add Cargo.toml src/main.rs
	printf '\nfn unstaged() {}\n' >>"$REPO/src/main.rs"
	run git -C "$REPO" commit -q -m "fix: add an unformatted file of a root crate with an unstaged edit"
	[ "$status" -ne 0 ] || { echo "the commit passed although cargo fmt rewrote a file with unstaged edits"; false; }
	assert_output_holds "$output" "src/main.rs holds unstaged edits and cargo fmt rewrote it"
	assert_summary_reached
	run git -C "$REPO" show :src/main.rs
	[ "$output" = "$(printf 'fn main(){println!("hi");}')" ] || {
		echo "the index does not hold the staged content of src/main.rs:"
		printf '%s\n' "$output"
		return 1
	}
}

@test "cargo fmt stages only the files of the crate it formatted, with the 2 crates a and b" {
	skip_unless_tool cargo
	setup_hook_repo
	local crate
	for crate in a b; do
		mkdir -p "$REPO/$crate/src"
		printf '[package]\nname = "%s"\nversion = "0.1.0"\nedition = "2021"\n' "$crate" >"$REPO/$crate/Cargo.toml"
		printf 'fn main(){println!("%s");}\n' "$crate" >"$REPO/$crate/src/main.rs"
	done
	printf 'fn other() {\n    println!("other");\n}\n' >"$REPO/a/src/other.rs"
	git -C "$REPO" add a b
	run git -C "$REPO" commit -q -m "fix: add 2 crates with unformatted files and a formatted file"
	[ "$status" -eq 0 ] || { echo "exit $status: $output"; false; }
	assert_output_holds "$output" "Staged a/src/main.rs, cargo fmt rewrote it." "Staged b/src/main.rs, cargo fmt rewrote it."
	[ "$(printf '%s\n' "$output" | grep -c 'Staged ' || true)" = 2 ] || {
		echo "the hook staged another file:"
		printf '%s\n' "$output"
		return 1
	}
	for crate in a b; do
		copy_committed "$crate/Cargo.toml"
		copy_committed "$crate/src/main.rs"
		run cargo fmt --check --manifest-path "$BATS_TEST_TMPDIR/$crate/Cargo.toml"
		[ "$status" -eq 0 ] || {
			echo "the committed main.rs of crate $crate is not cargo fmt clean:"
			printf '%s\n' "$output"
			return 1
		}
		run git -C "$REPO" diff --name-only -- "$crate"
		[ -z "$output" ] || { echo "crate $crate keeps unstaged changes: $output"; return 1; }
	done
}

@test "goimports stages only the files it rewrote" {
	skip_unless_tool go
	skip_unless_tool goimports
	setup_hook_repo
	printf 'module probe\n\ngo 1.21\n' >"$REPO/go.mod"
	printf 'package main\n\nimport "fmt"\n\nfunc main(){fmt.Println("hi")}\n' >"$REPO/a.go"
	printf 'package main\n\nfunc add(a int, b int) int {\n\treturn a + b\n}\n' >"$REPO/b.go"
	git -C "$REPO" add go.mod a.go b.go
	printf '\nfunc sub(a int, b int) int {\n\treturn a - b\n}\n' >>"$REPO/b.go"
	local stubbin="$BATS_TEST_TMPDIR/gobin"
	write_tool_wrappers "$stubbin" go goimports
	run commit_with_stubbed_tools "$stubbin"
	[ "$status" -eq 0 ] || { echo "exit $status: $output"; false; }
	assert_output_holds "$output" "Running goimports..." "Staged a.go, goimports rewrote it."
	[ "$(printf '%s\n' "$output" | grep -c 'Staged ' || true)" = 1 ] || {
		echo "the hook staged another file:"
		printf '%s\n' "$output"
		return 1
	}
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

@test "a goimports rewrite over unstaged edits blocks the commit" {
	skip_unless_tool go
	skip_unless_tool goimports
	setup_hook_repo
	printf 'module probe\n\ngo 1.21\n' >"$REPO/go.mod"
	printf 'package main\n\nimport "fmt"\n\nfunc main(){fmt.Println("hi")}\n' >"$REPO/b.go"
	git -C "$REPO" add go.mod b.go
	printf '\nfunc sub() {}\n' >>"$REPO/b.go"
	local stubbin="$BATS_TEST_TMPDIR/gobin"
	write_tool_wrappers "$stubbin" go goimports
	run commit_with_stubbed_tools "$stubbin"
	[ "$status" -ne 0 ] || { echo "the commit passed although goimports rewrote a file with unstaged edits"; false; }
	assert_output_holds "$output" "b.go holds unstaged edits and goimports rewrote it"
	assert_summary_reached
	run git -C "$REPO" show :b.go
	[ "$output" = "$(printf 'package main\n\nimport "fmt"\n\nfunc main(){fmt.Println("hi")}')" ] || {
		echo "the index does not hold the staged content of b.go:"
		printf '%s\n' "$output"
		return 1
	}
}

@test "shfmt and shellcheck receive a file name that starts with a dash after --" {
	setup_hook_repo
	printf '#!/usr/bin/env bash\nif true;then echo hi;fi\n' >"$REPO/-n.sh"
	git -C "$REPO" add -- -n.sh
	local stubbin="$BATS_TEST_TMPDIR/shellbin"
	write_dash_stub "$stubbin" shfmt -w
	write_dash_stub "$stubbin" shellcheck --severity=error
	write_stub "$stubbin" typos 'exit 0'
	export DASH_LOG="$BATS_TEST_TMPDIR/args"
	run commit_with_stubbed_tools "$stubbin"
	[ "$status" -eq 0 ] || { echo "exit $status: $output"; false; }
	assert_output_holds "$output" "Staged -n.sh, shfmt rewrote it."
	[ "$(cat "${DASH_LOG}_shfmt")" = "-w -- -n.sh" ] || {
		echo "shfmt received other arguments: $(cat "${DASH_LOG}_shfmt")"
		return 1
	}
	[ "$(cat "${DASH_LOG}_shellcheck")" = "--severity=error -- -n.sh" ] || {
		echo "shellcheck received other arguments: $(cat "${DASH_LOG}_shellcheck")"
		return 1
	}
	run git -C "$REPO" show HEAD:-n.sh
	[ "$output" = "$(printf '#!/usr/bin/env bash\nif true;then echo hi;fi\nshfmt = 1')" ] || {
		echo "the committed -n.sh does not hold the shfmt marker:"
		printf '%s\n' "$output"
		return 1
	}
}

@test "stylua and selene receive a file name that starts with a dash after --" {
	setup_hook_repo
	printf 'local x=1\nprint(x)\n' >"$REPO/-n.lua"
	git -C "$REPO" add -- -n.lua
	local stubbin="$BATS_TEST_TMPDIR/luabin"
	write_dash_stub "$stubbin" stylua
	write_dash_stub "$stubbin" selene
	write_stub "$stubbin" typos 'exit 0'
	export DASH_LOG="$BATS_TEST_TMPDIR/args"
	run commit_with_stubbed_tools "$stubbin"
	[ "$status" -eq 0 ] || { echo "exit $status: $output"; false; }
	assert_output_holds "$output" "Staged -n.lua, stylua rewrote it."
	[ "$(cat "${DASH_LOG}_stylua")" = "-- -n.lua" ] || {
		echo "stylua received other arguments: $(cat "${DASH_LOG}_stylua")"
		return 1
	}
	[ "$(cat "${DASH_LOG}_selene")" = "-- -n.lua" ] || {
		echo "selene received other arguments: $(cat "${DASH_LOG}_selene")"
		return 1
	}
	run git -C "$REPO" show HEAD:-n.lua
	[ "$output" = "$(printf 'local x=1\nprint(x)\nstylua = 1')" ] || {
		echo "the committed -n.lua does not hold the stylua marker:"
		printf '%s\n' "$output"
		return 1
	}
}

@test "clang-format receives a file name that starts with a dash after -- and cppcheck with the ./ prefix" {
	setup_hook_repo
	: >"$REPO/Makefile"
	printf 'int main(){int a=1;return a;}\n' >"$REPO/-n.c"
	git -C "$REPO" add Makefile -- -n.c
	local stubbin="$BATS_TEST_TMPDIR/cbin"
	write_dash_stub "$stubbin" clang-format -i
	write_cppcheck_stub "$stubbin"
	write_stub "$stubbin" typos 'exit 0'
	export DASH_LOG="$BATS_TEST_TMPDIR/args"
	run commit_with_stubbed_tools "$stubbin"
	[ "$status" -eq 0 ] || { echo "exit $status: $output"; false; }
	assert_output_holds "$output" "Staged -n.c, clang-format rewrote it."
	[ "$(cat "${DASH_LOG}_clang-format")" = "-i -- -n.c" ] || {
		echo "clang-format received other arguments: $(cat "${DASH_LOG}_clang-format")"
		return 1
	}
	[ "$(cat "${DASH_LOG}_cppcheck")" = "--enable=all --error-exitcode=1 ./-n.c" ] || {
		echo "cppcheck received other arguments: $(cat "${DASH_LOG}_cppcheck")"
		return 1
	}
	run git -C "$REPO" show HEAD:-n.c
	[ "$output" = "$(printf 'int main(){int a=1;return a;}\nclang-format = 1')" ] || {
		echo "the committed -n.c does not hold the clang-format marker:"
		printf '%s\n' "$output"
		return 1
	}
}

@test "gofmt and goimports receive a file name that starts with a dash after --" {
	setup_hook_repo
	printf 'module probe\n\ngo 1.21\n' >"$REPO/go.mod"
	printf 'package main\n\nfunc main() {}\n' >"$REPO/-n.go"
	git -C "$REPO" add go.mod -- -n.go
	local first="$BATS_TEST_TMPDIR/goimportsbin" second="$BATS_TEST_TMPDIR/gofmtbin"
	write_stub "$first" go 'exit 0'
	write_dash_stub "$first" goimports -w
	write_stub "$first" typos 'exit 0'
	export DASH_LOG="$BATS_TEST_TMPDIR/args"
	run commit_with_stubbed_tools "$first"
	[ "$status" -eq 0 ] || { echo "exit $status: $output"; false; }
	assert_output_holds "$output" "Staged -n.go, goimports rewrote it."
	[ "$(cat "${DASH_LOG}_goimports")" = "-w -- -n.go" ] || {
		echo "goimports received other arguments: $(cat "${DASH_LOG}_goimports")"
		return 1
	}
	run git -C "$REPO" show HEAD:-n.go
	[ "$output" = "$(printf 'package main\n\nfunc main() {}\ngoimports = 1')" ] || {
		echo "the committed -n.go does not hold the goimports marker:"
		printf '%s\n' "$output"
		return 1
	}
	printf '\nfunc second() {}\n' >>"$REPO/-n.go"
	git -C "$REPO" add -- -n.go
	write_stub "$second" go 'exit 0'
	write_dash_stub "$second" gofmt -w
	write_stub "$second" typos 'exit 0'
	run commit_with_stubbed_tools "$second"
	[ "$status" -eq 0 ] || { echo "exit $status: $output"; false; }
	assert_output_holds "$output" "Staged -n.go, gofmt rewrote it."
	[ "$(cat "${DASH_LOG}_gofmt")" = "-w -- -n.go" ] || {
		echo "gofmt received other arguments: $(cat "${DASH_LOG}_gofmt")"
		return 1
	}
	run git -C "$REPO" show HEAD:-n.go
	[ "$output" = "$(printf 'package main\n\nfunc main() {}\ngoimports = 1\n\nfunc second() {}\ngofmt = 1')" ] || {
		echo "the committed -n.go does not hold the gofmt marker:"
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
