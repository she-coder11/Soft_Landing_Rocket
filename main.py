"""
Soft-Landing Rocket
===================
A single-file arcade physics game built with Python 3 and Pygame.

Controls:
  SPACE / UP  – hold for thrust
  R           – restart level
  N           – next level (after a win)
  P           – pause / unpause
  Esc         – quit

Physics model: semi-implicit Euler integration, Moon-like gravity.
All physical constants are defined at the top of this file.
"""

from __future__ import annotations

import json
import math
import os
import random
import sys
from dataclasses import dataclass, field
from enum import Enum, auto
from pathlib import Path
from typing import List, Optional, Tuple

import pygame

# ---------------------------------------------------------------------------
# Constants – tweak these to change physics feel or visuals
# ---------------------------------------------------------------------------

# Display
SCREEN_W: int = 480
SCREEN_H: int = 720
FPS: int = 60
TITLE: str = "Soft-Landing Rocket"

# Physics
MAX_DT: float = 0.033          # clamp dt to avoid spiral-of-death at ~30 FPS

# Rocket geometry (pixels)
ROCKET_BODY_W: int = 22
ROCKET_BODY_H: int = 54
NOSE_H: int = 22
FIN_W: int = 14
FIN_H: int = 18
WINDOW_R: int = 6

# Camera
ROCKET_SCREEN_Y: float = 0.40  # rocket rests at this fraction of screen height
GROUND_H: int = 60             # height of the ground strip in pixels
PAD_W: int = 80                # landing-pad pixel width
PAD_H: int = 8

# HUD geometry
BAR_W: int = 16
ALT_BAR_X: int = 18
ALT_BAR_Y: int = 80
ALT_BAR_H: int = 560
SPEED_BAR_X: int = SCREEN_W - 40
SPEED_BAR_Y: int = 80
SPEED_BAR_H: int = 300
FUEL_BAR_X: int = SCREEN_W - 40
FUEL_BAR_Y: int = 420
FUEL_BAR_H: int = 220

# Scoring
MAX_STARS: int = 3

# Persistence
SCORES_FILE: Path = Path("scores.json")

# ---------------------------------------------------------------------------
# Colour palette
# ---------------------------------------------------------------------------

C_SKY        = (8,   10,  30)
C_GROUND     = (40,  50,  40)
C_PAD        = (200, 180, 60)
C_PAD_LIGHT  = (255, 240, 120)
C_ROCKET     = (210, 210, 220)
C_NOSE       = (230, 90,  60)
C_FIN        = (170, 170, 185)
C_WINDOW     = (120, 200, 255)
C_FLAME_CORE = (255, 240, 180)
C_FLAME_MID  = (255, 140, 30)
C_FLAME_OUT  = (200, 60,  10)
C_SMOKE      = (160, 160, 160)
C_WHITE      = (255, 255, 255)
C_GREEN      = (60,  220, 80)
C_AMBER      = (255, 180, 20)
C_RED        = (230, 50,  40)
C_MUTED      = (130, 140, 160)
C_STAR       = (220, 225, 255)
C_HUD_BG     = (20,  22,  40)
C_HUD_BORDER = (60,  65,  100)
C_DUST       = (180, 170, 130)
C_EXPLOSION  = (255, 120, 20)


# ---------------------------------------------------------------------------
# Level data
# ---------------------------------------------------------------------------

@dataclass
class Level:
    """All parameters that define one mission."""
    name: str
    hint: str
    altitude: float      # starting altitude in metres
    velocity: float      # starting downward velocity (m/s)
    fuel: float          # fuel units
    gravity: float       # downward accel (m/s²)
    thrust_accel: float  # upward accel while thrusting (m/s²)
    fuel_rate: float     # fuel units burned per second
    safe_speed: float    # maximum safe landing speed (m/s)
    pixels_per_metre: float = 4.0  # visual scale


LEVELS: List[Level] = [
    Level(
        name="Tutorial",
        hint="Hold SPACE to fire the engine and slow your descent.",
        altitude=300.0,
        velocity=0.0,
        fuel=200.0,
        gravity=1.6,
        thrust_accel=5.0,
        fuel_rate=8.0,
        safe_speed=2.5,
        pixels_per_metre=4.0,
    ),
    Level(
        name="Moon Landing",
        hint="Standard Moon gravity. Watch your fuel.",
        altitude=500.0,
        velocity=5.0,
        fuel=180.0,
        gravity=1.6,
        thrust_accel=4.0,
        fuel_rate=10.0,
        safe_speed=2.0,
        pixels_per_metre=3.5,
    ),
    Level(
        name="Fuel Crisis",
        hint="Very limited fuel — use short, controlled burns.",
        altitude=400.0,
        velocity=3.0,
        fuel=90.0,
        gravity=1.6,
        thrust_accel=4.0,
        fuel_rate=10.0,
        safe_speed=2.0,
        pixels_per_metre=3.5,
    ),
    Level(
        name="High Speed Entry",
        hint="You enter fast. Burn early!",
        altitude=600.0,
        velocity=18.0,
        fuel=200.0,
        gravity=1.6,
        thrust_accel=4.5,
        fuel_rate=12.0,
        safe_speed=2.0,
        pixels_per_metre=3.0,
    ),
    Level(
        name="Heavy World",
        hint="Strong gravity, tight fuel, strict speed limit. Stay calm.",
        altitude=450.0,
        velocity=8.0,
        fuel=130.0,
        gravity=3.7,
        thrust_accel=6.5,
        fuel_rate=15.0,
        safe_speed=1.5,
        pixels_per_metre=3.5,
    ),
]


