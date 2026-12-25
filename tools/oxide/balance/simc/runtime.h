/* The values and containers the translated simulator runs on.
 *
 * translate.py turns the scorer's Python into C function by function, and
 * this file is what that C stands on: Python's numbers, text, tuples, lists,
 * dicts and sets, with the same rules where the simulator relies on them
 * (dicts keep their order, 1 == 1.0 == True, // rounds down, max keeps the
 * first of equals, random.Random gives the same rolls).
 *
 * A value (V) is one 64-bit word. A float is stored as itself; everything
 * else sits in the space no real float uses, with its kind in the top 16 bits:
 * a whole number (48 bits), None/True/False, a piece of text (its place in
 * the text table, so equal text is the same word), or a pointer.
 *
 * Memory is never freed piece by piece. It comes from regions that are
 * emptied whole: scratch work after each look, a fight's own after the fight,
 * the graph's when the graph is dropped. Storing a short-lived value in a
 * long-lived container copies it there first (keep). */
#include <math.h>
#include <setjmp.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>

typedef uint64_t V;
typedef int64_t I;
typedef double F;
#define INL static inline __attribute__((always_inline))
#define COLD __attribute__((noinline, cold))
#define LIKELY(x) __builtin_expect(!!(x), 1)
#define UNLIKELY(x) __builtin_expect(!!(x), 0)

enum { T_INT = 0xFFF9, T_SPEC, T_STR, T_TUP, T_OBJ };
#define TAG(v) ((unsigned)((v) >> 48))
#define MK(t, x) (((V)(t) << 48) | ((V)(x) & 0xFFFFFFFFFFFFULL))
#define NONE MK(T_SPEC, 0)
#define FALSE_ MK(T_SPEC, 2)
#define TRUE_ MK(T_SPEC, 3)
#define UNSET MK(T_SPEC, 4)
#define STR(id) MK(T_STR, id)
#define PTR(v) ((void *)(uintptr_t)((v) & 0xFFFFFFFFFFFFULL))
#define IS_F(v) ((v) < MK(T_INT, 0))
#define IS_I(v) (TAG(v) == T_INT)
#define IS_S(v) (TAG(v) == T_STR)
#define IS_T(v) (TAG(v) == T_TUP)
#define IS_O(v) (TAG(v) == T_OBJ)
#define IS_B(v) (((v) | 1) == TRUE_)

INL V mk_i(I i) { return MK(T_INT, i); }
INL I as_i(V v) { return (I)(v << 16) >> 16; }
INL V mk_f(F f) { V v; memcpy(&v, &f, 8); return v; }
INL F as_f(V v) { F f; memcpy(&f, &v, 8); return f; }
INL V mk_b(int b) { return b ? TRUE_ : FALSE_; }

/* ---- errors: the Python side reads the message and raises ---- */
static jmp_buf on_error;
static char error_text[4096];
static const char *volatile where_ = "";
static COLD __attribute__((noreturn)) void die(const char *what, const char *more) {
    snprintf(error_text, sizeof error_text, "%s: %s (in %s)", what, more ? more : "", where_);
    longjmp(on_error, 1);
}

/* ---- regions ---- */
enum { R_FOREVER, R_CACHE, R_SEARCH, R_GRAPH, R_FIGHT, R_SCRATCH, REGIONS };
#define CHUNK (1u << 20)
typedef struct Chunk { struct Chunk *next; uint32_t region, big; size_t size; } Chunk;
typedef struct { char *cur, *end; Chunk *first, *at; Chunk *big; size_t bytes; } Region;
static Region regions[REGIONS];
static Region *here = &regions[R_FOREVER];
static Chunk *spare;

static Chunk *chunk_new(size_t size, uint32_t region) {
    Chunk *c;
    if (size == CHUNK && spare) { c = spare; spare = c->next; }
    else if (posix_memalign((void **)&c, CHUNK, size)) die("out of memory", "");
    c->next = NULL; c->region = region; c->size = size; c->big = size != CHUNK;
    return c;
}
static COLD void *region_more(Region *r, size_t n) {
    uint32_t id = (uint32_t)(r - regions);
    if (n > CHUNK / 4) {
        Chunk *c = chunk_new((n + 64 + CHUNK - 1) & ~(size_t)(CHUNK - 1), id);
        c->big = 1; c->next = r->big; r->big = c; r->bytes += c->size;
        return (char *)c + 64;
    }
    Chunk *c = r->at && r->at->next ? r->at->next : NULL;
    if (!c) {
        c = chunk_new(CHUNK, id);
        if (r->at) r->at->next = c; else r->first = c;
        r->bytes += CHUNK;
    }
    r->at = c;
    r->cur = (char *)c + 64; r->end = (char *)c + CHUNK;
    void *p = r->cur; r->cur += n;
    return p;
}
INL void *get_in(Region *r, size_t n) {
    n = (n + 7) & ~(size_t)7;
    if (LIKELY(r->cur && (size_t)(r->end - r->cur) >= n)) { void *p = r->cur; r->cur += n; return p; }
    return region_more(r, n);
}
INL void *get_mem(size_t n) { return get_in(here, n); }
/* Empty a region, giving back all but its first few chunks. */
static void region_clear(Region *r, int chunks_kept) {
    for (Chunk *c = r->big, *n; c; c = n) { n = c->next; r->bytes -= c->size; free(c); }
    r->big = NULL;
    Chunk *c = r->first;
    for (int i = 1; c && i < chunks_kept; i++) c = c->next;
    if (c) {
        for (Chunk *d = c->next, *n; d; d = n) { n = d->next; r->bytes -= d->size; d->next = spare; spare = d; }
        c->next = NULL;
    }
    r->at = r->first;
    if (r->first) { r->cur = (char *)r->first + 64; r->end = (char *)r->first + CHUNK; }
}
/* The region of something allocated whole (never of a pointer inside a big block). */
#define REGION_OF(p) (((Chunk *)((uintptr_t)(p) & ~(uintptr_t)(CHUNK - 1)))->region)

