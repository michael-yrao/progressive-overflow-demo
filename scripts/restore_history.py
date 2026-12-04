"""Restore stashed prior attempts back into their solution files at session end.

new_problem.py extracts a retried problem's prior attempts into <root>/.history/<n>_<name>.txt
so the file opens on a blank page (no fold, no extension — the spoiler is physically gone).
This puts them back once the rep is done, reconstructing the single file with full dated
history exactly as it was before the extract.

    python scripts/restore_history.py                 # today's completed attempts
    python scripts/restore_history.py --date 20260713 # a specific session
    python scripts/restore_history.py --all           # restore every stash, unconditionally
    python scripts/restore_history.py --dry-run       # report, change nothing
    python scripts/restore_history.py --drop-blank PATH...  # drop blank stubs already folded upstream

**--drop-blank.** A scaffolded stub that was never attempted locally, whose rep was then done on
the site and folded into the same file upstream, would block the next pull (the stub and the fold
both change the file). Such a file is reset to HEAD and its stash deleted, but only when its newest
dated attempt has no body, its stash exists, and the stash text sits verbatim in `git show HEAD:<file>`
(nothing is lost). Anything else is kept with a one-line reason; only the named files are touched.

**A file is only restored once its dated attempt has a real body.** A retry that was
scaffolded but never attempted still has `pass` under today's stub — pasting the prior
attempts back would expose the old solution before the rep ever happened, the exact failure
the extract exists to prevent. So an un-attempted problem keeps its stash out of the file
(and, being committed, that stash survives a cut-short session onto the next machine).

Also migrates LEGACY folded files: a solution file still carrying an old
`# region ⚠ PRIOR ATTEMPTS` (from the pre-stash era) has the markers stripped here, same
attempt-has-body guard applied. No stash is involved for those — the code never left.
"""
from __future__ import annotations

import argparse
import ast
import io
import re
import subprocess
import tokenize
from collections.abc import Callable, Sequence
from pathlib import Path

import session_date
from new_problem import (
    BLOCK_SEPARATOR,
    HISTORY_DIRNAME,
    REGION_HEAD,
    history_dir,
    module_level_insert_at,
    solution_class_start,
    source_root,
    split_stash,
    strip_pointer,
    strip_spoiler_region,
    trim_trailing_blanks,
)

# Git runs hooks with a cp1252 console on Windows; the first emoji printed would
# otherwise kill the script mid-report while the commit still succeeds. See _console.
import _console

_console.force_utf8()

# `def maxPathSum_20260713(...)` or `class Solution_20260713:` / `class StockSpanner_20260713:`
# — the dated attempt. The class arm matches ANY dated class name, not just `Solution`, so a
# design problem (StockSpanner, LRUCache, …) is correctly seen as attempted.
DATED_ATTEMPT = r"^\s*(?:def\s+\w+_{stamp}\s*\(|class\s+\w+_{stamp}\b)"
# The banner new_problem.py writes above a dated stub; not code, never counts as a body.
BANNER = re.compile(r"^\s*#\s*──.*Attempt")
# Inside a dated *class* attempt these are scaffold new_problem.py wrote, not the learner's work.
DEF_HEAD = re.compile(r"^\s*(?:async\s+)?def\s+\w+\s*\(")
DECORATOR = re.compile(r"^\s*@\w")
DEFINITION_NODES = (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)
DATED_NAME_SUFFIX = re.compile(r"_\d{8}$")
# The helper banner older scaffolds wrote; restore dates the helper itself, so it is stripped.
OBSOLETE_NOTE_PREFIX = "# NOTE: suffix any helper class"


def indent_of(line: str) -> int:
    return len(line) - len(line.lstrip())


def attempt_has_body(lines: list[str], stamp: str) -> bool:
    """True if the dated attempt contains anything beyond `pass` / comments / blanks.

    A dated *class* attempt (a design problem — `class KthLargest_20260810:`) carries its own
    method signatures, which new_problem.py wrote as part of the scaffold. Those are not the
    learner's work, so they must not count as a body: treating them as one made every
    multi-method scaffold look attempted, and the guard would then paste the prior solution
    back into the file before the rep had run — the exact spoiler the extract exists to
    prevent.
    """
    head = re.compile(DATED_ATTEMPT.format(stamp=re.escape(stamp)))
    start = next((i for i, ln in enumerate(lines) if head.match(ln)), None)
    if start is None:
        return False

    is_class_attempt = lines[start].lstrip().startswith("class")
    base = indent_of(lines[start])
    in_signature = False
    for line in lines[start + 1:]:
        if not line.strip():
            continue
        if indent_of(line) <= base and not line.lstrip().startswith("#"):
            break
        stripped = line.strip()
        if in_signature:
            in_signature = not stripped.endswith(":")
            continue
        if is_class_attempt and (DECORATOR.match(line) or DEF_HEAD.match(line)):
            in_signature = not stripped.endswith(":")
            continue
        if stripped in ("pass", "..."):
            continue
        if stripped.startswith("#") or BANNER.match(line):
            continue
        return True
    return False