# ---------------------------------------------------------------------------
# Particles
# ---------------------------------------------------------------------------

@dataclass
class Particle:
    x: float
    y: float
    vx: float
    vy: float
    radius: float
    color: Tuple[int, int, int]
    alpha: float        # 0-255
    fade_rate: float    # alpha lost per second
    shrink: bool = False


class ParticleSystem:
    """Manages a pool of short-lived particles for flames, dust, and debris."""

    def __init__(self) -> None:
        self.particles: List[Particle] = []

    def emit_flame(self, x: float, y: float, thrust_frac: float) -> None:
        """Spawn exhaust particles below the rocket nozzle."""
        count = random.randint(2, 4)
        for _ in range(count):
            speed = random.uniform(40, 100) * thrust_frac
            angle = math.radians(random.uniform(80, 100))  # mostly downward
            vx = math.cos(angle) * speed * random.choice([-1, 1]) * 0.3
            vy = math.sin(angle) * speed
            color = random.choice([C_FLAME_CORE, C_FLAME_MID, C_FLAME_OUT])
            self.particles.append(
                Particle(x, y, vx, vy,
                         radius=random.uniform(3, 7),
                         color=color,
                         alpha=220.0,
                         fade_rate=random.uniform(300, 500),
                         shrink=True)
            )

    def emit_smoke(self, x: float, y: float) -> None:
        """Sparse smoke puffs from the nozzle."""
        if random.random() > 0.3:
            return
        vx = random.uniform(-15, 15)
        vy = random.uniform(20, 60)
        self.particles.append(
            Particle(x, y, vx, vy,
                     radius=random.uniform(5, 10),
                     color=C_SMOKE,
                     alpha=120.0,
                     fade_rate=80.0,
                     shrink=False)
        )

    def emit_dust(self, x: float, y: float, count: int = 20) -> None:
        """Landing dust puff."""
        for _ in range(count):
            angle = random.uniform(math.pi, 2 * math.pi)  # upper hemisphere
            speed = random.uniform(10, 60)
            self.particles.append(
                Particle(x + random.uniform(-20, 20), y,
                         math.cos(angle) * speed,
                         math.sin(angle) * speed * 0.5,
                         radius=random.uniform(3, 8),
                         color=C_DUST,
                         alpha=200.0,
                         fade_rate=random.uniform(100, 200),
                         shrink=True)
            )

    def emit_explosion(self, x: float, y: float) -> None:
        """Crash explosion burst."""
        for _ in range(60):
            angle = random.uniform(0, 2 * math.pi)
            speed = random.uniform(20, 180)
            color = random.choice([C_EXPLOSION, C_FLAME_MID, C_FLAME_CORE, C_WHITE])
            self.particles.append(
                Particle(x, y,
                         math.cos(angle) * speed,
                         math.sin(angle) * speed,
                         radius=random.uniform(3, 10),
                         color=color,
                         alpha=255.0,
                         fade_rate=random.uniform(150, 350),
                         shrink=True)
            )

    def emit_debris(self, x: float, y: float) -> None:
        """Rocket debris pieces after crash."""
        for _ in range(12):
            angle = random.uniform(0, 2 * math.pi)
            speed = random.uniform(30, 120)
            self.particles.append(
                Particle(x, y,
                         math.cos(angle) * speed,
                         math.sin(angle) * speed - 60,
                         radius=random.uniform(4, 9),
                         color=C_ROCKET,
                         alpha=255.0,
                         fade_rate=random.uniform(80, 160),
                         shrink=False)
            )

    def update(self, dt: float) -> None:
        surviving = []
        for p in self.particles:
            p.x += p.vx * dt
            p.y += p.vy * dt
            p.vy += 60 * dt   # light gravity on particles
            p.alpha -= p.fade_rate * dt
            if p.shrink:
                p.radius -= p.radius * 2.0 * dt
            if p.alpha > 0 and p.radius > 0.5:
                surviving.append(p)
        self.particles = surviving

    def draw(self, surface: pygame.Surface) -> None:
        for p in self.particles:
            alpha = max(0, min(255, int(p.alpha)))
            color = (p.color[0], p.color[1], p.color[2])
            # Draw with per-surface alpha via a small temp surface
            r = max(1, int(p.radius))
            s = pygame.Surface((r * 2, r * 2), pygame.SRCALPHA)
            pygame.draw.circle(s, (*color, alpha), (r, r), r)
            surface.blit(s, (int(p.x) - r, int(p.y) - r))


