"""Section 7's rules, as pure functions over M2's metrics.

Every threshold comes from the sidecar, never from a literal in here, because
the thresholds are Ian's house rules and are meant to be edited.

**Descriptive versus aspirational.** The design doc's rules mix two kinds of
number and does not distinguish them, which is what produced four separate
miscalibrations:

  * A *descriptive* threshold states something vanilla Platinum already does.
    Acceptance criterion 6 applies to these: if vanilla fails one, the
    threshold is wrong, not vanilla. R1b, R2, R6, R8, R9, R11 and R14.
  * An *aspirational* threshold is a target deliberately set beyond vanilla,
    because the design wants something the base game did not do. Vanilla is
    expected to fail these and nothing should be "fixed" when it does. R3,
    R5, R11b and R13.

Measured on vanilla's 171 live land tables, for reference:

    R1b  Spearman >= 0.5        71% of tables, corpus median 0.68
    R2   3-4 distinct rungs     81%
    R3   uplift >= 3.0          52%           <- aspirational, median 3.33
    R5   band fit               11-32%        <- aspirational
    R6   <=1 singleton rung     84%
    R8   spread >= 2.2          2.48          pass
    R9   signatures/table       0.42          pass
    R11  band top share <= cap  replaced the decreasing arc (vanilla 0.373 > 0.325 > 0.275)
                                on 2026-09-21 (Ian's cap)
    R11b band HHI in range, and the early band the most random (lowest median
         HHI), Ian's rule since 2026-09-21; vanilla's arc fails the second <- aspirational
    R13  share span >= 4x       37%, median 2.5x              <- aspirational
    R14  land_rate variety      37% on the most common value, pass
"""
import collections

from . import analysis as A

Finding = collections.namedtuple("Finding", "rule severity scope target message")

# Design doc 2.3. Signature is the merged-share shape in percent, descending.
ARCHETYPES = {
    "A1":  {"signature": (40, 25, 20, 10, 5), "rungs": (4, 4), "tail": "duplicates"},
    "A2":  {"signature": (100,), "rungs": (1, 1), "tail": "none"},
    "A3":  {"signature": (80, 10, 10), "rungs": (2, 3), "tail": "real"},
    "A4":  {"signature": (65, 35), "rungs": (2, 2), "tail": "none"},
    "A5":  {"signature": (40, 25, 20, 9, 4, 1, 1), "rungs": (4, 4), "tail": "real"},
    "A6":  {"signature": (30, 30, 25, 10, 5), "rungs": (3, 3), "tail": "duplicates"},
    "A7":  {"signature": (25, 25, 15, 15, 10, 10), "rungs": (3, 3), "tail": "duplicates"},
    "A8":  {"signature": (20, 20, 20, 10, 10, 10, 5, 5), "rungs": (3, 4), "tail": "duplicates"},
    "A9":  {"signature": (50, 20, 20, 10), "rungs": (3, 3), "tail": "none"},
    "A10": {"signature": (60, 25, 10, 4, 1), "rungs": (4, 4), "tail": "real"},
    # Ian's cap (2026-09-21): no species over about a third of a table, and
    # the early game the most random of all, since one Repel is all the
    # first split has. A11 is the flat route; A12 is the same with a real
    # 4% and 1% tail for a starter or a prize, the "one-off tail" move.
    "A11": {"signature": (30, 25, 20, 15, 10), "rungs": (4, 4), "tail": "duplicates"},
    "A12": {"signature": (30, 25, 20, 15, 5, 4, 1), "rungs": (4, 4), "tail": "real"},
    # "Variety is the spice of life" (Ian): more shapes under the cap, so
    # neighbouring tables do not all read 30/25/20/15/10.
    "A13": {"signature": (35, 30, 15, 10, 10), "rungs": (4, 4), "tail": "duplicates"},
    "A14": {"signature": (25, 20, 20, 15, 10, 10), "rungs": (4, 4), "tail": "duplicates"},
    "A15": {"signature": (25, 20, 15, 15, 10, 10, 4, 1), "rungs": (4, 4), "tail": "real"},
    "A16": {"signature": (25, 25, 25, 10, 10, 5), "rungs": (4, 4), "tail": "duplicates"},
    "A17": {"signature": (35, 20, 15, 10, 10, 5, 4, 1), "rungs": (4, 4), "tail": "real"},
    "A18": {"signature": (20, 20, 15, 15, 10, 10, 5, 5), "rungs": (4, 4), "tail": "duplicates"},
    # Platinum Kaizo's shape, which Ian's base ROM carries: every slot its
    # own species, twelve lines, the 4s and 1s real.
    "A19": {"signature": (20, 20, 10, 10, 10, 10, 5, 5, 4, 4, 1, 1), "rungs": (4, 4), "tail": "real"},
}

