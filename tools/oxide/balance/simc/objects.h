/* What the translated code needs once the scorer's classes are known: objects
 * and their attributes, function values, the methods of Python's containers,
 * and the copying of values from one region to a longer-lived one. Included
 * by the generated file after its class tables. */

#ifdef CHECKED
#define WHERE(name) where_ = name;
#else
#define WHERE(name)
#endif

/* ---- objects ---- */
static V class_proto[CLASSES][MAX_SIZE];       /* what a class itself says its attributes are */

INL int is_class(V v, int c) { return IS_O(v) && KIND(v) == K_OBJ && CLS(v) == c; }
static V object_new(int c) {
    Obj *o = get_mem(sizeof(Obj) + class_size[c] * sizeof(V));
    o->h = HEAD(K_OBJ, c, class_size[c]);
    memcpy(o->f, class_proto[c], class_size[c] * sizeof(V));
    return MK_O(o);
}
static COLD __attribute__((noreturn)) void no_attribute(V o, int name) {
    char s[200];
    snprintf(s, sizeof s, "%s of %s", attr_names[name],
             o == NONE ? "None" : o == UNSET ? "unset" : IS_K(o, K_OBJ) ? class_names[CLS(o)] : IS_S(o) ? "text" : "a plain value");
    die("no attribute", s);
}
INL Obj *object_of(V o, int name) {
    if (UNLIKELY(!IS_K(o, K_OBJ) || !class_has[CLS(o)][name])) no_attribute(o, name);
    return OBJ(o);
}
INL V load_(V o, int at, int name) {
    V v = object_of(o, name)->f[at];
    if (UNLIKELY(v == UNSET)) no_attribute(o, name);
    return v;
}
INL V store_(V o, int at, int name, V v) {
    Obj *p = object_of(o, name);
    p->f[at] = barrier(p, v);
    return NONE;
}
#define FLD(o, a) load_(o, A_##a, N_##a)
#define SET(o, a, v) store_(o, A_##a, N_##a, v)
#define HAS(o, a) (IS_K(o, K_OBJ) && class_has[CLS(o)][N_##a])
#define RAW(o, a) (OBJ(o)->f[A_##a])

/* An attribute named by a piece of text. */
static int *name_of_text, names_known;
static int attr_named(V o, V k) {
    int name = (uint32_t)k < (uint32_t)names_known ? name_of_text[(uint32_t)k] : -1;
    if (name < 0 || !IS_K(o, K_OBJ) || !class_has[CLS(o)][name]) die("no attribute", TXT(k).s);
    return name;
}
static V get_named(V o, V k) { int n = attr_named(o, k); return load_(o, attr_at[n], n); }
static V set_named(V o, V k, V v) { int n = attr_named(o, k); return store_(o, attr_at[n], n, v); }

/* a.__dict__.update(b.__dict__), for two of one class. */
static V object_fill(V a, V b) {
    Obj *p = OBJ(a), *q = OBJ(b);
    if (!IS_K(a, K_OBJ) || !IS_K(b, K_OBJ) || p->h.cls != q->h.cls) die("filling one object from another kind", "");
    for (uint32_t i = 0; i < q->h.n; i++) if (q->f[i] != UNSET) p->f[i] = barrier(p, q->f[i]);
    return NONE;
}
/* a.__dict__ == b.__dict__ */
static int same_state(V a, V b) {
    Obj *p = OBJ(a), *q = OBJ(b);
    if (p->h.cls != q->h.cls) return 0;
    for (uint32_t i = 0; i < q->h.n; i++) if (!eq(p->f[i], q->f[i])) return 0;
    return 1;
}
static V copy_of(V v) {
    if (!IS_O(v)) return v;
    switch (KIND(v)) {
    case K_LIST: return list_of(v);
    case K_DICT: case K_SET: return MK_O(dict_copy(DCT(v), KIND(v)));
    case K_OBJ: { V o = object_new(CLS(v)); memcpy(OBJ(o)->f, OBJ(v)->f, OBJ(v)->h.n * sizeof(V)); return o; }
    }
    die("this cannot be copied", "");
}

