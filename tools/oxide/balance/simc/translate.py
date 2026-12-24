"""The simulator's Python, written out as C.

The scorer's battle, trainer AI and search are about 9,000 lines of plain
Python that use a small part of the language. This turns the functions a
reading needs into C that does the same thing step for step, so there is one
simulator to maintain: a change to the Python is a change to the C the next
time it is built (engine.py builds it when it is out of date).

It starts from a few root functions and follows every call. Names are looked
up in the live modules, so a function that one module replaces in another
(perfectline's effectiveness in fightsim) is followed as Python would. A
module's tables are not written into the C: they are copied in when the
engine starts (Unit.tables). A function kept by functools.lru_cache reads the
game's files, so it is asked of Python once per argument and remembered.

What it does with types: a value is a runtime.h V unless every assignment to a
local shows it is always a whole number (I), a float (F) or a truth value (B).

Anything it does not know how to write raises Unknown with the line, so a new
piece of Python in the simulator fails the build rather than going wrong.
"""
import ast
import builtins
import collections
import copy
import functools
import inspect
import re
import types


class Unknown(Exception):
    """Python this cannot write as C."""


E = collections.namedtuple("E", "c t lv")
E.__doc__ = """A C expression: its text, its type (V, I, F, B or None while not
yet known), and how it may be ordered: 0 fixed, 1 reads something a call may
change, 2 changes something."""

LIVE = ("Mon", "Side", "Battle", "Move")       # classes whose instances Python hands over
MATH = {"sqrt": ("sqrt", "F"), "exp": ("exp", "F"), "log": ("log", "F"), "ceil": ("(I)ceil", "I"),
        "floor": ("(I)floor", "I")}
RNG_METHODS = {"random", "randint", "randrange", "choice", "choices", "sample", "uniform", "getrandbits"}
BUILTIN_METHODS = {"append", "extend", "insert", "pop", "remove", "index", "count", "sort", "reverse", "clear", "copy",
                   "get", "items", "values", "keys", "update", "setdefault", "add", "discard", "startswith", "endswith",
                   "join", "lower", "title", "split", "union", "isdisjoint", "issubset"} | RNG_METHODS


def c_text(s):
    return '"' + "".join(c if 32 <= ord(c) < 127 and c not in '"\\?' else "".join(f"\\{b:03o}" for b in c.encode())
                         for c in s) + '"'


def source_of(fn):
    return inspect.unwrap(fn).__code__


class Files:
    """The parsed source files, and where each function starts in them."""

    def __init__(self):
        self.trees, self.at = {}, {}

    def tree(self, path):
        if path not in self.trees:
            with open(path, encoding="utf-8") as fh:
                self.trees[path] = t = ast.parse(fh.read())
            for n in ast.walk(t):
                if isinstance(n, (ast.FunctionDef, ast.Lambda)):
                    line = min([n.lineno] + [d.lineno for d in getattr(n, "decorator_list", ())])
                    self.at.setdefault((path, line), []).append(n)
        return self.trees[path]

    def node(self, code):
        """The source of a function, by where its code says it starts."""
        self.tree(code.co_filename)
        found = self.at.get((code.co_filename, code.co_firstlineno), [])
        kind = ast.Lambda if code.co_name == "<lambda>" else ast.FunctionDef
        found = [n for n in found if isinstance(n, kind) and (kind is ast.Lambda or n.name == code.co_name)]
        if len(found) > 1:
            spots = {(a, c) for a, _b, c, _d in code.co_positions() if a and c}
            found = [n for n in found if spots and all(
                (n.lineno, n.col_offset) <= s <= (n.end_lineno, n.end_col_offset) for s in spots)]
            found.sort(key=lambda n: (n.end_lineno - n.lineno, n.end_col_offset - n.col_offset))
        if not found:
            raise Unknown(f"no source for {code.co_qualname} at {code.co_filename}:{code.co_firstlineno}")
        return found[0]


def state_of(o):
    """{attribute: value} of an object, slots included."""
    out = {k: getattr(o, k) for c in type(o).__mro__ for k in getattr(c, "__slots__", ()) if hasattr(o, k)}
    out.update(getattr(o, "__dict__", {}))
    return out


def own_names(node):
    """(parameters, other locals, names declared nonlocal or global) of a
    function; a comprehension's variables are its own."""
    a = node.args
    params = [x.arg for x in a.posonlyargs + a.args] + ([a.vararg.arg] if a.vararg else [])
    if a.kwarg or a.kwonlyargs:
        raise Unknown(f"line {node.lineno}: keyword-only arguments")
    local, away = set(), set()

    def walk(n):
        if isinstance(n, (ast.FunctionDef, ast.Lambda)):
            if isinstance(n, ast.FunctionDef):
                local.add(n.name)
            return
        if isinstance(n, (ast.ListComp, ast.SetComp, ast.GeneratorExp, ast.DictComp)):
            walk(n.generators[0].iter)
            return
        if isinstance(n, (ast.Nonlocal, ast.Global)):
            away.update(n.names)
        if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store):
            local.add(n.id)
        if isinstance(n, (ast.Import, ast.ImportFrom)):
            local.update((x.asname or x.name).split(".")[0] for x in n.names)
        for k in ast.iter_child_nodes(n):
            walk(k)
    for n in node.body if isinstance(node, ast.FunctionDef) else [node.body]:
        walk(n)
    return params, local - set(params) - away, away


def used_inside(node):
    """The names a nested function takes from outside itself."""
    params, local, away = own_names(node)
    mine = set(params) | local
    out = set(away)
    seen = set()

    def walk(n, shadow):
        if isinstance(n, (ast.FunctionDef, ast.Lambda)):
            for d in n.args.defaults:
                walk(d, shadow)
            out.update(used_inside(n) - mine - shadow)
            return
        if isinstance(n, (ast.ListComp, ast.SetComp, ast.GeneratorExp, ast.DictComp)):
            inner = shadow | {x.id for g in n.generators for x in ast.walk(g.target) if isinstance(x, ast.Name)}
            for k in ast.iter_child_nodes(n):
                walk(k, inner)
            return
        if isinstance(n, ast.Name) and n.id not in mine and n.id not in shadow:
            out.add(n.id)
        for k in ast.iter_child_nodes(n):
            walk(k, shadow)
    for n in node.body if isinstance(node, ast.FunctionDef) else [node.body]:
        walk(n, set())
    return out - seen


class CFunc:
    """One function to be written: its source, its module's names, its class
    if it is a method, and for a nested one the function around it."""

    def __init__(self, unit, node, space, name, cls=None, outer=None, live=None):
        self.unit, self.node, self.space, self.name, self.cls, self.outer = unit, node, space, name, cls, outer
        self.live = live
        a = node.args
        self.params = [x.arg for x in a.posonlyargs + a.args]
        self.vararg = a.vararg.arg if a.vararg else None
        self.n_defaults = len(a.defaults)
        self.free = []           # names taken from the functions around it, in order
        self.body = None
        self.native = self.scoped = False

    def signature(self):
        args = (["V *env"] if self.nested else []) + [f"V {cv(p)}" for p in self.params + ([self.vararg] if self.vararg else [])]
        return f"static V {self.name}({', '.join(args) or 'void'})"

    @property
    def nested(self):
        return bool(self.free) or self.outer is not None


def cv(name):
    return "v_" + name


