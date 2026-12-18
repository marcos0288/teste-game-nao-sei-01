"""
roguelike01.teste (app.py)  —  versão melhorada
Arquivo único combinando:
- Streamlit + Pandas + HTML5 Canvas jogável no navegador
- Pygame-CE (janela nativa 2D)
- Panda3D (modo 3D opcional via --mode panda3d)

Controles (todos os modos):
  Setas ........ mover            A ........... atirar (mira automática no inimigo mais próximo)
  S / Espaço ... dash (invulnerável por instantes)
  P ............ pausar           B ........... reiniciar
  1 / 2 / 3 .... escolher carta de level up (Pygame/Canvas também aceitam clique)

Novidades:
- Mira automática, dash com recarga, invulnerabilidade após dano
- 6 tipos de inimigos (comum, veloz, tanque, brutamontes, caçador e flagelo)
- Dificuldade crescente por tempo e abates (a cada 5 abates, spawn acelera sem limite fixo)
- Gemas de XP com ímã de coleta; XP necessário por nível cresce
- 8 upgrades (cartas sem repetição), com limite de acúmulo
- Partículas, tremor de tela, pontuação e recorde salvo
- Pygame com cartas legíveis, barras, pausa e tela de fim de jogo
- Panda3D agora é um jogo 3D completo (visão aérea)
"""

from __future__ import annotations

import json
import math
import os
import random
import subprocess
import sys
import time
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

# ----------------------------------------------------------------------------
# Configuração única (Python e JavaScript leem os mesmos números)
# ----------------------------------------------------------------------------
CONFIG: dict = {
    "width": 900,
    "height": 600,
    "player": {
        "hp": 10,
        "dmg": 1,
        "atk_speed": 2.0,
        "speed": 260.0,
        "radius": 16,
        "iframes": 0.6,
        "bullet_speed": 560.0,
        "magnet": 70.0,
        "dash_speed": 720.0,
        "dash_time": 0.16,
        "dash_cd": 1.4,
    },
    "xp_base": 8,
    "xp_step": 2,
    "spawn": {"start": 4.0, "min": 0.8, "decay": 0.985, "max_mobs": 80},
    "mobs": {
        "grunt": {"name": "Comum", "hp": 2, "speed": 95.0, "radius": 18, "dmg": 1,
                  "xp": 1, "unlock": 0, "weight": 6, "color": "#dc4650"},
        "runner": {"name": "Veloz", "hp": 1, "speed": 165.0, "radius": 12, "dmg": 1,
                   "xp": 1, "unlock": 25, "weight": 3, "color": "#ff9f43"},
        "tank": {"name": "Tanque", "hp": 8, "speed": 58.0, "radius": 26, "dmg": 2,
                 "xp": 3, "unlock": 50, "weight": 2, "color": "#8e6bd8"},
        "brute": {"name": "Brutamontes", "hp": 16, "speed": 48.0, "radius": 30, "dmg": 3,
                  "xp": 6, "unlock": 90, "weight": 2, "color": "#b84fdb"},
        "hunter": {"name": "Caçador", "hp": 10, "speed": 145.0, "radius": 16, "dmg": 2,
                   "xp": 5, "unlock": 150, "weight": 2, "color": "#e67e22"},
        "overlord": {"name": "Flagelo", "hp": 30, "speed": 72.0, "radius": 34, "dmg": 4,
                     "xp": 12, "unlock": 240, "weight": 1, "color": "#e84363"},
    },
    "upgrades": [
        {"id": "dmg", "title": "+1 de Dano", "desc": "Cada tiro causa +1 de dano.", "max": 99},
        {"id": "hp", "title": "+5 de Vida", "desc": "Vida máxima +5 e cura +5.", "max": 99},
        {"id": "spd", "title": "+1 Vel. de Ataque", "desc": "+1 tiro por segundo.", "max": 99},
        {"id": "move", "title": "+10% Movimento", "desc": "Você anda mais rápido.", "max": 6},
        {"id": "multi", "title": "Tiro Extra", "desc": "Dispara +1 projétil em leque.", "max": 4},
        {"id": "pierce", "title": "Perfuração", "desc": "Tiros atravessam +1 inimigo.", "max": 4},
        {"id": "regen", "title": "Regeneração", "desc": "Recupera 1 de vida a cada 4s.", "max": 5},
        {"id": "magnet", "title": "Ímã de XP", "desc": "Atrai gemas de mais longe.", "max": 5},
    ],
}

WIDTH: int = CONFIG["width"]
HEIGHT: int = CONFIG["height"]
PL: dict = CONFIG["player"]
UPGRADE_POOL: List[dict] = CONFIG["upgrades"]
MOB_TYPES: Dict[str, dict] = CONFIG["mobs"]

SPREAD = 0.16  # abertura (rad) entre projéteis do tiro múltiplo


def hex_to_rgb(h: str) -> Tuple[int, int, int]:
    h = h.lstrip("#")
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)


# ----------------------------------------------------------------------------
# Recorde (arquivo local)
# ----------------------------------------------------------------------------
def _best_path() -> str:
    return os.environ.get("ROGUELIKE_BEST_FILE") or os.path.join(
        os.path.expanduser("~"), ".roguelike01_best.json"
    )


def load_best() -> int:
    try:
        with open(_best_path(), "r", encoding="utf-8") as fh:
            return int(json.load(fh).get("best", 0))
    except Exception:
        return 0


def save_best(value: int) -> None:
    try:
        with open(_best_path(), "w", encoding="utf-8") as fh:
            json.dump({"best": int(value)}, fh)
    except Exception:
        pass


# ----------------------------------------------------------------------------
# Entidades
# ----------------------------------------------------------------------------
@dataclass
class Bullet:
    x: float
    y: float
    vx: float
    vy: float
    damage: int
    pierce: int = 0
    radius: int = 5
    hit: set = field(default_factory=set)


@dataclass
class Mob:
    kind: str
    x: float
    y: float
    hp: int
    max_hp: int
    speed: float
    radius: int
    dmg: int
    xp: int
    color: Tuple[int, int, int]
    flash: float = 0.0


@dataclass
class Gem:
    x: float
    y: float
    value: int = 1
    radius: int = 6


@dataclass
class Particle:
    x: float
    y: float
    vx: float
    vy: float
    life: float
    max_life: float
    color: Tuple[int, int, int]


