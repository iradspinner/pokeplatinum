/* The search's graph (plfast.Search), where the C does something of its own.
 * The search itself, with what it learned about the options, is in one
 * region and its positions in another, so that they can be dropped at once.
 *
 * A graph that is kept whole (practice, the move search) can reach a million
 * positions. Its positions are bytes: what differs from the fight's opening,
 * and the row that stands for the position with its zeros and ones squeezed. */

static V graph_forget(V self) {
    region_clear(&regions[R_GRAPH], 4);
    object_of(self, N_nodes)->f[A_nodes] = MK_O(dict_new_in(&regions[R_GRAPH], 4096, K_DICT));
    dict_reindex(DCT(RAW(self, nodes)));
    return NONE;
}

/* A hash that tells 1 from 1.0 and from True, as the marshalled key of a kept
 * graph does in the Python. */
static uint64_t strict(V v) {
    if (TAG(v) < T_TUP) return mix(v);
    uint64_t h;
    if (IS_T(v)) {
        h = 0x345678 + TUP(v)->h.n;
        for (uint32_t i = 0; i < TUP(v)->h.n; i++) h = mix(h ^ strict(TUP(v)->e[i])) + i;
        return h;
    }
    if (!IS_K(v, K_SET)) die("this has no place in a position's key", "");
    h = 1927868237ULL;
    for (uint32_t i = 0; i < DCT(v)->h.n; i++) if (DCT(v)->e[i].k != UNSET) h += mix(strict(DCT(v)->e[i].k));
    return h;
}
static V strict_hash(V k) { return mk_i((I)(strict(k) >> 17)); }

/* ---- bytes ---- */
static struct { unsigned char *s; size_t n, cap; } packed;
static void byte_out(unsigned b) {
    if (packed.n == packed.cap) { packed.cap = packed.cap ? packed.cap * 2 : 4096; packed.s = realloc(packed.s, packed.cap); }
    packed.s[packed.n++] = (unsigned char)b;
}
static void bytes_out(const void *p, size_t n) { for (size_t i = 0; i < n; i++) byte_out(((const unsigned char *)p)[i]); }
static void small_out(uint64_t x) { for (; x > 127; x >>= 7) byte_out((unsigned)x | 128); byte_out((unsigned)x); }
static uint64_t small_in(const unsigned char **s) {
    uint64_t x = 0; int at = 0;
    for (; **s & 128; at += 7) x |= (uint64_t)(*(*s)++ & 127) << at;
    return x | (uint64_t)*(*s)++ << at;
}
/* The bytes written, as something the graph can hold. */
static V packed_in(uint32_t region) {
    uint32_t n = (uint32_t)((packed.n + 3) / 4);
    Floats *f = get_in(&regions[region], sizeof(Floats) + n * 4);
    f->h = HEAD(K_FLOATS, 0, n);
    memcpy(f->x, packed.s, packed.n);
    return MK_O(f);
}

/* ---- a row ---- */
/* Two bits a number: 0, 1, or another, which follow in order. */
static V row_pack(V row) {
    Floats *f = FLT(row); uint32_t n = f->h.n;
    packed.n = 0;
    bytes_out(&n, 4);
    for (uint32_t i = 0; i < n; i += 4) {
        unsigned b = 0;
        for (uint32_t j = i; j < n && j < i + 4; j++) b |= (f->x[j] == 0 ? 0u : f->x[j] == 1 ? 1u : 2u) << 2 * (j - i);
        byte_out(b);
    }
    for (uint32_t i = 0; i < n; i++) if (f->x[i] != 0 && f->x[i] != 1) bytes_out(&f->x[i], 4);
    return packed_in(R_GRAPH);
}
static uint32_t row_size(V p) { uint32_t n; memcpy(&n, FLT(p)->x, 4); return n; }
static void row_read(V p, float *x) {
    const unsigned char *s = (const unsigned char *)FLT(p)->x; uint32_t n = row_size(p);
    const unsigned char *more = s + 4 + (n + 3) / 4;
    for (uint32_t i = 0; i < n; i++) {
        unsigned c = s[4 + i / 4] >> 2 * (i % 4) & 3;
        if (c < 2) x[i] = (float)c; else { memcpy(&x[i], more, 4); more += 4; }
    }
}
static V row_unpack(V self, V nd) {
    V p = FLD(nd, x);
    Floats *f = get_mem(sizeof(Floats) + row_size(p) * 4);
    f->h = HEAD(K_FLOATS, 0, row_size(p));
    row_read(p, f->x);
    return MK_O(f);
}