class Unit:
    """Everything being translated together."""

    def __init__(self, roots, classes, hosts=(), swaps=None, natives=None, scoped=()):
        """`roots` are the functions Python will call; `classes` those whose
        instances it hands over; `hosts` more functions to ask Python for;
        `swaps` {function: another to translate in its place}; `natives`
        {function: the C function written by hand that does its work};
        `scoped` functions that return a plain value (or nothing) and leave
        nothing behind but what they stored in something longer-lived, so
        that their scratch memory is given back as they return."""
        self.files, self.funcs, self.order = Files(), {}, []
        self.strings, self.string_list = {}, []
        self.tables, self.table_list = {}, []        # (id of space, name) -> index, and [(space, name)]
        self.consts, self.const_init = {}, []
        self.host_ids, self.hosts = {}, []
        self.host_set = {source_of(h) for h in hosts}
        self.swaps = {source_of(k): v for k, v in (swaps or {}).items()}
        self.natives = {source_of(k): v for k, v in (natives or {}).items()}
        self.scoped = {source_of(k) for k in scoped}
        self.called = {}                             # attribute called as a function -> where
        self.scanned = {}                            # id -> a live value looked through for functions and classes
        self.classes, self.class_list = {}, []
        self.attrs = {}                              # attribute -> {classes whose own code sets it}
        self.values = {}                             # C function name -> CFunc used as a value
        self.todo = []
        self.rebound = set()                         # (module name, name) written while running
        self.temp = 0
        for c in classes:
            self.add_class(c)
        self.roots = [self.function(f) for f in roots]
        self.run()

    # ---- what is in it ----

    def string(self, s):
        if s not in self.strings:
            self.strings[s] = len(self.string_list)
            self.string_list.append(s)
        return f"STR({self.strings[s]})"

    def table(self, space, name):
        """A module's value, copied in when the engine starts."""
        key = (space["__name__"], name)
        if key not in self.tables:
            self.tables[key] = len(self.table_list)
            self.table_list.append((space, name))
            self.scan(space[name])
        return f"G[{self.tables[key]}]"

    def scan(self, v):
        """Translate the functions a table holds, and note the classes of
        its objects."""
        if isinstance(v, (str, int, float, type(None))) or id(v) in self.scanned:
            return
        self.scanned[id(v)] = v
        if isinstance(v, dict):
            for k, x in v.items():
                self.scan(k)
                self.scan(x)
        elif isinstance(v, (list, tuple, set, frozenset)):
            for x in v:
                self.scan(x)
        elif isinstance(v, types.FunctionType):
            f = self.function(v)
            self.values[f.name] = f
            for c in v.__closure__ or ():
                self.scan(c.cell_contents)
        elif type(v) in self.classes or type(v).__module__.startswith("tools.oxide."):
            self.add_class(type(v))
            for x in state_of(v).values():
                self.scan(x)

    def host(self, fn):
        code = source_of(fn)
        if code not in self.host_ids:
            self.host_ids[code] = len(self.hosts)
            self.hosts.append(fn)
        return self.host_ids[code]

    def is_host(self, fn):
        return hasattr(fn, "cache_info") or source_of(fn) in self.host_set

    def add_class(self, cls):
        if cls in self.classes:
            return
        self.classes[cls] = len(self.class_list)
        self.class_list.append(cls)
        for k in cls.__mro__:
            for name, v in vars(k).items():
                if not callable(v) and not isinstance(v, (staticmethod, property)) and not name.startswith("__"):
                    self.attrs.setdefault(name, set()).add(cls)
            for name in getattr(k, "__slots__", ()):
                self.attrs.setdefault(name, set()).add(cls)
            for v in vars(k).values():
                if isinstance(v, types.FunctionType):
                    try:
                        node = self.files.node(v.__code__)
                    except (Unknown, OSError, TypeError):
                        continue
                    if not node.args.args:
                        continue
                    me = node.args.args[0].arg
                    for n in ast.walk(node):
                        if isinstance(n, ast.Attribute) and isinstance(n.value, ast.Name) and n.value.id == me \
                                and isinstance(n.ctx, ast.Store):
                            self.attrs.setdefault(n.attr, set()).add(cls)
        self.changed = True

    def written(self, name):
        self.attrs.setdefault(name, set())

    def function(self, fn, cls=None):
        """The CFunc of a live Python function."""
        fn = self.swaps.get(source_of(fn), fn)
        code = source_of(fn)
        if code not in self.funcs:
            node = self.files.node(code)
            space = inspect.unwrap(fn).__globals__
            try:
                if code not in self.natives:
                    own_names(node)
            except Unknown as e:
                raise Unknown(f"{space['__name__']}.{code.co_qualname}: {e}") from None
            name = "f_" + space["__name__"].split(".")[-1] + "_" + code.co_qualname.replace(".", "_").replace(
                "<lambda>", "lambda").replace("<locals>", "in")
            if any(f.name == name for f in self.order):
                name += f"_{len(self.order)}"
            if cls is None and code.co_qualname.count(".") == 1:             # a method handed over by itself
                cls = space.get(code.co_qualname.split(".")[0])
            f = CFunc(self, node, space, name, cls, live=inspect.unwrap(fn))
            f.free, f.scoped = sorted(set(code.co_freevars) - {"__class__"}), code in self.scoped
            self.funcs[code] = f
            if code in self.natives:
                f.name, f.native = self.natives[code], True
                return f
            self.order.append(f)
            self.todo.append(f)
        return self.funcs[code]

    def methods(self, name):
        """{class: CFunc} of a method over the classes in play."""
        out = {}
        for cls in list(self.class_list):
            v = inspect.getattr_static(cls, name, None)
            if isinstance(v, staticmethod):
                v = v.__func__
            if isinstance(v, types.FunctionType):
                owner = next(k for k in cls.__mro__ if name in vars(k))
                out[cls] = self.function(v, owner)
        return out

    def run(self):
        """Translate until nothing new turns up, then once more for good,
        since a class met late adds to what a method call may mean."""
        while True:
            self.changed = False
            while self.todo:
                f = self.todo.pop()
                Writer(self, f).write()
            n = len(self.order), len(self.class_list)
            for f in list(self.order):
                if f.outer is None:
                    Writer(self, f).write()
            if not self.todo and not self.changed and n == (len(self.order), len(self.class_list)):
                break

    # ---- layout ----

    def written_outside(self):
        """Attributes set on an object from outside its class, as in
        `mon.acted_turn = `, in every function of the files read, translated
        or not, since Python may set one before it hands the object over. The
        class is told by what else that function takes from the same name: a
        class that lacks any of it is ruled out."""
        free = [c for c in self.class_list if not hasattr(c, "__slots__")]
        out = {a: set(cs) for a, cs in self.attrs.items()}
        can = {}                             # attribute or method -> the classes sure to have it
        for tree in list(self.files.trees.values()):
            for top in ast.walk(tree):
                if not isinstance(top, ast.FunctionDef):
                    continue
                stores, reads = {}, {}
                for n in ast.walk(top):
                    if isinstance(n, ast.Attribute) and isinstance(n.value, ast.Name) and n.value.id != "self":
                        (stores if isinstance(n.ctx, ast.Store) else reads).setdefault(n.value.id, set()).add(n.attr)
                    elif isinstance(n, ast.Attribute) and isinstance(n.ctx, ast.Store) and not isinstance(n.value, ast.Name) \
                            and n.attr in out:
                        out[n.attr] |= set(free)         # c.b.cur().pursuing = : nothing here tells whose
                for x, attrs in stores.items():
                    attrs = {a for a in attrs if a in out}
                    if not attrs:
                        continue
                    told = reads.get(x, set()) | stores[x]
                    for a in told - set(can):
                        can[a] = {c for c in self.class_list if c in self.attrs.get(a, ()) or hasattr(c, a)}
                    for a in attrs:
                        who = set(free)
                        for other in told - {a}:
                            who &= can[other] or who
                        out[a] |= who
        return out

    def layout(self):
        """Each attribute's place, the same in every class that has it, and
        each class's size."""
        have = self.written_outside()
        used = {c: set() for c in self.class_list}
        self.offsets = {}
        for a in sorted(have, key=lambda a: (-len(have[a]), a)):
            k = 0
            while any(k in used[c] for c in have[a]):
                k += 1
            self.offsets[a] = k
            for c in have[a]:
                used[c].add(k)
        self.sizes = {c: max(used[c], default=-1) + 1 for c in self.class_list}
        self.has = have

    # ---- the file ----

    def source(self):
        self.layout()
        used = [f for f in self.order if f.name in self.values or f.outer is None] + [f for f in self.funcs.values() if f.native]
        wrappers = [x for f in used for x in self.wrapper(f) + [""]]         # first, as they may need more constants
        out = ["/* Written by translate.py from the scorer's Python. Not for editing. */", '#include "runtime.h"', ""]
        out += [f"#define A_{a} {k}" for a, k in sorted(self.offsets.items())]
        names = [a for a, _k in sorted(self.offsets.items(), key=lambda t: t[1])]
        self.attr_ids = {a: i for i, a in enumerate(names)}
        out += [f"#define N_{a} {i}" for a, i in self.attr_ids.items()]
        out += [f"enum {{ {', '.join(f'C_{c.__name__}' for c in self.class_list)}, CLASSES }};"]
        out += ["static const uint32_t class_size[] = {" + ", ".join(str(self.sizes[c]) for c in self.class_list) + "};"]
        out += [f"static const unsigned char class_has[CLASSES][{len(names)}] = {{"]
        out += ["    {" + ",".join("1" if c in self.has[a] else "0" for a in names) + "}," for c in self.class_list]
        out += ["};", "static const char *const attr_names[] = {" + ", ".join(f'"{a}"' for a in names) + "};",
                "static const int attr_at[] = {" + ", ".join(str(self.offsets[a]) for a in names) + "};",
                f"#define ATTRS {len(names)}", f"#define MAX_SIZE {max(self.sizes.values())}",
                "static const char *const class_names[] = {" + ", ".join(f'"{c.__name__}"' for c in self.class_list) + "};",
                f"#define TABLES {max(1, len(self.table_list))}", "static V G[TABLES];",
                f"#define CONSTS {max(1, len(self.const_init))}", "static V K[CONSTS];",
                "static const char *const const_text[] = {"]
        out += [f"    {c_text(s)}," for s in self.string_list] + ["};",
                "static const uint32_t const_len[] = {" + ", ".join(str(len(s.encode())) for s in self.string_list) + "};",
                f"#define TEXTS {len(self.string_list)}", '#include "objects.h"', '#include "nets.h"', '#include "graph.h"', ""]
        out += [f.signature() + ";" for f in self.order]
        out += [f"static V w_{f.name}(V *env, int n, V *a);" for f in used] + [""]
        out += ["static V call_object(V o, int n, V *a) {", "    V b[n + 1]; b[0] = o; memcpy(b + 1, a, n * sizeof(V));",
                "    switch (CLS(o)) {"]
        for c, f in self.methods("__call__").items():
            out.append(f"    case C_{c.__name__}: return w_{f.name}(NULL, n + 1, b);")
        out += ["    }", '    die("this object cannot be called", "");', "}", ""]
        for f in self.order:
            out += f.body + [""]
        out += wrappers
        self.value_list = used
        out += ["static const Fn fn_table[] = {" + ", ".join(f"w_{f.name}" for f in used) + "};",
                "static const char *const fn_names[] = {" + ", ".join(f'"{f.name}"' for f in used) + "};",
                f"#define FUNCTIONS {len(used)}", "static void make_consts(void) {"]
        out += [f"    K[{i}] = {c};" for i, c in enumerate(self.const_init)] + ["}", '#include "bridge.h"', ""]
        return "\n".join(out)

    def wrapper(self, f):
        """A function in the shape every function value is called in."""
        n, m = len(f.params), f.n_defaults
        out = [f"static V w_{f.name}(V *env, int n, V *a) {{", "    (void)env; (void)a;"]
        args = ["env"] if f.nested else []
        if f.vararg:
            out += [f"    Tuple *t = tup_new(n > {n} ? n - {n} : 0);", f"    for (int i = {n}; i < n; i++) t->e[i - {n}] = a[i];"]
        if n - m or not f.vararg:
            most = "" if f.vararg else f" || n > {n}"
            out.append(f'    if (n < {n - m}{most}) die("called with the wrong number of arguments", "{f.name}");')
        for i in range(n):
            if i < n - m:
                args.append(f"a[{i}]")
            else:
                args.append(f"n > {i} ? a[{i}] : {self.default(f, i - (n - m))}")
        if f.vararg:
            args.append("MK_T(t)")
        return out + [f"    return {f.name}({', '.join(args)});", "}"]

    def default(self, f, k):
        """Where a function's k-th default value is kept."""
        if f.outer is not None:
            return f"env[{len(f.free) + k}]"
        node = f.node.args.defaults[k]
        if isinstance(node, ast.Constant):
            return Writer(self, f).as_v(Writer(self, f).constant(node.value))
        return self.table({"__name__": f"{f.name}#defaults", str(k): f.live.__defaults__[k]}, str(k))


