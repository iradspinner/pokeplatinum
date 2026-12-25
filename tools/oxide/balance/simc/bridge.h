/* Python's way in: values handed over and back as a run of 64-bit words, and
 * the calls engine.py makes. Included at the end of the generated file.
 *
 * In a run of words a plain value is itself, but for text, which is its place
 * in the list of pieces sent along (on the way in) or in the engine's own
 * table (on the way out). A container is a word giving its kind and count,
 * then what it holds; one already met is a word giving its place among the
 * containers met; one the other side keeps is KEPT and its value. */
#define EXPORT __attribute__((visibility("default")))
#define BACK 0xFFFE
#define KEPT 0xFFFF
#define KIND_OF(w) ((int)(((w) >> 40) & 0xFF))
#define COUNT_OF(w) ((uint32_t)((w) & 0xFFFFFFFFULL))
#define EXTRA_OF(w) ((int)(((w) >> 32) & 0xFF))

/* ---- words in ---- */
typedef struct { const uint64_t *w; int64_t at, n; V *texts; V *met; int64_t n_met, cap_met; Region *r; int known; } In;

static void meet(In *in, V v) {
    if (in->n_met == in->cap_met) { in->cap_met = in->cap_met ? in->cap_met * 2 : 256; in->met = realloc(in->met, in->cap_met * sizeof(V)); }
    if (in->known && (IS_T(v) || IS_O(v))) ((H *)PTR(v))->known = 1;
    in->met[in->n_met++] = v;
}
static V read_value(In *in) {
    if (in->at >= in->n) die("the words ran out", "");
    uint64_t w = in->w[in->at++];
    if (w < MK(T_STR, 0)) return w;
    switch (TAG(w)) {
    case T_STR: return in->texts[w & 0xFFFFFFFFULL];
    case BACK: return in->met[w & 0xFFFFFFFFULL];
    case KEPT: return in->w[in->at++];
    case T_TUP: {
        uint32_t n = COUNT_OF(w); Tuple *t = tup_new(n);
        for (uint32_t i = 0; i < n; i++) t->e[i] = NONE;
        meet(in, MK_T(t));
        for (uint32_t i = 0; i < n; i++) t->e[i] = read_value(in);
        return MK_T(t);
    }
    }
    uint32_t n = COUNT_OF(w);
    switch (KIND_OF(w)) {
    case K_LIST: {
        List *l = list_new(n); meet(in, MK_O(l));
        for (uint32_t i = 0; i < n; i++) { V v = read_value(in); l->e[l->h.n++] = v; }
        return MK_O(l);
    }
    case K_DICT: case K_SET: {
        Dict *d = dict_new_in(here, n, KIND_OF(w)); d->factory = EXTRA_OF(w); meet(in, MK_O(d));
        if (n > 8) dict_reindex(d);
        for (uint32_t i = 0; i < n; i++) { V k = read_value(in), v = KIND_OF(w) == K_DICT ? read_value(in) : NONE; dict_put(d, k, v); }
        return MK_O(d);
    }
    case K_OBJ: {
        V o = object_new(EXTRA_OF(w)); meet(in, o);
        for (uint32_t i = 0; i < n; i++) { uint64_t a = in->w[in->at++]; V v = read_value(in); OBJ(o)->f[attr_at[a]] = v; }
        return o;
    }
    case K_FUN: {                                   /* its place in the table of functions, then its cells */
        uint64_t i = in->w[in->at++];
        Fun *f = fun_new(fn_table[i], fn_names[i], n); meet(in, MK_O(f));
        for (uint32_t j = 0; j < n; j++) { V *c = cell(UNSET); f->env[j] = (V)(uintptr_t)c; *c = read_value(in); }
        return MK_O(f);
    }
    case K_FLOATS: {
        Floats *f = get_mem(sizeof(Floats) + n * sizeof(float)); f->h = HEAD(K_FLOATS, 0, n);
        memcpy(f->x, in->w + in->at, n * sizeof(float)); in->at += (n + 1) / 2;
        meet(in, MK_O(f));
        return MK_O(f);
    }
    case K_RNG: {
        Rng *r = get_mem(sizeof(Rng)); r->h = HEAD(K_RNG, 0, 0);
        for (int i = 0; i < 624; i++) r->mt[i] = (uint32_t)in->w[in->at++];
        r->at = (int)in->w[in->at++];
        meet(in, MK_O(r));
        return MK_O(r);
    }
    }
    die("words this does not know", "");
}