/* ---- functions as values ---- */
static Fun *fun_new_in(Region *r, Fn fn, const char *name, int n) {
    Fun *f = get_in(r, sizeof(Fun) + n * sizeof(V));
    f->h = HEAD(K_FUN, 0, n); f->fn = fn; f->name = name;
    return f;
}
INL Fun *fun_new(Fn fn, const char *name, int n) { return fun_new_in(here, fn, name, n); }
/* A function with nothing of its own, made once. */
#define fn_value(fn, name) ({ static V made; if (UNLIKELY(!made)) made = MK_O(fun_new_in(&regions[R_FOREVER], fn, name, 0)); made; })
/* An object's method taken as a value. */
static V bound_call(V *env, int n, V *a) {
    V b[n + 1]; b[0] = env[0]; memcpy(b + 1, a, n * sizeof(V));
    return ((Fn)(uintptr_t)env[1])(NULL, n + 1, b);
}
static V bound(Fn fn, const char *name, V self) {
    Fun *f = fun_new(bound_call, name, 2);
    f->env[0] = self; f->env[1] = (V)(uintptr_t)fn;
    return MK_O(f);
}
static V call_object(V o, int n, V *a);
INL V call_any(V f, int n, V *a) {
    if (IS_K(f, K_FUN)) return FUN(f)->fn(FUN(f)->env, n, a);
    if (IS_K(f, K_OBJ)) return call_object(f, n, a);
    die("this cannot be called", f == NONE ? "None" : f == UNSET ? "unset" : "");
}
static COLD V bad_method(const char *name) { die("nothing here has this method", name); }

