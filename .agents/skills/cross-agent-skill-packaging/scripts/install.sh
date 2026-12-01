#!/usr/bin/env bash
# Install Agent Skills folders into the skill directories of several coding agents.
#
# Dry run by default: prints what it would do. Add --apply to make changes.
# Works with bash 3.2 (macOS default) and newer; no dependencies.
#
# Usage:
#   install.sh [options] SKILL_DIR [SKILL_DIR ...]
#   install.sh --from .agents/skills --agent claude --agent codex --scope personal --apply
#
# Options:
#   --agent NAME     claude | codex | cursor | copilot | gemini | all   (repeatable; default: all)
#   --scope SCOPE    personal (home directory, default) | project
#   --project DIR    project root for --scope project (default: current directory)
#   --mode MODE      symlink (default; updates follow the source) | copy
#   --from DIR       install every skill folder found in DIR (folders with SKILL.md)
#   --force          replace an existing skill folder or link with the same name
#   --apply          actually do it (otherwise dry run)
#   -h, --help       show this help
#
# Target directories (checked against vendor docs on 2026-12-01; see references/agent-paths.md):
#   agent     personal                 project
#   claude    ~/.claude/skills         .claude/skills
#   codex     ~/.agents/skills         .agents/skills
#   cursor    ~/.cursor/skills         .agents/skills
#   copilot   ~/.copilot/skills        .agents/skills
#   gemini    ~/.gemini/skills         .agents/skills
# Several agents share .agents/skills; each target directory is written once.

set -euo pipefail

usage() { sed -n '2,30p' "$0" | sed 's/^# \{0,1\}//'; }

AGENTS=""
SCOPE="personal"
PROJECT="$(pwd)"
MODE="symlink"
FORCE=0
APPLY=0
SKILLS=()

while [ $# -gt 0 ]; do
  case "$1" in
    --agent) AGENTS="$AGENTS $2"; shift 2 ;;
    --scope) SCOPE="$2"; shift 2 ;;
    --project) PROJECT="$2"; shift 2 ;;
    --mode) MODE="$2"; shift 2 ;;
    --from)
      [ -d "$2" ] || { echo "error: --from $2 is not a directory" >&2; exit 2; }
      for d in "$2"/*/; do
        [ -f "${d}SKILL.md" ] && SKILLS+=("${d%/}")
      done
      shift 2 ;;
    --force) FORCE=1; shift ;;
    --apply) APPLY=1; shift ;;
    -h|--help) usage; exit 0 ;;
    -*) echo "error: unknown option $1" >&2; exit 2 ;;
    *) SKILLS+=("${1%/}"); shift ;;
  esac
done

[ ${#SKILLS[@]} -gt 0 ] || { echo "error: no skills given (pass folders or --from DIR)" >&2; exit 2; }
case "$SCOPE" in personal|project) ;; *) echo "error: --scope must be personal or project" >&2; exit 2 ;; esac
case "$MODE" in symlink|copy) ;; *) echo "error: --mode must be symlink or copy" >&2; exit 2 ;; esac
[ -n "$AGENTS" ] || AGENTS="all"
case " $AGENTS " in *" all "*) AGENTS="claude codex cursor copilot gemini" ;; esac

target_dir() {
  local agent="$1"
  if [ "$SCOPE" = "personal" ]; then
    case "$agent" in
      claude) echo "$HOME/.claude/skills" ;;
      codex) echo "$HOME/.agents/skills" ;;
      cursor) echo "$HOME/.cursor/skills" ;;
      copilot) echo "$HOME/.copilot/skills" ;;
      gemini) echo "$HOME/.gemini/skills" ;;
      *) return 1 ;;
    esac
  else
    case "$agent" in
      claude) echo "$PROJECT/.claude/skills" ;;
      codex|cursor|copilot|gemini) echo "$PROJECT/.agents/skills" ;;
      *) return 1 ;;
    esac
  fi
}

abspath() { (cd "$1" && pwd -P); }

TARGETS=""
for agent in $AGENTS; do
  dir="$(target_dir "$agent")" || { echo "error: unknown agent '$agent'" >&2; exit 2; }
  case "
$TARGETS
" in *"
$dir
"*) ;; *) TARGETS="$TARGETS
$dir" ;; esac
done

run() {
  if [ "$APPLY" -eq 1 ]; then "$@"; else printf '  would run:'; printf ' %q' "$@"; printf '\n'; fi
}

[ "$APPLY" -eq 1 ] || echo "DRY RUN (add --apply to make changes)"
status=0
for skill in "${SKILLS[@]}"; do
  [ -f "$skill/SKILL.md" ] || { echo "skip: $skill has no SKILL.md" >&2; status=1; continue; }
  src="$(abspath "$skill")"
  name="$(basename "$src")"
  printf '%s\n' "$TARGETS" | while IFS= read -r dir; do
    [ -n "$dir" ] || continue
    dest="$dir/$name"
    if [ -e "$dest" ] || [ -L "$dest" ]; then
      if [ -L "$dest" ] && [ "$(readlink "$dest")" = "$src" ]; then
        echo "ok:   $dest already links to $src"
        continue
      fi
      if [ "$(abspath "$dest" 2>/dev/null || true)" = "$src" ]; then
        echo "ok:   $dest is the source itself"
        continue
      fi
      if [ "$FORCE" -ne 1 ]; then
        echo "skip: $dest exists (use --force to replace)"
        continue
      fi
      run rm -rf "$dest"
    fi
    echo "$MODE: $src -> $dest"
    run mkdir -p "$dir"
    if [ "$MODE" = "symlink" ]; then
      run ln -s "$src" "$dest"
    else
      run cp -R "$src" "$dest"
    fi
  done
done
exit $status
