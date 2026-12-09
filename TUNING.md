# Tuning Guide & Extension Notes

## Physics constants (top of `main.py`)

| Constant in `Level` dataclass | Effect |
|-------------------------------|--------|
| `gravity`      | Downward acceleration (m/s²). Earth = 9.8, Moon = 1.6, Mars ≈ 3.7 |
| `thrust_accel` | Upward acceleration while firing (m/s²). Must be > gravity to gain altitude |
| `fuel_rate`    | Fuel burned per second. Higher = more pressure, shorter burns |
| `safe_speed`   | Maximum impact speed for a safe landing (m/s). Lower = harder |
| `altitude`     | Starting height in metres |
| `velocity`     | Starting downward speed (m/s). Non-zero makes early braking essential |
| `fuel`         | Starting fuel units. Reduce for scarcity challenge |
| `pixels_per_metre` | Visual scale. Higher = camera zooms in, lower = wider view |

### Integration method

The game uses **semi-implicit Euler**:

```
net_accel = gravity - thrust_accel   # positive = downward
velocity += net_accel * dt
altitude -= velocity * dt            # altitude falls as velocity is positive
```

Delta-time is clamped to `MAX_DT = 0.033 s` so physics stays stable even
if a frame takes very long (e.g., window focus loss).

---

## Adding a new level

Append a `Level(...)` entry to the `LEVELS` list in `main.py`:

```python
Level(
    name="Mars Surface",
    hint="Mars gravity. Watch the dust.",
    altitude=400.0,
    velocity=6.0,
    fuel=160.0,
    gravity=3.7,
    thrust_accel=5.5,
    fuel_rate=11.0,
    safe_speed=2.0,
    pixels_per_metre=3.5,
),
```

The game cycles through all entries in order.  `N` wraps around back to
level 1 after the last level.

---

## Extension ideas

### Wind
Add a horizontal force component to the physics update in `Rocket.update`:

```python
# In Rocket.update, after velocity integration:
self.horizontal_vel += wind_accel * dt          # drift left/right
self.horizontal_pos += self.horizontal_vel * dt
```

Draw the rocket offset from screen centre by `horizontal_pos * ppm`.
Add left/right thrust keys for lateral control.

### Moving landing pad
Animate `PAD_X` in `Game._draw`:

```python
pad_offset = int(50 * math.sin(pygame.time.get_ticks() / 2000))
pad_x = SCREEN_W // 2 - PAD_W // 2 + pad_offset
```

Check horizontal position against the pad bounds at touchdown.

### 2D horizontal control
1. Add `horizontal_pos` and `horizontal_vel` fields to `Rocket`.
2. Map LEFT/RIGHT (or A/D) keys to horizontal thrust.
3. Change the camera to a 2D scrolling view.
4. Add a horizontal landing-position accuracy bonus to the score.

### Sound effects
```python
import pygame.mixer
pygame.mixer.init()
thrust_sound = pygame.mixer.Sound("thrust.wav")   # add your file
```
Play `thrust_sound` when `self.rocket.thrusting` is True.

### Persistent high scores
Scores are already saved to `scores.json` after each game session.
To make the leaderboard multi-player, store a list of `{name, score}` dicts
per level key and add a name-entry screen.

### Difficulty selector
Add a `difficulty` multiplier to the `Game` class that scales `gravity`,
`safe_speed`, and `fuel_rate` across all levels before handing them to
the `Rocket` constructor.

---

## Balancing checklist

When tuning a level, verify these conditions hold:

1. **Engine can counteract gravity**: `thrust_accel > gravity`
2. **Fuel is sufficient for a careful player**: simulate a constant-burn
   approach; the required burn time should be well under `fuel / fuel_rate`.
3. **Starting velocity is survivable**: even with full-burn from the start,
   the rocket can stop before impact.
4. **Safe speed is achievable**: the terminal velocity under optimal play
   should clearly fall below `safe_speed`.

A quick sanity check script:

```python
from main import LEVELS
for lv in LEVELS:
    ratio = lv.thrust_accel / lv.gravity
    burn_budget = lv.fuel / lv.fuel_rate
    print(f"{lv.name}: thrust/gravity={ratio:.2f}  burn_budget={burn_budget:.1f}s")
```