/* ---- heap things ---- */
enum { K_TUPLE, K_LIST, K_DICT, K_SET, K_OBJ, K_FUN, K_RNG, K_FLOATS, K_CLASS };
/* `known`: Python handed this over and keeps its own object for it. */
typedef struct { uint8_t kind, known; uint16_t cls; uint32_t n; } H;
#define HEAD(k, c, m) ((H){.kind = (uint8_t)(k), .cls = (uint16_t)(c), .n = (uint32_t)(m)})
typedef struct { H h; uint64_t hash; V e[]; } Tuple;
typedef struct { H h; V *e; uint32_t cap; uint32_t pad; } List;
typedef struct { V k, v; } Pair;
/* n counts the slots used, gaps included; `live` the entries. A set is a
 * dict whose values are never read. `index` is there past 8 entries. */
typedef struct { H h; uint32_t live, cap; Pair *e; uint32_t *index; uint32_t mask; uint32_t factory; } Dict;
typedef struct { H h; V f[]; } Obj;
typedef V (*Fn)(V *env, int n, V *a);
typedef struct { H h; Fn fn; const char *name; V env[]; } Fun;
typedef struct { H h; uint32_t mt[624]; int at; } Rng;
typedef struct { H h; float x[]; } Floats;

#define KIND(v) (((H *)PTR(v))->kind)
#define CLS(v) (((H *)PTR(v))->cls)
#define IS_K(v, k) (IS_O(v) && KIND(v) == (k))
#define TUP(v) ((Tuple *)PTR(v))
#define LST(v) ((List *)PTR(v))
#define DCT(v) ((Dict *)PTR(v))
#define OBJ(v) ((Obj *)PTR(v))
#define FUN(v) ((Fun *)PTR(v))
#define RNG(v) ((Rng *)PTR(v))
#define FLT(v) ((Floats *)PTR(v))
#define MK_T(p) MK(T_TUP, (uintptr_t)(p))
#define MK_O(p) MK(T_OBJ, (uintptr_t)(p))

/* ---- text ---- */
typedef struct { const char *s; uint32_t len; uint32_t hash; } Text;
static Text *texts;
static uint32_t n_texts, cap_texts, *text_index, text_mask;

static uint32_t text_hash(const char *s, uint32_t n) {
    uint32_t h = 2166136261u;
    for (uint32_t i = 0; i < n; i++) h = (h ^ (unsigned char)s[i]) * 16777619u;
    return h ^ (h >> 15);
}
static void text_reindex(void) {
    text_mask = text_mask ? text_mask * 2 + 1 : 65535;
    free(text_index);
    text_index = calloc((size_t)text_mask + 1, 4);
    for (uint32_t i = 0; i < n_texts; i++) {
        uint32_t j = texts[i].hash & text_mask;
        while (text_index[j]) j = (j + 1) & text_mask;
        text_index[j] = i + 1;
    }
}
static V text(const char *s, uint32_t n) {
    uint32_t h = text_hash(s, n), j = h & text_mask, i;
    for (; (i = text_index[j]); j = (j + 1) & text_mask)
        if (texts[i - 1].hash == h && texts[i - 1].len == n && !memcmp(texts[i - 1].s, s, n)) return STR(i - 1);
    if (n_texts == cap_texts) { cap_texts = cap_texts ? cap_texts * 2 : 65536; texts = realloc(texts, cap_texts * sizeof *texts); }
    char *c = malloc(n + 1); memcpy(c, s, n); c[n] = 0;
    texts[n_texts] = (Text){c, n, h};
    text_index[j] = ++n_texts;
    if (n_texts * 2 > text_mask) text_reindex();
    return STR(n_texts - 1);
}
#define TXT(v) (texts[(uint32_t)(v)])
static V cstr(const char *s) { return text(s, (uint32_t)strlen(s)); }

/* ---- making things ---- */
INL Tuple *tup_new(uint32_t n) {
    Tuple *t = get_mem(sizeof(Tuple) + n * sizeof(V));
    t->h = HEAD(K_TUPLE, 0, n); t->hash = 0;
    return t;
}
static Tuple *empty_tuple;
INL List *list_new(uint32_t cap) {
    List *l = get_mem(sizeof(List));
    l->h = HEAD(K_LIST, 0, 0); l->cap = cap;
    l->e = cap ? get_mem(cap * sizeof(V)) : NULL;
    return l;
}
static Dict *dict_new_in(Region *r, uint32_t cap, int kind) {
    Dict *d = get_in(r, sizeof(Dict));
    d->h = HEAD(kind, 0, 0); d->live = 0; d->cap = cap; d->index = NULL; d->mask = 0; d->factory = 0;
    d->e = cap ? get_in(r, cap * sizeof(Pair)) : NULL;
    return d;
}
INL Dict *dict_new(uint32_t cap) { return dict_new_in(here, cap, K_DICT); }
INL Dict *set_new(uint32_t cap) { return dict_new_in(here, cap, K_SET); }

static V keep_in(V v, uint32_t region);
/* A value about to be stored in something of this region: itself, or a copy
 * where it would not live as long. */
INL V barrier(void *holder, V v) {
    if (LIKELY(TAG(v) < T_TUP)) return v;
    uint32_t mine = REGION_OF(holder);
    if (LIKELY(REGION_OF(PTR(v)) <= mine)) return v;
    return keep_in(v, mine);
}
static COLD void list_grow(List *l) {
    uint32_t cap = l->cap ? l->cap * 2 : 8;
    V *e = get_in(&regions[REGION_OF(l)], cap * sizeof(V));
    if (l->h.n) memcpy(e, l->e, l->h.n * sizeof(V));
    l->e = e; l->cap = cap;
}
INL void list_push(List *l, V v) {
    if (UNLIKELY(l->h.n == l->cap)) list_grow(l);
    l->e[l->h.n++] = barrier(l, v);
}