class Writer:
    """Writes one function."""

    def __init__(self, unit, f):
        self.u, self.f, self.node = unit, f, f.node
        self.params, self.local, self.away = own_names(f.node)
        self.inner = {}                      # a nested function's node -> its CFunc

    # ---- the whole function ----

    def write(self):
        f, node = self.f, self.node
        self.shadow = []                     # comprehension scopes: [{name: (C name, type, cell)}]
        inside = [n for n in self.nested_nodes(node)]
        taken = set()
        for n in inside:
            taken |= used_inside(n)
        self.cells = {x for x in self.local | set(self.params) if x in taken}
        self.kind = {x: None for x in self.local if x not in self.cells}
        self.defs = {}                       # a nested def's name -> its node, if nothing else is ever that name
        names = collections.Counter(n.id for n in ast.walk(node) if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store))
        for n in inside:
            if isinstance(n, ast.FunctionDef):
                if names[n.name] or n.name in self.defs:
                    self.defs[n.name] = None
                else:
                    self.defs[n.name] = n
        for _ in range(8):
            before = dict(self.kind)
            self.temps, self.lines, self.pad, self.finals, self.loops = 0, [], 1, [], []
            self.declared = []
            self.block(node.body if isinstance(node, ast.FunctionDef) else [ast.copy_location(ast.Return(node.body), node)])
            if self.kind == before:
                break
        head = [f"    (void)env;"] if f.nested else []
        head += [f"    V *c_{x} = (V *)(uintptr_t)env[{i}];" for i, x in enumerate(f.free)]
        head += [f"    V *c_{x} = cell({cv(x)});" for x in self.params if x in self.cells]
        head += [f"    V *c_{x} = cell(UNSET);" for x in sorted(self.local) if x in self.cells]
        zero = {"I": "0", "F": "0", "B": "0", "V": "UNSET", None: "UNSET"}
        ctype = {"I": "I", "F": "F", "B": "int", "V": "V", None: "V"}
        head += [f"    {ctype[self.kind[x]]} {cv(x)} = {zero[self.kind[x]]}; (void){cv(x)};" for x in sorted(self.local)
                 if x not in self.cells]
        name, sign = f.space["__name__"].split(".")[-1], f.signature()
        first = [f"/* {name}.py:{node.lineno} */", sign + " {"]
        last = ["    return NONE;", "}"]
        if f.scoped:
            inner = sign.replace(f"static V {f.name}(", f"static V {f.name}_inside(")
            first = [f"/* {name}.py:{node.lineno} */", inner + " {"]
            last += [sign + " {", "    Mark m = mark_here();",
                     f"    V out = {f.name}_inside({', '.join((['env'] if f.nested else []) + [cv(p) for p in self.params])});",
                     f'    if (TAG(out) >= T_TUP) die("a scoped function must return a plain value", "{f.name}");',
                     "    release(m);", "    return out;", "}"]
        f.body = first + [f'    WHERE("{f.name}")'] + head + self.lines + last

    def nested_nodes(self, node):
        """The functions written directly inside this one."""
        out = []

        def walk(n):
            for k in ast.iter_child_nodes(n):
                if isinstance(k, (ast.FunctionDef, ast.Lambda)):
                    out.append(k)
                    for d in k.args.defaults:
                        walk(d)
                else:
                    walk(k)
        for n in node.body if isinstance(node, ast.FunctionDef) else [node.body]:
            if isinstance(n, (ast.FunctionDef, ast.Lambda)):
                out.append(n)
            else:
                walk(n)
        return out

    def bad(self, node, why):
        raise Unknown(f"{self.f.space['__name__']}.{self.f.name}, line {getattr(node, 'lineno', '?')}: {why}: "
                      f"{ast.unparse(node)[:160]}")

    def tmp(self, stem="t"):
        self.temps += 1
        return f"{stem}{self.temps}"

    def put(self, line):
        self.lines.append("    " * self.pad + line)

    # ---- names ----

    def find(self, name):
        """(what kind of name, more): 'comp', 'local', 'cell', 'free' or
        'global'."""
        for s in reversed(self.shadow):
            if name in s:
                return "comp", s[name]
        if name in self.cells:
            return "cell", None
        if name in self.kind or name in self.params:
            return "local", None
        if name in self.f.free:
            return "cell", None
        return "global", None

    def is_free(self, name):
        """Whether an enclosing function has this name."""
        f = self.f
        return name in f.free

    def value_of(self, name):
        """The live value of a module's or a built-in name."""
        if name in self.f.space:
            return True, self.f.space[name]
        if hasattr(builtins, name):
            return True, getattr(builtins, name)
        return False, None

    def live(self, node):
        """(True, the live value) of a name or module attribute that is no
        variable here, else (False, None)."""
        if isinstance(node, ast.Name) and self.find(node.id)[0] == "global":
            return self.value_of(node.id)
        if isinstance(node, ast.Attribute):
            ok, m = self.live(node.value)
            if ok and isinstance(m, types.ModuleType) and hasattr(m, node.attr):
                return True, getattr(m, node.attr)
        return False, None

    def space_of(self, node):
        """(the module's names, the name) a live name or attribute is kept
        under."""
        if isinstance(node, ast.Name):
            return self.f.space, node.id
        return vars(self.live(node.value)[1]), node.attr

    # ---- turning one type into another ----

    def as_v(self, e):
        if e.t in ("V", None):
            return e.c
        return {"I": f"mk_i({e.c})", "F": f"mk_f({e.c})", "B": f"mk_b({e.c})"}[e.t]

    def as_c(self, e):
        """As a C truth value."""
        if e.t == "B":
            return e.c
        if e.t in ("I", "F"):
            return f"({e.c} != 0)"
        return f"truthy({e.c})"

    def as_i(self, e):
        return e.c if e.t in ("I", "B") else f"to_int({e.c})" if e.t == "F" else f"whole({e.c})"

    def as_f(self, e):
        return e.c if e.t == "F" else f"(F)({e.c})" if e.t in ("I", "B") else f"num({e.c})"

    def seq(self, es, make, t, lv=1):
        """An expression over others, each worked out in Python's order where
        that could matter."""
        lv = max([lv] + [e.lv for e in es])
        busy = sum(e.lv == 2 for e in es)
        if busy == 0 or (busy == 1 and all(e.lv == 0 for e in es if e.lv != 2)):
            return E(make(es), t, lv)
        pre, new = [], []
        for e in es:
            if e.lv == 0:
                new.append(e)
                continue
            n = self.tmp()
            pre.append(f"{ {'I': 'I', 'F': 'F', 'B': 'int'}.get(e.t, 'V')} {n} = {e.c};")
            new.append(E(n, e.t, 0))
        return E("({ " + " ".join(pre) + f" {make(new)}; }})", t, lv)

    # ---- expressions ----

    def ex(self, n):
        m = getattr(self, "x_" + type(n).__name__, None)
        if m is None:
            self.bad(n, "an expression of a kind not translated")
        return m(n)

    def constant(self, v):
        if v is None:
            return E("NONE", "V", 0)
        if isinstance(v, bool):
            return E(str(int(v)), "B", 0)
        if isinstance(v, int):
            if abs(v) >= 1 << 46:
                raise Unknown(f"a whole number too big for the engine: {v}")
            return E(f"{v}LL" if v >= 0 else f"({v}LL)", "I", 0)
        if isinstance(v, float):
            return E(f"({v!r})" if v == v and abs(v) != float("inf") else "INFINITY" if v > 0 else "(-INFINITY)", "F", 0)
        if isinstance(v, str):
            return E(self.u.string(v), "V", 0)
        if isinstance(v, tuple):
            return E(self.hoist(tuple(self.constant(x) for x in v)), "V", 0)
        raise Unknown(f"a constant of type {type(v).__name__}")

    def hoist(self, parts, kind="tuple"):
        """A container that never changes, made once."""
        key = (kind, tuple(self.as_v(p) for p in parts))
        if key not in self.u.consts:
            self.u.consts[key] = len(self.u.const_init)
            n = len(parts)
            if kind == "tuple":
                c = f"({{ Tuple *t = tup_new({n}); " + "".join(f"t->e[{i}] = {self.as_v(p)}; " for i, p in enumerate(parts)) + "MK_T(t); })"
            elif kind == "set":
                c = f"({{ Dict *d = set_new({max(8, n)}); " + "".join(f"dict_put(d, {self.as_v(p)}, NONE); " for p in parts) + "MK_O(d); })"
            else:
                c = f"({{ Dict *d = dict_new({max(8, n // 2)}); " + "".join(
                    f"dict_put(d, {self.as_v(parts[i])}, {self.as_v(parts[i + 1])}); " for i in range(0, n, 2)) + "MK_O(d); })"
            self.u.const_init.append(c)
        return f"K[{self.u.consts[key]}]"

    def fixed(self, n):
        """The constant expression a node is, or None."""
        if isinstance(n, ast.Constant) and not isinstance(n.value, bytes):
            return self.constant(n.value)
        if isinstance(n, ast.UnaryOp) and isinstance(n.op, ast.USub) and isinstance(n.operand, ast.Constant):
            return self.constant(-n.operand.value)
        if isinstance(n, ast.Tuple) and isinstance(n.ctx, ast.Load):
            parts = [self.fixed(x) for x in n.elts]
            return None if None in parts else E(self.hoist(tuple(parts)), "V", 0)
        return None

    def x_Constant(self, n):
        return self.constant(n.value)

    def x_Name(self, n):
        kind, more = self.find(n.id)
        if kind == "comp":
            c, t, cell = more
            return E(f"(*{c})" if cell else c, t, 1 if cell else 0)
        if kind == "cell":
            return E(f"(*c_{n.id})", "V", 1)
        if kind == "local":
            return E(cv(n.id), self.kind.get(n.id, "V"), 0)
        return self.global_value(n)

    def global_value(self, n):
        ok, v = self.live(n)
        if not ok:
            self.bad(n, "a name not found")
        space, name = self.space_of(n)
        moving = (space.get("__name__"), name) in self.u.rebound
        if not moving:
            if v is None or isinstance(v, (bool, int, float, str)):
                return self.constant(v)
            if isinstance(v, (types.FunctionType, functools._lru_cache_wrapper)):
                if self.u.is_host(v):
                    self.bad(n, "a function Python keeps, used as a value")
                if not v.__closure__:
                    f = self.u.function(v)
                    self.u.values[f.name] = f
                    return E(f"fn_value(w_{f.name}, \"{f.name}\")", "V", 0)
            if isinstance(v, (type, types.ModuleType)):
                self.bad(n, "a class or module used as a value")
        return E(self.u.table(space, name), "V", 1 if moving else 0)

    def x_Attribute(self, n):
        ok, _v = self.live(n)
        if ok:
            return self.global_value(n)
        return self.load(self.ex(n.value), n.attr)

    def load(self, x, attr):
        if not self.u.attrs.get(attr) and self.u.methods(attr):
            found = {f.name: f for f in self.u.methods(attr).values()}
            if len(found) > 1:
                raise Unknown(f"{self.f.name}: the method {attr}, of several classes, used as a value")
            (name, f), = found.items()
            self.u.values[name] = f
            return E(f'bound(w_{name}, "{name}", {x.c})', "V", max(1, x.lv))
        self.u.attrs.setdefault(attr, set())
        return E(f"FLD({x.c}, {attr})", "V", max(1, x.lv))

    def method_values(self, attr, o):
        """{class: the C for its method of this name, bound to `o`}, empty
        where the name is an attribute."""
        if any(isinstance(inspect.getattr_static(c, attr, None), property) for c in self.u.class_list):
            raise Unknown(f"{self.f.name}: the property {attr} asked for by name")
        if self.u.attrs.get(attr):
            return {}
        out = {}
        for cls, f in self.u.methods(attr).items():
            self.u.values[f.name] = f
            out[cls] = f'bound(w_{f.name}, "{f.name}", {o})'
        return out

    def x_JoinedStr(self, n):
        parts = []
        for v in n.values:
            if isinstance(v, ast.Constant):
                parts.append(self.constant(v.value))
            else:
                if v.format_spec or v.conversion != -1:
                    self.bad(n, "a format")
                e = self.ex(v.value)
                parts.append(E(f"to_text({self.as_v(e)})", "V", max(1, e.lv)))
        out = parts[0]
        for p in parts[1:]:
            out = self.seq([out, p], lambda es: f"cat({es[0].c}, {es[1].c})", "V")
        return out

    def x_Tuple(self, n):
        done = self.fixed(n)
        if done:
            return done
        if any(isinstance(x, ast.Starred) for x in n.elts):
            self.bad(n, "a starred part")
        es = [self.ex(x) for x in n.elts]
        t = self.tmp()
        return self.seq(es, lambda es: f"({{ Tuple *{t} = tup_new({len(es)}); " + "".join(
            f"{t}->e[{i}] = {self.as_v(e)}; " for i, e in enumerate(es)) + f"MK_T({t}); }})", "V")

    def x_List(self, n):
        es = [self.ex(x) for x in n.elts]
        t = self.tmp()
        return self.seq(es, lambda es: f"({{ List *{t} = list_new({len(es)}); " + "".join(
            f"{t}->e[{i}] = {self.as_v(e)}; " for i, e in enumerate(es)) + f"{t}->h.n = {len(es)}; MK_O({t}); }})", "V")

    def x_Set(self, n):
        es = [self.ex(x) for x in n.elts]
        t = self.tmp()
        return self.seq(es, lambda es: f"({{ Dict *{t} = set_new(8); " + "".join(
            f"dict_put({t}, {self.as_v(e)}, NONE); " for e in es) + f"MK_O({t}); }})", "V")

    def x_Dict(self, n):
        if any(k is None for k in n.keys):
            self.bad(n, "a dict unpacked into another")
        es = [self.ex(x) for p in zip(n.keys, n.values) for x in p]
        t = self.tmp()
        return self.seq(es, lambda es: f"({{ Dict *{t} = dict_new({max(4, len(es) // 2) if es else 0}); " + "".join(
            f"dict_put({t}, {self.as_v(es[i])}, {self.as_v(es[i + 1])}); " for i in range(0, len(es), 2)) + f"MK_O({t}); }})", "V")

    def x_IfExp(self, n):
        c, a, b = self.ex(n.test), self.ex(n.body), self.ex(n.orelse)
        lv = max(1, c.lv, a.lv, b.lv) if max(a.lv, b.lv, c.lv) else 0
        t = self.join(a.t, b.t)
        if t in ("I", "F", "B"):
            return E(f"({self.as_c(c)} ? {a.c} : {b.c})", t, lv)
        return E(f"({self.as_c(c)} ? {self.as_v(a)} : {self.as_v(b)})", t, lv)

    @staticmethod
    def join(a, b):
        return b if a is None else a if b is None or a == b else "V"

    def x_BoolOp(self, n):
        es = [self.ex(x) for x in n.values]
        lv = max(e.lv for e in es)
        if all(e.t == "B" for e in es):
            return E("(" + (" && " if isinstance(n.op, ast.And) else " || ").join(e.c for e in es) + ")", "B", lv)
        t = None if any(e.t is None for e in es) else "V"
        out = es[-1]
        for e in reversed(es[:-1]):
            k = self.tmp()
            yes, no = (self.as_v(out), k) if isinstance(n.op, ast.And) else (k, self.as_v(out))
            out = E(f"({{ V {k} = {self.as_v(e)}; truthy({k}) ? {yes} : {no}; }})", "V", max(1, lv))
        return E(out.c, t or "V", max(1, lv))

    def test(self, n):
        """A node as a C truth value: (C text, level)."""
        if isinstance(n, ast.BoolOp):
            parts = [self.test(x) for x in n.values]
            return ("(" + (" && " if isinstance(n.op, ast.And) else " || ").join(c for c, _l in parts) + ")",
                    max(lv for _c, lv in parts))
        if isinstance(n, ast.UnaryOp) and isinstance(n.op, ast.Not):
            c, lv = self.test(n.operand)
            return f"!{c}" if c.startswith("(") or c.replace("_", "a").isalnum() else f"!({c})", lv
        e = self.ex(n)
        return self.as_c(e), e.lv

    def x_UnaryOp(self, n):
        if isinstance(n.op, ast.Not):
            c, lv = self.test(n)
            return E(c, "B", lv)
        e = self.ex(n.operand)
        if isinstance(n.op, ast.USub):
            if e.t in ("I", "F"):
                return E(f"(-{e.c})", e.t, e.lv)
            return E(f"neg({self.as_v(e)})", None if e.t is None else "V", max(1, e.lv))
        self.bad(n, "an operator")

    def x_BinOp(self, n):
        return self.binary(n, n.op, self.ex(n.left), self.ex(n.right))

    def binary(self, n, op, a, b):
        k = type(op).__name__
        if a.t is None or b.t is None:
            t = "F" if k == "Div" else None
            return self.seq([a, b], lambda es: f"add({self.as_v(es[0])}, {self.as_v(es[1])})", t)
        native = a.t in ("I", "B") and b.t in ("I", "B")
        real = "F" in (a.t, b.t)
        if k in ("Add", "Sub", "Mult"):
            sign = {"Add": "+", "Sub": "-", "Mult": "*"}[k]
            if native:
                return self.seq([a, b], lambda es: f"((I)({es[0].c}) {sign} (I)({es[1].c}))", "I", 0)
            if real:
                return self.seq([a, b], lambda es: f"({self.as_f(es[0])} {sign} {self.as_f(es[1])})", "F", 0)
            f = {"Add": "add", "Sub": "sub", "Mult": "mul"}[k]
            return self.seq([a, b], lambda es: f"{f}({self.as_v(es[0])}, {self.as_v(es[1])})", "V")
        if k == "Div":
            return self.seq([a, b], lambda es: f"divide({self.as_f(es[0])}, {self.as_f(es[1])})", "F", 0)
        if k in ("FloorDiv", "Mod"):
            if native:
                f = {"FloorDiv": "fdiv_i", "Mod": "fmod_i"}[k]
                return self.seq([a, b], lambda es: f"{f}({es[0].c}, {es[1].c})", "I", 0)
            f = {"FloorDiv": "floordiv", "Mod": "modulo"}[k]
            return self.seq([a, b], lambda es: f"{f}({self.as_v(es[0])}, {self.as_v(es[1])})", "V")
        if k == "Pow":
            if b.t == "F":
                return self.seq([a, b], lambda es: f"pow({self.as_f(es[0])}, {self.as_f(es[1])})", "F", 0)
            return self.seq([a, b], lambda es: f"power({self.as_v(es[0])}, {self.as_v(es[1])})", "V")
        if k in ("LShift", "RShift"):
            return self.seq([a, b], lambda es: f"({self.as_i(es[0])} {'<<' if k == 'LShift' else '>>'} {self.as_i(es[1])})", "I", 0)
        if k in ("BitAnd", "BitOr"):
            f = {"BitAnd": "bit_and", "BitOr": "bit_or"}[k]
            return self.seq([a, b], lambda es: f"{f}({self.as_v(es[0])}, {self.as_v(es[1])})", "V")
        self.bad(n, "an operator")

    def x_Compare(self, n):
        if len(n.ops) == 1:
            return self.compare(n, n.ops[0], n.left, n.comparators[0])
        # a < b < c: b is worked out once
        es = [self.ex(x) for x in [n.left] + n.comparators]
        names, pre = [], []
        for e in es:
            if e.lv == 0:
                names.append(e)
            else:
                t = self.tmp()
                pre.append(f"{ {'I': 'I', 'F': 'F', 'B': 'int'}.get(e.t, 'V')} {t} = {e.c};")
                names.append(E(t, e.t, 0))
        body = " && ".join(self.relate(n, op, a, b).c for op, a, b in zip(n.ops, names, names[1:]))
        lv = max(e.lv for e in es)
        return E("({ " + " ".join(pre) + f" ({body}); }})" if pre else f"({body})", "B", lv)

    def compare(self, n, op, left, right):
        if isinstance(op, (ast.In, ast.NotIn)):
            e = self.inside(n, self.ex(left), right)
            return e if isinstance(op, ast.In) else E(f"!{e.c}", "B", e.lv)
        if all(isinstance(x, ast.Attribute) and x.attr == "__dict__" for x in (left, right)):
            return self.seq([self.ex(left.value), self.ex(right.value)],
                            lambda es: ("" if isinstance(op, ast.Eq) else "!") + f"same_state({es[0].c}, {es[1].c})", "B", 1)
        for a, b in ((left, right), (right, left)):          # type(x) is SomeClass
            ok, cls = self.live(b)
            if ok and isinstance(cls, type) and isinstance(a, ast.Call) and isinstance(a.func, ast.Name) and a.func.id == "type":
                e = self.ex(a.args[0])
                c = f"is_class({self.as_v(e)}, C_{cls.__name__})" if cls in self.u.classes else "0"
                return E(c if isinstance(op, (ast.Is, ast.Eq)) else f"!{c}", "B", max(1, e.lv))
        return self.relate(n, op, self.ex(left), self.ex(right))

    def relate(self, n, op, a, b):
        k = type(op).__name__
        plain = ("I", "F", "B")
        if k in ("Is", "IsNot"):
            sign = "==" if k == "Is" else "!="
            return self.seq([a, b], lambda es: f"({self.as_v(es[0])} {sign} {self.as_v(es[1])})", "B", 0)
        if k in ("Eq", "NotEq"):
            no = "" if k == "Eq" else "!"
            if a.t in plain and b.t in plain:
                return self.seq([a, b], lambda es: f"({es[0].c} {'==' if k == 'Eq' else '!='} {es[1].c})", "B", 0)
            for x, y in ((a, b), (b, a)):
                if y.c.startswith("STR(") or y.c == "NONE":
                    return E(f"({x.c} {'==' if k == 'Eq' else '!='} {y.c})", "B", x.lv) if x.t in ("V", None) else E(
                        "0" if k == "Eq" else "1", "B", x.lv)
            if b.t == "I":
                return self.seq([a, b], lambda es: f"{no}eq_i({es[0].c}, {es[1].c})", "B", 1)
            return self.seq([a, b], lambda es: f"{no}eq({self.as_v(es[0])}, {self.as_v(es[1])})", "B", 1)
        sign = {"Lt": "<", "LtE": "<=", "Gt": ">", "GtE": ">="}.get(k)
        if sign is None:
            self.bad(n, "a comparison")
        if a.t in plain and b.t in plain:
            return self.seq([a, b], lambda es: f"({es[0].c} {sign} {es[1].c})", "B", 0)
        if "F" in (a.t, b.t):
            return self.seq([a, b], lambda es: f"({self.as_f(es[0])} {sign} {self.as_f(es[1])})", "B", 0)
        f, turn = {"Lt": ("lt", 0), "LtE": ("le", 0), "Gt": ("lt", 1), "GtE": ("le", 1)}[k]
        return self.seq([a, b], lambda es: f"{f}({self.as_v(es[turn])}, {self.as_v(es[1 - turn])})", "B", 1)

    def inside(self, n, x, right):
        """x in right."""
        if isinstance(right, (ast.Tuple, ast.List, ast.Set)):
            parts = [self.fixed(e) for e in right.elts]
            if None not in parts and len(parts) > 8 and x.t in ("V", None):
                return E(f"contains({self.hoist(tuple(parts), 'set')}, {self.as_v(x)})", "B", max(1, x.lv))
            es = [p or self.ex(e) for p, e in zip(parts, right.elts)]
            if all(e.lv < 2 for e in es):
                one = x if x.lv == 0 else E(self.tmp(), x.t, 0)
                body = " || ".join(self.relate(n, ast.Eq(), one, e).c for e in es) or "0"
                if x.lv == 0:
                    return E(f"({body})", "B", max(e.lv for e in es) if es else 0)
                t = {"I": "I", "F": "F", "B": "int"}.get(x.t, "V")
                return E(f"({{ {t} {one.c} = {x.c}; ({body}); }})", "B", max([x.lv] + [e.lv for e in es]))
        if isinstance(right, ast.Attribute) and right.attr == "__dict__":
            self.bad(n, "looking into __dict__")
        c = self.ex(right)
        return self.seq([x, c], lambda es: f"contains({self.as_v(es[1])}, {self.as_v(es[0])})", "B", 1)

    def x_Subscript(self, n):
        x = self.ex(n.value)
        if isinstance(n.slice, ast.Slice):
            s = n.slice
            ends = [self.ex(p) if p is not None else E("NO_END", "I", 0) for p in (s.lower, s.upper)]
            step = self.fixed(s.step) if s.step is not None else E("1", "I", 0)
            return self.seq([x] + ends, lambda es: f"slice({self.as_v(es[0])}, {self.as_i(es[1])}, {self.as_i(es[2])}, {step.c})", "V")
        k = self.ex(n.slice)
        # Reading a dict that makes up what it lacks changes it.
        if k.t == "I":
            return self.seq([x, k], lambda es: f"at_i({self.as_v(es[0])}, {es[1].c})", "V")
        return self.seq([x, k], lambda es: f"at({self.as_v(es[0])}, {self.as_v(es[1])})", "V")

    def x_Lambda(self, n):
        return self.closure(n)

    def closure(self, n):
        """A nested function as a value."""
        f = self.nested_func(n)
        env = [f"(V)(uintptr_t){self.cell_of(n, x)}" for x in f.free]
        es = [self.ex(d) for d in n.args.defaults]
        self.u.values[f.name] = f
        t = self.tmp()
        k = len(env)
        return self.seq(es, lambda es: f"({{ Fun *{t} = fun_new(w_{f.name}, \"{f.name}\", {k + len(es)}); " + "".join(
            f"{t}->env[{i}] = {c}; " for i, c in enumerate(env)) + "".join(
            f"{t}->env[{k + i}] = {self.as_v(e)}; " for i, e in enumerate(es)) + f"MK_O({t}); }})", "V")

    def cell_of(self, n, name):
        kind, more = self.find(name)
        if kind == "comp":
            if not more[2]:
                self.bad(n, f"{name} is taken by a function but not kept in a cell")
            return more[0]
        return f"c_{name}"

    def nested_func(self, n):
        if n not in self.inner:
            name = f"{self.f.name}_{getattr(n, 'name', 'lambda')}{n.lineno}_{n.col_offset}"
            old = next((f for f in self.u.order if f.name == name), None)
            f = old or CFunc(self.u, n, self.f.space, name, self.f.cls, outer=self.f)
            # What it takes from outside: anything that is a variable here or further out.
            f.free = sorted(x for x in used_inside(n) if self.find(x)[0] != "global")
            if not old:
                self.u.order.append(f)
            self.inner[n] = f
            Writer(self.u, f).write()
        return self.inner[n]

    # ---- comprehensions ----

    def comp(self, n, gens, sink):
        """The C statements that go through a comprehension, `sink` writing
        what is done with each item."""
        taken = set()
        for k in ast.walk(n):
            if isinstance(k, (ast.Lambda, ast.FunctionDef)):
                taken |= used_inside(k)
        saved, self.lines = self.lines, []
        pads, self.pad = self.pad, 0
        n_shadow = len(self.shadow)

        def level(i):
            if i == len(gens):
                sink()
                return
            g = gens[i]

            def body():
                for c in g.ifs:
                    self.put(f"if ({self.test(c)[0]}) {{")
                level(i + 1)
                for _c in g.ifs:
                    self.put("}")
            self.loop(g.target, g.iter, body, own=taken)
        level(0)
        out, self.lines, self.pad = " ".join(self.lines), saved, pads
        del self.shadow[n_shadow:]
        return out

    def x_ListComp(self, n):
        t = self.tmp("l")
        body = self.comp(n, n.generators, lambda: self.put(f"list_push({t}, {self.as_v(self.ex(n.elt))});"))
        return E(f"({{ List *{t} = list_new(8); {body} MK_O({t}); }})", "V", 2)

    def x_SetComp(self, n):
        t = self.tmp("s")
        body = self.comp(n, n.generators, lambda: self.put(f"dict_put({t}, {self.as_v(self.ex(n.elt))}, NONE);"))
        return E(f"({{ Dict *{t} = set_new(8); {body} MK_O({t}); }})", "V", 2)

    def x_DictComp(self, n):
        t = self.tmp("d")

        def sink():
            pair = self.seq([self.ex(n.key), self.ex(n.value)],
                            lambda es: f"dict_put({t}, {self.as_v(es[0])}, {self.as_v(es[1])})", "I")
            self.put(pair.c + ";")
        body = self.comp(n, n.generators, sink)
        return E(f"({{ Dict *{t} = dict_new(8); {body} MK_O({t}); }})", "V", 2)

    def x_GeneratorExp(self, n):
        return self.x_ListComp(n)            # only ever gone through once, so a list does

    # ---- loops ----

    def bind(self, target, own):
        """A comprehension's own variables, declared."""
        scope = {}
        for x in ast.walk(target):
            if isinstance(x, ast.Name):
                c = f"{cv(x.id)}_{self.tmp('')}"
                if x.id in own:
                    self.put(f"V *{c} = cell(UNSET);")
                    scope[x.id] = (c, "V", True)
                else:
                    scope[x.id] = (c, None, False)
        self.shadow.append(scope)
        return scope

    def set_target(self, target, e):
        """target = e, for a loop's variable or a plain assignment."""
        if isinstance(target, ast.Name):
            kind, more = self.find(target.id)
            if kind == "comp":
                c, t, cell = more
                if cell:
                    self.put(f"*{c} = {self.as_v(e)};")
                else:
                    # each comprehension variable is assigned in one place
                    self.shadow[-1][target.id] = (c, e.t or "V", False)
                    self.put(f"{ {'I': 'I', 'F': 'F', 'B': 'int'}.get(e.t, 'V')} {c} = {e.c}; (void){c};")
            elif kind == "cell":
                self.put(f"*c_{target.id} = barrier(c_{target.id}, {self.as_v(e)});")
            elif kind == "local":
                if target.id in self.kind:
                    self.kind[target.id] = t = self.join(self.kind[target.id], e.t)
                else:
                    t = "V"
                self.put(f"{cv(target.id)} = {e.c if t == e.t and t in ('I', 'F', 'B') else self.as_v(e)};")
            else:
                self.store_global(target, e)
        elif isinstance(target, (ast.Tuple, ast.List)):
            t = self.tmp()
            self.put(f"V {t} = {self.as_v(e)}; expect({t}, {len(target.elts)});")
            for i, x in enumerate(target.elts):
                self.set_target(x, E(f"at_i({t}, {i})", "V", 1))
        elif isinstance(target, ast.Attribute):
            if self.live(target.value)[0]:
                self.store_global(target, e)
                return
            if target.attr == "__dict__":
                self.bad(target, "writing __dict__")
            self.u.written(target.attr)
            x = self.ex(target.value)
            self.put(self.seq([e, x], lambda es: f"SET({es[1].c}, {target.attr}, {self.as_v(es[0])})", "V").c + ";")
        elif isinstance(target, ast.Subscript):
            x = self.ex(target.value)
            if isinstance(target.slice, ast.Slice):
                if any((target.slice.lower, target.slice.upper, target.slice.step)):
                    self.bad(target, "writing part of a list")
                self.put(self.seq([e, x], lambda es: f"list_refill({es[1].c}, {self.as_v(es[0])})", "V").c + ";")
                return
            k = self.ex(target.slice)
            self.put(self.seq([e, x, k], lambda es: f"put_at({es[1].c}, {self.as_v(es[2])}, {self.as_v(es[0])})", "V").c + ";")
        else:
            self.bad(target, "a target")

    def store_global(self, target, e):
        space, name = self.space_of(target)
        key = (space["__name__"], name)
        if key not in self.u.rebound:
            self.u.rebound.add(key)
            self.u.changed = True
        v = self.as_v(e)
        self.put(f"{self.u.table(space, name)} = {v};")

    def loop(self, target, it, body, own=None):
        """for target in it: body(). `own` (a set) makes the variables the
        comprehension's own, kept in cells where a function takes them."""
        def start(pairs):
            """Set the variables from [(target, E)] and write the body."""
            if own is not None:
                scope = {}
                for t, _e in pairs:
                    for x in ast.walk(t):
                        if isinstance(x, ast.Name):
                            c = f"{cv(x.id)}_{self.tmp('')}"
                            scope[x.id] = (c, None, x.id in own)
                            if x.id in own:
                                self.put(f"V *{c} = cell(UNSET);")
                self.shadow.append(scope)
            for t, e in pairs:
                self.set_target(t, e)
            body()

        def open_(line):
            self.put(line)
            self.pad += 1

        def close(n):
            for _ in range(n):
                self.pad -= 1
                self.put("}")

        call = it if isinstance(it, ast.Call) else None
        name = call.func.id if call and isinstance(call.func, ast.Name) and self.find(call.func.id)[0] == "global" else None
        if name == "range" and len(call.args) <= 3:
            args = [self.ex(a) for a in call.args]
            lo, hi, step = (E("0", "I", 0), args[0], None) if len(args) == 1 else (args[0], args[1], args[2] if len(args) == 3 else None)
            i, end, by = self.tmp("i"), self.tmp("n"), self.tmp("by")
            if step is None:
                open_(f"for (I {i} = {self.as_i(lo)}, {end} = {self.as_i(hi)}; {i} < {end}; {i}++) {{")
            else:
                open_(f"for (I {i} = {self.as_i(lo)}, {end} = {self.as_i(hi)}, {by} = {self.as_i(step)}; "
                      f"{by} > 0 ? {i} < {end} : {i} > {end}; {i} += {by}) {{")
            start([(target, E(i, "I", 0))])
            close(1)
            return
        if name == "enumerate" and isinstance(target, ast.Tuple) and len(target.elts) == 2:
            i = self.tmp("i")
            first = self.as_i(self.ex(call.args[1])) if len(call.args) > 1 else "0"
            open_("{")
            self.put(f"I {i} = {first} - 1;")
            self.source_loop(call.args[0], lambda e: (self.put(f"{i}++;"), start([(target.elts[0], E(i, "I", 0)), (target.elts[1], e)])))
            close(1)
            return
        if name == "zip" and isinstance(target, ast.Tuple) and len(target.elts) == len(call.args):
            open_("{")
            its = []
            for a in call.args:
                t = self.tmp("z")
                e = self.ex(a)
                self.put(f"Iter {t} = iter({self.as_v(e)}); V x{t};")
                its.append(t)
            open_("while (" + " && ".join(f"next(&{t}, &x{t})" for t in its) + ") {")
            start([(x, E(f"x{t}", "V", 0)) for x, t in zip(target.elts, its)])
            close(2)
            return
        if call and isinstance(call.func, ast.Attribute) and call.func.attr == "items" and not call.args \
                and isinstance(target, ast.Tuple) and len(target.elts) == 2 and not self.u.methods("items"):
            t, e = self.tmp("d"), self.ex(call.func.value)
            open_("{")
            self.put(f"Iter {t} = iter_dict({e.c}); V k{t}, v{t};")
            open_(f"while (next_pair(&{t}, &k{t}, &v{t})) {{")
            start([(target.elts[0], E(f"k{t}", "V", 0)), (target.elts[1], E(f"v{t}", "V", 0))])
            close(2)
            return
        self.source_loop(it, lambda e: start([(target, e)]))

    def source_loop(self, it, body):
        """Go through one source, `body` given each item."""
        call = it if isinstance(it, ast.Call) else None
        if isinstance(it, (ast.Tuple, ast.List)) and it.elts and not any(isinstance(x, ast.Starred) for x in it.elts):
            t, i = self.tmp("a"), self.tmp("i")
            self.put("{")
            self.pad += 1
            es = [self.ex(x) for x in it.elts]
            self.put(f"V {t}[] = {{{', '.join(self.as_v(e) for e in es)}}};")
            self.put(f"for (int {i} = 0; {i} < {len(es)}; {i}++) {{")
            self.pad += 1
            body(E(f"{t}[{i}]", "V", 0))
            self.pad -= 2
            self.put("} }")
            return
        t = self.tmp("d")
        self.put("{")
        self.pad += 1
        if call and isinstance(call.func, ast.Attribute) and call.func.attr == "values" and not call.args:
            e = self.ex(call.func.value)
            self.put(f"Iter {t} = iter_dict({e.c}); V k{t}, x{t};")
            self.put(f"while (next_pair(&{t}, &k{t}, &x{t})) {{")
        else:
            e = self.ex(it)
            self.put(f"Iter {t} = iter({self.as_v(e)}); V x{t};")
            self.put(f"while (next(&{t}, &x{t})) {{")
        self.pad += 1
        body(E(f"x{t}", "V", 0))
        self.pad -= 2
        self.put("} }")

    # ---- calls ----

    def x_Call(self, n):
        f = n.func
        ok, v = self.live(f)
        if ok:
            return self.live_call(n, v)
        if isinstance(f, ast.Attribute) and f.attr == "fromkeys" and self.live(f.value) == (True, dict):
            return self.seq([self.ex(a) for a in n.args], lambda es: "dict_fromkeys(" + self.as_v(es[0]) + ", " + (
                self.as_v(es[1]) if len(es) > 1 else "NONE") + ")", "V")
        if isinstance(f, ast.Name) and self.defs.get(f.id) is not None and self.find(f.id)[0] in ("local", "cell"):
            g = self.nested_func(self.defs[f.id])
            return self.direct(n, g, [E(f"FUN({self.x_Name(f).c})->env", "P", 0)])
        if isinstance(f, ast.Attribute):
            return self.method_call(n, f)
        if n.keywords:
            self.bad(n, "keywords to an unknown function")
        return self.any_call(self.ex(f), [self.ex(a) for a in n.args])

    def any_call(self, f, es):
        t = self.tmp("a")
        return self.seq([f] + es, lambda es: f"({{ V {t}[] = {{{', '.join(self.as_v(e) for e in es[1:]) or 'NONE'}}}; "
                                             f"call_any({es[0].c}, {len(es) - 1}, {t}); }})", "V", 2)

    def direct(self, n, g, first=()):
        """A call of a known function, its arguments put in place."""
        if any(isinstance(a, ast.Starred) for a in n.args) or any(k.arg is None for k in n.keywords):
            self.bad(n, "a starred argument")
        skip = [e for e in first if e.t != "P"]
        env = [e for e in first if e.t == "P"]
        args = skip + [self.ex(a) for a in n.args]
        names = g.params
        got = dict(zip(names, args[:len(names)]))
        order = list(args[:len(names)])
        rest = args[len(names):]
        if rest and not g.vararg:
            self.bad(n, f"too many arguments for {g.name}")
        for k in n.keywords:
            if k.arg not in names or k.arg in got:
                self.bad(n, f"an argument {g.name} does not have")
            got[k.arg] = self.ex(k.value)
            order.append(got[k.arg])
        miss = [p for p in names if p not in got]
        first_default = len(names) - g.n_defaults
        for p in miss:
            i = names.index(p) - first_default
            if i < 0:
                self.bad(n, f"{g.name} needs {p}")
            got[p] = E(f"{env[0].c}[{len(g.free) + i}]" if g.outer is not None else self.u.default(g, i), "V", 0)
        where = [p for p in names if p not in miss]
        by_order = list(dict.fromkeys(names[:len(args[:len(names)])] + [k.arg for k in n.keywords]))

        def make(es):
            now = dict(zip(by_order, es[:len(by_order)]))
            out = [e.c for e in env]
            out += [self.as_v(now.get(p, got[p])) for p in names]
            if g.vararg:
                more = es[len(by_order):]
                t = self.tmp()
                out.append(f"({{ Tuple *{t} = tup_new({len(more)}); " + "".join(
                    f"{t}->e[{i}] = {self.as_v(e)}; " for i, e in enumerate(more)) + f"MK_T({t}); }})")
            return f"{g.name}({', '.join(out)})"
        del where
        return self.seq([got[p] for p in by_order] + rest, make, "V", 2)

    def live_call(self, n, v):
        """A call of something the module or Python itself names."""
        name = getattr(v, "__name__", "")
        if v is re.sub and all(isinstance(a, ast.Constant) for a in n.args[:2]) and (
                n.args[0].value, n.args[1].value) == ("[^a-z0-9]", ""):
            return self.seq([self.ex(n.args[2])], lambda es: f"letters_only({es[0].c})", "V")
        if v is copy.copy:
            return self.seq([self.ex(n.args[0])], lambda es: f"copy_of({es[0].c})", "V")
        if isinstance(v, (types.FunctionType, functools._lru_cache_wrapper)):
            space, nm = self.space_of(n.func)
            if (space.get("__name__"), nm) in self.u.rebound:
                return self.any_call(self.global_value(n.func), [self.ex(a) for a in n.args])
            if self.u.is_host(v):
                es = [self.ex(a) for a in n.args]
                if n.keywords:
                    self.bad(n, "keywords to a function Python keeps")
                k, t = self.u.host(v), self.tmp("a")
                return self.seq(es, lambda es: f"({{ V {t}[] = {{{', '.join(self.as_v(e) for e in es) or 'NONE'}}}; "
                                               f"ask_python({k}, {len(es)}, {t}); }})", "V", 1)
            if v.__closure__:
                return self.any_call(E(self.u.table(space, nm), "V", 0), [self.ex(a) for a in n.args])
            return self.direct(n, self.u.function(v))
        if isinstance(v, type):
            return self.make(n, v)
        module = getattr(v, "__module__", None)
        if module == "math" and name in MATH:
            c, t = MATH[name]
            return self.seq([self.ex(n.args[0])], lambda es: f"{c}({self.as_f(es[0])})", t, 0)
        if module == "builtins" or v in vars(builtins).values():
            m = getattr(self, "b_" + name, None)
            if m:
                return m(n)
        if name == "array" and module == "numpy":
            return self.seq([self.ex(n.args[0])], lambda es: f"floats_of({es[0].c})", "V")
        self.bad(n, f"a call of {module}.{name}")

    def make(self, n, cls):
        """SomeClass(...), and the containers and numbers Python calls classes."""
        m = getattr(self, "b_" + cls.__name__, None)
        if m and cls.__module__ in ("builtins", "collections", "random", "enum"):
            return m(n)
        if cls.__module__ in ("builtins", "collections", "random"):
            self.bad(n, "a class not translated")
        self.u.add_class(cls)
        init = inspect.getattr_static(cls, "__init__", None)
        if not isinstance(init, types.FunctionType):
            return E(f"object_new(C_{cls.__name__})", "V", 1)
        owner = next(k for k in cls.__mro__ if "__init__" in vars(k))
        t = self.tmp("o")
        call = self.direct(n, self.u.function(init, owner), [E(t, "V", 0)])
        return E(f"({{ V {t} = object_new(C_{cls.__name__}); {call.c}; {t}; }})", "V", 2)

    def method_call(self, n, f):
        attr = f.attr
        if attr == "__new__":
            cls = self.live(f.value)[1]
            self.u.add_class(cls)
            return E(f"object_new(C_{cls.__name__})", "V", 1)
        if attr == "update" and isinstance(f.value, ast.Attribute) and f.value.attr == "__dict__" \
                and isinstance(n.args[0], ast.Attribute) and n.args[0].attr == "__dict__":
            return self.seq([self.ex(f.value.value), self.ex(n.args[0].value)], lambda es: f"object_fill({es[0].c}, {es[1].c})", "V", 2)
        if isinstance(f.value, ast.Call) and isinstance(f.value.func, ast.Name) and f.value.func.id == "super":
            mro = self.f.cls.__mro__
            owner = next(k for k in mro[1:] if attr in vars(k))
            return self.direct(n, self.u.function(vars(owner)[attr], owner), [E(cv(self.params[0]), "V", 0)])
        found = self.u.methods(attr)
        x = self.ex(f.value)
        if found:
            fs = {id(g): g for g in found.values()}
            t = self.tmp("o")
            me = E(t, "V", 0)
            if len(fs) == 1 and attr not in BUILTIN_METHODS:
                g = next(iter(fs.values()))
                if x.lv == 0:
                    return self.direct(n, g, [x])
                call = self.direct(n, g, [me])
                return E(f"({{ V {t} = {x.c}; {call.c}; }})", "V", 2)
            out = "bad_method(\"" + attr + "\")"
            if attr in BUILTIN_METHODS:
                try:
                    out = self.as_v(self.builtin_method(n, me, attr))
                except Unknown:
                    pass
            for g in fs.values():
                try:
                    call = self.direct(n, g, [me]).c
                except Unknown:
                    continue             # a method of the same name that takes other arguments
                test = " || ".join(f"is_class({t}, C_{c.__name__})" for c, h in found.items() if h is g)
                out = f"({test}) ? {call} : {out}"
            return E(f"({{ V {t} = {x.c}; {out}; }})", "V", 2)
        if attr in BUILTIN_METHODS:
            return self.builtin_method(n, x, attr)
        if n.keywords:
            self.bad(n, "keywords to an unknown function")
        self.u.called.setdefault(attr, set()).add(self.f.name)
        return self.any_call(self.load(x, attr), [self.ex(a) for a in n.args])

    def builtin_method(self, n, x, attr):
        if attr == "sort":
            return self.sorting(n, x, True)
        if attr == "update" and n.keywords:
            self.bad(n, "update with keywords")
        if attr == "choices":
            args = [self.ex(a) for a in n.args]
            return self.seq([x] + args, lambda es: f"rng_choices1(the_rng({es[0].c}), {self.choices_from(n.args[0], es[1])}, {es[2].c})", "V", 2)
        if n.keywords:
            self.bad(n, "keywords to a built-in method")
        es = [x] + [self.ex(a) for a in n.args]
        k = len(es) - 1
        V, I = self.as_v, self.as_i
        forms = {
            ("append", 1): (lambda e: f"(list_push(the_list({e[0].c}), {V(e[1])}), NONE)", "V", 2),
            ("extend", 1): (lambda e: f"add_to({e[0].c}, {V(e[1])})", "V", 2),
            ("insert", 2): (lambda e: f"list_insert({e[0].c}, {I(e[1])}, {V(e[2])})", "V", 2),
            ("pop", 0): (lambda e: f"list_pop({e[0].c}, -1)", "V", 2),
            ("pop", 1): (lambda e: f"pop_one({e[0].c}, {V(e[1])}, UNSET)", "V", 2),
            ("pop", 2): (lambda e: f"pop_one({e[0].c}, {V(e[1])}, {V(e[2])})", "V", 2),
            ("remove", 1): (lambda e: f"list_remove({e[0].c}, {V(e[1])})", "V", 2),
            ("index", 1): (lambda e: f"list_index({e[0].c}, {V(e[1])})", "I", 1),
            ("count", 1): (lambda e: f"list_count({e[0].c}, {V(e[1])})", "I", 1),
            ("reverse", 0): (lambda e: f"list_reverse({e[0].c})", "V", 2),
            ("clear", 0): (lambda e: f"clear_all({e[0].c})", "V", 2),
            ("copy", 0): (lambda e: f"copy_of({e[0].c})", "V", 1),
            ("get", 1): (lambda e: f"get_or({e[0].c}, {V(e[1])}, NONE)", "V", 1),
            ("get", 2): (lambda e: f"get_or({e[0].c}, {V(e[1])}, {V(e[2])})", "V", 1),
            ("items", 0): (lambda e: f"items_of({e[0].c})", "V", 1),
            ("values", 0): (lambda e: f"values_of({e[0].c})", "V", 1),
            ("keys", 0): (lambda e: f"list_of({e[0].c})", "V", 1),
            ("update", 1): (lambda e: f"update({e[0].c}, {V(e[1])})", "V", 2),
            ("setdefault", 2): (lambda e: f"set_default({e[0].c}, {V(e[1])}, {V(e[2])})", "V", 2),
            ("add", 1): (lambda e: f"(dict_put(DCT({e[0].c}), {V(e[1])}, NONE), NONE)", "V", 2),
            ("discard", 1): (lambda e: f"pop_one({e[0].c}, {V(e[1])}, NONE)", "V", 2),
            ("startswith", 1): (lambda e: f"starts({e[0].c}, {V(e[1])})", "B", 1),
            ("endswith", 1): (lambda e: f"ends_with({e[0].c}, {V(e[1])})", "B", 1),
            ("lower", 0): (lambda e: f"lowered({e[0].c})", "V", 1),
            ("split", 1): (lambda e: f"split_at({e[0].c}, {V(e[1])})", "V", 1),
            ("title", 0): (lambda e: f"titled({e[0].c})", "V", 1),
            ("join", 1): (lambda e: f"joined({e[0].c}, {V(e[1])})", "V", 1),
            ("random", 0): (lambda e: f"rng_random(the_rng({e[0].c}))", "F", 2),
            ("randint", 2): (lambda e: f"rng_between(the_rng({e[0].c}), {I(e[1])}, {I(e[2])})", "I", 2),
            ("randrange", 1): (lambda e: f"rng_below(the_rng({e[0].c}), {I(e[1])})", "I", 2),
            ("randrange", 2): (lambda e: f"rng_between(the_rng({e[0].c}), {I(e[1])}, {I(e[2])} - 1)", "I", 2),
            ("choice", 1): (lambda e: f"rng_choice(the_rng({e[0].c}), {V(e[1])})", "V", 2),
            ("sample", 2): (lambda e: f"rng_sample(the_rng({e[0].c}), {V(e[1])}, {I(e[2])})", "V", 2),
            ("uniform", 2): (lambda e: f"rng_uniform(the_rng({e[0].c}), {self.as_f(e[1])}, {self.as_f(e[2])})", "F", 2),
        }
        if (attr, k) not in forms:
            self.bad(n, f"the method {attr} with {k} arguments")
        make, t, lv = forms[attr, k]
        return self.seq(es, make, t, lv)

    def choices_from(self, node, e):
        return self.as_v(e)

    # ---- Python's own functions ----

    def b_len(self, n):
        return self.seq([self.ex(n.args[0])], lambda es: f"(I)length({es[0].c})", "I")

    def b_abs(self, n):
        e = self.ex(n.args[0])
        if e.t == "I":
            return self.seq([e], lambda es: f"llabs({es[0].c})", "I", 0)
        if e.t == "F":
            return self.seq([e], lambda es: f"fabs({es[0].c})", "F", 0)
        return self.seq([e], lambda es: f"absolute({self.as_v(es[0])})", "V")

    def b_int(self, n):
        e = self.ex(n.args[0]) if n.args else self.constant(0)
        if e.t in ("I", "B"):
            return E(f"((I){e.c})", "I", e.lv)
        return self.seq([e], lambda es: f"(I)({es[0].c})" if e.t == "F" else f"to_int({es[0].c})", "I", 0)

    def b_float(self, n):
        return self.seq([self.ex(n.args[0])], lambda es: self.as_f(es[0]), "F", 0)

    def b_bool(self, n):
        c, lv = self.test(n.args[0])
        return E(f"({c})", "B", lv)

    def b_str(self, n):
        return self.seq([self.ex(n.args[0])], lambda es: f"to_text({self.as_v(es[0])})", "V")

    def b_round(self, n):
        es = [self.ex(a) for a in n.args]
        if len(es) == 1:
            return self.seq(es, lambda es: f"round_i({self.as_f(es[0])})", "I", 0)
        return self.seq(es, lambda es: f"round_to({self.as_f(es[0])}, {self.as_i(es[1])})", "F", 0)

    def b_hash(self, n):
        return self.seq([self.ex(n.args[0])], lambda es: f"(I)(hash_v({self.as_v(es[0])}) >> 17)", "I")

    def b_id(self, n):
        return self.seq([self.ex(n.args[0])], lambda es: f"(I)({es[0].c} & 0xFFFFFFFFFFFFULL)", "I", 0)

    def b_any(self, n, all_=False):
        g = n.args[0]
        t, done = self.tmp("r"), self.tmp("done")
        if isinstance(g, (ast.GeneratorExp, ast.ListComp)):
            def sink():
                c = self.test(g.elt)[0]
                self.put(f"if ({'!(' + c + ')' if all_ else c}) {{ {t} = {int(not all_)}; goto {done}; }}")
            body = self.comp(g, g.generators, sink)
            return E(f"({{ __label__ {done}; int {t} = {int(all_)}; {body} {done}:; {t}; }})", "B", 2)
        e, x = self.ex(g), self.tmp("x")
        return E(f"({{ Iter i{t} = iter({e.c}); V {x}; int {t} = {int(all_)}; while (next(&i{t}, &{x})) "
                 f"if ({'!' if all_ else ''}truthy({x})) {{ {t} = {int(not all_)}; break; }} {t}; }})", "B", max(1, e.lv))

    def b_all(self, n):
        return self.b_any(n, True)

    def b_sum(self, n):
        g, t = n.args[0], self.tmp("sum")
        if len(n.args) > 1:
            self.bad(n, "sum with a start")
        if isinstance(g, (ast.GeneratorExp, ast.ListComp)):
            kinds = []

            def sink():
                e = self.ex(g.elt)
                kinds.append(e.t)
                self.put(f"SUM({t}, {self.as_v(e) if e.t in ('V', None) else e.c});")
            body = self.comp(g, g.generators, sink)
            k = kinds[-1]
            if k in ("I", "B"):
                return E(f"({{ I {t} = 0; {body.replace(f'SUM({t}, ', f'{t} += (')} {t}; }})", "I", 2)
            if k == "F":                     # an empty sum is the whole number 0, which only matters as a key
                return self.float_sum(body, t)
            return E(f"({{ Sum {t} = {{0}}; {body.replace(f'SUM({t}, ', f'sum_any(&{t}, ')} sum_value(&{t}); }})",
                     None if k is None else "V", 2)
        e = self.ex(g)
        return self.seq([e], lambda es: f"total({es[0].c})", "V")

    def float_sum(self, body, t):
        """Python adds floats with a running correction (since 3.12)."""
        return E(f"({{ Sum {t} = {{0}}; {body.replace(f'SUM({t}, ', f'sum_add(&{t}, ')} sum_end(&{t}); }})", "F", 2)

    def b_min(self, n, sign="<"):
        less = "lt"
        key = next((k.value for k in n.keywords if k.arg == "key"), None)
        other = next((k.value for k in n.keywords if k.arg == "default"), None)
        if len(n.args) > 1:
            if key is not None:
                self.bad(n, "min or max of several with a key")
            es = [self.ex(a) for a in n.args]
            ts = {e.t for e in es}
            if ts <= {"I"} or ts <= {"F"}:
                t = es[0].t
                names = [self.tmp() for _ in es]
                out = names[0]
                pre = " ".join(f"{t} {a} = {e.c};" for a, e in zip(names, es))
                body = " ".join(f"if ({a} {sign} {names[0]}) {names[0]} = {a};" for a in names[1:])
                return E(f"({{ {pre} {body} {out}; }})", t, max(e.lv for e in es))
            names = [self.tmp() for _ in es]
            pre = " ".join(f"V {a} = {self.as_v(e)};" for a, e in zip(names, es))
            test = (lambda a, b: f"{less}({a}, {b})") if sign == "<" else (lambda a, b: f"{less}({b}, {a})")
            body = " ".join(f"if ({test(a, names[0])}) {names[0]} = {a};" for a in names[1:])
            return E(f"({{ {pre} {body} {names[0]}; }})", None if None in ts else "V", max([1] + [e.lv for e in es]))
        best, k_best, have = self.tmp("best"), self.tmp("key"), self.tmp("have")
        down = sign == ">"
        g = n.args[0]
        if key is None:
            def take(e):
                v = self.tmp()
                self.put(f"V {v} = {self.as_v(e)}; if (!{have} || {f'lt({best}, {v})' if down else f'lt({v}, {best})'}) {{ {best} = {v}; {have} = 1; }}")
        else:
            def take(e):
                v, kv = self.tmp(), self.tmp()
                self.put(f"V {v} = {self.as_v(e)};")
                if isinstance(key, ast.Lambda) and len(key.args.args) == 1 and not key.args.defaults and not any(
                        isinstance(x, (ast.Lambda, ast.GeneratorExp, ast.ListComp)) for x in ast.walk(key.body)):
                    self.shadow.append({key.args.args[0].arg: (v, "V", False)})
                    ke = self.ex(key.body)
                    self.shadow.pop()
                    kc = self.as_v(ke)
                else:
                    kc = f"({{ V a{kv}[] = {{{v}}}; call_any(f{have}, 1, a{kv}); }})"
                self.put(f"V {kv} = {kc}; if (!{have} || {f'lt({k_best}, {kv})' if down else f'lt({kv}, {k_best})'}) "
                         f"{{ {best} = {v}; {k_best} = {kv}; {have} = 1; }}")
        pre = f"V {best} = UNSET, {k_best} = UNSET; int {have} = 0; (void){k_best};"
        if key is not None:
            simple = isinstance(key, ast.Lambda) and not any(isinstance(x, (ast.Lambda, ast.GeneratorExp, ast.ListComp))
                                                             for x in ast.walk(key.body))
            if not simple:
                pre += f" V f{have} = {self.key_value(key)};"
        if isinstance(g, (ast.GeneratorExp, ast.ListComp)):
            body = self.comp(g, g.generators, lambda: take(self.ex(g.elt)))
        else:
            saved, self.lines, pads, self.pad = self.lines, [], self.pad, 0
            x = self.tmp("m")
            if isinstance(g, ast.Call) and isinstance(g.func, ast.Name) and g.func.id == "range" and self.find("range")[0] == "global":
                fake = ast.Name(x, ast.Store())
                scope = {x: (x, None, False)}
                self.shadow.append(scope)
                self.loop(fake, g, lambda: take(self.x_Name(ast.Name(x, ast.Load()))))
                self.shadow.remove(scope)
            else:
                self.source_loop(g, take)
            body, self.lines, self.pad = " ".join(self.lines), saved, pads
        end = f"if (!{have}) " + (f"{best} = {self.as_v(self.ex(other))};" if other is not None else
                                  "die(\"min or max of nothing\", \"\");")
        return E(f"({{ {pre} {body} {end} {best}; }})", "V", 2)

    def key_value(self, key):
        return self.as_v(self.ex(key))

    def b_max(self, n):
        return self.b_min(n, ">")

    def b_next(self, n):
        g = n.args[0]
        if isinstance(g, (ast.GeneratorExp, ast.ListComp)):
            t, done = self.tmp("r"), self.tmp("done")
            body = self.comp(g, g.generators, lambda: self.put(f"{t} = {self.as_v(self.ex(g.elt))}; goto {done};"))
            end = f"{t} = {self.as_v(self.ex(n.args[1]))};" if len(n.args) > 1 else "die(\"next of nothing\", \"\");"
            return E(f"({{ __label__ {done}; V {t} = UNSET; {body} {end} {done}:; {t}; }})", "V", 2)
        if isinstance(g, ast.Call) and isinstance(g.func, ast.Name) and g.func.id == "iter":
            return self.seq([self.ex(g.args[0])], lambda es: f"first_of({es[0].c})", "V")
        self.bad(n, "next of something other than a generator")

    def b_tuple(self, n):
        if not n.args:
            return self.constant(())
        return self.seq([self.ex(n.args[0])], lambda es: f"tuple_of({es[0].c})", "V")

    def b_list(self, n):
        if not n.args:
            return E("MK_O(list_new(0))", "V", 1)
        r = n.args[0]
        if isinstance(r, ast.Call) and isinstance(r.func, ast.Name) and r.func.id == "range":
            x = ast.copy_location(ast.Name("range_item", ast.Load()), n)
            return self.ex(ast.copy_location(ast.ListComp(x, [ast.comprehension(ast.Name("range_item", ast.Store()), r, [], 0)]), n))
        return self.seq([self.ex(r)], lambda es: f"list_of({es[0].c})", "V")

    def b_set(self, n):
        if not n.args:
            return E("MK_O(set_new(0))", "V", 1)
        return self.seq([self.ex(n.args[0])], lambda es: f"set_of({es[0].c})", "V")

    b_frozenset = b_set

    def b_dict(self, n):
        es = [self.ex(a) for a in n.args]
        out = self.seq(es, lambda es: f"dict_of({es[0].c})" if es else "MK_O(dict_new(0))", "V")
        for k in n.keywords:
            v = self.ex(k.value)
            if k.arg is None:
                out = self.seq([out, v], lambda es: f"update({es[0].c}, {es[1].c})", "V")
                out = E(f"({{ V d = {out.c}; d; }})", "V", out.lv)
            else:
                key = self.u.string(k.arg)
                out = self.seq([out, v], lambda es: f"with_item({es[0].c}, {key}, {self.as_v(es[1])})", "V")
        return out

    def b_defaultdict(self, n):
        k = {"int": 1, "float": 2, "list": 3, "set": 4}.get(getattr(n.args[0], "id", None))
        if k is None:
            self.bad(n, "a defaultdict")
        return E(f"default_dict({k})", "V", 1)

    def b_Counter(self, n):
        if n.args:
            return self.seq([self.ex(n.args[0])], lambda es: f"counter_of({es[0].c})", "V")
        return E("default_dict(1)", "V", 1)

    def b_sorted(self, n):
        return self.sorting(n, self.ex(n.args[0]), False)

    def sorting(self, n, x, in_place):
        key = next((k.value for k in n.keywords if k.arg == "key"), None)
        down = next((k.value for k in n.keywords if k.arg == "reverse"), None)
        d = self.test(down)[0] if down is not None else "0"
        k = self.ex(key) if key is not None else E("UNSET", "V", 0)
        return self.seq([x, k], lambda es: f"sorted_({es[0].c if in_place else f'list_of({es[0].c})'}, {es[1].c}, {d})", "V", 2)

    def b_reversed(self, n):
        return self.seq([self.ex(n.args[0])], lambda es: f"reversed_({es[0].c})", "V")

    def b_enumerate(self, n):
        i, x = ast.Name("e_i", ast.Load()), ast.Name("e_x", ast.Load())
        t = ast.Tuple([ast.Name("e_i", ast.Store()), ast.Name("e_x", ast.Store())], ast.Store())
        return self.ex(ast.copy_location(ast.ListComp(ast.Tuple([i, x], ast.Load()), [ast.comprehension(t, n, [], 0)]), n))

    def b_zip(self, n):
        names = [f"z_{i}" for i in range(len(n.args))]
        t = ast.Tuple([ast.Name(x, ast.Store()) for x in names], ast.Store())
        v = ast.Tuple([ast.Name(x, ast.Load()) for x in names], ast.Load())
        return self.ex(ast.copy_location(ast.ListComp(v, [ast.comprehension(t, n, [], 0)]), n))

    def b_range(self, n):
        return self.b_list(ast.copy_location(ast.Call(ast.Name("list", ast.Load()), [n], []), n))

    def b_isinstance(self, n):
        e, kinds = self.ex(n.args[0]), n.args[1]
        tests = []
        name = self.tmp()
        for k in kinds.elts if isinstance(kinds, ast.Tuple) else [kinds]:
            v = self.live(k)[1]
            if v in (int, float, str, tuple, bool, list, dict):
                tests.append({int: f"(IS_I({name}) || IS_B({name}))", float: f"IS_F({name})", str: f"IS_S({name})",
                              tuple: f"IS_T({name})", bool: f"IS_B({name})", list: f"IS_K({name}, K_LIST)",
                              dict: f"IS_K({name}, K_DICT)"}[v])
            elif isinstance(v, type):
                self.u.add_class(v)
                tests += [f"is_class({name}, C_{c.__name__})" for c in self.u.class_list if issubclass(c, v)]
            else:
                self.bad(n, "isinstance")
        return E(f"({{ V {name} = {self.as_v(e)}; {' || '.join(tests)}; }})", "B", max(1, e.lv))

    def b_getattr(self, n):
        if not isinstance(n.args[1], ast.Constant):
            if len(n.args) > 2:
                self.bad(n, "getattr of a name worked out, with a default")
            return self.seq([self.ex(a) for a in n.args], lambda es: f"get_named({es[0].c}, {es[1].c})", "V")
        attr = n.args[1].value
        ok, m = self.live(n.args[0])
        if ok and isinstance(m, types.ModuleType):
            return self.ex(ast.copy_location(ast.Attribute(n.args[0], attr, ast.Load()), n))
        x = self.ex(n.args[0])
        if len(n.args) == 2:
            return self.load(x, attr)
        d = self.ex(n.args[2])
        t, o = self.tmp(), self.tmp("o")
        how = self.method_values(attr, o)
        if how:                              # a method some classes have and others lack
            out = self.as_v(d)
            for cls, c in how.items():
                out = f"is_class({o}, C_{cls.__name__}) ? {c} : {out}"
            return E(f"({{ V {o} = {x.c}; {out}; }})", "V", max(1, x.lv, d.lv))
        self.u.attrs.setdefault(attr, set())
        return E(f"({{ V {o} = {x.c}; V {t} = HAS({o}, {attr}) ? RAW({o}, {attr}) : UNSET; {t} == UNSET ? {self.as_v(d)} : {t}; }})",
                 "V", max(1, x.lv, d.lv))

    def b_hasattr(self, n):
        attr, x, o = n.args[1].value, self.ex(n.args[0]), self.tmp("o")
        how = self.method_values(attr, o)
        if how:
            return E(f"({{ V {o} = {x.c}; {' || '.join(f'is_class({o}, C_{c.__name__})' for c in how)}; }})", "B", max(1, x.lv))
        self.u.attrs.setdefault(attr, set())
        return E(f"({{ V {o} = {x.c}; HAS({o}, {attr}) && RAW({o}, {attr}) != UNSET; }})", "B", max(1, x.lv))

    def b_setattr(self, n):
        x, k, v = (self.ex(a) for a in n.args)
        if isinstance(n.args[1], ast.Constant):
            self.u.written(n.args[1].value)
            return self.seq([x, v], lambda es: f"SET({es[0].c}, {n.args[1].value}, {self.as_v(es[1])})", "V", 2)
        return self.seq([x, k, v], lambda es: f"set_named({es[0].c}, {es[1].c}, {self.as_v(es[2])})", "V", 2)

    def b_Random(self, n):
        return self.seq([self.ex(n.args[0])], lambda es: f"rng_new({self.as_v(es[0])})", "V")

    # ---- statements ----

    def block(self, body):
        for n in body:
            m = getattr(self, "s_" + type(n).__name__, None)
            if m is None:
                self.bad(n, "a statement of a kind not translated")
            m(n)

    def s_Expr(self, n):
        if isinstance(n.value, ast.Constant):
            return                           # a docstring
        self.put(f"(void){self.ex(n.value).c};")

    def s_Pass(self, n):
        self.put(";")

    def s_Nonlocal(self, n):
        pass

    def s_Global(self, n):
        for x in n.names:
            key = (self.f.space["__name__"], x)
            if key not in self.u.rebound:
                self.u.rebound.add(key)
                self.u.changed = True

    def s_Import(self, n):
        self.bad(n, "an import inside a function")

    def s_FunctionDef(self, n):
        e = self.closure(n)
        if n.name in self.cells:
            self.put(f"*c_{n.name} = {e.c};")
        else:
            self.kind[n.name] = "V"
            self.put(f"{cv(n.name)} = {e.c};")

    def s_Return(self, n):
        e = self.ex(n.value) if n.value is not None else E("NONE", "V", 0)
        if self.finals:
            t = self.tmp("ret")
            self.put(f"{{ V {t} = {self.as_v(e)};")
            self.leave(0)
            self.put(f"return {t}; }}")
        else:
            self.put(f"return {self.as_v(e)};")

    def leave(self, down_to):
        """Write out the finally blocks between here and there."""
        kept = self.finals
        while len(self.finals) > down_to:
            f = self.finals[-1]
            self.finals = self.finals[:-1]
            f()
        self.finals = kept

    def s_Raise(self, n):
        self.put(f'die("the simulator raised", {c_text(ast.unparse(n.exc)[:120])});')

    def s_Assert(self, n):
        self.put(f'if (!({self.test(n.test)[0]})) die("an assertion failed", {c_text(ast.unparse(n.test)[:120])});')

    def s_If(self, n):
        self.put(f"if ({self.test(n.test)[0]}) {{")
        self.inner_block(n.body)
        if n.orelse:
            self.put("} else {")
            self.inner_block(n.orelse)
        self.put("}")

    def inner_block(self, body):
        self.pad += 1
        self.block(body)
        self.pad -= 1

    def s_While(self, n):
        if n.orelse:
            self.bad(n, "while with else")
        self.put(f"while ({self.test(n.test)[0]}) {{")
        self.in_loop(lambda: self.inner_block(n.body))
        self.put("}")

    def in_loop(self, body):
        """Loops written as several C loops still leave with one break: each
        has labels of its own."""
        stop, on = self.tmp("stop"), self.tmp("on")
        self.loops.append((stop, on, len(self.finals)))
        self.put("{ __label__ " + on + ";")
        body()
        self.put(f"{on}:; }}")
        self.loops.pop()

    def s_For(self, n):
        if n.orelse:
            self.bad(n, "for with else")
        stop = self.tmp("stop")
        self.put("{ __label__ " + stop + ";")

        def body():
            on = self.tmp("on")
            self.loops.append((stop, on, len(self.finals)))
            self.put("{ __label__ " + on + ";")
            self.inner_block(n.body)
            self.put(f"{on}:; }}")
            self.loops.pop()
        self.loop(n.target, n.iter, body)
        self.put(f"{stop}:; }}")

    def s_Break(self, n):
        stop, _on, depth = self.loops[-1]
        self.leave(depth)
        self.put(f"goto {stop};" if any("__label__ " + stop in x for x in self.lines) else "break;")

    def s_Continue(self, n):
        _stop, on, depth = self.loops[-1]
        self.leave(depth)
        self.put(f"goto {on};")

    def s_Assign(self, n):
        v = n.value
        if len(n.targets) == 1 and isinstance(n.targets[0], ast.Tuple) and isinstance(v, ast.Tuple) \
                and len(v.elts) == len(n.targets[0].elts):
            self.together(n.targets[0].elts, v.elts)
            return
        e = self.ex(v)
        if len(n.targets) == 1:
            t = n.targets[0]
            if isinstance(t, (ast.Tuple, ast.List)):
                self.put("{")
                self.set_target(t, e)
                self.put("}")
            else:
                self.set_target(t, e)
            return
        t = self.tmp()
        self.put(f"{{ { {'I': 'I', 'F': 'F', 'B': 'int'}.get(e.t, 'V')} {t} = {e.c};")
        for x in n.targets:
            self.set_target(x, E(t, e.t, 0))
        self.put("}")

    def together(self, targets, values):
        """a, b = x, y: every value first, then every place."""
        self.put("{")
        now = []
        for v in values:
            e = self.ex(v)
            if e.lv == 0 and not isinstance(v, ast.Name):
                now.append(e)
            else:
                t = self.tmp()
                self.put(f"{ {'I': 'I', 'F': 'F', 'B': 'int'}.get(e.t, 'V')} {t} = {e.c};")
                now.append(E(t, e.t, 0))
        for x, e in zip(targets, now):
            self.set_target(x, e)
        self.put("}")

    def s_AugAssign(self, n):
        t = n.target
        add = isinstance(n.op, ast.Add)

        def step(old, new):
            if add and (old.t in ("V", None)) and new.t in ("V", None):
                return self.seq([old, new], lambda es: f"add_to({es[0].c}, {self.as_v(es[1])})", old.t or new.t, 2)
            return self.binary(n, n.op, old, new)
        if isinstance(t, ast.Name):
            self.set_target(t, step(self.x_Name(ast.copy_location(ast.Name(t.id, ast.Load()), t)), self.ex(n.value)))
            return
        self.put("{")
        o = self.tmp("o")
        self.put(f"V {o} = {self.as_v(self.ex(t.value))};")
        if isinstance(t, ast.Attribute):
            if self.live(t.value)[0]:
                self.bad(n, "adding to a module's value")
            self.u.written(t.attr)
            e = step(E(f"FLD({o}, {t.attr})", "V", 1), self.ex(n.value))
            self.put(f"SET({o}, {t.attr}, {self.as_v(e)});")
        else:
            k = self.tmp("k")
            self.put(f"V {k} = {self.as_v(self.ex(t.slice))};")
            e = step(E(f"at({o}, {k})", "V", 1), self.ex(n.value))
            self.put(f"put_at({o}, {k}, {self.as_v(e)});")
        self.put("}")

    def s_Try(self, n):
        if n.handlers or n.orelse or not n.finalbody:
            self.bad(n, "try with except")

        def end():
            self.put("{")
            self.inner_block(n.finalbody)
            self.put("}")
        self.finals = self.finals + [end]
        self.block(n.body)
        self.finals = self.finals[:-1]
        end()

    def s_With(self, n):
        if len(n.items) != 1 or n.items[0].optional_vars is not None:
            self.bad(n, "with")
        c = self.tmp("ctx")
        e = self.ex(n.items[0].context_expr)
        cls = self.live(n.items[0].context_expr.func)[1]
        enter, leave = (self.u.function(vars(cls)[k], cls) for k in ("__enter__", "__exit__"))
        self.put(f"{{ V {c} = {e.c}; (void){enter.name}({c});")

        def end():
            self.put(f"(void){leave.name}({c}{', MK_T(empty_tuple)' if leave.vararg else ', NONE, NONE, NONE'});")
        self.finals = self.finals + [end]
        self.block(n.body)
        self.finals = self.finals[:-1]
        end()
        self.put("}")

    def s_Delete(self, n):
        for t in n.targets:
            if not isinstance(t, ast.Subscript) or isinstance(t.slice, ast.Slice):
                self.bad(n, "del")
            self.put(self.seq([self.ex(t.value), self.ex(t.slice)], lambda es: f"pop_one({es[0].c}, {self.as_v(es[1])}, UNSET)", "V", 2).c + ";")