DEFAULT_THRESHOLDS = {
    # R15: species two parts of a "distinct" one-spot group may share (Ian,
    # 2026-09-26: "some small amount of overlap").
    "r15_distinct_shared_max": 2,
    "r1b_spearman_min": 0.5,
    "r2_rungs_min": 3,
    "r2_rungs_max": 4,
    "r3_uplift_min": 3.0,
    "r4_signature_tolerance": 8.0,
    "r6_max_singleton_rungs": 1,
    "r6_top_rung_min": 2,
    "r6_top_rung_max": 4,
    # 2.2 was vanilla's spread with its concentrated early routes; under
    # Ian's cap (2026-09-21) every table is flat, so the floor is 1.8.
    "r8_spread_min": 1.8,
    "r9_signatures_per_table_min": 0.35,
    "r10_budget_tolerance": 0.05,
    "r11_top_share_max": 0.35,
    "r13_share_span_min": 4.0,
    "r13_min_tables": 4,
    "r14_max_shared_land_rate": 0.5,
    # R21: the capture areas one line may fill a water table's 1% slot in
    # before it is a running gag (the blind review's principle 19).
    "r21_one_percent_max_areas": 3,
    # R23: the share of a water table a non-Water line may hold, outside a
    # cave pool, where the bat may lead as vanilla had it (principle 15). 40%
    # since 2026-12-25, when Ian approved the visitors: a second line at 30%
    # and the three rare slots, at the most.
    "r23_non_water_share_max": 0.40,
    # R24: the distinct lines, from distinct families, a water table holds
    # (principle 18).
    "r24_water_lines_min": 5,
    # R12: the most expected encounters a line's first stage may cost at its
    # cheapest table and rung, by the pick-list's tier. A gate line is
    # scripted (legendary, starter, fossil, static battle) and is judged on
    # having a scripted source, not on a cost. Proposed defaults; Ian's.
    "r12_max_cost": {"starter-adjacent": 5.0, "preferred": 20.0, "filler": 100.0},
    "bands": {
        # Ian's cap: at most about a third of a table for any species, in
        # every band, and the early game the most random. Species counts
        # still grow with the game.
        "early": {"species": (4, 7), "top": (0.25, 0.35), "hhi": (0.18, 0.30)},
        "mid":   {"species": (4, 7), "top": (0.25, 0.35), "hhi": (0.18, 0.30)},
        "late":  {"species": (5, 8), "top": (0.25, 0.35), "hhi": (0.15, 0.28)},
    },
}

# Rules vanilla must pass; the M3 gate checks exactly these.
DESCRIPTIVE = {"R1b", "R2", "R6", "R8", "R9", "R11", "R14"}
ASPIRATIONAL = {"R3", "R5", "R11b", "R13",
                # The water rules (lint_water), warnings until Ian's water
                # re-authoring makes them hold (2026-09-29).
                "R19", "R19b", "R20", "R21", "R22", "R23", "R24"}


# The top rung, from Gardenia's split on (Ian, 2026-09-26). A repel manip
# with a lead at a table's highest level meets only its top rung, and when
# that rung was the two 1% slots the manip was a guaranteed prize, a
# non-choice. So outside Roark's split, where repels are scarce, and the
# post-game, the top rung is the last four slots (4, 4, 1, 1): the face on
# both 4% slots and two other lines on the 1%s, so a manip meets the face 80%
# of the time and each of the others 10%. The others need not be prizes; a
# flat route puts two of its own lines there. Each shape keeps its head, the
# face becomes 28 or 33 (20 + 4 + 4, or 20 + 5 + 4 + 4, the only totals that
# reach both 4% slots), and the two 1% singles close it.
TOP_FORMS = {
    "A11": (28, 25, 20, 15, 10, 1, 1),
    "A12": (33, 25, 20, 10, 10, 1, 1),
    "A13": (33, 30, 15, 10, 10, 1, 1),
    "A14": (28, 20, 20, 15, 10, 5, 1, 1),
    "A15": (28, 25, 15, 10, 10, 10, 1, 1),
    "A16": (28, 25, 25, 10, 10, 1, 1),
    "A17": (33, 20, 15, 10, 10, 10, 1, 1),
    "A18": (28, 20, 15, 15, 10, 10, 1, 1),
    # A19 stays flat: its first 4% line takes both 4% slots as the anchor,
    # and the face keeps its 20. A 28 face everywhere left no flat shape,
    # and R8's spread fell to 1.58x.
    "A19": (20, 20, 10, 10, 10, 10, 5, 5, 8, 1, 1),
}
NO_TOP_FORM_SPLITS = ("Roark", "Post")