/* ---- equality, hashing, order ---- */
static int eq_slow(V a, V b);
INL int eq(V a, V b) {
    if (a == b) return 1;                       /* no NaN is ever compared */
    unsigned s = TAG(a), t = TAG(b);
    if (s == t && (s == T_INT || s == T_STR || s == T_SPEC)) return 0;
    if (s == T_STR || t == T_STR) return 0;
    if (a == NONE || b == NONE) return 0;
    return eq_slow(a, b);
}
INL int eq_i(V a, I b) { return a == mk_i(b) || (UNLIKELY(!IS_I(a)) && eq(a, mk_i(b))); }
INL int is_num(V v) { return IS_F(v) || IS_I(v) || IS_B(v); }
INL F num(V v) {
    if (IS_F(v)) return as_f(v);
    if (LIKELY(IS_I(v))) return (F)as_i(v);
    if (IS_B(v)) return v == TRUE_;
    die("a number was expected", IS_S(v) ? TXT(v).s : v == NONE ? "None" : v == UNSET ? "unset" : "a container");
}
INL I whole(V v) {
    if (LIKELY(IS_I(v))) return as_i(v);
    if (IS_B(v)) return v == TRUE_;
    die("a whole number was expected", IS_S(v) ? TXT(v).s : v == NONE ? "None" : IS_F(v) ? "a float" : "something else");
}
static uint64_t mix(uint64_t h) { h ^= h >> 32; h *= 0xd6e8feb86659fd93ULL; h ^= h >> 32; h *= 0xd6e8feb86659fd93ULL; return h ^ (h >> 32); }
static uint64_t hash_heap(V v);
INL uint64_t hash_v(V v) {
    if (LIKELY(TAG(v) == T_STR || TAG(v) == T_INT)) return (v ^ (v >> 29)) * 0x9E3779B97F4A7C15ULL;
    if (IS_B(v)) { V w = mk_i(v == TRUE_); return (w ^ (w >> 29)) * 0x9E3779B97F4A7C15ULL; }
    if (IS_F(v)) {
        F f = as_f(v);
        if (f == floor(f) && fabs(f) < 1e14) { V w = mk_i((I)f); return (w ^ (w >> 29)) * 0x9E3779B97F4A7C15ULL; }
        return mix(v);
    }
    if (TAG(v) == T_SPEC) return 0x51ed270b ^ (v * 31);
    return hash_heap(v);
}
static uint64_t hash_heap(V v) {
    if (IS_T(v)) {
        Tuple *t = TUP(v);
        if (t->hash) return t->hash;
        uint64_t h = 0x345678 + t->h.n;
        for (uint32_t i = 0; i < t->h.n; i++) h = (h ^ hash_v(t->e[i])) * 0xff51afd7ed558ccdULL, h ^= h >> 31;
        if (!h) h = 1;
        return t->hash = h;
    }
    if (KIND(v) == K_SET) {
        uint64_t h = 1927868237ULL; Dict *d = DCT(v);
        for (uint32_t i = 0; i < d->h.n; i++) if (d->e[i].k != UNSET) h ^= mix(hash_v(d->e[i].k));
        return h | 1;
    }
    if (KIND(v) == K_LIST || KIND(v) == K_DICT) die("this cannot be hashed", "a list or a dict");
    return mix((uintptr_t)PTR(v));
}

INL int dict_find(const Dict *d, V k, uint64_t *hash_out) {
    if (!d->index) {
        if (LIKELY(IS_S(k) || IS_I(k))) {
            for (uint32_t i = 0; i < d->h.n; i++) if (d->e[i].k == k) return (int)i;
            if (IS_S(k)) return -1;
        }
        for (uint32_t i = 0; i < d->h.n; i++) if (d->e[i].k != UNSET && eq(d->e[i].k, k)) return (int)i;
        return -1;
    }
    uint64_t h = hash_v(k);
    if (hash_out) *hash_out = h;
    for (uint32_t j = (uint32_t)(h ^ (h >> 32)) & d->mask, i; (i = d->index[j]); j = (j + 1) & d->mask)
        if (d->e[i - 1].k == k || (d->e[i - 1].k != UNSET && eq(d->e[i - 1].k, k))) return (int)i - 1;
    return -1;
}
static COLD void dict_reindex(Dict *d) {
    uint32_t size = 16;
    while (size < d->cap * 2) size *= 2;
    d->index = get_in(&regions[REGION_OF(d)], size * 4);
    memset(d->index, 0, size * 4);
    d->mask = size - 1;
    for (uint32_t i = 0; i < d->h.n; i++) {
        if (d->e[i].k == UNSET) continue;
        uint64_t h = hash_v(d->e[i].k);
        uint32_t j = (uint32_t)(h ^ (h >> 32)) & d->mask;
        while (d->index[j]) j = (j + 1) & d->mask;
        d->index[j] = i + 1;
    }
}
static COLD void dict_grow(Dict *d) {
    uint32_t cap = d->cap ? (d->live * 2 > d->cap ? d->cap * 2 : d->cap) : 8, n = 0;
    Pair *e = get_in(&regions[REGION_OF(d)], cap * sizeof(Pair));
    for (uint32_t i = 0; i < d->h.n; i++) if (d->e[i].k != UNSET) e[n++] = d->e[i];
    d->e = e; d->cap = cap; d->h.n = n; d->index = NULL;
    if (cap > 8) dict_reindex(d);
}
/* Whether the key was new. */
static int dict_put(Dict *d, V k, V v) {
    int i = dict_find(d, k, NULL);
    if (i >= 0) { d->e[i].v = barrier(d, v); return 0; }
    if (d->h.n == d->cap) dict_grow(d);
    k = barrier(d, k); v = barrier(d, v);
    d->e[d->h.n] = (Pair){k, v};
    d->h.n++; d->live++;
    if (d->index) {
        uint64_t h = hash_v(k);
        uint32_t j = (uint32_t)(h ^ (h >> 32)) & d->mask;
        while (d->index[j]) j = (j + 1) & d->mask;
        d->index[j] = d->h.n;
    }
    return 1;
}
static void dict_drop(Dict *d, int i) {
    d->live--;
    if (!d->index) {                              /* close the gap, order kept */
        memmove(d->e + i, d->e + i + 1, (d->h.n - i - 1) * sizeof(Pair));
        d->h.n--;
        return;
    }
    d->e[i].k = UNSET;                            /* the index still leads here, to a gap */
}
static void dict_clear(Dict *d) { d->h.n = d->live = 0; d->index = NULL; if (d->cap > 8) { d->cap = 0; d->e = NULL; } }
static Dict *dict_copy(const Dict *s, int kind) {
    Dict *d = dict_new_in(here, s->live, kind);
    if (s->live == s->h.n) { if (s->live) memcpy(d->e, s->e, s->live * sizeof(Pair)); }
    else for (uint32_t i = 0, n = 0; i < s->h.n; i++) if (s->e[i].k != UNSET) d->e[n++] = s->e[i];
    d->h.n = d->live = s->live;
    if (kind == s->h.kind) d->factory = s->factory;
    if (d->cap > 8) dict_reindex(d);
    return d;
}