/* ---- a position ---- */
enum { P_NONE, P_FALSE, P_TRUE, P_UNSET, P_FLOAT, P_INT, P_LESS, P_TEXT, P_LASTING, P_TUPLE, P_LIST, P_DICT, P_SET, P_MON, P_SMALL };
#define SMALLEST (256 - P_SMALL)                  /* whole numbers below this are one byte */
static V packing;                                 /* the position being written */

/* The same to the letter: values, their kinds, and the order of a dict. */
static int identical(V a, V b) {
    if (a == b) return 1;
    if (TAG(a) != TAG(b) || TAG(a) < T_TUP) return 0;
    if (IS_T(a)) {
        if (TUP(a)->h.n != TUP(b)->h.n) return 0;
        for (uint32_t i = 0; i < TUP(a)->h.n; i++) if (!identical(TUP(a)->e[i], TUP(b)->e[i])) return 0;
        return 1;
    }
    if (KIND(a) != KIND(b)) return 0;
    if (KIND(a) == K_LIST) {
        if (LST(a)->h.n != LST(b)->h.n) return 0;
        for (uint32_t i = 0; i < LST(a)->h.n; i++) if (!identical(LST(a)->e[i], LST(b)->e[i])) return 0;
        return 1;
    }
    if (KIND(a) == K_DICT || KIND(a) == K_SET) {
        Dict *s = DCT(a), *t = DCT(b);
        if (s->live != t->live || s->factory != t->factory || s->h.n != s->live || t->h.n != t->live) return 0;
        for (uint32_t i = 0; i < s->h.n; i++) if (!identical(s->e[i].k, t->e[i].k) || !identical(s->e[i].v, t->e[i].v)) return 0;
        return 1;
    }
    return 0;
}
static void value_out(V v) {
    if (IS_F(v)) { byte_out(P_FLOAT); bytes_out(&v, 8); return; }
    if (IS_I(v)) {
        I i = as_i(v);
        if (i >= 0 && i < SMALLEST) byte_out((unsigned)(P_SMALL + i));
        else { byte_out(i < 0 ? P_LESS : P_INT); small_out((uint64_t)(i < 0 ? -i : i)); }
        return;
    }
    if (IS_S(v)) { byte_out(P_TEXT); small_out((uint32_t)v); return; }
    if (TAG(v) == T_SPEC) { byte_out(v == NONE ? P_NONE : v == FALSE_ ? P_FALSE : v == TRUE_ ? P_TRUE : P_UNSET); return; }
    if (REGION_OF(PTR(v)) <= R_SEARCH) { byte_out(P_LASTING); bytes_out(&v, 8); return; }
    if (IS_T(v)) { byte_out(P_TUPLE); small_out(TUP(v)->h.n); for (uint32_t i = 0; i < TUP(v)->h.n; i++) value_out(TUP(v)->e[i]); return; }
    switch (KIND(v)) {
    case K_LIST: byte_out(P_LIST); small_out(LST(v)->h.n); for (uint32_t i = 0; i < LST(v)->h.n; i++) value_out(LST(v)->e[i]); return;
    case K_DICT: case K_SET: {
        Dict *d = DCT(v); int pairs = KIND(v) == K_DICT;
        byte_out(pairs ? P_DICT : P_SET); byte_out(d->factory); small_out(d->live);
        for (uint32_t i = 0; i < d->h.n; i++) if (d->e[i].k != UNSET) { value_out(d->e[i].k); if (pairs) value_out(d->e[i].v); }
        return;
    }
    case K_OBJ:
        for (int s = 0; s < 2; s++) {
            List *l = the_list(FLD(s ? FLD(packing, b) : FLD(packing, p), mons));
            for (uint32_t i = 0; i < l->h.n; i++) if (l->e[i] == v) { byte_out(P_MON); byte_out((unsigned)s << 7 | i); return; }
        }
        die("a stored position holds an object that is not one of its Pokemon", class_names[CLS(v)]);
    }
    die("a stored position holds something no one can pack", "");
}
static V value_in(const unsigned char **s, List **mons) {
    unsigned c = *(*s)++;
    if (c >= P_SMALL) return mk_i((I)c - P_SMALL);
    switch (c) {
    case P_NONE: return NONE;
    case P_FALSE: return FALSE_;
    case P_TRUE: return TRUE_;
    case P_UNSET: return UNSET;
    case P_FLOAT: case P_LASTING: { V v; memcpy(&v, *s, 8); *s += 8; return v; }
    case P_INT: return mk_i((I)small_in(s));
    case P_LESS: return mk_i(-(I)small_in(s));
    case P_TEXT: return STR(small_in(s));
    case P_TUPLE: { uint32_t n = (uint32_t)small_in(s); Tuple *t = tup_new(n); for (uint32_t i = 0; i < n; i++) t->e[i] = value_in(s, mons); return MK_T(t); }
    case P_LIST: { uint32_t n = (uint32_t)small_in(s); List *l = list_new(n); for (uint32_t i = 0; i < n; i++) l->e[i] = value_in(s, mons); l->h.n = n; return MK_O(l); }
    case P_DICT: case P_SET: {
        unsigned factory = *(*s)++; uint32_t n = (uint32_t)small_in(s);
        Dict *d = dict_new_in(here, n, c == P_DICT ? K_DICT : K_SET); d->factory = factory;
        for (uint32_t i = 0; i < n; i++) { V k = value_in(s, mons); d->e[i] = (Pair){k, c == P_DICT ? value_in(s, mons) : NONE}; }
        d->h.n = d->live = n;
        if (n > 8) dict_reindex(d);
        return MK_O(d);
    }
    case P_MON: { unsigned i = *(*s)++; return mons[i >> 7]->e[i & 127]; }
    }
    die("bytes nobody knows", "");
}
/* What of an object differs from the opening's, but for two places. */
static void object_out(V now, V was, int but, int but2) {
    Obj *p = OBJ(now), *q = OBJ(was); int from = 0;
    for (uint32_t i = 0; i < p->h.n; i++) {
        if (p->f[i] == q->f[i] || (int)i == but || (int)i == but2 || identical(p->f[i], q->f[i])) continue;
        small_out(i - from + 1); from = (int)i;
        value_out(p->f[i]);
    }
    byte_out(0);
}
static void object_in(Obj *p, const unsigned char **s, List **mons) {
    uint32_t at = 0;
    for (uint64_t d; (d = small_in(s));) { at += (uint32_t)d - 1; p->f[at] = value_in(s, mons); }
}
/* Put a new node's position and row away as bytes. */
static V node_pack(V self, V nd, V b, V x) {
    V start = FLD(self, start);
    RAW(b, log) = RAW(start, log);
    packing = b; packed.n = 0;
    object_out(b, start, A_p, A_b);
    for (int s = 0; s < 2; s++) {
        V side = s ? FLD(b, b) : FLD(b, p), was = s ? FLD(start, b) : FLD(start, p);
        object_out(side, was, A_mons, -1);
        List *l = the_list(FLD(side, mons)), *m = the_list(FLD(was, mons));
        if (l->h.n != m->h.n) die("a position with other Pokemon than the opening", "");
        for (uint32_t i = 0; i < l->h.n; i++) object_out(l->e[i], m->e[i], -1, -1);
    }
    RAW(nd, b) = packed_in(R_GRAPH);
    RAW(nd, x) = row_pack(x);
    return NONE;
}
/* A node's position, whole again. The dicts and lists that did not change are
 * the opening's own: whoever plays on from a position copies it first. */