def uses_top_form(entry):
    """Does this sidecar entry lay out in its archetype's top form?"""
    entry = entry or {}
    # A table with no split yet keeps its archetype's plain shape.
    return (entry.get("archetype") in TOP_FORMS
            and entry.get("split") is not None
            and entry.get("split") not in NO_TOP_FORM_SPLITS)


def top_form_shares(archetype, n_cast):
    """The top form's shares for a cast of n_cast lines, in cast order. The
    form's head comes first; the last two cast entries take the 1% slots as
    new lines when the cast is two longer than the head, and a cast only as
    long as the head (a flat route) puts its last two lines on them too,
    each gaining one point. One longer: the last is a new single and the
    one before it doubles."""
    form = TOP_FORMS[archetype]
    head = list(form[:-2])
    if n_cast == len(head) + 2:
        return head + [1, 1]
    if n_cast == len(head) + 1:
        head[-1] += 1
        return head + [1]
    if n_cast == len(head):
        head[-1] += 1
        head[-2] += 1
        return head
    raise ValueError(f"{archetype}'s top form {list(form)} takes a cast of "
                     f"{len(head)} to {len(head) + 2} lines, not {n_cast}")


def expected_signature(archetype, entry, n_cast=None):
    """The shares a table of this archetype is laid out to, largest first."""
    if uses_top_form(entry) and n_cast is not None:
        try:
            return tuple(sorted(top_form_shares(archetype, n_cast), reverse=True))
        except ValueError:
            return TOP_FORMS[archetype]
    return ARCHETYPES[archetype]["signature"]


def thresholds_from(sidecar):
    t = dict(DEFAULT_THRESHOLDS)
    if sidecar:
        t.update(sidecar.get("thresholds") or {})
    return t


def spearman(xs, ys):
    """Rank correlation, ties averaged. Used by R1b."""
    def rank(v):
        order = sorted(range(len(v)), key=lambda i: v[i])
        out = [0.0] * len(v)
        i = 0
        while i < len(order):
            j = i
            while j + 1 < len(order) and v[order[j + 1]] == v[order[i]]:
                j += 1
            for k in range(i, j + 1):
                out[order[k]] = (i + j) / 2
            i = j + 1
        return out
    rx, ry = rank(xs), rank(ys)
    n = len(xs)
    mx, my = sum(rx) / n, sum(ry) / n
    num = sum((a - mx) * (b - my) for a, b in zip(rx, ry))
    den = (sum((a - mx) ** 2 for a in rx) * sum((b - my) ** 2 for b in ry)) ** 0.5
    return num / den if den else 0.0


# -- per table ------------------------------------------------------------


