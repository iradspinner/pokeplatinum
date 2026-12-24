/* The screen's best sixes (plteam.score_sixes with `keep`): every six of the
 * box in the order combinations are drawn up, scored by its members' rows of
 * the margin table, and the best kept. A branch is left out where even the
 * best of the members still to come could not lift it to the worst six held.
 * What comes back is a little more than was asked for, so that Python scores
 * and orders the last ones itself, ties included. */
typedef struct { double score; int64_t drawn; int32_t m[6]; } Six;
static struct {
    const double *M; int n, e, size; double depth, hole;
    double *top1, *top2;                          /* the best and second of the members from each place on */
    Six *held; int64_t n_held, room, keep; double bar;
    int64_t drawn;
} sx;

static double six_choose(int n, int k) { double c = 1; for (int i = 0; i < k; i++) c = c * (n - i) / (i + 1); return k > n ? 0 : c; }
KERNEL void six_join(const double *restrict a, const double *restrict b, const double *restrict x, double *restrict to, double *restrict to2, int e) {
    for (int i = 0; i < e; i++) {
        double hi = a[i] > x[i] ? a[i] : x[i], low = a[i] > x[i] ? x[i] : a[i];
        to[i] = hi; to2[i] = b[i] > low ? b[i] : low;
    }
}
KERNEL double six_score(const double *restrict a, const double *restrict b, int e, double depth, double hole) {
    double s = 0;
    for (int i = 0; i < e; i++) {
        double x = a[i] < -3 ? -3 : a[i] > 3 ? 3 : a[i], y = b[i] < 0 ? 0 : b[i] > 3 ? 3 : b[i];
        s += x + depth * y - (a[i] <= 0 ? hole : 0);
    }
    return s;
}
static int by_score(const void *a, const void *b) { double x = ((const Six *)a)->score, y = ((const Six *)b)->score; return x < y ? 1 : x > y ? -1 : 0; }
static void six_hold(double s, const int32_t *m) {
    if (sx.n_held == sx.room) {
        if (sx.n_held > 2 * sx.keep) {
            qsort(sx.held, sx.n_held, sizeof(Six), by_score);
            sx.bar = sx.held[sx.keep - 1].score - 1e-9;
            int64_t n = sx.keep;
            while (n < sx.n_held && sx.held[n].score >= sx.bar) n++;
            sx.n_held = n;
        }
        if (sx.n_held * 2 > sx.room) { sx.room *= 2; sx.held = realloc(sx.held, sx.room * sizeof(Six)); }
        if (s < sx.bar) return;
    }
    Six *x = &sx.held[sx.n_held++];
    x->score = s; x->drawn = sx.drawn; memcpy(x->m, m, sizeof x->m);
}
static void six_walk(int depth, int from, const double *a, const double *b, int32_t *m) {
    int e = sx.e, left = sx.size - depth;
    double c[e], d[e];
    for (int i = from; i <= sx.n - left; i++) {
        m[depth] = i;
        six_join(a, b, sx.M + (size_t)i * e, c, d, e);
        if (left == 1) {
            double s = six_score(c, d, e, sx.depth, sx.hole);
            if (s >= sx.bar) six_hold(s, m);
            sx.drawn++;
            continue;
        }
        double c2[e], d2[e];
        six_join(c, d, sx.top1 + (size_t)(i + 1) * e, c2, d2, e);
        six_join(c2, d2, sx.top2 + (size_t)(i + 1) * e, c2, d2, e);
        if (six_score(c2, d2, e, sx.depth, sx.hole) < sx.bar) sx.drawn += (int64_t)(six_choose(sx.n - i - 1, left - 1) + .5);
        else six_walk(depth + 1, i + 1, c, d, m);
    }
}
/* The sixes found: their members, and the order each was drawn up in. */
EXPORT int64_t eng_sixes(const double *M, int n, int e, int size, double depth, double hole, int64_t keep, const Six **out) {
    if (size < 2 || size > 6 || size > n || keep < 1) return -1;
    double low = -1e300, *t1 = malloc(8 * (size_t)(n + 1) * e), *t2 = malloc(8 * (size_t)(n + 1) * e), a[e], b[e]; int32_t m[6] = {0};
    for (int j = 0; j < e; j++) { t1[(size_t)n * e + j] = t2[(size_t)n * e + j] = a[j] = b[j] = low; }
    for (int i = n - 1; i >= 0; i--) six_join(t1 + (size_t)(i + 1) * e, t2 + (size_t)(i + 1) * e, M + (size_t)i * e, t1 + (size_t)i * e, t2 + (size_t)i * e, e);
    free(sx.held);
    sx.M = M; sx.n = n; sx.e = e; sx.size = size; sx.depth = depth; sx.hole = hole; sx.top1 = t1; sx.top2 = t2;
    sx.keep = keep; sx.room = 4 * keep + 1024; sx.held = malloc(sx.room * sizeof(Six)); sx.n_held = 0; sx.bar = low; sx.drawn = 0;
    six_walk(0, 0, a, b, m);
    free(t1); free(t2);
    *out = sx.held;
    return sx.n_held;
}