static V node_unpack(V self, V nd) {
    V bytes = FLD(nd, b), start = FLD(self, start);
    if (!IS_K(bytes, K_FLOATS)) return bytes;
    const unsigned char *s = (const unsigned char *)FLT(bytes)->x;
    V b = copy_of(start), sides[2]; List *mons[2];
    for (int i = 0; i < 2; i++) {
        sides[i] = copy_of(i ? RAW(start, b) : RAW(start, p));
        mons[i] = LST(RAW(sides[i], mons) = list_of(RAW(sides[i], mons)));
    }
    RAW(b, p) = sides[0]; RAW(b, b) = sides[1];
    for (int i = 0; i < 2; i++) for (uint32_t j = 0; j < mons[i]->h.n; j++) mons[i]->e[j] = copy_of(mons[i]->e[j]);
    object_in(OBJ(b), &s, mons);
    for (int i = 0; i < 2; i++) {
        object_in(OBJ(sides[i]), &s, mons);
        for (uint32_t j = 0; j < mons[i]->h.n; j++) object_in(OBJ(mons[i]->e[j]), &s, mons);
    }
    return b;
}

/* ---- the whole graph at once ---- */
#define NODES(self) the_dict(FLD(self, nodes))
static I times_seen(V nd) { return whole(RAW(nd, n)); }
/* Pass the network's values back through every outcome drawn until they stop
 * moving (plfastlearn.settle). v0 has each position's own, in order. */
