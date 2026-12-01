"""How much context each skill costs an agent, in estimated tokens.

Agents load skills in three tiers (agentskills.io specification, "Progressive
disclosure"): metadata (name + description, ~100 tokens, always loaded), the SKILL.md
body (< 5000 tokens recommended, loaded on activation) and resources (loaded on demand).

Estimate (no tokenizer, no dependencies): Latin and other characters / 4, Cyrillic
characters / 2.5 - the validator's estimate_tokens(). Pure English text gives chars/4,
pure Russian chars/2.5. Real tokenizers differ by model; expect roughly +-30%.
"""

import os

from benchmarks.common import SKILL_VALIDATE, SKILLS, load

METADATA_GUIDE = 100     # agentskills.io: "~100 tokens"
BODY_GUIDE = 5000        # agentskills.io: "< 5000 tokens recommended"


def cyrillic_share(text):
    if not text:
        return 0.0
    return sum(1 for ch in text if "\u0400" <= ch <= "\u04ff") / float(len(text))


def skill_cost(path, validator):
    with open(os.path.join(path, "SKILL.md"), encoding="utf-8") as fh:
        text = fh.read()
    fm, body, err = validator.parse_frontmatter(text)
    if err:
        raise ValueError("%s: %s" % (path, err))
    meta_text = "name: %s\ndescription: %s" % (fm["name"], fm["description"])
    # The largest file in references/ (assets/ when a skill has no references/).
    largest = None
    for sub in ("references", "assets"):
        folder = os.path.join(path, sub)
        files = sorted(os.listdir(folder)) if os.path.isdir(folder) else []
        for name in files:
            fpath = os.path.join(folder, name)
            if not os.path.isfile(fpath):
                continue
            with open(fpath, encoding="utf-8") as fh:
                content = fh.read()
            tokens = validator.estimate_tokens(content)
            if largest is None or tokens > largest["tokens"]:
                largest = {"file": "%s/%s" % (sub, name), "tokens": tokens,
                           "cyrillic_share": round(cyrillic_share(content), 3)}
        if largest:
            break
    return {
        "skill": fm["name"],
        "metadata_chars": len(meta_text),
        "metadata_tokens": validator.estimate_tokens(meta_text),
        "body_lines": body.count("\n") + 1 if body else 0,
        "body_chars": len(body),
        "body_tokens": validator.estimate_tokens(body),
        "body_cyrillic_share": round(cyrillic_share(body), 3),
        "largest_resource": largest,
    }


def run(quick=False):
    validator = load(SKILL_VALIDATE)
    rows = [skill_cost(p, validator) for p in validator.find_skills(SKILLS)]
    return {
        "estimate": "latin_chars/4 + cyrillic_chars/2.5",
        "guidance": {"metadata_tokens": METADATA_GUIDE, "body_tokens": BODY_GUIDE},
        "skills": rows,
        "total_metadata_tokens": sum(r["metadata_tokens"] for r in rows),
    }
