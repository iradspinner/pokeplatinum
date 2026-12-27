"use strict";
exports.__esModule = true;

// Oxide patch (encounter tool, 2026-09-26): Platinum Oxide's own damage rules,
// as its engine applies them in src/battle/battle_lib.c's
// BattleSystem_CalcMoveDamage, in the same places and with the same integer
// rounding. Element 5's abilities that change damage or a stat stage (Ian's
// ruling), the moves whose power or damage Oxide works out in code, the
// always-critical moves, and a dual type's two factors applied in the type
// chart's row order. Since the staples rulings (2026-09-26) also: critical
// hits at 1.5x, Simple doubling a stat change when it is made, Normalize's
// fifth, Lightning Rod and Storm Drain taking their type, Grass types immune
// to powder moves, and Sturdy surviving any hit from full HP. The move lists come from platinum-oxide-data.js, which
// make_calc_mechanics.py generates from the engine, so they are Oxide's and
// not Showdown's.

var helpers_1 = require("../helpers");
var data_1 = require("./platinum-oxide-data");

function data() {
    return data_1.platinumOxideData || {};
}

function inList(list, move) {
    return (data()[list] || []).indexOf(move.name) !== -1;
}

function isContact(ctx) {
    // Long Reach's holder makes no contact, nor does a punch thrown with a
    // Punching Glove (Battler_MoveMakesContact).
    return inList("contact", ctx.move) && !ctx.attacker.hasAbility("Long Reach") &&
        !(ctx.attacker.hasItem("Punching Glove") && inList("punching", ctx.move));
}

function anyAbility(ctx) {
    var names = Array.prototype.slice.call(arguments, 1);
    return ctx.attacker.hasAbility.apply(ctx.attacker, names) ||
        ctx.defender.hasAbility.apply(ctx.defender, names);
}