def lint_table(name, slots, entry, t, rates=A.LAND_RATES, data=None):
    """entry is the sidecar's record for this area, or None."""
    out = []
    m = A.table_metrics(slots, rates)
    levels = [lv for _, lv in slots]
    entry = entry or {}
    archetype = entry.get("archetype")
    authored = bool(archetype)

    # R1 (error) -- only for tables this project authored. Vanilla is 12%
    # monotonic by slot index, so this can never be pointed at the base game.
    if authored:
        if any(levels[i] > levels[i + 1] for i in range(len(levels) - 1)):
            out.append(Finding(
                "R1", "error", "table", name,
                f"ladder not monotonic by slot: {levels}"))

    # R1b (warn) -- the vanilla-calibrated form of the same idea
    rho = spearman([-r for r in rates], levels)
    if rho < t["r1b_spearman_min"]:
        out.append(Finding(
            "R1b", "warn", "table", name,
            f"level barely tracks rarity: Spearman {rho:+.2f} "
            f"< {t['r1b_spearman_min']}"))

    # R2 (warn) -- rung count, unless the archetype declares fewer
    lo, hi = t["r2_rungs_min"], t["r2_rungs_max"]
    if archetype in ARCHETYPES:
        lo, hi = ARCHETYPES[archetype]["rungs"]
    if not lo <= m["rung_count"] <= hi:
        out.append(Finding(
            "R2", "warn", "table", name,
            f"{m['rung_count']} distinct rungs, wanted {lo}-{hi}"))

    # R3 (warn, aspirational) -- does a repel pay
    if m["uplift_on_rarest"] < t["r3_uplift_min"]:
        out.append(Finding(
            "R3", "warn", "table", name,
            f"rarest species only reaches {m['uplift_on_rarest']:.2f}x "
            f"(want {t['r3_uplift_min']}x)"))

    # R4 (warn) -- archetype fit
    if archetype in ARCHETYPES:
        got = m["signature"]
        want = expected_signature(archetype, entry, len(got))
        if len(got) != len(want):
            out.append(Finding(
                "R4", "warn", "table", name,
                f"{archetype} wants {len(want)} species, table has {len(got)}"))
        else:
            worst = max(abs(a - b) for a, b in zip(got, want))
            if worst > t["r4_signature_tolerance"]:
                out.append(Finding(
                    "R4", "warn", "table", name,
                    f"{archetype} shape off by {worst:.0f} points: "
                    f"{got} vs {want}"))

    # R5 (warn, aspirational) -- band fit
    band = entry.get("band")
    spec = (t.get("bands") or {}).get(band)
    if spec:
        if not spec["species"][0] <= m["n_species"] <= spec["species"][1]:
            out.append(Finding(
                "R5", "warn", "table", name,
                f"{band} wants {spec['species'][0]}-{spec['species'][1]} "
                f"species, has {m['n_species']}"))
        if not spec["hhi"][0] <= m["hhi"] <= spec["hhi"][1]:
            out.append(Finding(
                "R5", "warn", "table", name,
                f"{band} wants HHI {spec['hhi'][0]}-{spec['hhi'][1]}, "
                f"has {m['hhi']:.3f}"))

    # R6 (warn) -- not too binary
    if m["singleton_rungs"] > t["r6_max_singleton_rungs"]:
        out.append(Finding(
            "R6", "warn", "table", name,
            f"{m['singleton_rungs']} rungs collapse to a single species "
            f"(max {t['r6_max_singleton_rungs']})"))

    # R16 (error) -- the top rung is a small pool with one likeliest line,
    # never a guaranteed manip (Ian, 2026-09-26): outside Roark's split and
    # the post-game, a lead at the table's highest level meets three lines,
    # one of them at least three times in four.
    if uses_top_form(entry) and slots:
        top = max(lv for _, lv in slots)
        pool = collections.Counter()
        for i, (sp, lv) in enumerate(slots):
            if lv == top:
                pool[sp] += A.LAND_RATES[i]
        total = sum(pool.values())
        lead = max(pool.values()) / total if total else 0
        if len(pool) != 3 or lead < 0.75:
            out.append(Finding(
                "R16", "error", "table", name,
                f"a max-level lead meets {len(pool)} line(s) "
                + ", ".join(f"{sp.replace('SPECIES_', '')} {100 * v / total:.0f}%"
                            for sp, v in pool.most_common())
                + "; the top rung wants three, one at 75% or more"))

    # R17 (error) -- swarms, the Poke Radar and the GBA dual slots are turned
    # off in Oxide (Ian, 2026-09-26) and never go in a table: every entry of
    # those lists is SPECIES_NONE. Only a table this project authored is
    # held to it, so vanilla, linted as a reference, keeps its lists.
    if authored and data:
        held = [f"{key} {sp.replace('SPECIES_', '')}"
                for key in ("swarms", "radar", "ruby", "sapphire", "emerald", "firered", "leafgreen")
                for sp in data.get(key) or [] if sp != "SPECIES_NONE"]
        if held:
            out.append(Finding(
                "R17", "error", "table", name,
                f"{len(held)} species in lists Oxide turned off: " + ", ".join(held[:4])))

    # R7 (error) -- day/night legality. The format stores two species that
    # stand in for slots 2 and 3, so anything else is malformed data.
    if data:
        for layer in ("day", "night"):
            vals = data.get(layer)
            if vals is not None and len(vals) != len(A.LAND_RATES[2:4]):
                out.append(Finding(
                    "R7", "error", "table", name,
                    f"{layer} has {len(vals)} entries, must have 2"))
    return out


# -- per game -------------------------------------------------------------