# ----------------------------------------------------------------------------
# Lógica do jogo (usada por Pygame e Panda3D)
# ----------------------------------------------------------------------------
@dataclass
class GameState:
    player_x: float = WIDTH / 2
    player_y: float = HEIGHT / 2
    player_radius: int = PL["radius"]
    move_speed: float = PL["speed"]
    last_move: Tuple[float, float] = (1.0, 0.0)
    aim_dir: Tuple[float, float] = (1.0, 0.0)

    hp: int = PL["hp"]
    max_hp: int = PL["hp"]
    damage: int = PL["dmg"]
    attack_speed: float = PL["atk_speed"]
    multishot: int = 1
    pierce: int = 0
    regen: float = 0.0
    regen_acc: float = 0.0
    magnet: float = PL["magnet"]
    stacks: Dict[str, int] = field(default_factory=dict)

    xp: int = 0
    level: int = 1
    kills: int = 0
    elapsed_time: float = 0.0
    score: int = 0
    best: int = field(default_factory=load_best)

    spawn_timer: float = 0.0
    fire_timer: float = 0.0
    iframes: float = 0.0
    dash_timer: float = 0.0
    dash_cd: float = 0.0
    dash_dir: Tuple[float, float] = (1.0, 0.0)
    shake: float = 0.0

    bullets: List[Bullet] = field(default_factory=list)
    mobs: List[Mob] = field(default_factory=list)
    gems: List[Gem] = field(default_factory=list)
    particles: List[Particle] = field(default_factory=list)

    game_over: bool = False
    paused: bool = False
    choosing_upgrade: bool = False
    pending_levels: int = 0
    current_cards: List[dict] = field(default_factory=list)

    def __post_init__(self) -> None:
        for _ in range(2):
            self.spawn_mob()

    # ---- utilidades ------------------------------------------------------
    def reset(self) -> None:
        fresh = GameState()
        for k, v in fresh.__dict__.items():
            setattr(self, k, v)

    def toggle_pause(self) -> None:
        if not self.game_over and not self.choosing_upgrade:
            self.paused = not self.paused

    @property
    def xp_needed(self) -> int:
        return CONFIG["xp_base"] + (self.level - 1) * CONFIG["xp_step"]

    @property
    def spawn_interval(self) -> float:
        sp = CONFIG["spawn"]
        # A cada 5 abates, o intervalo diminui 2,5%; o divisor cresce sem limite.
        time_interval = max(sp["min"], sp["start"] * (sp["decay"] ** self.elapsed_time))
        kill_tiers = self.kills // 5
        return time_interval / (1.0 + kill_tiers * 0.025)

    @property
    def dash_ready(self) -> bool:
        return self.dash_cd <= 0 and self.dash_timer <= 0

    def burst(self, x: float, y: float, color: Tuple[int, int, int], n: int = 8, speed: float = 160.0) -> None:
        for _ in range(n):
            ang = random.uniform(0, math.tau)
            sp = random.uniform(0.3, 1.0) * speed
            life = random.uniform(0.25, 0.55)
            self.particles.append(Particle(x, y, math.cos(ang) * sp, math.sin(ang) * sp, life, life, color))

    # ---- inimigos --------------------------------------------------------
    def _pick_kind(self) -> str:
        names = [k for k, m in MOB_TYPES.items() if self.elapsed_time >= m["unlock"]]
        weights = [MOB_TYPES[k]["weight"] for k in names]
        return random.choices(names, weights)[0]

    def spawn_mob(self) -> None:
        if len(self.mobs) >= CONFIG["spawn"]["max_mobs"]:
            return
        kind = self._pick_kind()
        t = MOB_TYPES[kind]
        margin = 20
        x = y = margin
        for _ in range(12):  # evita nascer em cima do jogador
            side = random.choice(["top", "bottom", "left", "right"])
            if side == "top":
                x, y = random.uniform(margin, WIDTH - margin), margin
            elif side == "bottom":
                x, y = random.uniform(margin, WIDTH - margin), HEIGHT - margin
            elif side == "left":
                x, y = margin, random.uniform(margin, HEIGHT - margin)
            else:
                x, y = WIDTH - margin, random.uniform(margin, HEIGHT - margin)
            if math.hypot(x - self.player_x, y - self.player_y) > 220:
                break
        scale = int(self.elapsed_time / (60 if kind in ("tank", "brute", "overlord") else 90))
        hp = t["hp"] + scale
        self.mobs.append(Mob(kind, x, y, hp, hp, t["speed"], t["radius"], t["dmg"], t["xp"], hex_to_rgb(t["color"])))

    # ---- combate ---------------------------------------------------------
    def aim_vector(self) -> Tuple[float, float]:
        best_d, target = 1e18, None
        for m in self.mobs:
            d = (m.x - self.player_x) ** 2 + (m.y - self.player_y) ** 2
            if d < best_d:
                best_d, target = d, m
        if target is not None:
            dx, dy = target.x - self.player_x, target.y - self.player_y
            length = math.hypot(dx, dy) or 1.0
            return dx / length, dy / length
        return self.last_move

    def shoot(self) -> None:
        if self.fire_timer > 0 or self.game_over or self.choosing_upgrade or self.paused:
            return
        ax, ay = self.aim_vector()
        self.aim_dir = (ax, ay)
        base = math.atan2(ay, ax)
        n = self.multishot
        for i in range(n):
            ang = base + (i - (n - 1) / 2) * SPREAD
            nx, ny = math.cos(ang), math.sin(ang)
            self.bullets.append(
                Bullet(
                    x=self.player_x + nx * (self.player_radius + 6),
                    y=self.player_y + ny * (self.player_radius + 6),
                    vx=nx * PL["bullet_speed"],
                    vy=ny * PL["bullet_speed"],
                    damage=self.damage,
                    pierce=self.pierce,
                )
            )
        self.fire_timer = 1.0 / max(self.attack_speed, 0.1)

    def _kill_mob(self, mob: Mob) -> None:
        self.mobs.remove(mob)
        self.kills += 1
        self.gems.append(Gem(mob.x, mob.y, mob.xp))
        self.burst(mob.x, mob.y, mob.color, 12, 220)

    def _add_xp(self, amount: int) -> None:
        self.xp += amount
        while self.xp >= self.xp_needed:
            self.xp -= self.xp_needed
            self.level += 1
            self.pending_levels += 1
        if self.pending_levels > 0 and not self.choosing_upgrade:
            self.open_level_up()

    # ---- cartas ----------------------------------------------------------
    def open_level_up(self) -> None:
        avail = [u for u in UPGRADE_POOL if self.stacks.get(u["id"], 0) < u["max"]]
        if not avail:  # tudo no máximo: só cura
            self.pending_levels = 0
            self.hp = min(self.max_hp, self.hp + 3)
            return
        self.pending_levels -= 1
        self.choosing_upgrade = True
        self.current_cards = random.sample(avail, min(3, len(avail)))

    def apply_upgrade(self, card_index: int) -> None:
        if not self.choosing_upgrade or not (0 <= card_index < len(self.current_cards)):
            return
        uid = self.current_cards[card_index]["id"]
        self.stacks[uid] = self.stacks.get(uid, 0) + 1
        if uid == "dmg":
            self.damage += 1
        elif uid == "hp":
            self.max_hp += 5
            self.hp += 5
        elif uid == "spd":
            self.attack_speed += 1.0
        elif uid == "move":
            self.move_speed *= 1.10
        elif uid == "multi":
            self.multishot += 1
        elif uid == "pierce":
            self.pierce += 1
        elif uid == "regen":
            self.regen += 0.25
        elif uid == "magnet":
            self.magnet += 40.0
        self.choosing_upgrade = False
        self.current_cards = []
        if self.pending_levels > 0:
            self.open_level_up()

    # ---- fim de jogo -----------------------------------------------------
    def _die(self) -> None:
        self.hp = 0
        self.game_over = True
        self.shake = 14.0
        self.score = self.kills * 10 + int(self.elapsed_time)
        if self.score > self.best:
            self.best = self.score
            save_best(self.best)

    # ---- laço principal --------------------------------------------------
    def _update_effects(self, dt: float) -> None:
        self.shake = max(0.0, self.shake - dt * 30.0)
        for p in self.particles:
            p.x += p.vx * dt
            p.y += p.vy * dt
            p.life -= dt
        self.particles = [p for p in self.particles if p.life > 0]

    def update(self, dt: float, move_x: float, move_y: float, shooting: bool, dash: bool = False) -> None:
        dt = min(dt, 0.05)
        if self.paused:
            return
        self._update_effects(dt)
        if self.game_over or self.choosing_upgrade:
            return

        self.elapsed_time += dt
        self.score = self.kills * 10 + int(self.elapsed_time)
        self.fire_timer = max(0.0, self.fire_timer - dt)
        self.iframes = max(0.0, self.iframes - dt)
        self.dash_cd = max(0.0, self.dash_cd - dt)

        # movimento / dash
        moving = move_x != 0 or move_y != 0
        nx = ny = 0.0
        if moving:
            length = math.hypot(move_x, move_y)
            nx, ny = move_x / length, move_y / length
            self.last_move = (nx, ny)
        if dash and self.dash_ready:
            self.dash_dir = (nx, ny) if moving else self.last_move
            self.dash_timer = PL["dash_time"]
            self.dash_cd = PL["dash_cd"]
            self.iframes = max(self.iframes, PL["dash_time"] + 0.1)
            self.burst(self.player_x, self.player_y, (120, 220, 255), 10, 120)
        if self.dash_timer > 0:
            self.dash_timer -= dt
            vx, vy = self.dash_dir[0] * PL["dash_speed"], self.dash_dir[1] * PL["dash_speed"]
        elif moving:
            vx, vy = nx * self.move_speed, ny * self.move_speed
        else:
            vx = vy = 0.0
        r = self.player_radius
        self.player_x = max(r, min(WIDTH - r, self.player_x + vx * dt))
        self.player_y = max(r, min(HEIGHT - r, self.player_y + vy * dt))

        if shooting:
            self.shoot()

        # regeneração
        if self.regen > 0 and self.hp < self.max_hp:
            self.regen_acc += self.regen * dt
            if self.regen_acc >= 1.0:
                self.regen_acc -= 1.0
                self.hp += 1

        # spawn
        self.spawn_timer += dt
        spawned_this_frame = 0
        while self.spawn_timer >= self.spawn_interval and spawned_this_frame < 8:
            self.spawn_timer -= self.spawn_interval
            self.spawn_mob()
            spawned_this_frame += 1

        # projéteis
        alive: List[Bullet] = []
        for b in self.bullets:
            b.x += b.vx * dt
            b.y += b.vy * dt
            if not (0 <= b.x <= WIDTH and 0 <= b.y <= HEIGHT):
                continue
            consumed = False
            for mob in self.mobs:
                if id(mob) in b.hit:
                    continue
                if math.hypot(b.x - mob.x, b.y - mob.y) <= b.radius + mob.radius:
                    b.hit.add(id(mob))
                    mob.hp -= b.damage
                    mob.flash = 0.08
                    self.burst(b.x, b.y, (255, 220, 120), 3, 90)
                    if mob.hp <= 0:
                        self._kill_mob(mob)
                    if b.pierce > 0:
                        b.pierce -= 1
                    else:
                        consumed = True
                    break
            if not consumed:
                alive.append(b)
        self.bullets = alive

        # inimigos
        for mob in self.mobs:
            mob.flash = max(0.0, mob.flash - dt)
            dx, dy = self.player_x - mob.x, self.player_y - mob.y
            dist = math.hypot(dx, dy) or 1.0
            mob.x += dx / dist * mob.speed * dt
            mob.y += dy / dist * mob.speed * dt
        for i, a in enumerate(self.mobs):  # separação simples
            for b in self.mobs[i + 1:]:
                ddx, ddy = b.x - a.x, b.y - a.y
                d = math.hypot(ddx, ddy) or 0.01
                min_d = a.radius + b.radius
                if d < min_d:
                    push = (min_d - d) / 2
                    ux, uy = ddx / d, ddy / d
                    a.x -= ux * push
                    a.y -= uy * push
                    b.x += ux * push
                    b.y += uy * push
        if self.iframes <= 0:
            for mob in self.mobs:
                if math.hypot(self.player_x - mob.x, self.player_y - mob.y) <= self.player_radius + mob.radius:
                    self.hp -= mob.dmg
                    self.iframes = PL["iframes"]
                    self.shake = 8.0
                    self.burst(self.player_x, self.player_y, (255, 90, 90), 10, 200)
                    if self.hp <= 0:
                        self._die()
                    break

        # gemas
        remaining: List[Gem] = []
        for g in self.gems:
            dx, dy = self.player_x - g.x, self.player_y - g.y
            d = math.hypot(dx, dy) or 1.0
            if d <= self.player_radius + g.radius:
                self._add_xp(g.value)
                continue
            if d <= self.magnet:
                g.x += dx / d * 420.0 * dt
                g.y += dy / d * 420.0 * dt
            remaining.append(g)
        self.gems = remaining