static int eq_slow(V a, V b) {
    if (is_num(a) && is_num(b)) return num(a) == num(b);
    if (TAG(a) != TAG(b) || TAG(a) < T_TUP) return 0;
    if (IS_T(a)) {
        Tuple *s = TUP(a), *t = TUP(b);
        if (s->h.n != t->h.n || (s->hash && t->hash && s->hash != t->hash)) return 0;
        for (uint32_t i = 0; i < s->h.n; i++) if (!eq(s->e[i], t->e[i])) return 0;
        return 1;
    }
    if (KIND(a) != KIND(b)) return 0;
    switch (KIND(a)) {
    case K_LIST: {
        List *s = LST(a), *t = LST(b);
        if (s->h.n != t->h.n) return 0;
        for (uint32_t i = 0; i < s->h.n; i++) if (!eq(s->e[i], t->e[i])) return 0;
        return 1;
    }
    case K_DICT: case K_SET: {
        Dict *s = DCT(a), *t = DCT(b);
        if (s->live != t->live) return 0;
        for (uint32_t i = 0; i < s->h.n; i++) {
            if (s->e[i].k == UNSET) continue;
            int j = dict_find(t, s->e[i].k, NULL);
            if (j < 0 || (KIND(a) == K_DICT && !eq(s->e[i].v, t->e[j].v))) return 0;
        }
        return 1;
    }
    }
    return 0;
}
static int cmp(V a, V b) {
    if (is_num(a) && is_num(b)) { F x = num(a), y = num(b); return x < y ? -1 : x > y; }
    if (IS_S(a) && IS_S(b)) {
        if (a == b) return 0;
        Text s = TXT(a), t = TXT(b);
        int c = memcmp(s.s, t.s, s.len < t.len ? s.len : t.len);
        return c ? c : s.len < t.len ? -1 : s.len > t.len;
    }
    if (IS_T(a) && IS_T(b)) {
        Tuple *s = TUP(a), *t = TUP(b);
        for (uint32_t i = 0; i < s->h.n && i < t->h.n; i++) if (!eq(s->e[i], t->e[i])) return cmp(s->e[i], t->e[i]);
        return s->h.n < t->h.n ? -1 : s->h.n > t->h.n;
    }
    die("these cannot be put in order", IS_S(a) ? TXT(a).s : IS_S(b) ? TXT(b).s : a == NONE || b == NONE ? "None" : "containers");
}
static int within(V a, V b) {                     /* one set in another */
    Dict *s = DCT(a);
    for (uint32_t i = 0; i < s->h.n; i++) if (s->e[i].k != UNSET && dict_find(DCT(b), s->e[i].k, NULL) < 0) return 0;
    return 1;
}
static int less(V a, V b, int equal_too) {
    if (IS_K(a, K_SET) && IS_K(b, K_SET)) return within(a, b) && (equal_too || DCT(a)->live < DCT(b)->live);
    int c = cmp(a, b);
    return c < 0 || (equal_too && c == 0);
}
INL int lt(V a, V b) { return LIKELY(IS_I(a) && IS_I(b)) ? as_i(a) < as_i(b) : less(a, b, 0); }
INL int le(V a, V b) { return LIKELY(IS_I(a) && IS_I(b)) ? as_i(a) <= as_i(b) : less(a, b, 1); }

/* ---- truth, arithmetic ---- */
static int truthy_slow(V v) {
    if (IS_F(v)) return as_f(v) != 0;
    if (IS_S(v)) return TXT(v).len != 0;
    if (IS_T(v)) return TUP(v)->h.n != 0;
    if (v == UNSET) die("a value was never set", "");
    switch (KIND(v)) { case K_LIST: return LST(v)->h.n != 0; case K_DICT: case K_SET: return DCT(v)->live != 0; }
    return 1;
}
INL int truthy(V v) {
    if (TAG(v) == T_SPEC && v != UNSET) return v == TRUE_;
    if (IS_I(v)) return v != mk_i(0);
    return truthy_slow(v);
}
static V cat(V a, V b);
INL int floaty(V a, V b) { return IS_F(a) || IS_F(b); }
#define ARITH(name, iop, fop) INL V name(V a, V b) { \
    if (LIKELY(IS_I(a) && IS_I(b))) { I x = as_i(a), y = as_i(b); (void)x; (void)y; return iop; } \
    return name##_slow(a, b); }