/* ---- keeping a value longer than the region it is in ---- */
typedef struct { void *from; V to; } Moved;
static struct { Moved *e; uint32_t cap, n, *used; } moved;   /* `used` lists the slots taken, to empty only those */
static int keeping;
static V *moved_at(void *p) {
    if (moved.n * 2 >= moved.cap) {
        uint32_t old = moved.cap; Moved *e = moved.e;
        moved.cap = old ? old * 2 : 4096; moved.e = calloc(moved.cap, sizeof(Moved));
        for (uint32_t i = 0; i < old; i++) if (e[i].from) {
            uint32_t j = (uint32_t)(mix((uintptr_t)e[i].from)) & (moved.cap - 1);
            while (moved.e[j].from) j = (j + 1) & (moved.cap - 1);
            moved.e[j] = e[i];
        }
        free(e); free(moved.used);
        moved.used = malloc(moved.cap / 2 * 4);
        moved.n = 0;
        for (uint32_t i = 0; i < moved.cap; i++) if (moved.e[i].from) moved.used[moved.n++] = i;
    }
    uint32_t j = (uint32_t)(mix((uintptr_t)p)) & (moved.cap - 1);
    while (moved.e[j].from && moved.e[j].from != p) j = (j + 1) & (moved.cap - 1);
    if (!moved.e[j].from) { moved.e[j].from = p; moved.e[j].to = UNSET; moved.used[moved.n++] = j; }
    return &moved.e[j].to;
}
static V keep_one(V v, uint32_t region) {
    if (TAG(v) < T_TUP || REGION_OF(PTR(v)) <= region) return v;
    Region *r = &regions[region];
    if (IS_T(v)) {                      /* holds no cycles of its own, but may hold an object that does */
        Tuple *s = TUP(v);
        V *to = moved_at(s);
        if (*to != UNSET) return *to;
        Tuple *t = get_in(r, sizeof(Tuple) + s->h.n * sizeof(V));
        t->h = HEAD(K_TUPLE, 0, s->h.n); t->hash = s->hash;
        *to = MK_T(t);
        for (uint32_t i = 0; i < s->h.n; i++) t->e[i] = keep_one(s->e[i], region);
        return MK_T(t);
    }
    void *p = PTR(v);
    V *to = moved_at(p), out;
    if (*to != UNSET) return *to;
    switch (KIND(v)) {
    case K_LIST: {
        List *s = p, *l = get_in(r, sizeof(List));
        l->h = HEAD(K_LIST, 0, s->h.n); l->cap = s->h.n; l->e = s->h.n ? get_in(r, s->h.n * sizeof(V)) : NULL;
        *to = out = MK_O(l);
        for (uint32_t i = 0; i < s->h.n; i++) l->e[i] = keep_one(s->e[i], region);
        return out;
    }
    case K_DICT: case K_SET: {
        Dict *s = p, *d = dict_new_in(r, s->live, s->h.kind);
        d->factory = s->factory;
        *to = out = MK_O(d);
        for (uint32_t i = 0; i < s->h.n; i++) if (s->e[i].k != UNSET) {
            V k = keep_one(s->e[i].k, region), x = keep_one(s->e[i].v, region);
            d->e[d->h.n++] = (Pair){k, x};
        }
        d->live = d->h.n;
        if (d->cap > 8) dict_reindex(d);
        return out;
    }
    case K_OBJ: {
        Obj *s = p, *o = get_in(r, sizeof(Obj) + s->h.n * sizeof(V));
        o->h = HEAD(K_OBJ, s->h.cls, s->h.n);
        *to = out = MK_O(o);
        for (uint32_t i = 0; i < s->h.n; i++) o->f[i] = keep_one(s->f[i], region);
        return out;
    }
    case K_FLOATS: {
        Floats *s = p, *f = get_in(r, sizeof(Floats) + s->h.n * sizeof(float));
        memcpy(f, s, sizeof(Floats) + s->h.n * sizeof(float)); f->h.known = 0;
        return *to = MK_O(f);
    }
    case K_RNG: { Rng *g = get_in(r, sizeof(Rng)); *g = *(Rng *)p; g->h.known = 0; return *to = MK_O(g); }
    }
    die("this cannot be kept", KIND(v) == K_FUN ? FUN(v)->name : "");
}
static void moved_empty(void) {
    for (uint32_t i = 0; i < moved.n; i++) moved.e[moved.used[i]].from = NULL;
    moved.n = 0;
    if (moved.cap > 1 << 16) { free(moved.e); free(moved.used); memset(&moved, 0, sizeof moved); }
}
static COLD V keep_in(V v, uint32_t region) {
    V out = keep_one(v, region);
    moved_empty();
    return out;
}

/* ---- scratch memory given back as a function returns ---- */
typedef struct { Region *r; Chunk *at, *big; char *cur, *end; } Mark;
static Mark mark_here(void) { return (Mark){here, here->at, here->big, here->cur, here->end}; }
static void release(Mark m) {
    while (m.r->big != m.big) { Chunk *c = m.r->big; m.r->big = c->next; m.r->bytes -= c->size; free(c); }
    if (m.at) { m.r->at = m.at; m.r->cur = m.cur; m.r->end = m.end; }
    else if (m.r->first) { m.r->at = m.r->first; m.r->cur = (char *)m.r->first + 64; m.r->end = (char *)m.r->first + CHUNK; }
}