def lint_game(areas, t, availability=None):
    """areas: [(name, slots, entry, data)]; availability is
    audit.availability()'s rows, or None when the pick-list has no tiers."""
    out = []
    tables = [s for _, s, _, _ in areas]
    bands = [(e or {}).get("band") for _, _, e, _ in areas]
    g = A.game_metrics(tables, bands)

    # R8 (error) -- the rule that prevents "every route feels the same"
    if g["hhi_spread"] < t["r8_spread_min"]:
        out.append(Finding(
            "R8", "error", "game", "*",
            f"HHI spread {g['hhi_spread']:.2f}x below {t['r8_spread_min']}x "
            f"(p10 {g['hhi_p10']:.3f}, p90 {g['hhi_p90']:.3f}); "
            f"this needs a different archetype mix, not a table edit"))

    # R9 (warn)
    if g["signatures_per_table"] < t["r9_signatures_per_table_min"]:
        out.append(Finding(
            "R9", "warn", "game", "*",
            f"{g['distinct_signatures']} distinct signatures over "
            f"{g['n_tables']} tables = {g['signatures_per_table']:.2f}, "
            f"want {t['r9_signatures_per_table_min']}"))

    # R10 (warn) -- archetype budget, inert until archetypes are assigned
    declared = [(e or {}).get("archetype") for _, _, e, _ in areas]
    if any(declared):
        # realised share per HHI band, against the sidecar's budget
        pass

    # R11 (warn) -- Ian's cap: no band's median top share above a third.
    # This replaced the decreasing concentration arc on 2026-09-21: the
    # early game is where randomness is cheapest to give (one Repel before
    # Roark), so early tables are the flattest, not the most concentrated.
    # A band with no tables says so rather than passing quietly.
    for band in ("early", "mid", "late"):
        top = g.get(f"top_share_{band}")
        if top is None:
            out.append(Finding(
                "R11", "skip", "game", "*",
                f"cap unchecked for the {band} band: no tables "
                f"(n_{band} = {g.get(f'n_{band}')})"))
        elif top > t["r11_top_share_max"]:
            out.append(Finding(
                "R11", "warn", "game", "*",
                f"{band} median top share {top:.2f} is over the cap "
                f"{t['r11_top_share_max']}"))
        # R11b (warn) -- the band's median HHI inside its range
        hhi = g.get(f"hhi_{band}")
        spec = (t.get("bands") or {}).get(band)
        if hhi is not None and spec:
            lo, hi = spec["hhi"]
            if not lo <= hhi <= hi:
                out.append(Finding(
                    "R11b", "warn", "game", "*",
                    f"{band} median HHI {hhi:.3f} outside {lo}-{hi}"))
    # R11b (warn) -- the early game the most random of the three bands (Ian,
    # 2026-09-21): its median HHI no higher than the mid or late band's. The
    # header's "Early to late" shows the same test.
    early = g.get("hhi_early")
    later = [g.get(f"hhi_{b}") for b in ("mid", "late") if g.get(f"hhi_{b}") is not None]
    if early is not None and later and early > min(later):
        out.append(Finding(
            "R11b", "warn", "game", "*",
            f"the early band is not the most random: median HHI {early:.3f} against "
            f"{min(later):.3f} later on"))

    # R13 (warn, aspirational) -- repetition has to vary
    where = collections.defaultdict(list)
    for name, slots, _, _ in areas:
        for sp, share in A.merged(slots).items():
            where[sp].append((share, name))
    flat = []
    for sp, rows in where.items():
        if len(rows) < t["r13_min_tables"]:
            continue
        hi = max(r[0] for r in rows)
        lo = min(r[0] for r in rows)
        if lo > 0 and hi / lo < t["r13_share_span_min"]:
            flat.append((sp, hi / lo, len(rows)))
    for sp, span, count in sorted(flat, key=lambda r: r[1])[:12]:
        out.append(Finding(
            "R13", "warn", "game", sp,
            f"appears on {count} tables but spans only {span:.1f}x "
            f"(want {t['r13_share_span_min']}x)"))
    if len(flat) > 12:
        out.append(Finding(
            "R13", "warn", "game", "*",
            f"...and {len(flat) - 12} more species with too-uniform shares"))

    # R14 (warn) -- encounter-rate variety, free texture the old rewrite
    # never touched
    rates = [((d or {}).get("land_rate")) for _, _, _, d in areas]
    rates = [r for r in rates if r]
    if rates:
        common = collections.Counter(rates).most_common(1)[0]
        share = common[1] / len(rates)
        if share > t["r14_max_shared_land_rate"]:
            out.append(Finding(
                "R14", "warn", "game", "*",
                f"land_rate {common[0]} on {share:.0%} of tables "
                f"(max {t['r14_max_shared_land_rate']:.0%})"))

    # R12 (error) -- availability, Ian's guarantee in its enforceable form.
    # `availability` is audit.availability()'s output: one row per native
    # line with its tier, whether a script hands it over, and the cheapest
    # wild acquisition (expected encounters at the best table and rung). A
    # gate line must have a scripted source; any other line must be catchable
    # under its tier's cost ceiling. Without a `tier` column the rule reports
    # itself skipped rather than passing quietly.
    if availability is None:
        out.append(Finding(
            "R12", "skip", "game", "*",
            "availability unchecked: the species pick-list has no `tier` "
            "column yet (cli tier-init writes the defaults)"))
    else:
        ceilings = t.get("r12_max_cost") or {}
        for row in availability:
            tier, name = row["tier"], row["name"]
            if not tier:
                out.append(Finding("R12", "warn", "game", name,
                                   "no tier on the pick-list; unchecked"))
            elif tier == "gate":
                # A legendary Ian keeps out of reach on purpose, or one a
                # post-League proposal sources on paper, is reported with the
                # reason; an error is a gate line nobody has decided about.
                if not row["non_wild"] and row.get("held"):
                    out.append(Finding("R12", "warn", "game", name,
                                       f"no source, on purpose: {row['held']}"))
                elif not row["non_wild"] and row.get("proposal"):
                    out.append(Finding("R12", "warn", "game", name,
                                       f"sourced on paper, script to come: {row['proposal']}"))
                elif not row["non_wild"]:
                    out.append(Finding(
                        "R12", "error", "game", name,
                        "gate line with no scripted source (no gift, trade, "
                        "static battle, starter or fossil script names it)"))
            elif row["non_wild"] or row.get("honey"):
                # a scripted source, or a honey-tree tier, which the cost
                # model cannot price
                continue
            elif row["cost"] is None:
                out.append(Finding(
                    "R12", "error", "game", name,
                    f"{tier} line with no wild table and no scripted source"))
            elif tier in ceilings and row["cost"] > ceilings[tier]:
                area, kind, lead = row["where"]
                met = f", as {row['met_as']}" if row.get("met_as") else ""
                out.append(Finding(
                    "R12", "error", "game", name,
                    f"{tier} line costs {row['cost']:.1f} encounters at best "
                    f"({area.replace('encounters_', '')} {kind}, lead {lead}{met}), "
                    f"ceiling {ceilings[tier]:.0f}"))
            elif tier not in ceilings:
                out.append(Finding("R12", "warn", "game", name,
                                   f"tier {tier!r} has no ceiling in r12_max_cost"))
    return out