def find_source(number: str) -> Path | None:
    """The solution .py for a problem number — the stash filename drops the pattern folder,
    but the number is the identity, so glob it back (mirrors new_problem's twin check)."""
    matches = sorted(source_root().glob(f"*/{number}_*.py"))
    return matches[0] if matches else None


DATED_DEF_OR_CLASS = re.compile(r"^\s*(?:def\s+\w+|class\s+\w+)_(\d{8})\b", re.M)


def detect_session_stamp() -> str | None:
    """Newest dated-attempt stamp (`_YYYYMMDD`) across the stashed problems' source files.

    Restore runs at session end, and the stash exists only for problems touched THIS
    session — each such file carries today's dated attempt at the top. Defaulting to this
    instead of the wall clock is what keeps a **past-midnight close-out correct**: the stubs
    are stamped with the session's start date, so `now()` (already rolled to the next day)
    would look for an attempt that doesn't exist and wrongly declare every problem
    un-attempted, keeping all stashes out. Returns None (→ caller falls back to now()) when
    there's no stash or no stamp to read.
    """
    stamps: list[str] = []
    hist = history_dir()
    if hist.exists():
        for stash in hist.glob("*.txt"):
            m = re.match(r"(\d+)_", stash.name)
            src = find_source(m.group(1)) if m else None
            if src is None:
                continue
            stamps += DATED_DEF_OR_CLASS.findall(src.read_text(encoding="utf-8"))
    return max(stamps) if stamps else None