static COLD V add_slow(V a, V b) {
    if (is_num(a) && is_num(b)) return floaty(a, b) ? mk_f(num(a) + num(b)) : mk_i(whole(a) + whole(b));
    return cat(a, b);
}
static V set_minus(V a, V b);
static COLD V sub_slow(V a, V b) {
    if (IS_O(a)) return set_minus(a, b);
    return floaty(a, b) ? mk_f(num(a) - num(b)) : mk_i(whole(a) - whole(b));
}
static V repeat(V a, I n);
static COLD V mul_slow(V a, V b) {
    if (IS_T(a) || IS_O(a)) return repeat(a, whole(b));
    return floaty(a, b) ? mk_f(num(a) * num(b)) : mk_i(whole(a) * whole(b));
}
ARITH(add, mk_i(x + y), )
ARITH(sub, mk_i(x - y), )
ARITH(mul, mk_i(x * y), )
INL I fdiv_i(I a, I b) { if (!b) die("division by zero", ""); I q = a / b; return q - ((a % b != 0) && ((a < 0) != (b < 0))); }
INL I fmod_i(I a, I b) { if (!b) die("division by zero", ""); I r = a % b; return r && ((r < 0) != (b < 0)) ? r + b : r; }
static V floordiv(V a, V b) {
    if (floaty(a, b)) { F y = num(b); if (y == 0) die("division by zero", ""); return mk_f(floor(num(a) / y)); }
    return mk_i(fdiv_i(whole(a), whole(b)));
}
static V modulo(V a, V b) {
    if (floaty(a, b)) { F x = num(a), y = num(b), r = fmod(x, y); return mk_f(r && ((r < 0) != (y < 0)) ? r + y : r); }
    return mk_i(fmod_i(whole(a), whole(b)));
}
INL F divide(F a, F b) { if (UNLIKELY(b == 0)) die("division by zero", ""); return a / b; }
static V power(V a, V b) {
    if (!floaty(a, b) && whole(b) >= 0) { I r = 1, x = whole(a); for (I n = whole(b); n > 0; n--) r *= x; return mk_i(r); }
    return mk_f(pow(num(a), num(b)));
}
static V neg(V a) { return IS_F(a) ? mk_f(-as_f(a)) : mk_i(-whole(a)); }
static V set_and(V a, V b), set_or(V a, V b);
static V bit_and(V a, V b) { return IS_O(a) ? set_and(a, b) : IS_B(a) && IS_B(b) ? mk_b(a == TRUE_ && b == TRUE_) : mk_i(whole(a) & whole(b)); }
static V bit_or(V a, V b) { return IS_O(a) ? set_or(a, b) : IS_B(a) && IS_B(b) ? mk_b(a == TRUE_ || b == TRUE_) : mk_i(whole(a) | whole(b)); }
/* int(x) and round(x, n), as Python does them. */
INL I to_int(V v) { return LIKELY(IS_I(v)) ? as_i(v) : IS_F(v) ? (I)as_f(v) : whole(v); }
static I round_i(F f) { return (I)nearbyint(f); }
static F round_to(F f, I n) {                    /* right for the short decimals the simulator rounds */
    char s[64]; snprintf(s, sizeof s, "%.*f", (int)n, f); return strtod(s, NULL);
}
static V absolute(V v) { return IS_F(v) ? mk_f(fabs(as_f(v))) : mk_i(llabs(whole(v))); }

/* ---- reading and writing containers ---- */
static uint32_t length(V v) {
    if (IS_T(v)) return TUP(v)->h.n;
    if (IS_S(v)) return TXT(v).len;
    if (IS_O(v)) switch (KIND(v)) {
        case K_LIST: case K_FLOATS: return LST(v)->h.n;
        case K_DICT: case K_SET: return DCT(v)->live;
    }
    die("this has no length", v == NONE ? "None" : "");
}
static COLD V key_error(V k) {
    char s[256];
    if (IS_S(k)) die("no such key", TXT(k).s);
    if (IS_I(k)) { snprintf(s, sizeof s, "%lld", (long long)as_i(k)); die("no such key", s); }
    if (IS_T(k)) {
        size_t n = 0; s[0] = 0;
        for (uint32_t i = 0; i < TUP(k)->h.n && n < 200; i++) {
            V e = TUP(k)->e[i];
            n += snprintf(s + n, sizeof s - n, "%s, ", IS_S(e) ? TXT(e).s : e == NONE ? "None" : "?");
        }
        die("no such key", s);
    }
    die("no such key", "");
}
static V make_default(Dict *d) {
    switch (d->factory) {
    case 1: return mk_i(0);
    case 2: return mk_f(0);
    case 3: return MK_O(list_new(0));
    case 4: return MK_O(set_new(0));
    }
    die("an unknown default", "");
}
INL V at_i(V v, I i) {
    if (LIKELY(IS_T(v))) {
        Tuple *t = TUP(v); if (i < 0) i += t->h.n;
        if (UNLIKELY((uint64_t)i >= t->h.n)) die("past the end of a tuple", "");
        return t->e[i];
    }
    if (IS_O(v) && KIND(v) == K_LIST) {
        List *l = LST(v); if (i < 0) i += l->h.n;
        if (UNLIKELY((uint64_t)i >= l->h.n)) die("past the end of a list", "");
        return l->e[i];
    }
    if (IS_O(v) && KIND(v) == K_DICT) {
        int j = dict_find(DCT(v), mk_i(i), NULL);
        if (j >= 0) return DCT(v)->e[j].v;
        if (DCT(v)->factory) { V x = make_default(DCT(v)); dict_put(DCT(v), mk_i(i), x); return x; }
        return key_error(mk_i(i));
    }
    if (IS_S(v)) { Text t = TXT(v); if (i < 0) i += t.len; if ((uint64_t)i >= t.len) die("past the end of text", t.s); return text(t.s + i, 1); }
    die("this cannot be indexed", v == NONE ? "None" : v == UNSET ? "unset" : "");
}
static V at(V v, V k) {
    if (IS_O(v) && KIND(v) == K_DICT) {
        int j = dict_find(DCT(v), k, NULL);
        if (LIKELY(j >= 0)) return DCT(v)->e[j].v;
        if (DCT(v)->factory) { V x = make_default(DCT(v)); dict_put(DCT(v), k, x); return DCT(v)->e[dict_find(DCT(v), k, NULL)].v; }
        return key_error(k);
    }
    if (IS_I(k) || IS_B(k)) return at_i(v, whole(k));
    die("this cannot be indexed", IS_S(k) ? TXT(k).s : "");
}
static void put_at(V v, V k, V x) {
    if (IS_K(v, K_DICT)) { dict_put(DCT(v), k, x); return; }
    if (IS_K(v, K_LIST)) {
        I i = whole(k); List *l = LST(v); if (i < 0) i += l->h.n;
        if ((uint64_t)i >= l->h.n) die("past the end of a list", "");
        l->e[i] = barrier(l, x); return;
    }
    die("this cannot be written to", "");
}
static V get_or(V d, V k, V other) {
    if (!IS_K(d, K_DICT)) die("get on something that is no dict", IS_S(k) ? TXT(k).s : "");
    int j = dict_find(DCT(d), k, NULL);
    return j >= 0 ? DCT(d)->e[j].v : other;
}
static int contains(V c, V x) {
    if (IS_T(c)) { Tuple *t = TUP(c); for (uint32_t i = 0; i < t->h.n; i++) if (eq(t->e[i], x)) return 1; return 0; }
    if (IS_S(c)) { if (!IS_S(x)) die("text was expected", ""); return strstr(TXT(c).s, TXT(x).s) != NULL; }
    if (IS_O(c)) switch (KIND(c)) {
        case K_DICT: case K_SET: return dict_find(DCT(c), x, NULL) >= 0;
        case K_LIST: { List *l = LST(c); for (uint32_t i = 0; i < l->h.n; i++) if (eq(l->e[i], x)) return 1; return 0; }
    }
    die("nothing can be in this", c == NONE ? "None" : c == UNSET ? "unset" : "");
}