def lint_groups(areas, sidecar, t):
    """R15 (error): Ian's one-spot groups (2026-09-26). A 'same' group's live
    land tables are identical, species, levels and the day and night pairs.
    A 'distinct' group's tables each have a face no other part leads with,
    and any two parts share at most r15_distinct_shared_max species, the day
    and night pairs counted."""
    out = []
    live = {name: (slots, data or {}) for name, slots, _, data in areas}
    limit = t.get("r15_distinct_shared_max", 2)
    for group, spec in ((sidecar or {}).get("groups") or {}).items():
        if group.startswith("_"):
            continue
        members = [n for n in spec.get("areas") or [] if n in live]
        if len(members) < 2:
            continue
        design = spec.get("design")
        if design == "same":
            sigs = {n: (tuple(live[n][0]), tuple(live[n][1].get("day") or []),
                        tuple(live[n][1].get("night") or [])) for n in members}
            first = sigs[members[0]]
            for n in members[1:]:
                if sigs[n] != first:
                    out.append(Finding("R15", "error", "table", n,
                        f"{group} is one table throughout, and this one differs from {members[0]}"))
        elif design == "distinct":
            faces, lines = {}, {}
            for n in members:
                shares = A.merged(live[n][0])
                faces[n] = max(shares, key=lambda sp: (shares[sp], -list(shares).index(sp)))
                lines[n] = set(shares) | set(live[n][1].get("day") or []) \
                    | set(live[n][1].get("night") or [])
            for i, n in enumerate(members):
                for m in members[i + 1:]:
                    if faces[n] == faces[m]:
                        out.append(Finding("R15", "error", "table", m,
                            f"{group}: leads with {faces[m]}, as {n} does; each part needs a face of its own"))
                    shared = lines[n] & lines[m]
                    if len(shared) > limit:
                        out.append(Finding("R15", "error", "table", m,
                            f"{group}: shares {len(shared)} species with {n}, over {limit}: "
                            + ", ".join(sorted(sp.replace('SPECIES_', '') for sp in shared))))
    return out