/* ---- the methods of lists, dicts and sets ---- */
INL List *the_list(V v) { if (UNLIKELY(!IS_K(v, K_LIST))) die("a list was expected", v == NONE ? "None" : ""); return LST(v); }
INL Dict *the_dict(V v) { if (UNLIKELY(!IS_K(v, K_DICT) && !IS_K(v, K_SET))) die("a dict was expected", v == NONE ? "None" : ""); return DCT(v); }
static V list_insert(V v, I i, V x) {
    List *l = the_list(v); I n = l->h.n;
    if (i < 0) i += n;
    if (i < 0) i = 0;
    if (i > n) i = n;
    list_push(l, x); x = l->e[n];
    memmove(l->e + i + 1, l->e + i, (n - i) * sizeof(V));
    l->e[i] = x;
    return NONE;
}
static V list_pop(V v, I i) {
    List *l = the_list(v); I n = l->h.n;
    if (i < 0) i += n;
    if (i < 0 || i >= n) die("nothing to take from the list", "");
    V x = l->e[i];
    memmove(l->e + i, l->e + i + 1, (n - i - 1) * sizeof(V));
    l->h.n--;
    return x;
}
/* x.pop(k), x.pop(k, other), x.discard(k): `other` UNSET where there must be one. */
static V pop_one(V v, V k, V other) {
    if (IS_K(v, K_LIST)) return list_pop(v, whole(k));
    Dict *d = the_dict(v);
    int i = dict_find(d, k, NULL);
    if (i < 0) { if (other == UNSET) key_error(k); return other; }
    V x = d->e[i].v;
    dict_drop(d, i);
    return x;
}
static I list_index(V v, V x) {
    uint32_t n = length(v);
    for (uint32_t i = 0; i < n; i++) if (eq(at_i(v, i), x)) return i;
    die("not in the list", IS_S(x) ? TXT(x).s : "");
}
static I list_count(V v, V x) { I c = 0; Iter t = iter(v); V y; while (next(&t, &y)) c += eq(x, y); return c; }
static V list_remove(V v, V x) {
    if (IS_K(v, K_SET)) { pop_one(v, x, UNSET); return NONE; }
    list_pop(v, list_index(v, x)); return NONE;
}
static V list_reverse(V v) {
    List *l = the_list(v);
    for (uint32_t i = 0, j = l->h.n; i + 1 < j; i++) { V x = l->e[i]; l->e[i] = l->e[--j]; l->e[j] = x; }
    return NONE;
}
static V clear_all(V v) { if (IS_K(v, K_LIST)) LST(v)->h.n = 0; else dict_clear(the_dict(v)); return NONE; }
/* x[:] = v */
static V list_refill(V v, V from) {
    List *l = the_list(v);
    V now = list_of(from);
    l->h.n = 0;
    for (uint32_t i = 0; i < LST(now)->h.n; i++) list_push(l, LST(now)->e[i]);
    return NONE;
}
static V update(V v, V from) {
    Dict *d = the_dict(v);
    if (IS_K(from, K_DICT) && d->h.kind == K_DICT) { Iter t = iter_dict(from); V k, x; while (next_pair(&t, &k, &x)) dict_put(d, k, x); }
    else { Iter t = iter(from); V x; while (next(&t, &x)) if (d->h.kind == K_SET) dict_put(d, x, NONE); else dict_put(d, at_i(x, 0), at_i(x, 1)); }
    return v;
}
static V set_default(V v, V k, V x) {
    Dict *d = the_dict(v);
    int i = dict_find(d, k, NULL);
    if (i < 0) { dict_put(d, k, x); i = dict_find(d, k, NULL); }
    return d->e[i].v;
}
static V with_item(V d, V k, V x) { dict_put(DCT(d), k, x); return d; }
static V dict_fromkeys(V keys, V x) {
    Dict *d = dict_new(length(keys)); Iter t = iter(keys); V k;
    while (next(&t, &k)) dict_put(d, k, x);
    return MK_O(d);
}
static V default_dict(int kind) { Dict *d = dict_new(8); d->factory = kind; return MK_O(d); }
static V counter_of(V c) {
    V v = default_dict(1); Iter t = iter(c); V x;
    while (next(&t, &x)) dict_put(DCT(v), x, add(get_or(v, x, mk_i(0)), mk_i(1)));
    return v;
}
INL void expect(V v, uint32_t n) { if (UNLIKELY(length(v) != n)) die("the wrong number of values to unpack", ""); }
static V first_of(V c) { Iter t = iter(c); V x; if (!next(&t, &x)) die("next of nothing", ""); return x; }
static V reversed_(V c) { V l = list_of(c); list_reverse(l); return l; }
/* list.sort: `key` UNSET where the values are their own keys. */
static V sorted_(V v, V key, int down) {
    List *l = the_list(v); uint32_t n = l->h.n;
    if (n < 2) return v;
    if (key == UNSET) { sort_by(l->e, l->e, n, down); return v; }
    V *k = get_mem(n * sizeof(V));
    for (uint32_t i = 0; i < n; i++) k[i] = call_any(key, 1, &l->e[i]);
    sort_by(l->e, k, n, down);
    return v;
}

