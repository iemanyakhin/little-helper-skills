"""A tiny YAML subset parser for tests (no PyYAML; standard library only).

Supports what the skill assets use: several documents separated by '---', comments,
block mappings and sequences by indentation, flow sequences [a, b] and flow mappings
{k: v}, single- and double-quoted strings, plain scalars, true/false/null and numbers.
Anything else (anchors, aliases, tags, block scalars, tabs) raises YAMLSubsetError, so
a file that parses here is also plain, portable YAML.
"""

import re

__all__ = ["YAMLSubsetError", "load_all", "load"]


class YAMLSubsetError(ValueError):
    pass


_INT = re.compile(r"^[-+]?\d+$")
_FLOAT = re.compile(r"^[-+]?(\d+\.\d*|\.\d+|\d+)([eE][-+]?\d+)?$")
_KEY = re.compile(r"^([^\s'\"{}\[\],#][^:#]*?|\"[^\"]*\"|'[^']*'):(?:\s+(.*))?$")


def _strip_comment(line, lineno):
    out, quote = [], None
    i = 0
    while i < len(line):
        ch = line[i]
        if quote:
            if ch == "\\" and quote == '"' and i + 1 < len(line):
                out.append(line[i:i + 2])
                i += 2
                continue
            if ch == quote:
                quote = None
        elif ch in "\"'" and (not out or out[-1][-1:] in " \t[{,:-" ):
            quote = ch
        elif ch == "#" and (i == 0 or line[i - 1] in " \t"):
            break
        out.append(ch)
        i += 1
    if quote:
        raise YAMLSubsetError("line %d: unterminated %s string" % (lineno, quote))
    return "".join(out).rstrip()


def _scalar(text, lineno):
    text = text.strip()
    if not text:
        return None
    if text[0] in "&*!|>%@`":
        raise YAMLSubsetError("line %d: unsupported YAML feature %r" % (lineno, text[0]))
    if text[0] == '"':
        if len(text) < 2 or text[-1] != '"':
            raise YAMLSubsetError("line %d: bad double-quoted string" % lineno)
        body = text[1:-1]
        return re.sub(r'\\(["\\/nt])', lambda m: {"n": "\n", "t": "\t"}.get(m.group(1), m.group(1)), body)
    if text[0] == "'":
        if len(text) < 2 or text[-1] != "'":
            raise YAMLSubsetError("line %d: bad single-quoted string" % lineno)
        return text[1:-1].replace("''", "'")
    low = text.lower()
    if low in ("true", "yes"):
        return True
    if low in ("false", "no"):
        return False
    if low in ("null", "~"):
        return None
    if _INT.match(text):
        return int(text)
    if _FLOAT.match(text):
        return float(text)
    return text


class _Flow(object):
    def __init__(self, text, lineno):
        self.s, self.i, self.lineno = text, 0, lineno

    def error(self, msg):
        raise YAMLSubsetError("line %d: %s in flow collection %r" % (self.lineno, msg, self.s))

    def ws(self):
        while self.i < len(self.s) and self.s[self.i] in " \t":
            self.i += 1

    def value(self, stops):
        self.ws()
        if self.i >= len(self.s):
            self.error("unexpected end")
        ch = self.s[self.i]
        if ch == "[":
            return self.seq()
        if ch == "{":
            return self.mapping()
        if ch in "\"'":
            j = self.i + 1
            while j < len(self.s):
                if self.s[j] == "\\" and ch == '"':
                    j += 2
                    continue
                if self.s[j] == ch:
                    if ch == "'" and self.s[j + 1:j + 2] == "'":
                        j += 2
                        continue
                    break
                j += 1
            else:
                self.error("unterminated string")
            raw = self.s[self.i:j + 1]
            self.i = j + 1
            return _scalar(raw, self.lineno)
        j = self.i
        while j < len(self.s) and self.s[j] not in stops:
            j += 1
        raw = self.s[self.i:j]
        self.i = j
        return _scalar(raw, self.lineno)

    def seq(self):
        self.i += 1
        out = []
        self.ws()
        if self.s[self.i:self.i + 1] == "]":
            self.i += 1
            return out
        while True:
            out.append(self.value(",]"))
            self.ws()
            ch = self.s[self.i:self.i + 1]
            self.i += 1
            if ch == "]":
                return out
            if ch != ",":
                self.error("expected , or ]")

    def mapping(self):
        self.i += 1
        out = {}
        self.ws()
        if self.s[self.i:self.i + 1] == "}":
            self.i += 1
            return out
        while True:
            key = self.value(":,}")
            self.ws()
            if self.s[self.i:self.i + 1] != ":":
                self.error("expected ':' after key %r" % (key,))
            self.i += 1
            if key in out:
                self.error("duplicate key %r" % (key,))
            out[key] = self.value(",}")
            self.ws()
            ch = self.s[self.i:self.i + 1]
            self.i += 1
            if ch == "}":
                return out
            if ch != ",":
                self.error("expected , or }")