/* ---- going through things ---- */
typedef struct { V c; uint32_t i; int kind; } Iter;
enum { IT_TUPLE, IT_LIST, IT_DICT, IT_TEXT };
INL Iter iter(V c) {
    if (IS_T(c)) return (Iter){c, 0, IT_TUPLE};
    if (IS_O(c)) switch (KIND(c)) {
        case K_LIST: return (Iter){c, 0, IT_LIST};
        case K_DICT: case K_SET: return (Iter){c, 0, IT_DICT};
    }
    if (IS_S(c)) return (Iter){c, 0, IT_TEXT};
    die("this cannot be gone through", c == NONE ? "None" : c == UNSET ? "unset" : "");
}
INL int next(Iter *t, V *x) {
    switch (t->kind) {
    case IT_TUPLE: if (t->i >= TUP(t->c)->h.n) return 0; *x = TUP(t->c)->e[t->i++]; return 1;
    case IT_LIST: if (t->i >= LST(t->c)->h.n) return 0; *x = LST(t->c)->e[t->i++]; return 1;
    case IT_DICT: {
        Dict *d = DCT(t->c);
        while (t->i < d->h.n && d->e[t->i].k == UNSET) t->i++;
        if (t->i >= d->h.n) return 0;
        *x = d->e[t->i++].k; return 1;
    }
    default: if (t->i >= TXT(t->c).len) return 0; *x = text(TXT(t->c).s + t->i++, 1); return 1;
    }
}
INL int next_pair(Iter *t, V *k, V *v) {
    Dict *d = DCT(t->c);
    while (t->i < d->h.n && d->e[t->i].k == UNSET) t->i++;
    if (t->i >= d->h.n) return 0;
    *k = d->e[t->i].k; *v = d->e[t->i++].v; return 1;
}
INL Iter iter_dict(V c) { if (!IS_K(c, K_DICT)) die("a dict was expected", c == NONE ? "None" : ""); return (Iter){c, 0, IT_DICT}; }