def duplicate_top_level_names(text: str) -> list[tuple[str, list[int]]]:
    """Top-level classes/functions defined more than once, as (name, line numbers).

    Why this check exists. Restore pastes the prior attempts back as a **verbatim line
    slice** and deliberately never parses their shape — that opacity is the invariant
    that keeps it working across dated methods, dated sibling classes and trailing
    unittest blocks. The cost is that it cannot notice when the merge lands two classes
    with the SAME name in one file, and Python silently binds the LAST one: today's
    attempt then runs a *previous attempt's* helper class.

    An undated helper (`TrieNode`) written today can be shadowed by an older attempt's
    helper of the same name. The classes may happen to be identical, so nothing crashes,
    which is the bad case: silently wrong. Restore now dates today's colliding helper itself
    (`date_colliding_helpers`); this check remains the net for anything it can't rename
    (no session stamp, a body that does not parse).

    Checking the merged text is cheap, needs no knowledge of the slice's shape, and so
    doesn't weaken the invariant above — it reads the RESULT, not the parts.
    """
    try:
        tree = ast.parse(text)
    except SyntaxError:
        return []  # a file mid-edit is not this check's problem
    seen: dict[str, list[int]] = {}
    for node in tree.body:
        if isinstance(node, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            seen.setdefault(node.name, []).append(node.lineno)
    return [(name, lines) for name, lines in seen.items() if len(lines) > 1]


def collision_warnings(path: Path, text: str) -> list[str]:
    """Human-readable warnings for duplicate definitions in `text`."""
    return [
        f"{path}: '{name}' defined {len(lines)}× (lines {', '.join(map(str, lines))}) — "
        f"Python binds the LAST one, so the newest attempt may be running an older "
        f"attempt's helper. Restore could not date it automatically; suffix the newest "
        f"with its date."
        for name, lines in duplicate_top_level_names(text)
    ]


def top_level_names(source: str) -> set[str] | None:
    """Names of the top-level classes/functions in `source`; None if it does not parse."""
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return None
    return {node.name for node in tree.body if isinstance(node, DEFINITION_NODES)}


def rename_name_tokens(source: str, name: str, new_name: str) -> str:
    """`source` with every NAME token equal to `name` renamed, spliced by (row, col) so
    formatting is untouched and strings and comments are never rewritten."""
    lines = source.split("\n")
    hits = [tok.start for tok in tokenize.generate_tokens(io.StringIO(source).readline)
            if tok.type == tokenize.NAME and tok.string == name]
    for row, col in sorted(hits, reverse=True):
        line = lines[row - 1]
        lines[row - 1] = line[:col] + new_name + line[col + len(name):]
    return "\n".join(lines)


def date_colliding_helpers(body_lines: list[str], merged_text: str,
                           stamp: str) -> tuple[list[str], list[str]]:
    """Today's undated top-level helpers that `merged_text` defines twice, renamed
    `<name>_<stamp>` in the body only. Returns (new body lines, renamed names).

    The stash is never touched: the oldest definition stays the undated canonical one.
    A body that does not parse is returned unchanged for `collision_warnings` to flag.
    """
    body_text = "\n".join(body_lines)
    body_names = top_level_names(body_text)
    if body_names is None:
        return body_lines, []
    colliding = [name for name, _ in duplicate_top_level_names(merged_text)
                 if name in body_names and not DATED_NAME_SUFFIX.search(name)]
    for name in colliding:
        body_text = rename_name_tokens(body_text, name, f"{name}_{stamp}")
    return body_text.split("\n"), colliding


def strip_obsolete_note(lines: list[str]) -> list[str]:
    """`lines` without the helper-suffix banner older scaffolds wrote."""
    return [ln for ln in lines if not ln.strip().startswith(OBSOLETE_NOTE_PREFIX)]


def insert_helpers(lines: list[str], helpers: list[str]) -> list[str]:
    """`lines` with the stashed module-level helpers placed directly above `class Solution:`
    (below anything the learner wrote in the gap), or past the imports when there is none.
    The helpers go in as the verbatim slice they were stashed as; two blank lines frame them."""
    at = solution_class_start(lines)
    if at is None:
        at = module_level_insert_at(lines)
    head = trim_trailing_blanks(lines[:at])
    tail = lines[at:]
    while tail and not tail[0].strip():
        tail = tail[1:]
    return (head + BLOCK_SEPARATOR if head else []) + helpers + (BLOCK_SEPARATOR + tail if tail else [])


def merge_stash(body: list[str], prior: list[str], helpers: list[str]) -> str:
    """The restored file text: today's body, helpers above `class Solution`, prior at EOF."""
    merged = body + [""] + prior if prior else body
    if helpers:
        merged = insert_helpers(merged, helpers)
    return "\n".join(merged).rstrip() + "\n"


def restore_stash(stash: Path, stamp: str | None, dry_run: bool,
                  warnings: list[str], renames: list[str]) -> str | None:
    """Paste `stash` back into its source file. Returns a skip reason, or None if restored."""
    m = re.match(r"(\d+)_", stash.name)
    if not m:
        return "unrecognized stash name"
    src = find_source(m.group(1))
    if src is None:
        return f"no source file for {m.group(1)}"

    src_lines = src.read_text(encoding="utf-8").splitlines()
    if stamp is not None and not attempt_has_body(src_lines, stamp):
        return f"attempt {stamp} still empty — keeping stash out"

    body = strip_pointer(src_lines)                 # drop the breadcrumb
    prior, helpers = split_stash(stash.read_text(encoding="utf-8"))  # no marker → old format
    if stamp is not None:
        body = strip_obsolete_note(body)
    text = merge_stash(body, prior, helpers)
    if stamp is not None:
        body, renamed = date_colliding_helpers(body, text, stamp)
        if renamed:
            text = merge_stash(body, prior, helpers)
        renames.extend(
            f"{m.group(1)}: dated today's helper {name} → {name}_{stamp} "
            f"(a restored attempt defines {name} too)" for name in renamed)
    # Checked on --dry-run too: the whole point is to see the collision BEFORE it lands.
    warnings.extend(collision_warnings(src, text))

    if not dry_run:
        src.write_text(text, encoding="utf-8", newline="\n")
        stash.unlink()
    return None


def strip_legacy_region(path: Path, stamp: str | None, dry_run: bool,
                        warnings: list[str]) -> str | None:
    """Strip a pre-stash `# region` fold from `path`. Returns a skip reason, or None if done."""
    text = path.read_text(encoding="utf-8")
    if REGION_HEAD not in text:
        return "no region"
    lines = text.splitlines()
    if stamp is not None and not attempt_has_body(lines, stamp):
        return f"attempt {stamp} still empty — keeping the fold"
    unfolded = "\n".join(strip_spoiler_region(lines)) + "\n"
    warnings.extend(collision_warnings(path, unfolded))
    if not dry_run:
        path.write_text(unfolded, encoding="utf-8", newline="\n")
    return None


GIT_TIMEOUT_SECONDS = 20
GitRunner = Callable[[Sequence[str], Path], "subprocess.CompletedProcess[str]"]


def run_git(args: Sequence[str], cwd: Path) -> "subprocess.CompletedProcess[str]":
    """Run `git <args>` in `cwd`, bounded by GIT_TIMEOUT_SECONDS; the caller reads returncode."""
    return subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True,
                          encoding="utf-8", timeout=GIT_TIMEOUT_SECONDS, check=False)