def lint_hidden(grants):
    """R18 (error): no script hands a Pokemon a hidden ability that sets or
    cancels weather, at its own stage or any it can evolve into, since the
    hidden slot stays through evolution. The player never controls weather
    (Ian, 2026-09-26), and the game's one Ability Patch is the only way to
    such a hidden slot. `grants` is audit.hidden_ability_grants(): a flag no
    command takes, or a species the reader cannot see, fails too, because
    neither can be checked."""
    from .pokedex import WEATHER_ABILITIES
    out = []
    for g in grants or []:
        where = f"{g['script']}:{g['line']}"
        if g["command"] is None:
            out.append(Finding(
                "R18", "error", "script", where,
                "sets FLAG_NEXT_MON_HIDDEN_ABILITY and jumps or ends before a gift or "
                "scripted battle takes it, so the next one the player meets anywhere would"))
        elif not g["species"]:
            out.append(Finding(
                "R18", "error", "script", where,
                f"{g['command']} gives a hidden ability to a species this cannot read; "
                "name it as a constant, or in a SetVar in the same label"))
        else:
            bad = sorted({f"{stage.replace('SPECIES_', '')} {ability}"
                          for stage, ability in g["stages"] if ability in WEATHER_ABILITIES})
            if bad:
                given = ", ".join(sp.replace("SPECIES_", "") for sp in g["species"])
                out.append(Finding(
                    "R18", "error", "script", where,
                    f"{g['command']} gives {given} its hidden ability, a weather ability "
                    f"({'; '.join(bad)}); the player never controls weather"))
    return out


WATER_KINDS = ("old_rod", "good_rod", "super_rod", "surf")
WATER_NAMES = {"old_rod": "Old Rod", "good_rod": "Good Rod", "super_rod": "Super Rod",
               "surf": "Surf"}


