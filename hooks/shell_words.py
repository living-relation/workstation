"""Python twin of shell-words.ps1: split a Bash or PowerShell command line into simple commands.

Change both together. Quotes are removed from words, so "--force" and --force read the same, and text inside
a quoted word, a comment or a heredoc body is never read as a command. $( ), bash backticks, ( ), bash -c,
pwsh -Command, cmd /c, eval, and a heredoc fed to a shell are commands too.

commands(text, shell) returns a list of Command. Command.mark is 'push' / 'pop' around a subshell or nested
script, else ''. It is a reader for the guards, not a shell: variables are not expanded. Stdlib only.
"""
import re

PLAIN = re.compile(r"""[^ \t\r\n;&|(){}$`\\'"#<>@]+""")
HERE_OPEN = re.compile(r"""@['"][ \t]*\r?\n""")
DOC_OPEN = re.compile(r"""<<(-?)[ \t]*(?:'([^']*)'|"([^"]*)"|\\?([^\s;|&<>()]+))""")
FD = re.compile(r"[ \t]*(\d+|-)")
SHELLS = ("bash", "sh", "zsh", "dash")
SKIPPED = ("&", ".", "()", "command", "exec", "builtin", "nohup", "time", "then", "do", "else", "elif", "if",
           "while", "until", "!", "setsid", "wsl")
PREFIXES = ("sudo", "env", "nice", "timeout", "stdbuf", "xargs")


class Command:
    def __init__(self, name="", args=None, redirects=None, sep="", stdin=None, mark=""):
        self.name, self.args, self.redirects = name, args or [], redirects or []
        self.sep, self.stdin, self.mark = sep, stdin, mark


def shell_kind(tool_name):
    return {"Bash": "bash", "PowerShell": "powershell"}.get(tool_name, "any")


def program(words):
    k, n = 0, len(words)
    while k < n:
        w = words[k]
        low = w.lower()
        if re.match(r"^[A-Za-z_]\w*\+?=", w) or re.match(r"^\$[\w:]+\+?=", w):
            k += 1
        elif re.match(r"^\$[\w:]+$", w) and k + 1 < n and re.match(r"^\+?=$", words[k + 1]):
            k += 2
        elif low in SKIPPED:
            k += 1
        elif low in PREFIXES:
            k += 1
            while k < n:
                o = words[k]
                if re.match(r"^-[unsk]$", o):
                    k += 2
                elif o.startswith("-") or re.match(r"^[A-Za-z_]\w*=", o) or (
                        low == "timeout" and re.match(r"^\d+(\.\d+)?[smhd]?$", o)):
                    k += 1
                else:
                    break
        else:
            break
    if k >= n:
        return "", []
    name = re.sub(r"\.(exe|cmd|bat)$", "", re.split(r"[\\/]", words[k])[-1].lower())
    return name, words[k + 1:]


class _State:
    def __init__(self):
        self.words, self.redirects, self.docs, self.buf = [], [], [], []
        self.redir, self.stdin, self.has = "", None, False

    def add(self, text):
        self.buf.append(text)
        self.has = True

    def word(self):
        if not self.has:
            return
        word = "".join(self.buf)
        if self.redir == "out":
            self.redirects.append(word)
        elif self.redir == "str":
            self.stdin = word
        elif self.redir != "in":
            self.words.append(word)
        self.redir, self.buf, self.has = "", [], False