var platinumOxideProfile = (0, helpers_1.makeProfile)({
    id: "platinum-oxide",
    gens: [4],
    titleMatchers: [{ equals: "Platinum Oxide" }],
    hooks: {
        // Pixilate and Liquid Voice change the move's type before anything
        // reads it (BattleSystem_SetMoveTypeByAbility).
        afterMoveType: [
            function (ctx) {
                var move = ctx.move;
                if (!move.bp) {
                    return;
                }
                if (ctx.attacker.hasAbility("Pixilate") && move.hasType("Normal") &&
                    !inList("pixilateKeepsType", move)) {
                    move.type = "Fairy";
                    ctx.state.pixilated = true;
                    ctx.desc.attackerAbility = ctx.attacker.ability;
                    ctx.desc.moveType = move.type;
                }
                else if (ctx.attacker.hasAbility("Liquid Voice") && inList("sound", move)) {
                    move.type = "Water";
                    ctx.desc.attackerAbility = ctx.attacker.ability;
                    ctx.desc.moveType = move.type;
                }
            }
        ],
        // Sap Sipper takes Grass moves, Lightning Rod Electric ones, Storm
        // Drain Water ones, Bulletproof ball and bomb moves and Overcoat
        // powder moves. Mold Breaker has already cleared the defender's
        // ability by the time this runs. A Grass type is immune to powder
        // moves whatever its ability.
        moveImmunity: [
            function (ctx, immune) {
                var move = ctx.move, def = ctx.defender;
                if ((def.hasAbility("Sap Sipper") && move.hasType("Grass")) ||
                    (def.hasAbility("Lightning Rod") && move.hasType("Electric")) ||
                    (def.hasAbility("Storm Drain") && move.hasType("Water")) ||
                    (def.hasAbility("Bulletproof") && inList("bullet", move)) ||
                    (def.hasAbility("Overcoat") && inList("powder", move))) {
                    ctx.desc.defenderAbility = def.ability;
                    return true;
                }
                if (def.hasType("Grass") && inList("powder", move)) {
                    return true;
                }
                return immune;
            }
        ],
        // The always-critical moves, and Merciless against a poisoned target.
        criticalHit: [
            function (ctx, isCritical) {
                if (ctx.defender.hasAbility("Battle Armor", "Shell Armor")) {
                    return isCritical;
                }
                if (inList("alwaysCrit", ctx.move)) {
                    return true;
                }
                if (ctx.attacker.hasAbility("Merciless") && ctx.defender.hasStatus("psn", "tox")) {
                    ctx.desc.attackerAbility = ctx.attacker.ability;
                    return true;
                }
                return isCritical;
            }
        ],
        // Psywave deals the user's level times a random 5 to 15, over 10, at
        // least 1 (effect script 88); Super Fang half the target's current HP
        // (effect script 40). Both ignore the rest of the formula.
        fixedDamage: [
            function (ctx, damage) {
                var move = ctx.move;
                if (move.named("Psywave")) {
                    var lv = ctx.attacker.level, rolls = [];
                    for (var i = 0; i < 16; i++) {
                        var r = 5 + Math.round(i * 10 / 15);
                        rolls.push(Math.max(1, Math.floor(lv * r / 10)));
                    }
                    return rolls;
                }
                if (move.named("Super Fang")) {
                    return Math.max(1, Math.floor(ctx.defender.curHP() / 2));
                }
                return damage;
            }
        ],
        // Powers Oxide works out in code (battle_script.c): Heavy Slam from
        // the weight ratio at hg-engine's thresholds, Trump Card from the PP
        // left (the calculator cannot know it, so full PP: 40), and the ones
        // BattleScript_ComputedMovePower works out from the battle. Those
        // that depend on an earlier turn (Retaliate, Echoed Voice, Stomping
        // Tantrum, Temper Flare, Lash Out) keep their table power, which is
        // what the engine uses when the condition is not met.
        moveBasePower: [
            function (ctx, basePower) {
                var move = ctx.move;
                // Fury Cutter since the move reworks (Ian, 2026-10-06) and
                // Triple Kick since 2026-10-12 (effect script 416): three
                // hits, the first at the move's listed power and each later
                // one 10 more, Fury Cutter 10, 20, 30 and Triple Kick 20,
                // 30, 40 (Ian, 2026-10-12).
                if (move.named("Fury Cutter") || move.named("Triple Kick")) {
                    var first = ctx.state.originalBasePower || move.bp || 30;
                    var hit = ctx.state.hitCount || 0;
                    var hits = move.hits || 1;
                    ctx.desc.moveBP = hits * first + 10 * hits * (hits - 1) / 2;
                    return first + 10 * hit;
                }
                if (move.named("Heavy Slam")) {
                    var aw = Math.max(1, Math.round(ctx.attacker.weightkg * 10));
                    var dw = Math.round(ctx.defender.weightkg * 10);
                    var ratio = Math.floor(dw * 10000 / aw);
                    basePower = ratio <= 2000 ? 120 : ratio <= 2500 ? 100 : ratio <= 3334 ? 80
                        : ratio <= 5000 ? 60 : 40;
                    ctx.desc.moveBP = basePower;
                    return basePower;
                }
                if (move.named("Trump Card")) {
                    ctx.desc.moveBP = 40;
                    return 40;
                }
                if (move.named("Electro Ball")) {
                    // The user's Speed over the target's, whole times, from the
                    // Speeds the turn order used: 40, 60, 80, 120, 150.
                    var side = ctx.field.attackerSide, other = ctx.field.defenderSide;
                    var mine = ctx.util.getFinalSpeed(ctx.gen, ctx.attacker, ctx.field, side);
                    var theirs = ctx.util.getFinalSpeed(ctx.gen, ctx.defender, ctx.field, other);
                    var ratio = theirs ? Math.min(4, Math.floor(mine / theirs)) : 0;
                    basePower = [40, 60, 80, 120, 150][ratio];
                    ctx.desc.moveBP = basePower;
                    return basePower;
                }
                if (move.named("Stored Power", "Power Trip")) {
                    basePower = 20 + 20 * ctx.util.countBoosts(ctx.gen, ctx.attacker.boosts);
                    ctx.desc.moveBP = basePower;
                    return basePower;
                }
                if (move.named("Hard Press")) {
                    basePower = Math.max(1, Math.floor(100 * ctx.defender.curHP() / ctx.defender.maxHP()));
                    ctx.desc.moveBP = basePower;
                    return basePower;
                }
                if (move.named("Last Respects")) {
                    basePower = 50 + 50 * (ctx.attacker.alliesFainted || 0);
                    ctx.desc.moveBP = basePower;
                    return basePower;
                }
                if (move.named("Grav Apple") && ctx.field.isGravity) {
                    basePower = Math.floor(basePower * 15 / 10);
                    ctx.desc.moveBP = basePower;
                    return basePower;
                }
                // Pika Papow and Veevee Volley take Return's effect, and the
                // calculator gives Return full friendship's 102.
                if (move.named("Pika Papow", "Veevee Volley")) {
                    ctx.desc.moveBP = 102;
                    return 102;
                }
            }
        ],
        // After Technician, in the engine's order: Sharpness, Strong Jaw, Mega
        // Launcher, Punk Rock, Pixilate, Sheer Force, Normalize, the auras,
        // Battery, the Punching Glove.
        powerAfterTechnician: [
            function (ctx, basePower) {
                var move = ctx.move, att = ctx.attacker, desc = ctx.desc;
                if (att.hasAbility("Sharpness") && inList("slicing", move)) {
                    basePower = Math.floor(basePower * 15 / 10);
                    desc.attackerAbility = att.ability;
                }
                if ((att.hasAbility("Strong Jaw") && inList("biting", move)) ||
                    (att.hasAbility("Mega Launcher") && inList("launcher", move))) {
                    basePower = Math.floor(basePower * 15 / 10);
                    desc.attackerAbility = att.ability;
                }
                if (att.hasAbility("Punk Rock") && inList("sound", move)) {
                    basePower = Math.floor(basePower * 13 / 10);
                    desc.attackerAbility = att.ability;
                }
                if (ctx.state.pixilated) {
                    basePower = Math.floor(basePower * 12 / 10);
                }
                if (att.hasAbility("Sheer Force") && inList("sheerForce", move)) {
                    basePower = Math.floor(basePower * 13 / 10);
                    desc.attackerAbility = att.ability;
                }
                // Normalize raises every move it makes Normal, Struggle aside.
                if (att.hasAbility("Normalize") && !move.named("Struggle")) {
                    basePower = Math.floor(basePower * 12 / 10);
                    desc.attackerAbility = att.ability;
                }
                if ((move.hasType("Dark") && anyAbility(ctx, "Dark Aura")) ||
                    (move.hasType("Fairy") && anyAbility(ctx, "Fairy Aura"))) {
                    basePower = anyAbility(ctx, "Aura Break")
                        ? Math.floor(basePower * 75 / 100)
                        : Math.floor(basePower * 133 / 100);
                }
                if (move.category === "Special" && ctx.field.attackerSide.isBattery) {
                    basePower = Math.floor(basePower * 130 / 100);
                }
                // The Punching Glove raises the engine's punches by a tenth. It
                // comes among the held items there, before Iron Fist, as here.
                if (att.hasItem("Punching Glove") && inList("punching", move)) {
                    basePower = Math.floor(basePower * 110 / 100);
                    desc.attackerItem = att.item;
                }
                return basePower;
            }
        ],
        // Reckless raises exactly the moves whose effect scripts set its 1.2
        // (make_calc_mechanics reads them): the recoil and crash moves, and
        // Oxide's one-turn reworks, Chloroblast among them.
        recklessMove: [
            function (ctx) {
                return inList("reckless", ctx.move);
            }
        ],
        // Beside Thick Fat: Purifying Salt halves Ghost moves and Water Bubble
        // Fire moves against its holder.
        defenderPowerMods: [
            function (ctx, basePower) {
                var move = ctx.move, def = ctx.defender;
                if (def.hasAbility("Purifying Salt") && move.hasType("Ghost")) {
                    basePower = Math.floor(basePower / 2);
                    ctx.desc.defenderAbility = def.ability;
                }
                if (def.hasAbility("Water Bubble") && move.hasType("Fire")) {
                    basePower = Math.floor(basePower / 2);
                    ctx.desc.defenderAbility = def.ability;
                }
                return basePower;
            }
        ],
        // The moves that attack with another stat (battle_lib.c, from
        // cloud/element4-stat-choice): Foul Play with the target's Attack and
        // its stages, which the target's Unaware does not hide, and Body Press
        // with the user's Defense and its stages, which it does.
        attackSource: [
            function (ctx) {
                if (ctx.move.named("Foul Play")) {
                    return { mon: ctx.defender, stat: "atk", pastUnaware: true };
                }
                if (ctx.move.named("Body Press")) {
                    return { mon: ctx.attacker, stat: "def" };
                }
            }
        ],
        // Psyshock, Psystrike and Secret Sword hit the target's Defense with
        // its Defense stages and modifiers; Sacred Sword, Darkest Lariat and
        // Chip Away ignore the target's stages.
        defenseSource: [
            function (ctx) {
                if (ctx.move.named("Psyshock", "Psystrike", "Secret Sword")) {
                    return { againstDefense: true };
                }
                if (ctx.move.named("Sacred Sword", "Darkest Lariat", "Chip Away")) {
                    return { ignoreStages: true };
                }
            }
        ],
        // Steelworker raises the attacking stat of Steel moves by half, and
        // Water Bubble doubles it for Water moves.
        attackStat: [
            function (ctx, attack) {
                var move = ctx.move, att = ctx.attacker;
                if (att.hasAbility("Steelworker") && move.hasType("Steel")) {
                    ctx.desc.attackerAbility = att.ability;
                    return Math.floor(attack * 150 / 100);
                }
                if (att.hasAbility("Water Bubble") && move.hasType("Water")) {
                    ctx.desc.attackerAbility = att.ability;
                    return attack * 2;
                }
                return attack;
            }
        ],
        // Snow in place of hail (Ian, 2026-11-03, the Ice proposal's second
        // lever): in hail an Ice type's Defense is one and a half times
        // against a move that hits Defense, beside sand's Sp. Def rise for
        // Rock types (battle_lib.c, the damage formula).
        // The Assault Vest first: it raises its holder's Sp. Def by half. That
        // its holder cannot pick a status move is the battle's to know.
        defenseStat: [
            function (ctx, defense) {
                if (!ctx.state.hitsDefense && ctx.defender.hasItem("Assault Vest")) {
                    ctx.desc.defenderItem = ctx.defender.item;
                    return Math.floor(defense * 150 / 100);
                }
                return defense;
            },
            function (ctx, defense) {
                if (ctx.state.hitsDefense && ctx.field.hasWeather("Hail") && ctx.defender.hasType("Ice")) {
                    ctx.desc.weather = ctx.field.weather;
                    return Math.floor(defense * 15 / 10);
                }
                return defense;
            }
        ],
        // After Flash Fire and before the formula's +2: Fluffy halves contact
        // moves and doubles Fire ones, Ice Scales halves special moves, and
        // Punk Rock halves sound moves.
        beforeFinalDamage: [
            function (ctx, baseDamage) {
                var move = ctx.move, def = ctx.defender;
                if (def.hasAbility("Fluffy")) {
                    if (isContact(ctx)) {
                        baseDamage = Math.floor(baseDamage / 2);
                    }
                    if (move.hasType("Fire")) {
                        baseDamage = baseDamage * 2;
                    }
                    ctx.desc.defenderAbility = def.ability;
                }
                if (def.hasAbility("Ice Scales") && move.category === "Special") {
                    baseDamage = Math.floor(baseDamage / 2);
                    ctx.desc.defenderAbility = def.ability;
                }
                if (def.hasAbility("Punk Rock") && inList("sound", move)) {
                    baseDamage = Math.floor(baseDamage / 2);
                    ctx.desc.defenderAbility = def.ability;
                }
                return baseDamage;
            }
        ],
        // Simple doubles a stat change as it is made (ChangeStatStage), so the
        // stages the calculator is given are already doubled.
        simpleAtCalc: [
            function () {
                return false;
            }
        ],
        // A critical hit multiplies the damage, after the formula's +2, by
        // 3/2, or by 9/4 for a Sniper (ApplyCriticalMul in battle_script.c).
        criticalDamage: [
            function (ctx) {
                var damage = ctx.state.baseDamage;
                if (ctx.attacker.hasAbility("Sniper")) {
                    ctx.desc.attackerAbility = ctx.attacker.ability;
                    return Math.floor(damage * 9 / 4);
                }
                return Math.floor(damage * 3 / 2);
            }
        ],
        // Sturdy leaves its holder 1 HP from any hit taken at full HP. Only
        // the first hit of a multi-hit move meets it at full HP.
        firstHitDamage: [
            function (ctx, damage) {
                var def = ctx.defender;
                if (!def.hasAbility("Sturdy") || def.curHP() !== def.maxHP()) {
                    return damage;
                }
                var cap = def.maxHP() - 1;
                var capped = typeof damage === "number" ? Math.min(damage, cap)
                    : damage.map(function (d) { return Math.min(d, cap); });
                if (String(capped) !== String(damage)) {
                    ctx.desc.defenderAbility = def.ability;
                }
                return capped;
            }
        ],
        // A dual type's factors in the chart's row order (Ian, 2026-09-22):
        // the engine walks its table and applies each matching row in turn, so
        // the factor whose row comes first is applied, and rounded, first.
        typeFactorOrder: [
            function (ctx, factors) {
                var order = data().chartOrder || {};
                var row = order[ctx.move.type] || {};
                var types = ctx.defender.types;
                var r1 = row[types[0]], r2 = types[1] ? row[types[1]] : undefined;
                if (r1 !== undefined && r2 !== undefined && r2 < r1) {
                    return [factors[1], factors[0]];
                }
                return factors;
            }
        ]
    }
});
exports.platinumOxideProfile = platinumOxideProfile;