/* ---- building ---- */
static V list_of(V c) {
    uint32_t n = IS_S(c) ? TXT(c).len : length(c), i = 0;
    List *l = list_new(n);
    if (IS_T(c)) memcpy(l->e, TUP(c)->e, n * sizeof(V));
    else { Iter t = iter(c); V x; while (next(&t, &x)) l->e[i++] = x; }
    l->h.n = n;
    return MK_O(l);
}
static V tuple_of(V c) {
    if (IS_T(c)) return c;
    uint32_t n = length(c), i = 0;
    Tuple *t = tup_new(n);
    Iter it = iter(c); V x;
    while (next(&it, &x)) t->e[i++] = x;
    return MK_T(t);
}
static V set_of(V c) {
    if (IS_K(c, K_SET)) return MK_O(dict_copy(DCT(c), K_SET));
    Dict *d = set_new(8); Iter it = iter(c); V x;
    while (next(&it, &x)) dict_put(d, x, NONE);
    return MK_O(d);
}
static V dict_of(V c) {
    if (IS_K(c, K_DICT)) return MK_O(dict_copy(DCT(c), K_DICT));
    Dict *d = dict_new(8); Iter it = iter(c); V x;
    while (next(&it, &x)) dict_put(d, at_i(x, 0), at_i(x, 1));
    return MK_O(d);
}
static V tup2(V a, V b) { Tuple *t = tup_new(2); t->e[0] = a; t->e[1] = b; return MK_T(t); }
static V values_of(V c) {
    Dict *d = DCT(c); List *l = list_new(d->live);
    Iter it = iter_dict(c); V k, v; while (next_pair(&it, &k, &v)) l->e[l->h.n++] = v;
    return MK_O(l);
}
static V items_of(V c) {
    Dict *d = DCT(c); List *l = list_new(d->live);
    Iter it = iter_dict(c); V k, v; while (next_pair(&it, &k, &v)) l->e[l->h.n++] = tup2(k, v);
    return MK_O(l);
}
static V cat(V a, V b) {
    if (IS_T(a) && IS_T(b)) {
        uint32_t n = TUP(a)->h.n, m = TUP(b)->h.n; Tuple *t = tup_new(n + m);
        memcpy(t->e, TUP(a)->e, n * sizeof(V)); memcpy(t->e + n, TUP(b)->e, m * sizeof(V));
        return MK_T(t);
    }
    if (IS_K(a, K_LIST) && IS_K(b, K_LIST)) {
        uint32_t n = LST(a)->h.n, m = LST(b)->h.n; List *l = list_new(n + m);
        if (n) memcpy(l->e, LST(a)->e, n * sizeof(V));
        if (m) memcpy(l->e + n, LST(b)->e, m * sizeof(V));
        l->h.n = n + m;
        return MK_O(l);
    }
    if (IS_S(a) && IS_S(b)) {
        uint32_t n = TXT(a).len, m = TXT(b).len; char s[n + m + 1];
        memcpy(s, TXT(a).s, n); memcpy(s + n, TXT(b).s, m);
        return text(s, n + m);
    }
    die("these cannot be added", IS_S(a) ? TXT(a).s : IS_S(b) ? TXT(b).s : a == NONE || b == NONE ? "None" : a == UNSET || b == UNSET ? "unset" : "");
}
/* a += b, which changes a list in place. */
static V add_to(V a, V b) {
    if (!IS_K(a, K_LIST)) return add(a, b);
    Iter t = iter(b); V x; uint32_t n = length(b);
    while (n-- && next(&t, &x)) list_push(LST(a), x);
    return a;
}
static V repeat(V a, I n) {
    uint32_t m = length(a); if (n < 0) n = 0;
    if (IS_T(a)) { Tuple *t = tup_new(m * n); for (I i = 0; i < n; i++) memcpy(t->e + i * m, TUP(a)->e, m * sizeof(V)); return MK_T(t); }
    if (!IS_K(a, K_LIST)) die("this cannot be repeated", "");
    List *l = list_new(m * n); for (I i = 0; i < n; i++) memcpy(l->e + i * m, LST(a)->e, m * sizeof(V));
    l->h.n = m * n; return MK_O(l);
}
#define NO_END INT64_MAX
static V slice(V v, I lo, I hi, I step) {
    I n = length(v);
    if (step == -1 && lo == NO_END && hi == NO_END) { lo = 0; hi = n; }
    else if (step != 1) die("this slice is not translated", "");
    if (lo == NO_END) lo = 0;
    if (hi == NO_END) hi = n;
    if (lo < 0) lo += n;
    if (hi < 0) hi += n;
    if (lo < 0) lo = 0;
    if (lo > n) lo = n;
    if (hi > n) hi = n;
    if (hi < lo) hi = lo;
    uint32_t m = (uint32_t)(hi - lo);
    if (IS_S(v)) return text(TXT(v).s + lo, m);
    V *from = IS_T(v) ? TUP(v)->e : LST(v)->e, *to, out;
    if (IS_T(v)) { Tuple *t = tup_new(m); to = t->e; out = MK_T(t); }
    else { List *l = list_new(m); l->h.n = m; to = l->e; out = MK_O(l); }
    if (step == 1) { if (m) memcpy(to, from + lo, m * sizeof(V)); }
    else for (uint32_t i = 0; i < m; i++) to[i] = from[hi - 1 - i];
    return out;
}
static V set_minus(V a, V b) {
    Dict *d = set_new(8); Iter t = iter(a); V x;
    while (next(&t, &x)) if (!contains(b, x)) dict_put(d, x, NONE);
    return MK_O(d);
}
static V set_and(V a, V b) {
    Dict *d = set_new(8); Iter t = iter(a); V x;
    while (next(&t, &x)) if (contains(b, x)) dict_put(d, x, NONE);
    return MK_O(d);
}
static V set_or(V a, V b) {
    V s = IS_K(a, K_DICT) ? dict_of(a) : set_of(a);
    if (IS_K(b, K_DICT) && IS_K(a, K_DICT)) { Iter t = iter_dict(b); V k, v; while (next_pair(&t, &k, &v)) dict_put(DCT(s), k, v); return s; }
    Iter t = iter(b); V x;
    while (next(&t, &x)) dict_put(DCT(s), x, NONE);
    return s;
}
/* Sorting keeps equals in their order, as Python's does. `keys` may be the
 * values themselves. */
static void sort_by(V *v, V *keys, uint32_t n, int down) {
    V *tv = n > 1 ? get_mem(n * sizeof(V)) : NULL, *tk = n > 1 ? get_mem(n * sizeof(V)) : NULL;
    int same = v == keys;
    if (n <= 24) {
        for (uint32_t i = 1; i < n; i++) {
            V x = v[i], k = keys[i]; uint32_t j = i;
            while (j > 0 && (down ? lt(keys[j - 1], k) : lt(k, keys[j - 1]))) { v[j] = v[j - 1]; if (!same) keys[j] = keys[j - 1]; j--; }
            v[j] = x; keys[j] = k;
        }
        return;
    }
    uint32_t m = n / 2;
    sort_by(v, keys, m, down); sort_by(v + m, keys + m, n - m, down);
    uint32_t i = 0, j = m, o = 0;
    while (i < m || j < n) {
        int right = i >= m || (j < n && (down ? lt(keys[i], keys[j]) : lt(keys[j], keys[i])));
        uint32_t s = right ? j++ : i++;
        tv[o] = v[s]; tk[o++] = keys[s];
    }
    memcpy(v, tv, n * sizeof(V));
    if (!same) memcpy(keys, tk, n * sizeof(V));
}