class _Reader:
    def __init__(self, text, shell, out, depth):
        self.s, self.shell, self.out, self.depth = text, shell, out, depth

    def group(self, start, closer):
        if self.depth >= 12:
            return len(self.s)
        self.depth += 1
        self.out.append(Command(mark="push"))
        end = self.run(start, closer)
        self.out.append(Command(mark="pop"))
        self.depth -= 1
        return end

    def script(self, text, shell):
        if self.depth >= 12 or not text:
            return
        self.out.append(Command(mark="push"))
        _Reader(text, shell, self.out, self.depth + 1).run(0, "")
        self.out.append(Command(mark="pop"))

    def wrapper(self, cmd):
        name, args = cmd.name, cmd.args
        if name in SHELLS:
            for j in range(len(args) - 1):
                if re.match(r"^-[a-zA-Z]*c[a-zA-Z]*$", args[j]):
                    self.script(args[j + 1], "bash")
                    return
            if cmd.stdin:
                self.script(cmd.stdin, "bash")
        elif name in ("pwsh", "powershell"):
            for j in range(len(args) - 1):
                if re.match(r"(?i)^[-/](c|co|com|comm|comma|comman|command)$", args[j]):
                    self.script(" ".join(args[j + 1:]), "powershell")
                    return
        elif name == "cmd":
            for j in range(len(args) - 1):
                if re.match(r"(?i)^//?[ck]$", args[j]):
                    self.script(" ".join(args[j + 1:]), "any")
                    return
        elif name == "eval":
            self.script(" ".join(args), "bash")
        elif name in ("iex", "invoke-expression"):
            self.script(" ".join(args), "powershell")

    def command(self, st, sep):
        st.word()
        if not st.words and not st.redirects:
            if sep and sep != ";" and self.out:
                self.out[-1].sep = sep
            return
        name, args = program(st.words)
        cmd = Command(name, args, st.redirects, sep, st.stdin)
        self.out.append(cmd)
        for doc in st.docs:
            if not doc["name"]:
                doc["name"], doc["args"] = name, args
        st.words, st.redirects, st.stdin = [], [], None
        self.wrapper(cmd)

    def docs(self, st, pos):
        s = self.s
        for doc in st.docs:
            body = []
            while pos < len(s):
                nl = s.find("\n", pos)
                if nl < 0:
                    nl = len(s)
                line = s[pos:nl].rstrip("\r")
                skip = 0
                if doc["strip"]:
                    skip = len(line) - len(line.lstrip("\t"))
                    line = line[skip:]
                if line == doc["delim"]:
                    pos = nl + 1
                    break
                if line.startswith(doc["delim"] + ")"):
                    pos += skip + len(doc["delim"])
                    break
                body.append(line + "\n")
                pos = nl + 1
            if doc["name"] in SHELLS and all(a.startswith("-") for a in doc["args"]):
                self.script("".join(body), "bash")
        st.docs = []
        return min(pos, len(s))

    def run(self, start, closer):
        s, n = self.s, len(self.s)
        bash, ps = self.shell == "bash", self.shell == "powershell"
        st = _State()
        parens = braces = 0
        i = start
        while i < n:
            plain = PLAIN.match(s, i)
            if plain:
                st.add(plain.group(0))
                i = plain.end()
                continue
            c = s[i]
            nxt = s[i + 1] if i + 1 < n else ""
            if closer and c == closer and (closer != ")" or parens == 0):
                self.command(st, "")
                return i + 1
            if c in " \t\r":
                st.word()
                i += 1
            elif c == "\n":
                self.command(st, ";")
                i += 1
                if st.docs:
                    i = self.docs(st, i)
            elif ((c == "\\" and not ps) or (c == "`" and not bash)) and nxt in ("\n", "\r"):
                i += 2
                if nxt == "\r" and i < n and s[i] == "\n":
                    i += 1
            elif c == ";":
                self.command(st, ";")
                i += 1
            elif c == "&":
                if nxt == "&":
                    self.command(st, "&&")
                    i += 2
                elif nxt == ">":
                    st.word()
                    i += 1
                elif not st.has and not st.words:
                    i += 1
                else:
                    self.command(st, "&")
                    i += 1
            elif c == "|":
                if nxt == "|":
                    self.command(st, "||")
                    i += 2
                else:
                    self.command(st, "|")
                    i += 1
            elif c == "(":
                so_far = "".join(st.buf)
                if not st.has or so_far.endswith(("=", "@")):
                    i = self.group(i + 1, ")")
                    st.add("()")
                else:
                    parens += 1
                    st.add(c)
                    i += 1
            elif c == ")":
                if parens > 0:
                    parens -= 1
                    st.add(c)
                else:
                    self.command(st, ";")
                i += 1
            elif c == "{":
                if not st.has and (not bash or not nxt or nxt.isspace()):
                    self.command(st, "{")
                else:
                    braces += 1
                    st.add(c)
                i += 1
            elif c == "}":
                if braces > 0:
                    braces -= 1
                    st.add(c)
                else:
                    self.command(st, "}")
                i += 1
            elif c == "$":
                if nxt == "(" and s[i + 2:i + 3] == "(":
                    end = s.find("))", i + 3)
                    st.add("$()")
                    i = n if end < 0 else end + 2
                elif nxt == "(":
                    i = self.group(i + 2, ")")
                    st.add("$()")
                elif nxt == "{":
                    end = s.find("}", i + 2)
                    end = n - 1 if end < 0 else end
                    st.add(s[i:end + 1])
                    i = end + 1
                else:
                    st.add(c)
                    i += 1
            elif c == "`":
                if bash:
                    i = self.group(i + 1, "`")
                    st.add("$()")
                elif ps and nxt:
                    st.add(nxt)
                    i += 2
                else:
                    st.add(c)
                    i += 1
            elif c == "\\":
                # Bash drops a backslash before any character; before a letter or digit it is kept here.
                if bash and nxt and not nxt.isalnum():
                    st.add(nxt)
                    i += 2
                else:
                    st.add(c)
                    i += 1
            elif c == "'":
                st.has = True
                j = i + 1
                while j < n:
                    end = s.find("'", j)
                    if end < 0:
                        st.add(s[j:])
                        j = n
                        break
                    st.add(s[j:end])
                    if ps and s[end + 1:end + 2] == "'":
                        st.add("'")
                        j = end + 2
                        continue
                    j = end + 1
                    break
                i = j
            elif c == '"':
                st.has = True
                j = i + 1
                while j < n:
                    d = s[j]
                    e = s[j + 1] if j + 1 < n else ""
                    if d == '"':
                        if ps and e == '"':
                            st.add('"')
                            j += 2
                            continue
                        break
                    if d == "\\" and not ps and e and (e == '"' or (bash and e in "\\$`")):
                        st.add(e)
                        j += 2
                    elif d == "`" and ps and e:
                        st.add(e)
                        j += 2
                    elif d == "$" and e == "(":
                        j = self.group(j + 2, ")")
                        st.add("$()")
                    elif d == "`" and bash:
                        j = self.group(j + 1, "`")
                        st.add("$()")
                    else:
                        st.add(d)
                        j += 1
                i = j + 1
            elif c == "#":
                if st.has:
                    st.add(c)
                    i += 1
                else:
                    end = s.find("\n", i)
                    i = n if end < 0 else end
            elif c == "@":
                opened = HERE_OPEN.match(s, i) if not bash and nxt in ("'", '"') else None
                if opened:
                    begin = opened.end()
                    close = re.compile("(?m)^" + nxt + "@").search(s, begin)
                    st.add(s[begin:close.start()] if close else s[begin:])
                    i = close.start() + 2 if close else n
                else:
                    st.add(c)
                    i += 1
            elif c == "<":
                if ps and nxt == "#":
                    end = s.find("#>", i + 2)
                    i = n if end < 0 else end + 2
                    continue
                st.word()
                if nxt == "<" and s[i + 2:i + 3] == "<":
                    st.redir = "str"
                    i += 3
                    continue
                if nxt == "<" and not ps:
                    opened = DOC_OPEN.match(s, i)
                    if opened:
                        delim = "".join(g or "" for g in opened.group(2, 3, 4))
                        st.docs.append({"delim": delim, "strip": opened.group(1) == "-", "name": "", "args": []})
                        i = opened.end()
                        continue
                if nxt == "(":
                    i = self.group(i + 2, ")")
                    continue
                st.redir = "in"
                i += 1
            elif c == ">":
                if st.has and re.match(r"^(\d+|\*)$", "".join(st.buf)):
                    st.buf, st.has = [], False
                st.word()
                i += 1
                if nxt in (">", "|"):
                    i += 1
                if i < n and s[i] == "&":
                    i += 1
                    fd = FD.match(s, i)
                    if fd:
                        i = fd.end()
                        continue
                st.redir = "out"
            else:
                st.add(c)
                i += 1
        self.command(st, "")
        return n


def commands(text, shell="any"):
    out = []
    _Reader(text or "", shell, out, 0).run(0, "")
    return out