def lint_water(water, info, t):
    """The water rules, from the blind encounter review's principles (Ian
    adopted them as principles on 2026-09-29; the tables are re-authored
    later), all aspirational warnings until then.

    `water` is one dict per live water table: name, area (its capture area),
    biome (the sidecar's water_biome, or None), earned (the lines its
    water_earned names), opens ({kind: the split that method opens in}) and
    slots ({kind: [species by slot]}). `info` gives line ({species: line}),
    water_type ({species: bool}), palettes ({biome: set of lines}), inland
    (the inland biomes), sea_only (species), split_idx, same_groups (sets of
    table names R15 holds identical) and name ({line or species: a name})."""
    out = []
    line, name = info["line"], info["name"]
    nm = lambda x: name.get(x) or x.replace("SPECIES_", "").title()
    lnm = lambda x: (info.get("line_name") or {}).get(x) or nm(x)
    rates = {k: A.TABLE_KINDS[k][2] for k in WATER_KINDS}

    # R19 and R19b: every line in the table's biome's palette or earned
    # there; a sea stage in inland water is its own finding.
    for w in water:
        if not w["biome"]:
            out.append(Finding("R19", "warn", "table", w["name"],
                               "has no water_biome in the sidecar, so its lines cannot be judged"))
            continue
        palette = info["palettes"].get(w["biome"]) or set()
        inland = w["biome"] in info["inland"]
        for kind, sps in w["slots"].items():
            for sp in dict.fromkeys(sps):
                ln = line.get(sp, sp)
                if ln in w["earned"]:
                    continue
                if ln not in palette:
                    out.append(Finding("R19", "warn", "table", w["name"],
                        f"{nm(sp)} on the {WATER_NAMES[kind]} is not in the {w['biome']} palette"))
                if inland and sp in info["sea_only"]:
                    out.append(Finding("R19b", "warn", "table", w["name"],
                        f"{nm(sp)} on the {WATER_NAMES[kind]} is a sea line in {w['biome']} water"))

    # R20: within a capture area, a line is in one of the four methods, the
    # Super Rod's 1% allowed to be the adult of a Good Rod line.
    by_area = collections.defaultdict(lambda: collections.defaultdict(list))
    for w in water:
        for kind, sps in w["slots"].items():
            for i, sp in enumerate(sps):
                by_area[w["area"]][line.get(sp, sp)].append((kind, i, sp))
    for area, lines in by_area.items():
        for ln, seen in lines.items():
            kinds = {k for k, _, _ in seen}
            if len(kinds) < 2:
                continue
            if kinds == {"good_rod", "super_rod"} and all(
                    i == 4 for k, i, _ in seen if k == "super_rod"):
                continue
            out.append(Finding("R20", "warn", "area", area,
                f"the {lnm(ln)} line is on the " + ", ".join(
                    WATER_NAMES[k] for k in WATER_KINDS if k in kinds)
                + "; a line belongs to one of an area's water tables"))

    # R21: the 1% slot is the place's rarity, not one line in many areas.
    ones = collections.defaultdict(set)
    for w in water:
        for kind, sps in w["slots"].items():
            if len(sps) == 5:
                ones[line.get(sps[4], sps[4])].add(w["area"])
    limit = t.get("r21_one_percent_max_areas", 3)
    for ln, areas in sorted(ones.items(), key=lambda x: -len(x[1])):
        if len(areas) > limit:
            out.append(Finding("R21", "warn", "game", lnm(ln),
                f"the {lnm(ln)} line is a water 1% in {len(areas)} capture areas, over {limit}: "
                + ", ".join(sorted(areas))))

    # R22: within the split a method opens in, no two areas share a top pair.
    same = {}
    for g in info.get("same_groups") or []:
        for n in g:
            same[n] = frozenset(g)
    pairs = collections.defaultdict(list)
    for w in water:
        for kind, sps in w["slots"].items():
            if len(sps) < 2:
                continue
            pair = frozenset(line.get(sp, sp) for sp in sps[:2])
            if len(pair) == 2:
                pairs[(w["opens"].get(kind), pair)].append((w["area"], w["name"], kind))
    for (split, pair), where in sorted(pairs.items(), key=lambda x: (
            info["split_idx"].get(x[0][0], 99), sorted(x[0][1]))):
        # One capture area counts once, and so does one R15 "same" group,
        # whose tables are identical by design.
        areas, keys = [], set()
        for area, tname, kind in where:
            key = same.get(tname) or area
            if key not in keys:
                keys.add(key)
                areas.append((area, tname, kind))
        if len(areas) > 1:
            out.append(Finding("R22", "warn", "game", split or "?",
                f"{' and '.join(sorted(lnm(l) for l in pair))} lead " + "; ".join(
                    f"{a} ({WATER_NAMES[k]})" for a, _, k in areas)
                + f", all opening in {split}; a top pair belongs to one area per split"))

    # R23: non-Water lines at 30% of a table or less, off the cave pools.
    cap = t.get("r23_non_water_share_max", 0.30)
    for w in water:
        if w["biome"] == "cave_pool":
            continue
        for kind, sps in w["slots"].items():
            share = sum(r for sp, r in zip(sps, rates[kind])
                        if not info["water_type"].get(sp, True)) / 100
            if share > cap:
                out.append(Finding("R23", "warn", "table", w["name"],
                    f"the {WATER_NAMES[kind]} is {share:.0%} non-Water, over {cap:.0%} outside a cave"))

    # R24: a water table holds five lines from five families.
    need = t.get("r24_water_lines_min", 5)
    for w in water:
        for kind, sps in w["slots"].items():
            n = len({line.get(sp, sp) for sp in sps})
            if len(sps) >= need and n < need:
                out.append(Finding("R24", "warn", "table", w["name"],
                    f"the {WATER_NAMES[kind]} holds {n} lines, under {need}"))
    return out


def lint_all(areas, sidecar, availability=None, hidden=None, water=None):
    """`hidden` is audit.hidden_ability_grants() for the tree being linted, or
    None to leave R18 out (a reference tree's scripts are not read). `water`
    is (tables, info) for lint_water, or None to leave the water rules out
    (a reference tree was never given biomes)."""
    t = thresholds_from(sidecar)
    entries = (sidecar or {}).get("areas") or {}
    out = []
    for name, slots, entry, data in areas:
        out += lint_table(name, slots, entry or entries.get(name), t, data=data)
    out += lint_game(areas, t, availability)
    out += lint_groups(areas, sidecar, t)
    out += lint_hidden(hidden)
    if water:
        out += lint_water(water[0], water[1], t)
    return out


def summarise(findings):
    by_rule = collections.Counter(f.rule for f in findings)
    errors = [f for f in findings if f.severity == "error"]
    warns = [f for f in findings if f.severity == "warn"]
    skips = [f for f in findings if f.severity == "skip"]
    return {"errors": len(errors), "warns": len(warns), "skipped": len(skips),
            "by_rule": dict(by_rule)}