# ---------------------------------------------------------------------------
# Rocket  (physics state + drawing)
# ---------------------------------------------------------------------------

class Rocket:
    """
    Physics state and visual representation of the player's rocket.

    Coordinate system:
      altitude  – metres above the ground (0 = touchdown)
      velocity  – positive means moving downward
    """

    def __init__(self, level: Level) -> None:
        self.level = level
        self.reset()

    def reset(self) -> None:
        lv = self.level
        self.altitude: float = lv.altitude    # metres
        self.velocity: float = lv.velocity    # m/s, positive = down
        self.fuel: float = lv.fuel
        self.thrusting: bool = False
        self.landed: bool = False
        self.crashed: bool = False
        self.thrust_frac: float = 0.0         # 0–1 for flame animation
        self.time_elapsed: float = 0.0

    def update(self, dt: float, thrust_key: bool) -> None:
        """Advance physics by dt seconds (semi-implicit Euler)."""
        if self.landed or self.crashed:
            return

        lv = self.level
        self.time_elapsed += dt

        # Thrust logic
        self.thrusting = thrust_key and self.fuel > 0
        if self.thrusting:
            thrust_accel = lv.thrust_accel
            self.fuel = max(0.0, self.fuel - lv.fuel_rate * dt)
            # Animate flame flicker
            self.thrust_frac = 0.8 + 0.2 * math.sin(self.time_elapsed * 30)
        else:
            thrust_accel = 0.0
            self.thrust_frac = 0.0

        # Semi-implicit Euler
        # net_accel: positive = downward
        net_accel = lv.gravity - thrust_accel
        self.velocity += net_accel * dt
        self.altitude -= self.velocity * dt  # altitude decreases as rocket descends

        # Landing / crash check
        if self.altitude <= 0.0:
            self.altitude = 0.0
            speed = abs(self.velocity)
            if speed <= lv.safe_speed:
                self.landed = True
                self.velocity = 0.0
            else:
                self.crashed = True

    # ------------------------------------------------------------------
    # Drawing
    # ------------------------------------------------------------------

    def draw(self, surface: pygame.Surface, screen_x: int, screen_y: int,
             particles: ParticleSystem) -> None:
        """Draw the rocket centred at (screen_x, screen_y)."""
        if self.crashed:
            return  # explosion replaces the rocket

        cx, cy = screen_x, screen_y

        # ---- Fins ----
        fin_top = cy + ROCKET_BODY_H // 2 - FIN_H
        fin_base = cy + ROCKET_BODY_H // 2
        left_fin = [
            (cx - ROCKET_BODY_W // 2, fin_top),
            (cx - ROCKET_BODY_W // 2 - FIN_W, fin_base),
            (cx - ROCKET_BODY_W // 2, fin_base),
        ]
        right_fin = [
            (cx + ROCKET_BODY_W // 2, fin_top),
            (cx + ROCKET_BODY_W // 2 + FIN_W, fin_base),
            (cx + ROCKET_BODY_W // 2, fin_base),
        ]
        pygame.draw.polygon(surface, C_FIN, left_fin)
        pygame.draw.polygon(surface, C_FIN, right_fin)

        # ---- Body ----
        body_rect = pygame.Rect(
            cx - ROCKET_BODY_W // 2,
            cy - ROCKET_BODY_H // 2,
            ROCKET_BODY_W,
            ROCKET_BODY_H,
        )
        pygame.draw.rect(surface, C_ROCKET, body_rect, border_radius=4)

        # ---- Nose cone ----
        nose_points = [
            (cx, cy - ROCKET_BODY_H // 2 - NOSE_H),
            (cx - ROCKET_BODY_W // 2, cy - ROCKET_BODY_H // 2),
            (cx + ROCKET_BODY_W // 2, cy - ROCKET_BODY_H // 2),
        ]
        pygame.draw.polygon(surface, C_NOSE, nose_points)

        # ---- Porthole window ----
        window_y = cy - ROCKET_BODY_H // 2 + 16
        pygame.draw.circle(surface, C_WINDOW, (cx, window_y), WINDOW_R)
        pygame.draw.circle(surface, C_WHITE, (cx, window_y), WINDOW_R, 1)

        # ---- Flame ----
        if self.thrusting:
            nozzle_x = cx
            nozzle_y = cy + ROCKET_BODY_H // 2
            self._draw_flame(surface, nozzle_x, nozzle_y)
            particles.emit_flame(nozzle_x, nozzle_y + 8, self.thrust_frac)
            particles.emit_smoke(nozzle_x, nozzle_y + 20)

    def _draw_flame(self, surface: pygame.Surface, x: int, y: int) -> None:
        """Draw a flickering layered flame polygon."""
        flicker = self.thrust_frac
        flame_h = int((24 + 16 * flicker) * flicker)
        flame_w = int(10 + 4 * flicker)

        # Outer flame
        outer = [
            (x, y + flame_h),
            (x - flame_w, y + flame_h // 3),
            (x - 4, y),
            (x + 4, y),
            (x + flame_w, y + flame_h // 3),
        ]
        pygame.draw.polygon(surface, C_FLAME_OUT, outer)

        # Mid flame
        mid_h = int(flame_h * 0.7)
        mid_w = int(flame_w * 0.6)
        mid = [
            (x, y + mid_h),
            (x - mid_w, y + mid_h // 3),
            (x - 3, y),
            (x + 3, y),
            (x + mid_w, y + mid_h // 3),
        ]
        pygame.draw.polygon(surface, C_FLAME_MID, mid)

        # Core
        core_h = int(flame_h * 0.4)
        core_w = int(flame_w * 0.3)
        core = [
            (x, y + core_h),
            (x - core_w, y + core_h // 3),
            (x - 2, y),
            (x + 2, y),
            (x + core_w, y + core_h // 3),
        ]
        pygame.draw.polygon(surface, C_FLAME_CORE, core)


# ---------------------------------------------------------------------------
# HUD
# ---------------------------------------------------------------------------

class HUD:
    """Renders instrument bars and numeric readouts."""

    def __init__(self) -> None:
        self.font_large = pygame.font.SysFont("consolas,monospace", 18, bold=True)
        self.font_small = pygame.font.SysFont("consolas,monospace", 13)
        self.font_banner = pygame.font.SysFont("consolas,monospace", 36, bold=True)
        self.font_sub    = pygame.font.SysFont("consolas,monospace", 20)
        self.font_star   = pygame.font.SysFont("consolas,monospace", 28, bold=True)

    # ------------------------------------------------------------------ bars

    def _draw_bar(
        self,
        surface: pygame.Surface,
        label: str,
        x: int, y: int, w: int, h: int,
        fraction: float,            # 0-1, amount filled
        bar_color: Tuple[int, int, int],
        show_marker: bool = False,
        marker_frac: float = 0.0,
    ) -> None:
        """Generic vertical bar with label."""
        # Background
        bg = pygame.Rect(x, y, w, h)
        pygame.draw.rect(surface, C_HUD_BG, bg, border_radius=3)
        pygame.draw.rect(surface, C_HUD_BORDER, bg, 1, border_radius=3)

        # Fill (from bottom up)
        fill_h = int(h * max(0.0, min(1.0, fraction)))
        if fill_h > 0:
            fill_rect = pygame.Rect(x, y + h - fill_h, w, fill_h)
            pygame.draw.rect(surface, bar_color, fill_rect, border_radius=2)

        # Label
        lbl = self.font_small.render(label, True, C_MUTED)
        surface.blit(lbl, (x + w // 2 - lbl.get_width() // 2, y + h + 4))

        # Optional marker line
        if show_marker:
            marker_y = y + int(h * (1.0 - marker_frac))
            pygame.draw.line(surface, C_WHITE,
                             (x - 2, marker_y), (x + w + 2, marker_y), 1)

    def draw_altitude_bar(self, surface: pygame.Surface,
                          fraction: float, rocket_frac: float) -> None:
        """Left bar: shows remaining altitude."""
        self._draw_bar(surface, "ALT",
                       ALT_BAR_X, ALT_BAR_Y, BAR_W, ALT_BAR_H,
                       fraction, C_GREEN)
        # Rocket marker icon on bar
        marker_y = ALT_BAR_Y + int(ALT_BAR_H * (1.0 - rocket_frac))
        pygame.draw.polygon(surface, C_NOSE, [
            (ALT_BAR_X + BAR_W + 2, marker_y),
            (ALT_BAR_X + BAR_W + 10, marker_y - 5),
            (ALT_BAR_X + BAR_W + 10, marker_y + 5),
        ])

    def draw_speed_bar(self, surface: pygame.Surface,
                       speed: float, max_speed: float,
                       safe_speed: float) -> None:
        """Right upper bar: descent speed."""
        fraction = min(1.0, speed / max_speed)
        safe_frac = safe_speed / max_speed

        # Color based on proximity to safe limit
        if speed <= safe_speed * 0.8:
            color = C_GREEN
        elif speed <= safe_speed:
            color = C_AMBER
        else:
            color = C_RED

        self._draw_bar(surface, "SPD",
                       SPEED_BAR_X, SPEED_BAR_Y, BAR_W, SPEED_BAR_H,
                       fraction, color,
                       show_marker=True, marker_frac=safe_frac)

    def draw_fuel_bar(self, surface: pygame.Surface,
                      fuel: float, max_fuel: float) -> None:
        """Right lower bar: fuel remaining."""
        fraction = fuel / max_fuel if max_fuel > 0 else 0.0
        color = C_RED if fraction < 0.2 else C_AMBER if fraction < 0.4 else C_GREEN
        self._draw_bar(surface, "FUEL",
                       FUEL_BAR_X, FUEL_BAR_Y, BAR_W, FUEL_BAR_H,
                       fraction, color)

    # ----------------------------------------------------------------- readouts

    def draw_readouts(self, surface: pygame.Surface,
                      altitude: float, speed: float, fuel: float) -> None:
        """Bottom-left numeric display."""
        panel_x, panel_y = 44, SCREEN_H - 90
        lines = [
            f"ALT  {altitude:6.1f} m",
            f"SPD  {speed:6.2f} m/s",
            f"FUEL {fuel:6.1f}",
        ]
        for i, line in enumerate(lines):
            txt = self.font_large.render(line, True, C_WHITE)
            surface.blit(txt, (panel_x, panel_y + i * 22))

    # --------------------------------------------------------------- banners

    def draw_level_intro(self, surface: pygame.Surface,
                         level: Level, level_index: int) -> None:
        """Full-screen overlay shown before the level starts."""
        overlay = pygame.Surface((SCREEN_W, SCREEN_H), pygame.SRCALPHA)
        overlay.fill((0, 0, 20, 200))
        surface.blit(overlay, (0, 0))

        title = self.font_banner.render(
            f"LEVEL {level_index + 1}: {level.name}", True, C_WHITE)
        surface.blit(title, (SCREEN_W // 2 - title.get_width() // 2,
                              SCREEN_H // 2 - 80))

        hint = self.font_sub.render(level.hint, True, C_MUTED)
        surface.blit(hint, (SCREEN_W // 2 - hint.get_width() // 2,
                             SCREEN_H // 2 - 20))

        stats = [
            f"Altitude  {level.altitude:.0f} m",
            f"Gravity   {level.gravity:.1f} m/s²",
            f"Fuel      {level.fuel:.0f}",
            f"Safe spd  {level.safe_speed:.1f} m/s",
        ]
        for i, s in enumerate(stats):
            t = self.font_small.render(s, True, C_MUTED)
            surface.blit(t, (SCREEN_W // 2 - 90, SCREEN_H // 2 + 30 + i * 18))

        prompt = self.font_sub.render("Press SPACE to launch", True, C_PAD_LIGHT)
        surface.blit(prompt, (SCREEN_W // 2 - prompt.get_width() // 2,
                               SCREEN_H // 2 + 130))

    def draw_win_banner(self, surface: pygame.Surface,
                        stars: int, score: int, best: int,
                        speed: float, fuel: float) -> None:
        """Result overlay for a successful landing."""
        overlay = pygame.Surface((SCREEN_W, SCREEN_H), pygame.SRCALPHA)
        overlay.fill((0, 10, 0, 180))
        surface.blit(overlay, (0, 0))

        title = self.font_banner.render("SUCCESSFUL LANDING", True, C_GREEN)
        surface.blit(title, (SCREEN_W // 2 - title.get_width() // 2, 180))

        stars_str = "★" * stars + "☆" * (MAX_STARS - stars)
        star_txt = self.font_star.render(stars_str, True, C_PAD_LIGHT)
        surface.blit(star_txt, (SCREEN_W // 2 - star_txt.get_width() // 2, 240))

        details = [
            f"Landing speed: {speed:.2f} m/s",
            f"Fuel remaining: {fuel:.1f}",
            f"Score: {score}",
            f"Best:  {best}",
        ]
        for i, d in enumerate(details):
            t = self.font_sub.render(d, True, C_WHITE)
            surface.blit(t, (SCREEN_W // 2 - t.get_width() // 2, 300 + i * 28))

        tip = self.font_small.render("N – next level   R – retry   Esc – quit",
                                     True, C_MUTED)
        surface.blit(tip, (SCREEN_W // 2 - tip.get_width() // 2, SCREEN_H - 60))

    def draw_crash_banner(self, surface: pygame.Surface,
                          impact_speed: float) -> None:
        """Result overlay for a crash."""
        overlay = pygame.Surface((SCREEN_W, SCREEN_H), pygame.SRCALPHA)
        overlay.fill((30, 0, 0, 180))
        surface.blit(overlay, (0, 0))

        title = self.font_banner.render("CRASHED", True, C_RED)
        surface.blit(title, (SCREEN_W // 2 - title.get_width() // 2, 220))

        impact = self.font_sub.render(
            f"Impact speed: {impact_speed:.2f} m/s", True, C_AMBER)
        surface.blit(impact, (SCREEN_W // 2 - impact.get_width() // 2, 290))

        tip = self.font_small.render("R – retry   Esc – quit", True, C_MUTED)
        surface.blit(tip, (SCREEN_W // 2 - tip.get_width() // 2, SCREEN_H - 60))

    def draw_pause(self, surface: pygame.Surface) -> None:
        overlay = pygame.Surface((SCREEN_W, SCREEN_H), pygame.SRCALPHA)
        overlay.fill((0, 0, 0, 140))
        surface.blit(overlay, (0, 0))
        txt = self.font_banner.render("PAUSED", True, C_WHITE)
        surface.blit(txt, (SCREEN_W // 2 - txt.get_width() // 2,
                           SCREEN_H // 2 - 20))
        tip = self.font_small.render("P – resume", True, C_MUTED)
        surface.blit(tip, (SCREEN_W // 2 - tip.get_width() // 2,
                           SCREEN_H // 2 + 30))

    def draw_menu(self, surface: pygame.Surface) -> None:
        """Title screen."""
        surface.fill(C_SKY)
        title = self.font_banner.render("SOFT-LANDING ROCKET", True, C_WHITE)
        surface.blit(title, (SCREEN_W // 2 - title.get_width() // 2, 160))

        sub = self.font_sub.render("An arcade physics game", True, C_MUTED)
        surface.blit(sub, (SCREEN_W // 2 - sub.get_width() // 2, 220))

        controls = [
            "SPACE / UP – Thrust",
            "R          – Restart",
            "N          – Next level",
            "P          – Pause",
            "Esc        – Quit",
        ]
        for i, c in enumerate(controls):
            t = self.font_small.render(c, True, C_MUTED)
            surface.blit(t, (SCREEN_W // 2 - 90, 300 + i * 22))

        start = self.font_sub.render("Press SPACE to start", True, C_PAD_LIGHT)
        surface.blit(start, (SCREEN_W // 2 - start.get_width() // 2,
                              SCREEN_H - 100))


# ---------------------------------------------------------------------------
# Camera / world-to-screen helper
# ---------------------------------------------------------------------------

class Camera:
    """Maps world altitude to screen Y coordinate."""

    def __init__(self, level: Level) -> None:
        self.level = level
        # The rocket should appear near the upper portion of the screen
        # when at altitude, then smoothly reveal the ground as it descends.

    def world_to_screen_y(self, altitude: float) -> int:
        """
        Returns the screen Y of the ground (y = 0 altitude).
        The rocket is then drawn at ground_screen_y - altitude_px.
        """
        ppm = self.level.pixels_per_metre
        rocket_target_y = int(SCREEN_H * ROCKET_SCREEN_Y)
        ground_screen_y = rocket_target_y + int(altitude * ppm)

        # Clamp so the ground doesn't fly off screen
        ground_min = SCREEN_H - GROUND_H - 10
        if ground_screen_y > ground_min:
            ground_screen_y = ground_min

        return ground_screen_y

    def ground_screen_y(self, altitude: float) -> int:
        return self.world_to_screen_y(altitude)


# ---------------------------------------------------------------------------
# Background: stars with parallax
# ---------------------------------------------------------------------------

class Starfield:
    """Two-layer parallax starfield drawn with pygame primitives."""

    def __init__(self) -> None:
        rng = random.Random(42)   # deterministic seed
        self.near: List[Tuple[int, int, int]] = [
            (rng.randint(0, SCREEN_W), rng.randint(0, SCREEN_H), rng.randint(1, 2))
            for _ in range(80)
        ]
        self.far: List[Tuple[int, int, int]] = [
            (rng.randint(0, SCREEN_W), rng.randint(0, SCREEN_H), 1)
            for _ in range(120)
        ]

    def draw(self, surface: pygame.Surface, altitude: float,
             max_altitude: float) -> None:
        """Draw stars; near layer shifts slightly with altitude for parallax."""
        parallax_offset = int((1.0 - altitude / max_altitude) * 40)
        for sx, sy, r in self.far:
            pygame.draw.circle(surface, C_STAR, (sx, (sy + parallax_offset // 2) % SCREEN_H), r)
        for sx, sy, r in self.near:
            pygame.draw.circle(surface, C_WHITE, (sx, (sy + parallax_offset) % SCREEN_H), r)


# ---------------------------------------------------------------------------
# Scoring utilities
# ---------------------------------------------------------------------------

def calculate_score(rocket: Rocket) -> Tuple[int, int]:
    """
    Returns (score, stars).
    Score rewards: low landing speed, remaining fuel, and quick time.
    """
    lv = rocket.level
    speed = abs(rocket.velocity)
    fuel_frac = rocket.fuel / lv.fuel if lv.fuel > 0 else 0.0

    # Speed component: 0-500 (500 = perfect near-zero touch)
    speed_score = max(0, int(500 * (1.0 - speed / lv.safe_speed)))

    # Fuel component: 0-300
    fuel_score = int(300 * fuel_frac)

    # Time component: bonus for finishing quickly (up to 200)
    time_bonus = max(0, int(200 - rocket.time_elapsed * 2))

    total = speed_score + fuel_score + time_bonus

    # Stars
    if total >= 800:
        stars = 3
    elif total >= 500:
        stars = 2
    else:
        stars = 1

    return total, stars


def load_best_scores() -> dict:
    if SCORES_FILE.exists():
        try:
            return json.loads(SCORES_FILE.read_text())
        except (json.JSONDecodeError, OSError):
            pass
    return {}


def save_best_scores(scores: dict) -> None:
    try:
        SCORES_FILE.write_text(json.dumps(scores, indent=2))
    except OSError:
        pass


# ---------------------------------------------------------------------------
# Game state machine
# ---------------------------------------------------------------------------

class GameState(Enum):
    MENU      = auto()
    INTRO     = auto()   # level intro card
    PLAYING   = auto()
    PAUSED    = auto()
    WON       = auto()
    CRASHED   = auto()


class Game:
    """
    Top-level game object.  Owns the Pygame window, event loop, and all
    game subsystems.  Drives a simple state machine:

        MENU → INTRO → PLAYING → WON / CRASHED
                  ↑                    |
                  └────────────────────┘  (R / N)
    """

    def __init__(self) -> None:
        pygame.init()
        self.screen = pygame.display.set_mode((SCREEN_W, SCREEN_H))
        pygame.display.set_caption(TITLE)
        self.clock = pygame.time.Clock()

        self.state = GameState.MENU
        self.level_index: int = 0

        self.best_scores: dict = load_best_scores()
        self.particles = ParticleSystem()
        self.starfield  = Starfield()
        self.hud        = HUD()

        # Set when we enter a level
        self.rocket:   Optional[Rocket]  = None
        self.camera:   Optional[Camera]  = None

        # Result state (set on win/crash)
        self.final_score: int = 0
        self.final_stars: int = 0
        self.impact_speed: float = 0.0

        # Screen-shake state
        self.shake_timer: float = 0.0
        self.shake_mag:   int   = 0

    # ----------------------------------------------------------------- helpers

    def _current_level(self) -> Level:
        return LEVELS[self.level_index]

    def _best_key(self) -> str:
        return str(self.level_index)

    def _enter_level(self, index: int) -> None:
        self.level_index = index % len(LEVELS)
        self.particles.particles.clear()
        lv = self._current_level()
        self.rocket = Rocket(lv)
        self.camera = Camera(lv)
        self.state  = GameState.INTRO

    def _start_shake(self, duration: float = 0.6, magnitude: int = 10) -> None:
        self.shake_timer = duration
        self.shake_mag   = magnitude

    # ------------------------------------------------------------------ loop

    def run(self) -> None:
        running = True
        while running:
            dt = min(self.clock.tick(FPS) / 1000.0, MAX_DT)

            # Screen-shake countdown
            if self.shake_timer > 0:
                self.shake_timer -= dt

            # ---- Events ----
            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    running = False
                elif event.type == pygame.KEYDOWN:
                    if not self._handle_keydown(event.key):
                        running = False

            # ---- Update ----
            self._update(dt)

            # ---- Draw ----
            self._draw()

            # Apply screen-shake offset
            if self.shake_timer > 0:
                shake_x = random.randint(-self.shake_mag, self.shake_mag)
                shake_y = random.randint(-self.shake_mag, self.shake_mag)
                self.screen.scroll(shake_x, shake_y)

            pygame.display.flip()

        save_best_scores(self.best_scores)
        pygame.quit()
        sys.exit()

    # ------------------------------------------------------------------ input

    def _handle_keydown(self, key: int) -> bool:
        """Returns False if the game should quit."""
        if key == pygame.K_ESCAPE:
            return False

        if self.state == GameState.MENU:
            if key == pygame.K_SPACE:
                self._enter_level(0)

        elif self.state == GameState.INTRO:
            if key in (pygame.K_SPACE, pygame.K_RETURN):
                self.state = GameState.PLAYING

        elif self.state == GameState.PLAYING:
            if key == pygame.K_p:
                self.state = GameState.PAUSED
            elif key == pygame.K_r:
                self._enter_level(self.level_index)

        elif self.state == GameState.PAUSED:
            if key == pygame.K_p:
                self.state = GameState.PLAYING
            elif key == pygame.K_r:
                self._enter_level(self.level_index)

        elif self.state == GameState.WON:
            if key == pygame.K_n:
                self._enter_level(self.level_index + 1)
            elif key == pygame.K_r:
                self._enter_level(self.level_index)

        elif self.state == GameState.CRASHED:
            if key == pygame.K_r:
                self._enter_level(self.level_index)

        return True

    # ----------------------------------------------------------------- update

    def _update(self, dt: float) -> None:
        if self.state != GameState.PLAYING:
            self.particles.update(dt)
            return

        assert self.rocket is not None

        # Thrust input
        keys = pygame.key.get_pressed()
        thrust = keys[pygame.K_SPACE] or keys[pygame.K_UP]

        prev_crashed = self.rocket.crashed
        prev_landed  = self.rocket.landed

        self.rocket.update(dt, thrust)
        self.particles.update(dt)

        # Transition: just landed
        if self.rocket.landed and not prev_landed:
            self._on_land()

        # Transition: just crashed
        if self.rocket.crashed and not prev_crashed:
            self._on_crash()

    def _on_land(self) -> None:
        assert self.rocket is not None and self.camera is not None
        score, stars = calculate_score(self.rocket)

        # Update best score
        key = self._best_key()
        best = self.best_scores.get(key, 0)
        if score > best:
            self.best_scores[key] = score
            save_best_scores(self.best_scores)

        self.final_score = score
        self.final_stars = stars

        # Dust puff
        gsy = self.camera.ground_screen_y(0) - PAD_H
        self.particles.emit_dust(SCREEN_W // 2, gsy)
        self.state = GameState.WON

    def _on_crash(self) -> None:
        assert self.rocket is not None and self.camera is not None
        self.impact_speed = abs(self.rocket.velocity)
        gsy = self.camera.ground_screen_y(0)
        self.particles.emit_explosion(SCREEN_W // 2, gsy - 20)
        self.particles.emit_debris(SCREEN_W // 2, gsy - 20)
        self._start_shake(duration=0.7, magnitude=12)
        self.state = GameState.CRASHED

    # ------------------------------------------------------------------- draw

    def _draw(self) -> None:
        self.screen.fill(C_SKY)

        if self.state == GameState.MENU:
            self.hud.draw_menu(self.screen)
            return

        assert self.rocket is not None and self.camera is not None
        lv = self._current_level()

        alt = self.rocket.altitude
        gsy = self.camera.ground_screen_y(alt)     # screen Y of ground surface
        rocket_sx = SCREEN_W // 2
        rocket_sy = gsy - int(alt * lv.pixels_per_metre) - ROCKET_BODY_H // 2

        # ---- Sky / stars ----
        self.starfield.draw(self.screen, alt, lv.altitude)

        # ---- Ground strip ----
        ground_rect = pygame.Rect(0, gsy, SCREEN_W, SCREEN_H - gsy)
        pygame.draw.rect(self.screen, C_GROUND, ground_rect)

        # ---- Landing pad ----
        pad_x = SCREEN_W // 2 - PAD_W // 2
        pad_rect = pygame.Rect(pad_x, gsy - PAD_H, PAD_W, PAD_H)
        pygame.draw.rect(self.screen, C_PAD, pad_rect, border_radius=2)
        # Blinking edge lights
        t = pygame.time.get_ticks() / 1000.0
        light_on = int(t * 2) % 2 == 0
        if light_on:
            pygame.draw.circle(self.screen, C_PAD_LIGHT,
                               (pad_x + 4, gsy - PAD_H // 2), 3)
            pygame.draw.circle(self.screen, C_PAD_LIGHT,
                               (pad_x + PAD_W - 4, gsy - PAD_H // 2), 3)

        # ---- Particles ----
        self.particles.draw(self.screen)

        # ---- Rocket ----
        self.rocket.draw(self.screen, rocket_sx, rocket_sy, self.particles)

        # ---- HUD ----
        if self.state not in (GameState.WON, GameState.CRASHED):
            alt_frac    = alt / lv.altitude
            rocket_frac = 1.0 - alt_frac
            self.hud.draw_altitude_bar(self.screen, alt_frac, rocket_frac)

            speed = abs(self.rocket.velocity)
            max_display_speed = max(lv.safe_speed * 3, 10.0)
            self.hud.draw_speed_bar(self.screen, speed,
                                    max_display_speed, lv.safe_speed)
            self.hud.draw_fuel_bar(self.screen, self.rocket.fuel, lv.fuel)
            self.hud.draw_readouts(self.screen, alt, speed, self.rocket.fuel)

            # Level name top-centre
            font = self.hud.font_small
            lvl_txt = font.render(
                f"LEVEL {self.level_index + 1}  {lv.name}", True, C_MUTED)
            self.screen.blit(lvl_txt,
                             (SCREEN_W // 2 - lvl_txt.get_width() // 2, 8))

        # ---- Overlays ----
        if self.state == GameState.INTRO:
            self.hud.draw_level_intro(self.screen, lv, self.level_index)

        elif self.state == GameState.PAUSED:
            self.hud.draw_pause(self.screen)

        elif self.state == GameState.WON:
            best = self.best_scores.get(self._best_key(), self.final_score)
            self.hud.draw_win_banner(
                self.screen,
                self.final_stars, self.final_score, best,
                abs(self.rocket.velocity), self.rocket.fuel,
            )

        elif self.state == GameState.CRASHED:
            self.hud.draw_crash_banner(self.screen, self.impact_speed)


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

def main() -> None:
    game = Game()
    game.run()


if __name__ == "__main__":
    main()