/* ---- words out ---- */
static uint64_t *out_w; static int64_t out_n, out_cap;
static void put_word(uint64_t w) {
    if (out_n == out_cap) { out_cap = out_cap ? out_cap * 2 : 4096; out_w = realloc(out_w, out_cap * 8); }
    out_w[out_n++] = w;
}
static int64_t out_met;
static void write_value(V v) {
    if (TAG(v) < T_TUP) { put_word(v); return; }
    H *h = PTR(v);
    if (h->known) { put_word((uint64_t)KEPT << 48); put_word(v); return; }
    V *seen = moved_at(h);
    if (*seen != UNSET) { put_word(MK(BACK, as_i(*seen))); return; }
    *seen = mk_i(out_met++);
    uint32_t n = h->n;
    if (IS_T(v)) { put_word(MK(T_TUP, n)); for (uint32_t i = 0; i < n; i++) write_value(TUP(v)->e[i]); return; }
#define OPEN(k, extra, n) put_word(MK(T_OBJ, ((uint64_t)(k) << 40) | ((uint64_t)(extra) << 32) | (n)))
    switch (h->kind) {
    case K_LIST: OPEN(K_LIST, 0, n); for (uint32_t i = 0; i < n; i++) write_value(LST(v)->e[i]); return;
    case K_DICT: case K_SET: {
        Dict *d = DCT(v); OPEN(h->kind, d->factory, d->live);
        for (uint32_t i = 0; i < d->h.n; i++) if (d->e[i].k != UNSET) { write_value(d->e[i].k); if (h->kind == K_DICT) write_value(d->e[i].v); }
        return;
    }
    case K_OBJ: OPEN(K_OBJ, h->cls, n); for (uint32_t i = 0; i < n; i++) write_value(OBJ(v)->f[i]); return;
    case K_FLOATS: OPEN(K_FLOATS, 0, n); for (uint32_t i = 0; i < n; i++) put_word(mk_f(FLT(v)->x[i])); return;
    case K_RNG: OPEN(K_RNG, 0, 0); for (int i = 0; i < 624; i++) put_word(RNG(v)->mt[i]); put_word(RNG(v)->at); return;
    case K_FUN: OPEN(K_FUN, 0, 0); put_word(cstr(FUN(v)->name)); return;
    }
    die("this cannot be handed to Python", "");
}
static void write_out(V v) {
    out_n = out_met = 0;
    write_value(v);
    moved_empty();
}

/* ---- the calls ---- */
#define GUARD(bad) jmp_buf before; memcpy(&before, &on_error, sizeof before); \
    if (setjmp(on_error)) { memcpy(&on_error, &before, sizeof before); return bad; }
#define UNGUARD memcpy(&on_error, &before, sizeof before)

EXPORT const char *eng_error(void) { return error_text; }
EXPORT int eng_start(void) {
    GUARD(1)
    here = &regions[R_FOREVER];
    text_reindex();
    for (int i = 0; i < TEXTS; i++) text(const_text[i], const_len[i]);
    empty_tuple = tup_new(0);
    name_of_text = malloc(4 * (TEXTS + ATTRS)); names_known = TEXTS + ATTRS;
    for (int i = 0; i < names_known; i++) name_of_text[i] = -1;
    for (int i = 0; i < ATTRS; i++) name_of_text[(uint32_t)cstr(attr_names[i])] = i;
    for (int c = 0; c < CLASSES; c++) for (int i = 0; i < MAX_SIZE; i++) class_proto[c][i] = UNSET;
    for (int i = 0; i < TABLES; i++) G[i] = UNSET;
    make_consts();
    UNGUARD;
    return 0;
}
/* Words into a value in a region; `met` is given each container made, in the
 * order they come. */
