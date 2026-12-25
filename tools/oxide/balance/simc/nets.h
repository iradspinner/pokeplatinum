/* The two small networks the search asks what a position is worth
 * (plfast.OwnValue and plfast.SharedValue), one position at a time. Teaching
 * them stays in numpy. The sums are added in another order than numpy adds
 * them, so an answer may differ from numpy's in its last digits. */
#define KERNEL static __attribute__((noinline, optimize("O3,fast-math")))

/* out = relu(x W + b), W kept with one row for each input. */
KERNEL void net_layer(const float *restrict x, int n, const float *restrict w, const float *restrict b, int m, float *restrict out) {
    for (int j = 0; j < m; j++) out[j] = b[j];
    for (int i = 0; i < n; i++, w += m) {
        float v = x[i];
        if (v == 0) continue;
        for (int j = 0; j < m; j++) out[j] += v * w[j];
    }
    for (int j = 0; j < m; j++) out[j] = out[j] > 0 ? out[j] : 0;
}
KERNEL float net_dot(const float *restrict a, const float *restrict b, int n) {
    float s = 0;
    for (int i = 0; i < n; i++) s += a[i] * b[i];
    return s;
}
static F net_squash(F z) { z = z < -30 ? -30 : z > 30 ? 30 : z; return 1 / (1 + exp(-z)); }

static F own_logit(V self, const float *x, uint32_t n) {
    List *w = the_list(FLD(self, w));
    Floats *a = FLT(w->e[0]), *b = FLT(w->e[1]), *c = FLT(w->e[2]), *d = FLT(w->e[3]), *e = FLT(w->e[4]), *f = FLT(w->e[5]);
    int m = (int)b->h.n, k = (int)d->h.n;
    if (a->h.n != n * b->h.n) die("the network was taught on rows of another length", "");
    float h[m], g[k];
    net_layer(x, (int)n, a->x, b->x, m, h);
    net_layer(h, m, c->x, d->x, k, g);
    return (F)net_dot(g, e->x, k) + (F)f->x[0];
}
static V own_one(V self, V x) { return mk_f(net_squash(own_logit(self, FLT(x)->x, FLT(x)->h.n))); }

/* ---- the shared player ---- */
enum { PAIR_IN = 18, WIDE = 128, MOST_NETS = 8 };
typedef struct { int in, out; float *w, *b; } Layer;
typedef struct { Layer a, b, c, d, e, f, o; } Net;
static Net nets[MOST_NETS]; static int n_nets; static V nets_from;