def _value(text, lineno):
    text = text.strip()
    if text[:1] in "[{":
        flow = _Flow(text, lineno)
        val = flow.value("")
        flow.ws()
        if flow.i != len(text):
            flow.error("trailing text")
        return val
    return _scalar(text, lineno)


def _parse_block(lines, pos, indent):
    """lines: list of (lineno, indent, text). Returns (value, next_pos)."""
    if lines[pos][2].startswith("- ") or lines[pos][2] == "-":
        return _parse_seq(lines, pos, indent)
    return _parse_map(lines, pos, indent)


def _parse_seq(lines, pos, indent):
    out = []
    while pos < len(lines) and lines[pos][1] == indent and (lines[pos][2].startswith("- ") or lines[pos][2] == "-"):
        lineno, _, text = lines[pos]
        item = text[1:].strip()
        pos += 1
        if not item:
            if pos < len(lines) and lines[pos][1] > indent:
                val, pos = _parse_block(lines, pos, lines[pos][1])
            else:
                val = None
        elif _KEY.match(item) and item[0] not in "[{\"'":
            # "- key: value" starts a mapping whose keys sit at indent + 2.
            sub = [(lineno, indent + 2, item)]
            while pos < len(lines) and lines[pos][1] > indent:
                sub.append(lines[pos])
                pos += 1
            val, used = _parse_map(sub, 0, indent + 2)
            if used != len(sub):
                raise YAMLSubsetError("line %d: bad indentation in sequence item" % sub[used][0])
        else:
            val = _value(item, lineno)
        out.append(val)
    return out, pos


def _parse_map(lines, pos, indent):
    out = {}
    while pos < len(lines) and lines[pos][1] == indent:
        lineno, _, text = lines[pos]
        if text.startswith("- "):
            break
        m = _KEY.match(text)
        if not m:
            raise YAMLSubsetError("line %d: expected 'key: value', got %r" % (lineno, text))
        key = _scalar(m.group(1), lineno)
        if key in out:
            raise YAMLSubsetError("line %d: duplicate key %r" % (lineno, key))
        rest = (m.group(2) or "").strip()
        pos += 1
        if rest:
            out[key] = _value(rest, lineno)
        elif pos < len(lines) and (lines[pos][1] > indent or
                                   (lines[pos][1] == indent and lines[pos][2].startswith("- "))):
            out[key], pos = _parse_block(lines, pos, lines[pos][1])
        else:
            out[key] = None
    if pos < len(lines) and lines[pos][1] > indent:
        raise YAMLSubsetError("line %d: unexpected indentation" % lines[pos][0])
    return out, pos


def load_all(text):
    """Parse every document in `text`; returns a list (empty documents are skipped)."""
    docs, current = [], []
    for lineno, raw in enumerate(text.splitlines(), 1):
        if "\t" in raw[:len(raw) - len(raw.lstrip())]:
            raise YAMLSubsetError("line %d: tabs in indentation" % lineno)
        if raw.rstrip() in ("---", "..."):
            docs.append(current)
            current = []
            continue
        if raw.startswith("%"):
            raise YAMLSubsetError("line %d: directives are not supported" % lineno)
        line = _strip_comment(raw, lineno)
        if not line.strip():
            continue
        current.append((lineno, len(line) - len(line.lstrip(" ")), line.strip()))
    docs.append(current)
    out = []
    for lines in docs:
        if not lines:
            continue
        if lines[0][1] != 0:
            raise YAMLSubsetError("line %d: document must start at column 0" % lines[0][0])
        val, pos = _parse_block(lines, 0, 0)
        if pos != len(lines):
            raise YAMLSubsetError("line %d: could not parse" % lines[pos][0])
        out.append(val)
    return out


def load(text):
    docs = load_all(text)
    if len(docs) != 1:
        raise YAMLSubsetError("expected one document, found %d" % len(docs))
    return docs[0]