EXPORT int64_t eng_load(const uint64_t *w, int64_t n, const char *s, const uint32_t *lens, int n_texts_in, int region, int known, V *out, V *met) {
    Region *was = here;
    GUARD((here = was, -1))
    here = &regions[region];
    In in = {w, 0, n, malloc(8 * (size_t)(n_texts_in + 1)), NULL, 0, 0, here, known};
    for (int i = 0; i < n_texts_in; i++) { in.texts[i] = text(s, lens[i]); s += lens[i]; }
    *out = read_value(&in);
    if (met) memcpy(met, in.met, in.n_met * sizeof(V));
    free(in.texts); free(in.met);
    here = was;
    UNGUARD;
    return in.n_met;
}
EXPORT void eng_table(int i, V v) { G[i] = v; }
EXPORT V eng_table_now(int i) { return G[i]; }
EXPORT void eng_proto(int c, int name, V v) { class_proto[c][attr_at[name]] = v; }
/* Call a function of the table; its arguments and answer are values. */
EXPORT int eng_call(int f, int n, V *a, V *out) {
    GUARD(1)
    *out = fn_table[f](NULL, n, a);
    UNGUARD;
    return 0;
}
EXPORT int64_t eng_dump(V v, const uint64_t **w) {
    GUARD(-1)
    write_out(v);
    *w = out_w;
    UNGUARD;
    return out_n;
}
EXPORT const char *eng_text(uint32_t id, uint32_t *len) { *len = texts[id].len; return texts[id].s; }
EXPORT uint32_t eng_texts(void) { return n_texts; }
EXPORT V eng_item(V v, int i) { return TUP(v)->e[i]; }
/* An object's attribute, by its number. */
EXPORT V eng_get(V o, int name) { return OBJ(o)->f[attr_at[name]]; }
EXPORT int eng_set(V o, int name, V v) {
    GUARD(1)
    store_(o, attr_at[name], name, v);
    UNGUARD;
    return 0;
}
EXPORT void eng_region(int r) { here = &regions[r]; }
EXPORT void eng_clear(int r, int kept) { region_clear(&regions[r], kept); }
EXPORT int64_t eng_bytes(int r) { return (int64_t)regions[r].bytes; }

/* ---- a search's graph, whole ---- */
EXPORT int64_t eng_nodes(V search) { return NODES(search)->h.n; }
/* The places of the positions looked into this often. */
EXPORT int64_t eng_used(V search, int64_t least, int64_t *at) {
    Dict *d = NODES(search); int64_t n = 0;
    for (uint32_t i = 0; i < d->h.n; i++) if (times_seen(d->e[i].v) >= least) at[n++] = i;
    return n;
}
EXPORT int eng_row_size(V search) { return (int)row_size(RAW(NODES(search)->e[0].v, x)); }
/* The rows and worths of the positions at these places, or from the first. */
EXPORT void eng_rows(V search, const int64_t *at, int64_t from, int64_t n, float *x, float *v) {
    Dict *d = NODES(search); uint32_t size = row_size(RAW(d->e[0].v, x));
    for (int64_t i = 0; i < n; i++) {
        V nd = d->e[at ? at[i] : from + i].v;
        row_read(RAW(nd, x), x + i * size);
        if (v) v[i] = (float)num(RAW(nd, v));
    }
}
EXPORT int eng_settle(V search, const double *v0, int sweeps, double caution, double discount) {
    GUARD(1)
    graph_settle(search, v0, sweeps, caution, discount);
    UNGUARD;
    return 0;
}

/* ---- questions for Python ---- */
static int (*asked)(int k, const uint64_t *w, int64_t n);
static V answer; static Dict *answers;
EXPORT void eng_asked(int (*f)(int, const uint64_t *, int64_t)) { asked = f; }
EXPORT void eng_answer(V v) { answer = v; }
static V ask_python(int k, int n, V *a) {
    if (!answers) answers = dict_new_in(&regions[R_FOREVER], 64, K_DICT);
    Tuple *t = tup_new(n + 1);
    t->e[0] = mk_i(k); memcpy(t->e + 1, a, n * sizeof(V));
    int i = dict_find(answers, MK_T(t), NULL);
    if (LIKELY(i >= 0)) return answers->e[i].v;
    write_out(MK_T(t));
    if (asked(k, out_w, out_n)) die("Python could not answer", "");
    dict_put(answers, MK_T(t), answer);
    return answer;
}

#include "sixes.h"