/* ---- sums: Python carries a correction for each float it adds ---- */
typedef struct { F hi, lo; I i; int real; } Sum;
INL void sum_add(Sum *s, F x) {
    F t = s->hi + x;
    s->lo += fabs(s->hi) >= fabs(x) ? (s->hi - t) + x : (x - t) + s->hi;
    s->hi = t;
}
INL F sum_end(const Sum *s) { return s->lo && isfinite(s->lo) ? s->hi + s->lo : s->hi; }
static void sum_any(Sum *s, V v) {
    if (IS_F(v)) { if (!s->real) { s->real = 1; s->hi = (F)s->i + as_f(v); } else sum_add(s, as_f(v)); }
    else if (s->real) s->hi += (F)whole(v);
    else s->i += whole(v);
}
static V sum_value(const Sum *s) { return s->real ? mk_f(sum_end(s)) : mk_i(s->i); }
static V total(V c) { Sum s = {0}; Iter t = iter(c); V x; while (next(&t, &x)) sum_any(&s, x); return sum_value(&s); }

/* ---- text ---- */
static V letters_only(V v) {                      /* re.sub("[^a-z0-9]", "", v) */
    Text t = TXT(v); char s[t.len + 1]; uint32_t n = 0;
    for (uint32_t i = 0; i < t.len; i++) if ((t.s[i] >= 'a' && t.s[i] <= 'z') || (t.s[i] >= '0' && t.s[i] <= '9')) s[n++] = t.s[i];
    return text(s, n);
}
static V lowered(V v) {
    Text t = TXT(v); char s[t.len + 1];
    for (uint32_t i = 0; i < t.len; i++) s[i] = t.s[i] >= 'A' && t.s[i] <= 'Z' ? t.s[i] + 32 : t.s[i];
    return text(s, t.len);
}
static V titled(V v) {                            /* letters after a letter small, the others capital */
    Text t = TXT(v); char s[t.len + 1]; int in = 0;
    for (uint32_t i = 0; i < t.len; i++) {
        char c = t.s[i]; int up = c >= 'A' && c <= 'Z', low = c >= 'a' && c <= 'z';
        s[i] = in ? (up ? c + 32 : c) : (low ? c - 32 : c);
        in = up || low;
    }
    return text(s, t.len);
}
static V split_at(V v, V by) {
    Text t = TXT(v), b = TXT(by); List *l = list_new(4); uint32_t from = 0;
    for (uint32_t i = 0; i + b.len <= t.len;) {
        if (!memcmp(t.s + i, b.s, b.len)) { V x = text(t.s + from, i - from); t = TXT(v); b = TXT(by); list_push(l, x); i += b.len; from = i; }
        else i++;
    }
    list_push(l, text(TXT(v).s + from, TXT(v).len - from));
    return MK_O(l);
}

/* ---- numbers ---- */
static I rng_between(Rng *r, I lo, I hi) { return lo + rng_below(r, hi - lo + 1); }
static V floats_of(V c) {                         /* np.array(c, np.float32) */
    uint32_t n = length(c), i = 0;
    Floats *f = get_mem(sizeof(Floats) + n * sizeof(float));
    f->h = HEAD(K_FLOATS, 0, n);
    Iter t = iter(c); V x;
    while (next(&t, &x)) f->x[i++] = (float)num(x);
    return MK_O(f);
}

/* ---- functions Python answers, once for each question ---- */
static V ask_python(int k, int n, V *a);
