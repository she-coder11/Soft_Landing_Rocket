# Soft-Landing Rocket 🚀

A polished single-file arcade physics game built with Python 3 and Pygame.
Guide a small rocket to a soft landing on the Moon — or wherever gravity
takes you.

---

## Requirements

| Package | Version |
|---------|---------|
| Python  | 3.9+    |
| Pygame  | 2.x     |

No other dependencies.  All visuals are drawn with Pygame primitives;
no external image or sound files are needed.

---

## Installation

```bash
pip install pygame
```

---

## Running

```bash
python main.py
```

---

## Controls

| Key            | Action                     |
|----------------|----------------------------|
| **SPACE / UP** | Hold to fire engine        |
| **R**          | Restart current level      |
| **N**          | Next level (after a win)   |
| **P**          | Pause / unpause            |
| **Esc**        | Quit                       |

---

## How to play

1. The rocket starts at altitude and falls under gravity.
2. Hold **SPACE** (or **UP**) to fire the engine.  Thrust costs fuel.
3. Touch down at **≤ safe speed** (shown on the speed bar) to win.
4. Land too fast → **CRASH**.  Run out of fuel → free-fall.
5. Your score depends on landing speed, remaining fuel, and time taken.
   Earn up to **3 stars** per level.  Best scores are saved to `scores.json`.

---

## Levels

| # | Name            | Challenge                             |
|---|-----------------|---------------------------------------|
| 1 | Tutorial        | Gentle introduction, plenty of fuel   |
| 2 | Moon Landing    | Standard parameters, moderate fuel    |
| 3 | Fuel Crisis     | Very limited fuel — be efficient      |
| 4 | High Speed Entry| You enter fast, must brake early      |
| 5 | Heavy World     | Strong gravity, tight fuel, strict limit |

---

## Project layout

```
main.py        — complete game source
README.md      — this file
TUNING.md      — physics tuning and extension guide
scores.json    — best scores (created automatically on first play)
```

---

## Scoring formula

```
speed_score  = 500 × (1 − landing_speed / safe_speed)
fuel_score   = 300 × (fuel_remaining / starting_fuel)
time_bonus   = max(0, 200 − elapsed_seconds × 2)
total        = speed_score + fuel_score + time_bonus

Stars:  ≥ 800 → ★★★   ≥ 500 → ★★   < 500 → ★
```
