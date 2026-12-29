#!/usr/bin/env bash

retire_settings_keys() {
	local merged="$1"
	local retired="$ROOT_DIR/.claude/settings.retired.json"
	[[ -f "$retired" ]] || return 0

	if command -v jq >/dev/null 2>&1; then
		local out="${merged}.retired"
		if jq --slurpfile r "$retired" '
			. as $doc |
			[$r[0] | keys[] | split(".") | . as $p
				| select(((try ($doc | getpath($p[:-1])) catch null) | type) == "object")] as $del |
			$doc | delpaths($del)
		' "$merged" >"$out" 2>/dev/null; then
			mv "$out" "$merged"
		else
			rm -f "$out"
		fi
	elif command -v python3 >/dev/null 2>&1; then
		local out="${merged}.retired"
		if python3 - "$merged" "$retired" >"$out" <<'PY'
import json, sys

try:
    with open(sys.argv[2], encoding="utf-8") as f:
        retired = json.load(f)
except (OSError, ValueError):
    retired = {}
if not isinstance(retired, dict):
    retired = {}
with open(sys.argv[1], encoding="utf-8") as f:
    doc = json.load(f)
for dotted in retired:
    segs = dotted.split(".")
    node = doc
    for seg in segs[:-1]:
        node = node.get(seg) if isinstance(node, dict) else None
        if node is None:
            break
    if isinstance(node, dict):
        node.pop(segs[-1], None)
print(json.dumps(doc, indent=2))
PY
		then
			mv "$out" "$merged"
		else
			rm -f "$out"
		fi
	fi
}

inject_claude_settings() {
	local template="$ROOT_DIR/.claude/settings.template.json"
	local settings="$HOME/.claude/settings.json"

	if [[ ! -f "$template" ]]; then
		echo -e "${YELLOW}Settings template not found: $template${NC}"
		return 0
	fi

	if [[ ! -f "$settings" ]]; then
		cp "$template" "$settings"
		retire_settings_keys "$settings"
		echo -e "${GREEN}Created $settings from template${NC}"
		return 0
	fi

	local tmp="${settings}.tmp"

	if command -v jq >/dev/null 2>&1; then
		if jq -s '.[1] * .[0]' "$template" "$settings" >"$tmp" 2>/dev/null; then
			retire_settings_keys "$tmp"
			mv "$tmp" "$settings"
			echo -e "${GREEN}Claude settings merged (template values applied, local-only keys preserved)${NC}"
			return 0
		fi
		rm -f "$tmp"
	elif command -v python3 >/dev/null 2>&1; then
		if python3 - "$template" "$settings" >"$tmp" <<'PY'
import json, sys

def overlay(live, template):
    if isinstance(live, dict) and isinstance(template, dict):
        out = dict(live)
        for key, value in template.items():
            out[key] = overlay(live[key], value) if key in live else value
        return out
    return template

with open(sys.argv[1]) as f:
    template = json.load(f)
with open(sys.argv[2]) as f:
    live = json.load(f)
if not isinstance(template, dict) or not isinstance(live, dict):
    sys.exit(1)
print(json.dumps(overlay(live, template), indent=2))
PY
		then
			retire_settings_keys "$tmp"
			mv "$tmp" "$settings"
			echo -e "${GREEN}Claude settings merged (template values applied, local-only keys preserved)${NC}"
			return 0
		fi
		rm -f "$tmp"
	else
		echo -e "${YELLOW}Neither jq nor python3 found, skipping settings merge${NC}"
		return 0
	fi

	echo -e "${YELLOW}$settings is not a valid JSON object, skipping settings merge${NC}"
	return 0
}

strip_windows_lsp_wrappers() {
	case "$OS" in
	linux | macos) ;;
	*) return 0 ;;
	esac

	local marketplace="$HOME/.claude/plugins/marketplaces/claude-plugins-official/.claude-plugin/marketplace.json"
	[[ -f "$marketplace" ]] || return 0
	command -v jq >/dev/null 2>&1 || return 0

	local tmp="${marketplace}.tmp"
	if ! jq '
		def bins: {
			"typescript": "typescript-language-server",
			"pyright": "pyright-langserver",
			"intelephense": "intelephense"
		};
		.plugins //= [] |
		.plugins |= map(
			if has("lspServers") and (.lspServers | type) == "object"
			then .lspServers |= with_entries(
				(bins[.key]) as $bin |
				if $bin != null and (.value.command? == "cmd.exe")
				then .value.command = $bin | .value.args = ["--stdio"]
				else .
				end
			)
			else .
			end
		)' "$marketplace" >"$tmp" 2>/dev/null; then
		rm -f "$tmp"
		return 0
	fi

	if cmp -s "$tmp" "$marketplace"; then
		rm -f "$tmp"
		return 0
	fi

	if jq -e . "$tmp" >/dev/null 2>&1; then
		mv "$tmp" "$marketplace"
		echo -e "${GREEN}Stripped cmd.exe wrappers from Claude LSP marketplace${NC}"
	else
		rm -f "$tmp"
	fi
}