/* ---- text work ---- */
static int starts(V s, V p) {
    if (IS_T(p)) { for (uint32_t i = 0; i < TUP(p)->h.n; i++) if (starts(s, TUP(p)->e[i])) return 1; return 0; }
    return TXT(s).len >= TXT(p).len && !memcmp(TXT(s).s, TXT(p).s, TXT(p).len);
}
static int ends_with(V s, V p) {
    if (IS_T(p)) { for (uint32_t i = 0; i < TUP(p)->h.n; i++) if (ends_with(s, TUP(p)->e[i])) return 1; return 0; }
    return TXT(s).len >= TXT(p).len && !memcmp(TXT(s).s + TXT(s).len - TXT(p).len, TXT(p).s, TXT(p).len);
}
static V to_text(V v) {
    char s[64];
    if (IS_S(v)) return v;
    if (IS_I(v)) { snprintf(s, sizeof s, "%lld", (long long)as_i(v)); return cstr(s); }
    if (v == NONE) return cstr("None");
    if (IS_B(v)) return cstr(v == TRUE_ ? "True" : "False");
    die("this cannot be written as text", IS_F(v) ? "a float" : "");
}
static V joined(V sep, V parts) {
    V out = cstr(""); Iter t = iter(parts); V x; int first = 1;
    while (next(&t, &x)) { if (!first) out = cat(out, sep); out = cat(out, x); first = 0; }
    return out;
}

/* ---- random.Random ---- */
static void rng_init(Rng *r, uint32_t s) {
    r->mt[0] = s;
    for (int i = 1; i < 624; i++) r->mt[i] = 1812433253u * (r->mt[i - 1] ^ (r->mt[i - 1] >> 30)) + i;
    r->at = 624;
}
static void rng_seed(Rng *r, uint64_t seed) {     /* a whole number's seeding (init_by_array) */
    uint32_t key[2] = {(uint32_t)seed, (uint32_t)(seed >> 32)}; int len = key[1] ? 2 : 1, i = 1, j = 0;
    rng_init(r, 19650218u);
    for (int k = 624; k; k--) {
        r->mt[i] = (r->mt[i] ^ ((r->mt[i - 1] ^ (r->mt[i - 1] >> 30)) * 1664525u)) + key[j] + j;
        if (++i >= 624) { r->mt[0] = r->mt[623]; i = 1; }
        if (++j >= len) j = 0;
    }
    for (int k = 623; k; k--) {
        r->mt[i] = (r->mt[i] ^ ((r->mt[i - 1] ^ (r->mt[i - 1] >> 30)) * 1566083941u)) - i;
        if (++i >= 624) { r->mt[0] = r->mt[623]; i = 1; }
    }
    r->mt[0] = 0x80000000u;
}
static uint32_t rng_u32(Rng *r) {
    if (r->at >= 624) {
        uint32_t *m = r->mt; int k = 0; uint32_t y;
        for (; k < 227; k++) { y = (m[k] & 0x80000000u) | (m[k + 1] & 0x7fffffffu); m[k] = m[k + 397] ^ (y >> 1) ^ (-(y & 1) & 0x9908b0dfu); }
        for (; k < 623; k++) { y = (m[k] & 0x80000000u) | (m[k + 1] & 0x7fffffffu); m[k] = m[k - 227] ^ (y >> 1) ^ (-(y & 1) & 0x9908b0dfu); }
        y = (m[623] & 0x80000000u) | (m[0] & 0x7fffffffu); m[623] = m[396] ^ (y >> 1) ^ (-(y & 1) & 0x9908b0dfu);
        r->at = 0;
    }
    uint32_t y = r->mt[r->at++];
    y ^= y >> 11; y ^= (y << 7) & 0x9d2c5680u; y ^= (y << 15) & 0xefc60000u;
    return y ^ (y >> 18);
}
static F rng_random(Rng *r) { uint32_t a = rng_u32(r) >> 5, b = rng_u32(r) >> 6; return (a * 67108864.0 + b) * (1.0 / 9007199254740992.0); }
static I rng_below(Rng *r, I n) {
    if (n <= 0) die("a draw from nothing", "");
    int k = 64 - __builtin_clzll((uint64_t)n);
    uint64_t x;
    do {
        if (k <= 32) x = rng_u32(r) >> (32 - k);
        else { x = rng_u32(r); x |= (uint64_t)(rng_u32(r) >> (64 - k)) << 32; }
    } while (x >= (uint64_t)n);
    return (I)x;
}
static Rng *the_rng(V v) { if (!IS_K(v, K_RNG)) die("no dice here", v == NONE ? "None" : ""); return RNG(v); }
static V rng_new(V seed) { Rng *r = get_mem(sizeof(Rng)); r->h = HEAD(K_RNG, 0, 0); I s = whole(seed); rng_seed(r, (uint64_t)(s < 0 ? -s : s)); return MK_O(r); }
static V rng_choice(Rng *r, V seq) { return at_i(seq, rng_below(r, length(seq))); }
/* sample(seq, k), from few enough that Python draws from a list of them all. */
static V rng_sample(Rng *r, V seq, I k) {
    List *pool = LST(list_of(seq)), *out = list_new((uint32_t)k); I n = pool->h.n;
    if (k < 0 || k > n || n > 21) die("a sample larger than the engine draws", "");
    for (I i = 0; i < k; i++) {
        I j = rng_below(r, n - i);
        out->e[out->h.n++] = pool->e[j];
        pool->e[j] = pool->e[n - i - 1];
    }
    return MK_O(out);
}
INL F rng_uniform(Rng *r, F a, F b) { return a + (b - a) * rng_random(r); }
/* choices(seq, weights)[0]: one weighted draw. */
static V rng_choices1(Rng *r, V seq, V weights) {
    uint32_t n = length(weights); F cum[n], tot = 0;
    for (uint32_t i = 0; i < n; i++) cum[i] = tot += num(at_i(weights, i));
    F x = rng_random(r) * (tot + 0.0); uint32_t lo = 0, hi = n - 1;
    while (lo < hi) { uint32_t m = (lo + hi) / 2; if (x < cum[m]) hi = m; else lo = m + 1; }
    List *l = list_new(1); l->e[0] = at_i(seq, lo); l->h.n = 1;
    return MK_O(l);
}

/* ---- calls ---- */
static V call(V f, int n, V *a) {
    if (!IS_K(f, K_FUN)) die("this cannot be called", f == NONE ? "None" : f == UNSET ? "unset" : "");
    return FUN(f)->fn(FUN(f)->env, n, a);
}
static V *cell(V v) { V *c = get_mem(sizeof(V)); *c = v; return c; }