static Layer net_take(V net, const char *name) {          /* torch keeps a row for each output: turned round here */
    char s[32]; snprintf(s, sizeof s, "%s.weight", name);
    Floats *w = FLT(at(net, cstr(s))); snprintf(s, sizeof s, "%s.bias", name);
    Floats *b = FLT(at(net, cstr(s)));
    Layer l = {(int)(w->h.n / b->h.n), (int)b->h.n, malloc(w->h.n * 4), malloc(b->h.n * 4)};
    if (l.out > WIDE) die("a layer wider than the engine allows", name);
    for (int i = 0; i < l.in; i++) for (int j = 0; j < l.out; j++) l.w[i * l.out + j] = w->x[j * l.in + i];
    memcpy(l.b, b->x, b->h.n * 4);
    return l;
}
static void nets_take(V list) {
    List *l = the_list(list);
    if (l->h.n > MOST_NETS) die("more networks than the engine allows", "");
    n_nets = 0;
    for (uint32_t i = 0; i < l->h.n; i++) {
        V n = l->e[i];
        nets[i] = (Net){net_take(n, "a"), net_take(n, "b"), net_take(n, "c"), net_take(n, "d"), net_take(n, "e"), net_take(n, "f"), net_take(n, "o")};
    }
    n_nets = (int)l->h.n; nets_from = list;
}
KERNEL float net_judge(const Net *t, const float *pairs, const unsigned char *both, const float *field, int n_field,
                       const float *up, const float *foe_up, int n, int f) {
    int m = t->b.out, k = t->c.out, q = t->d.out;
    float z[n * f][m], h[WIDE], in[2 * WIDE], x[2 * k + q + n_field], out[WIDE], next[WIDE];
    for (int i = 0; i < n * f; i++) {
        if (!both[i]) { for (int j = 0; j < m; j++) z[i][j] = 0; continue; }
        net_layer(pairs + i * PAIR_IN, PAIR_IN, t->a.w, t->a.b, t->a.out, h);
        net_layer(h, t->a.out, t->b.w, t->b.b, m, z[i]);
    }
    for (int j = 0; j < 2 * k + q; j++) x[j] = 0;
    for (int e = 0; e < f; e++) {                          /* each enemy: its pairs' best and their sum */
        if (foe_up[e] == 0) continue;
        for (int j = 0; j < m; j++) { in[j] = 0; in[m + j] = 0; }
        for (int i = 0; i < n; i++) for (int j = 0; j < m; j++) { float v = z[i * f + e][j]; in[j] = v > in[j] ? v : in[j]; in[m + j] += v; }
        for (int j = 0; j < m; j++) in[m + j] /= 6;
        net_layer(in, 2 * m, t->c.w, t->c.b, k, out);
        for (int j = 0; j < k; j++) { x[j] += out[j] / 3; x[k + q + j] = out[j] > x[k + q + j] ? out[j] : x[k + q + j]; }
    }
    for (int i = 0; i < n; i++) {                          /* each of mine, the same way */
        if (up[i] == 0) continue;
        for (int j = 0; j < m; j++) { in[j] = 0; in[m + j] = 0; }
        for (int e = 0; e < f; e++) for (int j = 0; j < m; j++) { float v = z[i * f + e][j]; in[j] = v > in[j] ? v : in[j]; in[m + j] += v; }
        for (int j = 0; j < m; j++) in[m + j] /= 6;
        net_layer(in, 2 * m, t->d.w, t->d.b, q, out);
        for (int j = 0; j < q; j++) x[k + j] += out[j] / 3;
    }
    for (int j = 0; j < n_field; j++) x[2 * k + q + j] = field[j];
    net_layer(x, 2 * k + q + n_field, t->e.w, t->e.b, t->e.out, out);
    net_layer(out, t->e.out, t->f.w, t->f.b, t->f.out, next);
    float s = t->o.b[0];
    for (int j = 0; j < t->f.out; j++) s += next[j] * t->o.w[j];
    return s;
}
static float least(float a, float b) { return a < b ? a : b; }
static float most(float a, float b) { return a > b ? a : b; }
static V shared_one(V self, V row) {
    V list = FLD(self, nets);
    if (UNLIKELY(list != nets_from)) nets_take(list);
    int n = (int)whole(FLD(self, n)), f = (int)whole(FLD(self, f)), size = (int)FLT(row)->h.n;
    const float *hit = FLT(FLD(self, hit))->x, *taken = FLT(FLD(self, taken))->x, *first = FLT(FLD(self, first))->x, *x = FLT(row)->x;
    enum { RACE_IN = 8 };
    int n_field = size - RACE_IN - 4 * f - 2 * n - f - n - (5 * n + 5 * f + n * f);
    const float *hp = x, *foe_hp = hp + n, *up = foe_hp + f, *foe_up = up + n, *out = foe_up + f, *foe_out = out + n, *ill = foe_out + f + n * f,
                *foe_ill = ill + 2 * n, *own = foe_ill + 2 * f, *foe_pp = own + n_field, *pp = foe_pp + f, *race = pp + n;
    int room = own[n_field - 1] > 0;
    float pairs[n * f * PAIR_IN], field[n_field + RACE_IN + 5]; unsigned char both[n * f];
    for (int i = 0; i < n; i++) for (int e = 0; e < f; e++) {
        float *p = pairs + (i * f + e) * PAIR_IN;
        float give = least(hit[i * f + e] / most(foe_hp[e], .02f), 2), take = least(taken[i * f + e] / most(hp[i], .02f), 2);
        float need = least(6, ceilf(1 / most(give, .02f))) / 6, last = least(6, ceilf(1 / most(take, .02f))) / 6;
        float quick = room ? 1 - first[i * f + e] : first[i * f + e];
        float v[PAIR_IN] = {give, take, need, last, quick, last - need + (quick - .5f) / 6, give >= 1, take >= 1,
                            hp[i], out[i], ill[2 * i], ill[2 * i + 1], pp[i], foe_hp[e], foe_out[e], foe_ill[2 * e], foe_ill[2 * e + 1], foe_pp[e]};
        memcpy(p, v, sizeof v);
        both[i * f + e] = up[i] * foe_up[e] > 0;
    }
    memcpy(field, own, n_field * 4); memcpy(field + n_field, race, RACE_IN * 4);
    float ups = 0, foe_ups = 0, hps = 0, foe_hps = 0;
    for (int i = 0; i < n; i++) { ups += up[i]; hps += hp[i]; }
    for (int e = 0; e < f; e++) { foe_ups += foe_up[e]; foe_hps += foe_hp[e]; }
    float *t = field + n_field + RACE_IN;
    t[0] = ups / 6; t[1] = foe_ups / 6; t[2] = hps / 6; t[3] = foe_hps / 6; t[4] = (ups - foe_ups) / 6;
    F s = 0;
    for (int i = 0; i < n_nets; i++) s += net_judge(&nets[i], pairs, both, field, n_field + RACE_IN + 5, up, foe_up, n, f);
    return mk_f(1 / (1 + exp(-s / n_nets)));
}