def _normalized(text: str) -> str:
    return text.replace("\r\n", "\n").strip()


def _kept(path: Path, reason: str) -> tuple[bool, str]:
    return False, f"Kept {path} ({reason})"


def drop_blank_stub(path: Path, git: GitRunner = run_git) -> tuple[bool, str]:
    """Reset `path` to HEAD and delete its stash when the stub is blank and already in HEAD.

    Returns (dropped, one report line). Every condition that fails keeps the file and names
    itself in the line; a git failure or timeout keeps it too.
    """
    if not path.is_file():
        return _kept(path, "no such file")
    text = path.read_text(encoding="utf-8")
    stamps = DATED_DEF_OR_CLASS.findall(text)
    if not stamps:
        return _kept(path, "no dated attempt stub")
    stamp = max(stamps)
    if attempt_has_body(text.splitlines(), stamp):
        return _kept(path, f"attempt {stamp} has a body")
    stash = path.parent.parent / HISTORY_DIRNAME / f"{path.stem}.txt"
    if not stash.is_file():
        return _kept(path, "no stash")
    stash_text = _normalized(stash.read_text(encoding="utf-8"))
    try:
        shown = git(["show", f"HEAD:./{path.name}"], path.parent)
        if shown.returncode != 0:
            return _kept(path, "not in HEAD")
        if not stash_text or stash_text not in _normalized(shown.stdout):
            return _kept(path, "stash text not found verbatim in HEAD")
        checkout = git(["checkout", "HEAD", "--", path.name], path.parent)
    except (OSError, subprocess.SubprocessError) as exc:
        return _kept(path, f"git failed: {exc.__class__.__name__}")
    if checkout.returncode != 0:
        return _kept(path, "git checkout failed")
    stash.unlink()
    if not any(stash.parent.iterdir()):
        stash.parent.rmdir()
    return True, f"Dropped {path} (blank stub; its stash is already in HEAD)"


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--drop-blank", nargs="+", metavar="PATH", default=None,
                    help="drop each named solution file whose stub is blank and whose stash "
                         "is already in HEAD (reset to HEAD, delete the stash); touches nothing else")
    ap.add_argument("--date", default=None,
                    help="session datestamp (YYYYMMDD); default = auto-detect from the "
                         "stashed files' newest dated attempt (correct across midnight), "
                         "else today")
    ap.add_argument("--all", action="store_true",
                    help="restore every stash / strip every region unconditionally, even "
                         "an un-attempted one — for reconciling old files, not session end")
    ap.add_argument("--dry-run", action="store_true", help="report only")
    args = ap.parse_args()

    if args.drop_blank is not None:
        for target in args.drop_blank:
            print(drop_blank_stub(Path(target))[1])
        return

    # Explicit --date wins; else the stubs' own newest dated attempt (it survives a
    # close-out that runs after the rollover hour); else the session date.
    rule_stamp = session_date.resolve(fmt="%Y%m%d")
    session_stamp = args.date or detect_session_stamp() or rule_stamp
    if not args.all and not args.date and session_stamp != rule_stamp:
        print(f"Using session date {session_stamp} (auto-detected from stubs; "
              f"the session-date rule says {rule_stamp}).")
    stamp = None if args.all else session_stamp
    verb = "Would restore" if args.dry_run else "Restored"
    done, kept, warnings, renames = [], [], [], []

    # 1. Restore stashes written by the new extract path.
    hist = history_dir()
    if hist.exists():
        for stash in sorted(hist.glob("*.txt")):
            reason = restore_stash(stash, stamp, args.dry_run, warnings, renames)
            (kept if reason else done).append((stash, reason))

    # 2. Migrate any legacy folded files (their code never left the file).
    for path in sorted(source_root().glob("*/*.py")):
        reason = strip_legacy_region(path, stamp, args.dry_run, warnings)
        if reason == "no region":
            continue
        (kept if reason else done).append((path, reason))

    for target, _ in done:
        print(f"{verb} {target}")
    for target, reason in kept:
        print(f"Kept {target} ({reason})")
    for rename in renames:
        print(rename)
    if not done:
        print("Nothing to restore.")

    # Surface loudly and last, so it survives a wall of "Restored ..." lines. Not fatal:
    # the paste itself is correct; these are the collisions auto-dating could not resolve.
    if warnings:
        print(f"\n⚠️  {len(warnings)} name collision(s) in the merged file(s):")
        for warning in warnings:
            print(f"   - {warning}")


if __name__ == "__main__":
    main()
