"""What stands in a fight's opening weather's way (tools/oxide/encounters/fightweather.py).
Every fight's own opening is selftest/weather.py's."""
from harness import check, mew, wall
from engine import mon

RAIN, SNOW = 2, 5       # OVERWORLD_WEATHER_RAINING and _SNOWING
RAIN_UP, SNOW_UP, SUN_ENDS, WEATHER = 1 << 1, 1 << 7, 1 << 4, 0x80FF


@check("weather/move", "A weather move takes the place's weather away, and it does not come back")
def move_over_place(t):
    r = t.fight(mew("splash"), wall("sunny day", "splash"), [1] * 8, [2, 1] + [2] * 6, weather=RAIN)
    fields = [x.field & WEATHER for x in r.turns]
    t.ok(fields[0] == RAIN_UP, f"the fight opens in the rain that never ends: {fields[0]:#x}")
    t.ok(fields[1] == SUN_ENDS, f"the sun replaces it: {fields[1]:#x}")
    t.ok(fields[-1] == 0, f"and the sky is clear once the sun has ended: {[hex(f) for f in fields]}")


@check("weather/same", "Snow Warning says nothing where it snows already")
def ability_over_same(t):
    r = t.fight(mew("splash"), mon("abomasnow", ["splash"], ability="snow warning", level=100), [1] * 2, weather=SNOW)
    t.silent(r, "Snow Warning")
    t.ok(r.turns[0].field & WEATHER == SNOW_UP, f"the snow stands: {r.turns[0].field & WEATHER:#x}")