# ----------------------------------------------------------------------------
# Detecção de ambiente
# ----------------------------------------------------------------------------
def _has_display() -> bool:
    return bool(os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY"))


def is_streamlit_runtime() -> bool:
    if os.environ.get("ROGUELIKE_FORCE_STREAMLIT") == "1":
        return True
    try:
        from streamlit.runtime.scriptrunner import is_running_with_streamlit

        return bool(is_running_with_streamlit())
    except Exception:
        return False


# ----------------------------------------------------------------------------
# Versão HTML5 Canvas (roda dentro do Streamlit)
# ----------------------------------------------------------------------------
_CANVAS_TEMPLATE = r"""
<div style="display:flex;flex-direction:column;align-items:center;gap:8px;font-family:monospace;color:#eee;">
  <canvas id="game" width="__W__" height="__H__" tabindex="0"
          style="background:#16181e;border:2px solid #353a4a;border-radius:8px;max-width:100%;outline:none;"></canvas>
  <div style="font-size:13px;color:#b8c0d4;text-align:center;">
    Clique no jogo para focar • Setas: mover • A: atirar (mira automática) • S/Espaço: dash •
    P: pausar • B: reiniciar • 1/2/3 ou clique: carta
  </div>
</div>
<script>
(() => {
  const C = __CONFIG__;
  const P = C.player;
  const canvas = document.getElementById("game");
  const ctx = canvas.getContext("2d");
  const W = C.width, H = C.height;
  const SPREAD = 0.16;

  let best = 0;
  try { best = parseInt(localStorage.getItem("rl01_best") || "0") || 0; } catch (e) {}
  function saveBest() { try { localStorage.setItem("rl01_best", String(best)); } catch (e) {} }

  let S;
  function newState() {
    const s = {
      px: W / 2, py: H / 2, pr: P.radius, speed: P.speed, lastX: 1, lastY: 0, aimX: 1, aimY: 0,
      hp: P.hp, maxHp: P.hp, dmg: P.dmg, atk: P.atk_speed, multi: 1, pierce: 0, regen: 0, regenAcc: 0,
      magnet: P.magnet, stacks: {},
      xp: 0, level: 1, kills: 0, t: 0, score: 0,
      spawnT: 0, fireT: 0, iframes: 0, dashT: 0, dashCd: 0, dashX: 1, dashY: 0, shake: 0,
      bullets: [], mobs: [], gems: [], parts: [],
      gameOver: false, paused: false, choosing: false, pending: 0, cards: []
    };
    return s;
  }
  function reset() { S = newState(); spawnMob(); spawnMob(); }

  const xpNeeded = () => C.xp_base + (S.level - 1) * C.xp_step;
  const spawnInterval = () => {
    const timeInterval = Math.max(C.spawn.min, C.spawn.start * Math.pow(C.spawn.decay, S.t));
    const killTiers = Math.floor(S.kills / 5);
    return timeInterval / (1 + killTiers * 0.025);
  };

  function burst(x, y, color, n, sp) {
    for (let i = 0; i < n; i++) {
      const a = Math.random() * Math.PI * 2, v = (0.3 + Math.random() * 0.7) * sp;
      const life = 0.25 + Math.random() * 0.3;
      S.parts.push({ x, y, vx: Math.cos(a) * v, vy: Math.sin(a) * v, life, max: life, color });
    }
  }

  function pickKind() {
    const names = Object.keys(C.mobs).filter(k => S.t >= C.mobs[k].unlock);
    let total = 0; names.forEach(k => total += C.mobs[k].weight);
    let r = Math.random() * total;
    for (const k of names) { r -= C.mobs[k].weight; if (r <= 0) return k; }
    return names[0];
  }

  function spawnMob() {
    if (S.mobs.length >= C.spawn.max_mobs) return;
    const kind = pickKind(), t = C.mobs[kind], m = 20;
    let x = m, y = m;
    for (let i = 0; i < 12; i++) {
      const side = Math.floor(Math.random() * 4);
      if (side === 0) { x = Math.random() * (W - 2 * m) + m; y = m; }
      if (side === 1) { x = Math.random() * (W - 2 * m) + m; y = H - m; }
      if (side === 2) { x = m; y = Math.random() * (H - 2 * m) + m; }
      if (side === 3) { x = W - m; y = Math.random() * (H - 2 * m) + m; }
      if (Math.hypot(x - S.px, y - S.py) > 220) break;
    }
    const hp = t.hp + Math.floor(S.t / (["tank", "brute", "overlord"].includes(kind) ? 60 : 90));
    S.mobs.push({ kind, x, y, hp, maxHp: hp, speed: t.speed, r: t.radius, dmg: t.dmg, xp: t.xp, color: t.color, flash: 0 });
  }

  function aimVec() {
    let best2 = Infinity, tg = null;
    for (const m of S.mobs) {
      const d = (m.x - S.px) ** 2 + (m.y - S.py) ** 2;
      if (d < best2) { best2 = d; tg = m; }
    }
    if (tg) {
      const dx = tg.x - S.px, dy = tg.y - S.py, l = Math.hypot(dx, dy) || 1;
      return [dx / l, dy / l];
    }
    return [S.lastX, S.lastY];
  }

  function shoot() {
    const [ax, ay] = aimVec();
    S.aimX = ax; S.aimY = ay;
    const base = Math.atan2(ay, ax);
    for (let i = 0; i < S.multi; i++) {
      const ang = base + (i - (S.multi - 1) / 2) * SPREAD;
      const nx = Math.cos(ang), ny = Math.sin(ang);
      S.bullets.push({
        x: S.px + nx * (S.pr + 6), y: S.py + ny * (S.pr + 6),
        vx: nx * P.bullet_speed, vy: ny * P.bullet_speed,
        dmg: S.dmg, pierce: S.pierce, r: 5, hit: new Set()
      });
    }
    S.fireT = 1 / Math.max(S.atk, 0.1);
  }

  function openCards() {
    const avail = C.upgrades.filter(u => (S.stacks[u.id] || 0) < u.max);
    if (!avail.length) { S.pending = 0; S.hp = Math.min(S.maxHp, S.hp + 3); return; }
    S.pending -= 1;
    S.choosing = true;
    const pool = avail.slice(), out = [];
    while (out.length < 3 && pool.length) out.push(pool.splice(Math.floor(Math.random() * pool.length), 1)[0]);
    S.cards = out;
  }

  function applyCard(i) {
    if (!S.choosing || !S.cards[i]) return;
    const id = S.cards[i].id;
    S.stacks[id] = (S.stacks[id] || 0) + 1;
    if (id === "dmg") S.dmg += 1;
    else if (id === "hp") { S.maxHp += 5; S.hp += 5; }
    else if (id === "spd") S.atk += 1;
    else if (id === "move") S.speed *= 1.1;
    else if (id === "multi") S.multi += 1;
    else if (id === "pierce") S.pierce += 1;
    else if (id === "regen") S.regen += 0.25;
    else if (id === "magnet") S.magnet += 40;
    S.choosing = false; S.cards = [];
    if (S.pending > 0) openCards();
  }

  function addXp(n) {
    S.xp += n;
    while (S.xp >= xpNeeded()) { S.xp -= xpNeeded(); S.level += 1; S.pending += 1; }
    if (S.pending > 0 && !S.choosing) openCards();
  }

  function die() {
    S.hp = 0; S.gameOver = true; S.shake = 14;
    S.score = S.kills * 10 + Math.floor(S.t);
    if (S.score > best) { best = S.score; saveBest(); }
  }

  // ---- entrada ----
  const keys = {};
  window.addEventListener("keydown", (e) => {
    const k = e.key.toLowerCase();
    if (["arrowup", "arrowdown", "arrowleft", "arrowright", " "].includes(k)) e.preventDefault();
    keys[k] = true;
    if (k === "b") reset();
    if (k === "p" && !S.gameOver && !S.choosing) S.paused = !S.paused;
    if (S.choosing) { if (k === "1") applyCard(0); if (k === "2") applyCard(1); if (k === "3") applyCard(2); }
  });
  window.addEventListener("keyup", (e) => { keys[e.key.toLowerCase()] = false; });

  let cardRects = [];
  canvas.addEventListener("click", (e) => {
    canvas.focus();
    if (!S.choosing) return;
    const r = canvas.getBoundingClientRect();
    const x = (e.clientX - r.left) * (W / r.width), y = (e.clientY - r.top) * (H / r.height);
    cardRects.forEach((b, i) => { if (x >= b.x && x <= b.x + b.w && y >= b.y && y <= b.y + b.h) applyCard(i); });
  });

  // ---- simulação ----
  function step(dt) {
    const s = S;
    if (s.paused) return;
    s.shake = Math.max(0, s.shake - dt * 30);
    for (const p of s.parts) { p.x += p.vx * dt; p.y += p.vy * dt; p.life -= dt; }
    s.parts = s.parts.filter(p => p.life > 0);
    if (s.gameOver || s.choosing) return;

    s.t += dt;
    s.score = s.kills * 10 + Math.floor(s.t);
    s.fireT = Math.max(0, s.fireT - dt);
    s.iframes = Math.max(0, s.iframes - dt);
    s.dashCd = Math.max(0, s.dashCd - dt);

    const mx = (keys["arrowright"] ? 1 : 0) - (keys["arrowleft"] ? 1 : 0);
    const my = (keys["arrowdown"] ? 1 : 0) - (keys["arrowup"] ? 1 : 0);
    const moving = mx !== 0 || my !== 0;
    let nx = 0, ny = 0;
    if (moving) { const l = Math.hypot(mx, my); nx = mx / l; ny = my / l; s.lastX = nx; s.lastY = ny; }
    if ((keys["s"] || keys[" "]) && s.dashCd <= 0 && s.dashT <= 0) {
      s.dashX = moving ? nx : s.lastX; s.dashY = moving ? ny : s.lastY;
      s.dashT = P.dash_time; s.dashCd = P.dash_cd; s.iframes = Math.max(s.iframes, P.dash_time + 0.1);
      burst(s.px, s.py, "#78dcff", 10, 120);
    }
    let vx = 0, vy = 0;
    if (s.dashT > 0) { s.dashT -= dt; vx = s.dashX * P.dash_speed; vy = s.dashY * P.dash_speed; }
    else if (moving) { vx = nx * s.speed; vy = ny * s.speed; }
    s.px = Math.max(s.pr, Math.min(W - s.pr, s.px + vx * dt));
    s.py = Math.max(s.pr, Math.min(H - s.pr, s.py + vy * dt));

    if (keys["a"] && s.fireT <= 0) shoot();

    if (s.regen > 0 && s.hp < s.maxHp) {
      s.regenAcc += s.regen * dt;
      if (s.regenAcc >= 1) { s.regenAcc -= 1; s.hp += 1; }
    }

    s.spawnT += dt;
    let spawnedThisFrame = 0;
    while (s.spawnT >= spawnInterval() && spawnedThisFrame < 8) {
      s.spawnT -= spawnInterval();
      spawnMob();
      spawnedThisFrame++;
    }

    const alive = [];
    for (const b of s.bullets) {
      b.x += b.vx * dt; b.y += b.vy * dt;
      if (b.x < 0 || b.x > W || b.y < 0 || b.y > H) continue;
      let consumed = false;
      for (let j = 0; j < s.mobs.length; j++) {
        const m = s.mobs[j];
        if (b.hit.has(m)) continue;
        if (Math.hypot(b.x - m.x, b.y - m.y) <= b.r + m.r) {
          b.hit.add(m); m.hp -= b.dmg; m.flash = 0.08;
          burst(b.x, b.y, "#ffdc78", 3, 90);
          if (m.hp <= 0) {
            s.mobs.splice(j, 1); s.kills += 1;
            s.gems.push({ x: m.x, y: m.y, v: m.xp, r: 6 });
            burst(m.x, m.y, m.color, 12, 220);
          }
          if (b.pierce > 0) b.pierce -= 1; else consumed = true;
          break;
        }
      }
      if (!consumed) alive.push(b);
    }
    s.bullets = alive;

    for (const m of s.mobs) {
      m.flash = Math.max(0, m.flash - dt);
      const dx = s.px - m.x, dy = s.py - m.y, d = Math.hypot(dx, dy) || 1;
      m.x += dx / d * m.speed * dt; m.y += dy / d * m.speed * dt;
    }
    for (let i = 0; i < s.mobs.length; i++) {
      for (let j = i + 1; j < s.mobs.length; j++) {
        const a = s.mobs[i], b = s.mobs[j];
        const dx = b.x - a.x, dy = b.y - a.y, d = Math.hypot(dx, dy) || 0.01, md = a.r + b.r;
        if (d < md) { const push = (md - d) / 2, ux = dx / d, uy = dy / d;
          a.x -= ux * push; a.y -= uy * push; b.x += ux * push; b.y += uy * push; }
      }
    }
    if (s.iframes <= 0) {
      for (const m of s.mobs) {
        if (Math.hypot(s.px - m.x, s.py - m.y) <= s.pr + m.r) {
          s.hp -= m.dmg; s.iframes = P.iframes; s.shake = 8;
          burst(s.px, s.py, "#ff5a5a", 10, 200);
          if (s.hp <= 0) die();
          break;
        }
      }
    }

    const rem = [];
    for (const g of s.gems) {
      const dx = s.px - g.x, dy = s.py - g.y, d = Math.hypot(dx, dy) || 1;
      if (d <= s.pr + g.r) { addXp(g.v); continue; }
      if (d <= s.magnet) { g.x += dx / d * 420 * dt; g.y += dy / d * 420 * dt; }
      rem.push(g);
    }
    s.gems = rem;
  }

  // ---- desenho ----
  function circle(x, y, r, color) { ctx.fillStyle = color; ctx.beginPath(); ctx.arc(x, y, r, 0, Math.PI * 2); ctx.fill(); }
  function bar(x, y, w, h, frac, color, bg) {
    ctx.fillStyle = bg; ctx.fillRect(x, y, w, h);
    ctx.fillStyle = color; ctx.fillRect(x, y, w * Math.max(0, Math.min(1, frac)), h);
  }
  function center(text, y, font, color) {
    ctx.font = font; ctx.fillStyle = color; ctx.textAlign = "center"; ctx.fillText(text, W / 2, y); ctx.textAlign = "left";
  }

  function render() {
    const s = S;
    ctx.setTransform(1, 0, 0, 1, 0, 0);
    ctx.fillStyle = "#0e1014"; ctx.fillRect(0, 0, W, H);
    const sx = s.shake > 0 ? (Math.random() * 2 - 1) * s.shake : 0;
    const sy = s.shake > 0 ? (Math.random() * 2 - 1) * s.shake : 0;
    ctx.translate(sx, sy);

    ctx.fillStyle = "#16181e"; ctx.fillRect(0, 0, W, H);
    ctx.strokeStyle = "#20232c"; ctx.lineWidth = 1;
    for (let x = 0; x < W; x += 50) { ctx.beginPath(); ctx.moveTo(x, 0); ctx.lineTo(x, H); ctx.stroke(); }
    for (let y = 0; y < H; y += 50) { ctx.beginPath(); ctx.moveTo(0, y); ctx.lineTo(W, y); ctx.stroke(); }

    for (const g of s.gems) circle(g.x, g.y, g.r, "#46d2ff");
    for (const p of s.parts) { ctx.globalAlpha = Math.max(0, p.life / p.max); circle(p.x, p.y, 3, p.color); }
    ctx.globalAlpha = 1;
    for (const b of s.bullets) circle(b.x, b.y, b.r, "#ffdc46");
    for (const m of s.mobs) {
      circle(m.x, m.y, m.r, m.flash > 0 ? "#ffffff" : m.color);
      if (m.hp < m.maxHp) bar(m.x - m.r, m.y - m.r - 9, m.r * 2, 4, m.hp / m.maxHp, "#ff6b6b", "#401a1a");
    }

    const blink = s.iframes > 0 && s.dashT <= 0 && Math.floor(s.t * 20) % 2 === 0;
    if (!s.gameOver && !blink) {
      circle(s.px, s.py, s.pr, s.dashT > 0 ? "#9be8ff" : "#50c878");
      ctx.strokeStyle = "#cfffe0"; ctx.lineWidth = 2; ctx.beginPath();
      ctx.moveTo(s.px + s.aimX * s.pr, s.py + s.aimY * s.pr);
      ctx.lineTo(s.px + s.aimX * (s.pr + 12), s.py + s.aimY * (s.pr + 12)); ctx.stroke();
    }
    ctx.setTransform(1, 0, 0, 1, 0, 0);

    // HUD
    ctx.font = "15px monospace"; ctx.fillStyle = "#ebebf0";
    ctx.fillText(`HP ${s.hp}/${s.maxHp}`, 16, 24);
    bar(90, 11, 180, 14, s.hp / s.maxHp, "#e05561", "#3a1f24");
    ctx.fillStyle = "#ebebf0";
    ctx.fillText(`NV ${s.level}  XP ${s.xp}/${xpNeeded()}`, 16, 46);
    bar(160, 34, 110, 8, s.xp / xpNeeded(), "#46d2ff", "#1c2f3a");
    ctx.fillStyle = "#b8c0d4";
    ctx.fillText(`DANO ${s.dmg}  ATQ ${s.atk.toFixed(0)}/s  TIROS ${s.multi}  PERF ${s.pierce}`, 16, 66);
    ctx.textAlign = "right"; ctx.fillStyle = "#ebebf0";
    ctx.fillText(`PONTOS ${s.score}   RECORDE ${best}`, W - 16, 24);
    ctx.fillText(`ABATES ${s.kills}   TEMPO ${Math.floor(s.t)}s`, W - 16, 46);
    ctx.textAlign = "left";
    ctx.fillStyle = "#b8c0d4"; ctx.fillText("DASH", 16, H - 14);
    bar(60, H - 25, 100, 10, 1 - s.dashCd / P.dash_cd, s.dashCd > 0 ? "#7a8aa8" : "#78dcff", "#222733");

    cardRects = [];
    if (s.choosing) {
      ctx.fillStyle = "rgba(0,0,0,0.78)"; ctx.fillRect(0, 0, W, H);
      center(`NÍVEL ${s.level} — ESCOLHA 1 CARTA`, 130, "26px monospace", "#ffdc5a");
      const cw = 240, ch = 200, gap = 30, x0 = (W - (cw * 3 + gap * 2)) / 2;
      s.cards.forEach((c, i) => {
        const box = { x: x0 + i * (cw + gap), y: 170, w: cw, h: ch };
        cardRects.push(box);
        ctx.fillStyle = "#282c3a"; ctx.fillRect(box.x, box.y, box.w, box.h);
        ctx.strokeStyle = "#ffdc5a"; ctx.lineWidth = 2; ctx.strokeRect(box.x, box.y, box.w, box.h);
        ctx.fillStyle = "#ffdc5a"; ctx.font = "bold 18px monospace"; ctx.fillText(`[${i + 1}] ${c.title}`, box.x + 14, box.y + 44);
        ctx.fillStyle = "#d0d6e6"; ctx.font = "14px monospace";
        const words = c.desc.split(" "); let line = "", yy = box.y + 90;
        for (const w of words) {
          if ((line + w).length > 24) { ctx.fillText(line, box.x + 14, yy); yy += 20; line = ""; }
          line += w + " ";
        }
        ctx.fillText(line, box.x + 14, yy);
        const st = s.stacks[c.id] || 0;
        if (st) { ctx.fillStyle = "#8a93aa"; ctx.fillText(`Acúmulos atuais: ${st}`, box.x + 14, box.y + ch - 16); }
      });
    }
    if (s.paused) {
      ctx.fillStyle = "rgba(0,0,0,0.6)"; ctx.fillRect(0, 0, W, H);
      center("PAUSADO", H / 2, "38px monospace", "#ebebf0");
      center("Pressione P para continuar", H / 2 + 34, "16px monospace", "#b8c0d4");
    }
    if (s.gameOver) {
      ctx.fillStyle = "rgba(60,0,0,0.8)"; ctx.fillRect(0, 0, W, H);
      center("GAME OVER", H / 2 - 40, "42px monospace", "#ff5a5a");
      center(`Pontos ${s.score}  •  Recorde ${best}  •  Nível ${s.level}  •  Abates ${s.kills}`, H / 2 + 6, "17px monospace", "#ebebf0");
      center("Pressione B para recomeçar", H / 2 + 44, "18px monospace", "#ffdc5a");
    }
  }

  reset();
  let last = performance.now();
  function loop(now) {
    const dt = Math.min((now - last) / 1000, 0.05);
    last = now;
    step(dt);
    render();
    requestAnimationFrame(loop);
  }
  requestAnimationFrame(loop);
})();
</script>
"""


def _canvas_game_html() -> str:
    return (
        _CANVAS_TEMPLATE.replace("__CONFIG__", json.dumps(CONFIG))
        .replace("__W__", str(WIDTH))
        .replace("__H__", str(HEIGHT))
    )


# ----------------------------------------------------------------------------
# Streamlit
# ----------------------------------------------------------------------------
def run_streamlit() -> None:
    import pandas as pd
    import streamlit as st
    import streamlit.components.v1 as components

    st.set_page_config(page_title="roguelike01.teste", layout="wide")

    def show_df(df: "pd.DataFrame") -> None:
        try:
            st.dataframe(df, width="stretch", hide_index=True)
        except TypeError:  # versões antigas do Streamlit
            st.dataframe(df, use_container_width=True, hide_index=True)

    try:
        st.title("roguelike01.teste — jogável no navegador")
        components.html(_canvas_game_html(), height=PL_CANVAS_HEIGHT, scrolling=False)

        tab_rules, tab_mobs, tab_cards = st.tabs(["Regras", "Inimigos", "Cartas"])
        with tab_rules:
            show_df(
                pd.DataFrame(
                    [
                        {"Parâmetro": "Spawn", "Regra": "Acelera com o tempo e mais 2,5% a cada 5 abates; escala sem limite fixo"},
                        {"Parâmetro": "Mira", "Regra": "Automática no inimigo mais próximo"},
                        {"Parâmetro": "Dash", "Regra": "S/Espaço — invulnerável, recarga de 1,4s"},
                        {"Parâmetro": "Dano recebido", "Regra": "Por contato, com 0,6s de invulnerabilidade"},
                        {"Parâmetro": "Progressão", "Regra": "Inimigos soltam gemas de XP; XP por nível cresce"},
                        {"Parâmetro": "Pontuação", "Regra": "10 por abate + 1 por segundo (recorde salvo)"},
                    ]
                )
            )
        with tab_mobs:
            show_df(
                pd.DataFrame(
                    [
                        {"Tipo": m["name"], "Vida": m["hp"], "Velocidade": m["speed"], "Dano": m["dmg"],
                         "XP": m["xp"], "Aparece após (s)": m["unlock"]}
                        for m in MOB_TYPES.values()
                    ]
                )
            )
        with tab_cards:
            show_df(
                pd.DataFrame(
                    [{"Carta": u["title"], "Efeito": u["desc"], "Máx.": u["max"] if u["max"] < 99 else "∞"}
                     for u in UPGRADE_POOL]
                )
            )

        if _has_display():
            st.caption("Janela nativa (apenas execução local):")
            l1, l2 = st.columns(2)
            if l1.button("Abrir Pygame local"):
                subprocess.Popen([sys.executable, os.path.abspath(__file__), "--mode", "pygame"])
            if l2.button("Abrir Panda3D local"):
                subprocess.Popen([sys.executable, os.path.abspath(__file__), "--mode", "panda3d"])
    except Exception as exc:
        st.exception(exc)


PL_CANVAS_HEIGHT = HEIGHT + 90


# ----------------------------------------------------------------------------
# Pygame
# ----------------------------------------------------------------------------
def run_pygame() -> None:
    import pygame

    pygame.init()
    screen = pygame.display.set_mode((WIDTH, HEIGHT))
    pygame.display.set_caption("roguelike01.teste - Pygame")
    clock = pygame.time.Clock()
    world = pygame.Surface((WIDTH, HEIGHT))

    font = pygame.font.Font(None, 24)
    font_small = pygame.font.Font(None, 20)
    font_big = pygame.font.Font(None, 56)
    font_card = pygame.font.Font(None, 30)

    state = GameState()
    card_rects: List[pygame.Rect] = []
    number_keys = {pygame.K_1: 0, pygame.K_KP1: 0, pygame.K_2: 1, pygame.K_KP2: 1, pygame.K_3: 2, pygame.K_KP3: 2}

    def text(surf, f, msg, color, pos, center=False):
        img = f.render(msg, True, color)
        rect = img.get_rect(center=pos) if center else img.get_rect(topleft=pos)
        surf.blit(img, rect)

    def bar(surf, x, y, w, h, frac, color, bg):
        pygame.draw.rect(surf, bg, (x, y, w, h))
        pygame.draw.rect(surf, color, (x, y, int(w * max(0.0, min(1.0, frac))), h))

    def wrap(f, msg, width):
        lines, line = [], ""
        for word in msg.split():
            test = f"{line} {word}".strip()
            if f.size(test)[0] <= width:
                line = test
            else:
                lines.append(line)
                line = word
        if line:
            lines.append(line)
        return lines

    running = True
    while running:
        dt = clock.tick(60) / 1000.0
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                running = False
            elif event.type == pygame.KEYDOWN:
                if event.key == pygame.K_ESCAPE:
                    running = False
                elif event.key == pygame.K_b:
                    state.reset()
                elif event.key == pygame.K_p:
                    state.toggle_pause()
                elif state.choosing_upgrade and event.key in number_keys:
                    state.apply_upgrade(number_keys[event.key])
            elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1 and state.choosing_upgrade:
                for i, rect in enumerate(card_rects):
                    if rect.collidepoint(event.pos):
                        state.apply_upgrade(i)
                        break

        keys = pygame.key.get_pressed()
        move_x = (1 if keys[pygame.K_RIGHT] else 0) - (1 if keys[pygame.K_LEFT] else 0)
        move_y = (1 if keys[pygame.K_DOWN] else 0) - (1 if keys[pygame.K_UP] else 0)
        state.update(dt, move_x, move_y, keys[pygame.K_a], keys[pygame.K_s] or keys[pygame.K_SPACE])

        # ---- mundo ----
        world.fill((22, 24, 30))
        for gx in range(0, WIDTH, 50):
            pygame.draw.line(world, (32, 35, 44), (gx, 0), (gx, HEIGHT))
        for gy in range(0, HEIGHT, 50):
            pygame.draw.line(world, (32, 35, 44), (0, gy), (WIDTH, gy))
        for g in state.gems:
            pygame.draw.circle(world, (70, 210, 255), (int(g.x), int(g.y)), g.radius)
        for p in state.particles:
            k = max(0.0, p.life / p.max_life)
            col = tuple(int(c * k) for c in p.color)
            pygame.draw.circle(world, col, (int(p.x), int(p.y)), 3)
        for b in state.bullets:
            pygame.draw.circle(world, (255, 220, 70), (int(b.x), int(b.y)), b.radius)
        for m in state.mobs:
            pygame.draw.circle(world, (255, 255, 255) if m.flash > 0 else m.color, (int(m.x), int(m.y)), m.radius)
            if m.hp < m.max_hp:
                bar(world, int(m.x - m.radius), int(m.y - m.radius - 9), m.radius * 2, 4, m.hp / m.max_hp,
                    (255, 107, 107), (64, 26, 26))
        blink = state.iframes > 0 and state.dash_timer <= 0 and int(state.elapsed_time * 20) % 2 == 0
        if not state.game_over and not blink:
            col = (155, 232, 255) if state.dash_timer > 0 else (80, 200, 120)
            pygame.draw.circle(world, col, (int(state.player_x), int(state.player_y)), state.player_radius)
            ax, ay = state.aim_dir
            r = state.player_radius
            pygame.draw.line(
                world, (207, 255, 224),
                (state.player_x + ax * r, state.player_y + ay * r),
                (state.player_x + ax * (r + 12), state.player_y + ay * (r + 12)), 2,
            )
        screen.fill((14, 16, 20))
        sh = state.shake
        screen.blit(world, (random.uniform(-sh, sh) if sh else 0, random.uniform(-sh, sh) if sh else 0))

        # ---- HUD ----
        text(screen, font, f"HP {state.hp}/{state.max_hp}", (235, 235, 240), (16, 12))
        bar(screen, 110, 14, 180, 14, state.hp / state.max_hp, (224, 85, 97), (58, 31, 36))
        text(screen, font, f"NV {state.level}  XP {state.xp}/{state.xp_needed}", (235, 235, 240), (16, 36))
        bar(screen, 190, 40, 100, 8, state.xp / state.xp_needed, (70, 210, 255), (28, 47, 58))
        text(screen, font_small,
             f"DANO {state.damage}  ATQ {state.attack_speed:.0f}/s  TIROS {state.multishot}  PERF {state.pierce}",
             (184, 192, 212), (16, 62))
        text(screen, font, f"PONTOS {state.score}   RECORDE {state.best}", (235, 235, 240), (WIDTH - 16, 12))
        screen.blit(font.render(f"ABATES {state.kills}   TEMPO {int(state.elapsed_time)}s", True, (235, 235, 240)),
                    (WIDTH - 16 - font.size(f"ABATES {state.kills}   TEMPO {int(state.elapsed_time)}s")[0], 34))
        text(screen, font_small, "DASH", (184, 192, 212), (16, HEIGHT - 24))
        bar(screen, 60, HEIGHT - 24, 100, 10, 1 - state.dash_cd / PL["dash_cd"],
            (122, 138, 168) if state.dash_cd > 0 else (120, 220, 255), (34, 39, 51))

        # ---- overlays ----
        card_rects = []
        if state.choosing_upgrade:
            veil = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
            veil.fill((0, 0, 0, 200))
            screen.blit(veil, (0, 0))
            text(screen, font_big, f"NIVEL {state.level} - ESCOLHA 1 CARTA", (255, 220, 90), (WIDTH // 2, 120), True)
            card_w, card_h, gap = 240, 220, 30
            start_x = (WIDTH - (card_w * 3 + gap * 2)) // 2
            for i, card in enumerate(state.current_cards):
                rect = pygame.Rect(start_x + i * (card_w + gap), 170, card_w, card_h)
                card_rects.append(rect)
                hover = rect.collidepoint(pygame.mouse.get_pos())
                pygame.draw.rect(screen, (52, 57, 76) if hover else (40, 44, 58), rect, border_radius=10)
                pygame.draw.rect(screen, (255, 220, 90), rect, 2, border_radius=10)
                text(screen, font_card, f"[{i + 1}] {card['title']}", (255, 220, 90), (rect.x + 14, rect.y + 20))
                for j, ln in enumerate(wrap(font, card["desc"], card_w - 28)):
                    text(screen, font, ln, (208, 214, 230), (rect.x + 14, rect.y + 70 + j * 24))
                have = state.stacks.get(card["id"], 0)
                if have:
                    text(screen, font_small, f"Acumulos atuais: {have}", (138, 147, 170), (rect.x + 14, rect.bottom - 26))
        if state.paused:
            veil = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
            veil.fill((0, 0, 0, 150))
            screen.blit(veil, (0, 0))
            text(screen, font_big, "PAUSADO", (235, 235, 240), (WIDTH // 2, HEIGHT // 2), True)
            text(screen, font, "Pressione P para continuar", (184, 192, 212), (WIDTH // 2, HEIGHT // 2 + 40), True)
        if state.game_over:
            veil = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
            veil.fill((60, 0, 0, 200))
            screen.blit(veil, (0, 0))
            text(screen, font_big, "GAME OVER", (255, 90, 90), (WIDTH // 2, HEIGHT // 2 - 40), True)
            text(screen, font,
                 f"Pontos {state.score}  |  Recorde {state.best}  |  Nivel {state.level}  |  Abates {state.kills}",
                 (235, 235, 240), (WIDTH // 2, HEIGHT // 2 + 6), True)
            text(screen, font, "Pressione B para recomecar", (255, 220, 90), (WIDTH // 2, HEIGHT // 2 + 44), True)

        pygame.display.flip()

    pygame.quit()


# ----------------------------------------------------------------------------
# Panda3D (3D, visão aérea) — requer: pip install panda3d
# ----------------------------------------------------------------------------
def run_panda3d() -> None:
    from direct.gui.OnscreenText import OnscreenText
    from direct.showbase.ShowBase import ShowBase
    from direct.task import Task
    from panda3d.core import AmbientLight, CardMaker, DirectionalLight, TextNode, Vec4

    class RoguelikePanda3D(ShowBase):
        def __init__(self) -> None:
            super().__init__()
            self.disableMouse()
            self.setBackgroundColor(0.05, 0.06, 0.08)
            self.state = GameState()
            self.keys = {k: False for k in ("left", "right", "up", "down", "a", "s")}
            self.nodes: Dict[str, dict] = {"mob": {}, "bullet": {}, "gem": {}}

            self.camera.setPos(0, -380, 620)
            self.camera.lookAt(0, 40, 0)

            cm = CardMaker("ground")
            cm.setFrame(-WIDTH / 2, WIDTH / 2, -HEIGHT / 2, HEIGHT / 2)
            ground = self.render.attachNewNode(cm.generate())
            ground.setP(-90)
            ground.setColor(0.09, 0.1, 0.12, 1)

            amb = AmbientLight("amb")
            amb.setColor(Vec4(0.55, 0.55, 0.6, 1))
            sun = DirectionalLight("sun")
            sun.setColor(Vec4(0.9, 0.9, 0.85, 1))
            sun_np = self.render.attachNewNode(sun)
            sun_np.setHpr(-30, -60, 0)
            self.render.setLight(self.render.attachNewNode(amb))
            self.render.setLight(sun_np)

            self.player = self._make_ball((0.31, 0.78, 0.47, 1), self.state.player_radius)
            self.hud = OnscreenText(text="", pos=(-1.3, 0.9), scale=0.05, fg=(0.92, 0.92, 0.95, 1),
                                    align=TextNode.ALeft, mayChange=True)
            self.msg = OnscreenText(text="", pos=(0, 0.1), scale=0.07, fg=(1, 0.86, 0.35, 1),
                                    align=TextNode.ACenter, mayChange=True)
            self.help = OnscreenText(text="Setas mover | A atirar | S dash | P pausa | B reinicia | 1/2/3 cartas",
                                     pos=(-1.3, -0.95), scale=0.04, fg=(0.7, 0.75, 0.83, 1),
                                     align=TextNode.ALeft)

            for name, key in (("left", "arrow_left"), ("right", "arrow_right"), ("up", "arrow_up"),
                              ("down", "arrow_down"), ("a", "a"), ("s", "s")):
                self.accept(key, self._set_key, [name, True])
                self.accept(key + "-up", self._set_key, [name, False])
            self.accept("space", self._set_key, ["s", True])
            self.accept("space-up", self._set_key, ["s", False])
            self.accept("b", self.state.reset)
            self.accept("p", self.state.toggle_pause)
            for i, k in enumerate(("1", "2", "3")):
                self.accept(k, self.state.apply_upgrade, [i])

            self.last_time = time.time()
            self.taskMgr.add(self._loop, "game_loop")

        def _make_ball(self, color, radius):
            node = None
            for path in ("models/misc/sphere", "smiley", "models/smiley"):
                try:
                    node = self.loader.loadModel(path)
                    break
                except Exception:
                    node = None
            if node is None:  # alternativa: quadrado achatado
                cm = CardMaker("fallback")
                cm.setFrame(-1, 1, -1, 1)
                node = self.render.attachNewNode(cm.generate())
                node.setP(-90)
            node.reparentTo(self.render)
            node.setTextureOff(1)
            node.setColor(*color)
            node.setScale(radius)
            return node

        def _set_key(self, name: str, value: bool) -> None:
            self.keys[name] = value

        @staticmethod
        def _pos(x: float, y: float, z: float) -> Tuple[float, float, float]:
            return x - WIDTH / 2, HEIGHT / 2 - y, z

        def _sync(self, kind: str, objs, color_fn, radius_fn) -> None:
            pool = self.nodes[kind]
            seen = set()
            for o in objs:
                key = id(o)
                seen.add(key)
                if key not in pool:
                    pool[key] = self._make_ball(color_fn(o), radius_fn(o))
                pool[key].setPos(*self._pos(o.x, o.y, radius_fn(o)))
            for key in [k for k in pool if k not in seen]:
                pool.pop(key).removeNode()

        def _loop(self, task):
            now = time.time()
            dt = min(now - self.last_time, 0.1)
            self.last_time = now
            k, s = self.keys, self.state
            s.update(dt, (1 if k["right"] else 0) - (1 if k["left"] else 0),
                     (1 if k["down"] else 0) - (1 if k["up"] else 0), k["a"], k["s"])

            self.player.setPos(*self._pos(s.player_x, s.player_y, s.player_radius))
            if s.game_over or (s.iframes > 0 and s.dash_timer <= 0 and int(s.elapsed_time * 20) % 2 == 0):
                self.player.hide()
            else:
                self.player.show()
            self._sync("mob", s.mobs,
                       lambda m: tuple(c / 255 for c in m.color) + (1,), lambda m: m.radius)
            self._sync("bullet", s.bullets, lambda b: (1, 0.86, 0.27, 1), lambda b: b.radius)
            self._sync("gem", s.gems, lambda g: (0.27, 0.82, 1, 1), lambda g: g.radius)

            self.hud.setText(
                f"HP {s.hp}/{s.max_hp}   NV {s.level}  XP {s.xp}/{s.xp_needed}   DANO {s.damage}   "
                f"ATQ {s.attack_speed:.0f}/s   PONTOS {s.score}   RECORDE {s.best}"
            )
            if s.choosing_upgrade:
                lines = [f"NIVEL {s.level} - ESCOLHA UMA CARTA"] + [
                    f"[{i + 1}] {c['title']} - {c['desc']}" for i, c in enumerate(s.current_cards)
                ]
                self.msg.setText("\n".join(lines))
            elif s.game_over:
                self.msg.setText("GAME OVER - pressione B")
            elif s.paused:
                self.msg.setText("PAUSADO")
            else:
                self.msg.setText("")
            return Task.cont

    RoguelikePanda3D().run()


# ----------------------------------------------------------------------------
if __name__ == "__main__":
    args = [a.lower() for a in sys.argv[1:]]
    if "--mode" in args:
        idx = args.index("--mode")
        mode = args[idx + 1] if idx + 1 < len(args) else ""
        if mode == "panda3d":
            run_panda3d()
        elif mode == "pygame":
            run_pygame()
        else:
            run_streamlit()
    elif is_streamlit_runtime() or not _has_display():
        run_streamlit()
    else:
        run_pygame()