static void graph_settle(V self, const double *v0, int sweeps, double caution, double discount) {
    Dict *d = NODES(self); uint32_t n = d->h.n, m = 0, places = 0, kids = 0;
    double *v = malloc((n + 1) * 8), *ended = NULL; uint32_t n_ended = 0;
    memcpy(v, v0, n * 8);
    for (uint32_t i = 0; i < n; i++) {
        V nd = d->e[i].v, out;
        RAW(nd, v) = mk_i(i);                      /* its place, for the outcomes that lead to it */
        if (RAW(nd, acts) == NONE) continue;
        out = RAW(nd, out);
        for (uint32_t a = 0; a < LST(out)->h.n; a++) {
            uint32_t k = LST(LST(out)->e[a])->h.n;
            m += k > 0; kids += k;
        }
    }
    /* A tried option is a run of `kid`; a position is a run of options. */
    uint32_t *kid = malloc(4 * (size_t)(kids + 1)), *first = malloc(4 * (size_t)(m + 1)), *option = malloc(4 * (size_t)(m + 1)),
             *owner = malloc(4 * (size_t)(m + 1)), *run = malloc(4 * (size_t)(m + 2));
    double *q = calloc(m + 1, 8);
    ended = malloc(8 * (size_t)(kids + 1));
    m = kids = 0;
    for (uint32_t i = 0; i < n; i++) {
        V nd = d->e[i].v;
        if (RAW(nd, acts) == NONE) continue;
        List *out = LST(RAW(nd, out)); uint32_t was = m;
        for (uint32_t a = 0; a < out->h.n; a++) {
            List *l = LST(out->e[a]);
            if (!l->h.n) continue;
            first[m] = kids; option[m] = a; owner[m++] = i;
            for (uint32_t j = 0; j < l->h.n; j++) {
                V o = l->e[j];
                if (IS_K(o, K_OBJ) && IS_I(RAW(o, v))) kid[kids++] = (uint32_t)as_i(RAW(o, v));
                else { kid[kids++] = n + n_ended; ended[n_ended++] = IS_K(o, K_OBJ) ? num(RAW(o, v)) : num(o); }
            }
        }
        if (m > was) run[places++] = was;
    }
    first[m] = kids; run[places] = m;
    for (int s = 0; s < sweeps; s++) {
        for (uint32_t r = 0; r < m; r++) {
            double sum = 0;
            for (uint32_t j = first[r]; j < first[r + 1]; j++) sum += kid[j] < n ? v[kid[j]] : ended[kid[j] - n];
            q[r] = (discount * sum) / (double)(first[r + 1] - first[r]);
        }
        double moved_most = 0;
        for (uint32_t p = 0; p < places; p++) {
            uint32_t best = run[p]; double top = -1e300;
            for (uint32_t r = run[p]; r < run[p + 1]; r++) {
                double low = q[r] - caution / sqrt((double)(first[r + 1] - first[r]));
                if (low > top) { top = low; best = r; }
            }
            double c = (double)(first[best + 1] - first[best]), w = c / (c + 1.0), now = w * q[best] + (1 - w) * v0[owner[best]];
            double by = fabs(now - v[owner[best]]);
            if (by > moved_most) moved_most = by;
            v[owner[best]] = now;
        }
        if (moved_most < 0.002) break;
    }
    for (uint32_t r = 0; r < m; r++) LST(RAW(d->e[owner[r]].v, q))->e[option[r]] = mk_f(q[r]);
    for (uint32_t i = 0; i < n; i++) { V nd = d->e[i].v; RAW(nd, v0) = mk_f(v0[i]); RAW(nd, v) = mk_f(v[i]); }
    free(v); free(ended); free(kid); free(first); free(option); free(owner); free(run); free(q);
}
