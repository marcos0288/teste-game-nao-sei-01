"""
roguelike01.teste (app.py)
Arquivo único combinando:
- Streamlit + Pandas + HTML5 Canvas jogável no navegador (setas, A, B, 3 cartas)
- Pygame-CE (jogo 2D em janela nativa)
- Panda3D (modo 3D opcional via --mode panda3d, quando instalado localmente)

Execução:
    streamlit run app.py
    python app.py --mode pygame
    python app.py --mode panda3d
"""

from __future__ import annotations

import math
import os
import random
import subprocess
import sys
import time
from dataclasses import dataclass, field
from typing import List, Tuple

WIDTH, HEIGHT = 1280, 760
SPAWN_INTERVAL = 5.0

MOB_BASE_HP = 2
MOB_BASE_SPEED = 95.0
MOB_BASE_DAMAGE = 1

BLUE_MOB_KILL_THRESHOLD = 15
BLUE_MOB_HP = 15
BLUE_MOB_SPEED = 52.0
BLUE_MOB_DAMAGE = 5

PLAYER_BASE_HP = 10
PLAYER_BASE_DMG = 1
PLAYER_BASE_ATK_SPEED = 2.0
XP_PER_MOB = 1
XP_PER_LEVEL = 10

UPGRADE_POOL = [
    {"id": "dmg", "title": "+1 de Dano", "desc": "Aumenta o dano de cada tiro em +1."},
    {"id": "hp", "title": "+5 de Vida", "desc": "Aumenta a vida máxima e cura em +5."},
    {"id": "spd", "title": "+1 de Vel. de Ataque", "desc": "Aumenta tiros por segundo em +1."},
]


@dataclass
class Bullet:
    x: float
    y: float
    vx: float
    vy: float
    damage: int
    radius: int = 5


@dataclass
class Mob:
    x: float
    y: float
    kind: str = "crimson"
    hp: int = MOB_BASE_HP
    max_hp: int = MOB_BASE_HP
    speed: float = MOB_BASE_SPEED
    damage: int = MOB_BASE_DAMAGE
    radius: int = 18
    attack_cooldown: float = 0.0


@dataclass
class GameState:
    player_x: float = WIDTH / 2
    player_y: float = HEIGHT / 2
    player_radius: int = 20
    player_speed: float = 280.0
    aim_dir: Tuple[float, float] = (1.0, 0.0)

    hp: int = PLAYER_BASE_HP
    max_hp: int = PLAYER_BASE_HP
    damage: int = PLAYER_BASE_DMG
    attack_speed: float = PLAYER_BASE_ATK_SPEED

    xp: int = 0
    level: int = 1
    kills: int = 0
    elapsed_time: float = 0.0

    spawn_timer: float = 0.0
    fire_timer: float = 0.0

    bullets: List[Bullet] = field(default_factory=list)
    mobs: List[Mob] = field(default_factory=list)

    game_over: bool = False
    choosing_upgrade: bool = False
    current_cards: List[dict] = field(default_factory=list)

    def reset(self) -> None:
        fresh = GameState()
        for k, v in fresh.__dict__.items():
            setattr(self, k, v)

    def spawn_mob(self) -> None:
        side = random.choice(["top", "bottom", "left", "right"])
        margin = 24
        if side == "top":
            x, y = random.uniform(margin, WIDTH - margin), margin
        elif side == "bottom":
            x, y = random.uniform(margin, WIDTH - margin), HEIGHT - margin
        elif side == "left":
            x, y = margin, random.uniform(margin, HEIGHT - margin)
        else:
            x, y = WIDTH - margin, random.uniform(margin, HEIGHT - margin)

        if self.kills >= BLUE_MOB_KILL_THRESHOLD and random.random() < 0.45:
            self.mobs.append(
                Mob(
                    x=x,
                    y=y,
                    kind="blue",
                    hp=BLUE_MOB_HP,
                    max_hp=BLUE_MOB_HP,
                    speed=BLUE_MOB_SPEED,
                    damage=BLUE_MOB_DAMAGE,
                    radius=24,
                )
            )
        else:
            self.mobs.append(
                Mob(
                    x=x,
                    y=y,
                    kind="crimson",
                    hp=MOB_BASE_HP,
                    max_hp=MOB_BASE_HP,
                    speed=MOB_BASE_SPEED,
                    damage=MOB_BASE_DAMAGE,
                    radius=18,
                )
            )

    def shoot(self) -> None:
        if self.fire_timer > 0 or self.game_over or self.choosing_upgrade:
            return
        dx, dy = self.aim_dir
        length = math.hypot(dx, dy) or 1.0
        nx, ny = dx / length, dy / length
        bullet_speed = 600.0
        self.bullets.append(
            Bullet(
                x=self.player_x + nx * (self.player_radius + 6),
                y=self.player_y + ny * (self.player_radius + 6),
                vx=nx * bullet_speed,
                vy=ny * bullet_speed,
                damage=self.damage,
            )
        )
        self.fire_timer = 1.0 / max(self.attack_speed, 0.1)

    def open_level_up(self) -> None:
        self.choosing_upgrade = True
        self.current_cards = [random.choice(UPGRADE_POOL) for _ in range(3)]

    def apply_upgrade(self, card_index: int) -> None:
        if not self.choosing_upgrade or not (0 <= card_index < len(self.current_cards)):
            return
        card = self.current_cards[card_index]
        if card["id"] == "dmg":
            self.damage += 1
        elif card["id"] == "hp":
            self.max_hp += 5
            self.hp += 5
        elif card["id"] == "spd":
            self.attack_speed += 1.0
        self.choosing_upgrade = False
        self.current_cards = []

    def update(self, dt: float, move_x: float, move_y: float, shooting: bool) -> None:
        if self.game_over or self.choosing_upgrade:
            return

        self.elapsed_time += dt
        if self.fire_timer > 0:
            self.fire_timer -= dt

        if move_x != 0 or move_y != 0:
            length = math.hypot(move_x, move_y)
            nx, ny = move_x / length, move_y / length
            self.aim_dir = (nx, ny)
            self.player_x += nx * self.player_speed * dt
            self.player_y += ny * self.player_speed * dt
            self.player_x = max(self.player_radius, min(WIDTH - self.player_radius, self.player_x))
            self.player_y = max(self.player_radius, min(HEIGHT - self.player_radius, self.player_y))

        if shooting:
            self.shoot()

        self.spawn_timer += dt
        if self.spawn_timer >= SPAWN_INTERVAL:
            self.spawn_timer -= SPAWN_INTERVAL
            self.spawn_mob()

        for bullet in self.bullets[:]:
            bullet.x += bullet.vx * dt
            bullet.y += bullet.vy * dt
            if not (0 <= bullet.x <= WIDTH and 0 <= bullet.y <= HEIGHT):
                self.bullets.remove(bullet)
                continue

            hit = False
            for mob in self.mobs[:]:
                if math.hypot(bullet.x - mob.x, bullet.y - mob.y) <= bullet.radius + mob.radius:
                    mob.hp -= bullet.damage
                    hit = True
                    if mob.hp <= 0:
                        self.mobs.remove(mob)
                        self.kills += 1
                        self.xp += XP_PER_MOB
                        if self.xp >= XP_PER_LEVEL:
                            self.xp -= XP_PER_LEVEL
                            self.level += 1
                            self.open_level_up()
                    break
            if hit and bullet in self.bullets:
                self.bullets.remove(bullet)

        for mob in self.mobs:
            if mob.attack_cooldown > 0:
                mob.attack_cooldown -= dt

            dx = self.player_x - mob.x
            dy = self.player_y - mob.y
            dist = math.hypot(dx, dy) or 1.0
            mob.x += (dx / dist) * mob.speed * dt
            mob.y += (dy / dist) * mob.speed * dt

            if dist <= self.player_radius + mob.radius and mob.attack_cooldown <= 0:
                self.hp -= mob.damage
                mob.attack_cooldown = 1.0
                if self.hp <= 0:
                    self.hp = 0
                    self.game_over = True
                    break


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


def _canvas_game_html() -> str:
    return """
    <div style="display:flex;flex-direction:column;align-items:center;gap:10px;font-family:'Segoe UI',system-ui,monospace;color:#eef2ff;">
      <canvas id="game" width="1280" height="700" style="background:radial-gradient(circle at 50% 45%,#1d2333 0%,#0f131c 75%);border:2px solid #3b4663;border-radius:14px;box-shadow:0 18px 45px rgba(0,0,0,0.55);max-width:100%;height:auto;"></canvas>
      <div style="font-size:13px;color:#b8c4e0;letter-spacing:0.2px;">
        Clique no canvas para focar • <b>Setas</b>: Mover • <b>A</b>: Atirar • <b>B</b>: Reiniciar • <b>1/2/3 ou clique</b>: Carta • Após 15 abates surgem <b>Mobs Azuis</b> (15 HP, lentos, 5 dano)
      </div>
    </div>
    <script>
    (() => {
      const canvas = document.getElementById("game");
      const ctx = canvas.getContext("2d");
      const W = canvas.width, H = canvas.height;

      const POOL = [
        { id: "dmg", title: "+1 de Dano", desc: "Dano permanente +1" },
        { id: "hp",  title: "+5 de Vida", desc: "HP max e atual +5" },
        { id: "spd", title: "+1 Vel. Ataque", desc: "Tiros/seg +1" }
      ];

      let state;
      function resetState() {
        state = {
          px: W / 2, py: H / 2, pr: 20, speed: 280,
          aimX: 1, aimY: 0,
          hp: 10, maxHp: 10, dmg: 1, atkSpeed: 2,
          xp: 0, level: 1, kills: 0,
          spawnTimer: 0, fireTimer: 0,
          bullets: [], mobs: [], particles: [],
          gameOver: false, choosing: false, cards: []
        };
      }
      resetState();

      const keys = {};
      window.addEventListener("keydown", (e) => {
        const k = e.key.toLowerCase();
        if (["arrowup","arrowdown","arrowleft","arrowright"," "].includes(k)) e.preventDefault();
        keys[k] = true;
        if (k === "b") resetState();
        if (state.choosing) {
          if (k === "1") applyCard(0);
          if (k === "2") applyCard(1);
          if (k === "3") applyCard(2);
        }
      });
      window.addEventListener("keyup", (e) => { keys[e.key.toLowerCase()] = false; });

      function spawnBurst(x, y, color, count = 10) {
        for (let i = 0; i < count; i++) {
          const ang = Math.random() * Math.PI * 2;
          const spd = 60 + Math.random() * 190;
          state.particles.push({
            x, y, vx: Math.cos(ang) * spd, vy: Math.sin(ang) * spd,
            life: 0.35 + Math.random() * 0.25, maxLife: 0.6, color, r: 2.5 + Math.random() * 3
          });
        }
      }

      function spawnMob() {
        const side = ["top","bottom","left","right"][Math.floor(Math.random()*4)];
        const m = 26;
        let x = m, y = m;
        if (side === "top") { x = Math.random()*(W-2*m)+m; y = m; }
        if (side === "bottom") { x = Math.random()*(W-2*m)+m; y = H-m; }
        if (side === "left") { x = m; y = Math.random()*(H-2*m)+m; }
        if (side === "right") { x = W-m; y = Math.random()*(H-2*m)+m; }

        if (state.kills >= 15 && Math.random() < 0.45) {
          state.mobs.push({ x, y, kind: "blue", hp: 15, maxHp: 15, speed: 52, dmg: 5, r: 24, cd: 0 });
        } else {
          state.mobs.push({ x, y, kind: "crimson", hp: 2, maxHp: 2, speed: 95, dmg: 1, r: 18, cd: 0 });
        }
      }

      function openCards() {
        state.choosing = true;
        state.cards = [0,1,2].map(() => POOL[Math.floor(Math.random()*POOL.length)]);
      }

      function applyCard(i) {
        if (!state.choosing || !state.cards[i]) return;
        const c = state.cards[i];
        if (c.id === "dmg") state.dmg += 1;
        if (c.id === "hp") { state.maxHp += 5; state.hp += 5; }
        if (c.id === "spd") state.atkSpeed += 1;
        state.choosing = false;
        state.cards = [];
      }

      let cardRects = [];
      canvas.addEventListener("click", (e) => {
        if (!state.choosing) return;
        const r = canvas.getBoundingClientRect();
        const x = (e.clientX - r.left) * (W / r.width);
        const y = (e.clientY - r.top) * (H / r.height);
        cardRects.forEach((box, i) => {
          if (x >= box.x && x <= box.x+box.w && y >= box.y && y <= box.y+box.h) applyCard(i);
        });
      });

      let last = performance.now();
      function loop(now) {
        const dt = Math.min((now - last) / 1000, 0.05);
        last = now;

        if (!state.gameOver && !state.choosing) {
          if (state.fireTimer > 0) state.fireTimer -= dt;
          let mx = (keys["arrowright"]?1:0) - (keys["arrowleft"]?1:0);
          let my = (keys["arrowdown"]?1:0) - (keys["arrowup"]?1:0);
          if (mx || my) {
            const len = Math.hypot(mx, my) || 1;
            state.aimX = mx/len; state.aimY = my/len;
            state.px = Math.max(state.pr, Math.min(W-state.pr, state.px + state.aimX*state.speed*dt));
            state.py = Math.max(state.pr, Math.min(H-state.pr, state.py + state.aimY*state.speed*dt));
          }
          if (keys["a"] && state.fireTimer <= 0) {
            state.bullets.push({
              x: state.px + state.aimX*(state.pr+8),
              y: state.py + state.aimY*(state.pr+8),
              vx: state.aimX*600, vy: state.aimY*600,
              dmg: state.dmg, r: 5.5
            });
            state.fireTimer = 1 / Math.max(state.atkSpeed, 0.1);
          }

          state.spawnTimer += dt;
          if (state.spawnTimer >= 5.0) { state.spawnTimer -= 5.0; spawnMob(); }

          for (let i = state.bullets.length-1; i >= 0; i--) {
            const b = state.bullets[i];
            b.x += b.vx*dt; b.y += b.vy*dt;
            if (b.x<0||b.x>W||b.y<0||b.y>H) { state.bullets.splice(i,1); continue; }
            for (let j = state.mobs.length-1; j >= 0; j--) {
              const m = state.mobs[j];
              if (Math.hypot(b.x-m.x, b.y-m.y) <= b.r+m.r) {
                m.hp -= b.dmg;
                spawnBurst(b.x, b.y, m.kind === "blue" ? "#60a5fa" : "#ff6b6b", 5);
                state.bullets.splice(i,1);
                if (m.hp <= 0) {
                  spawnBurst(m.x, m.y, m.kind === "blue" ? "#3b82f6" : "#ef4444", 14);
                  state.mobs.splice(j,1);
                  state.kills += 1;
                  state.xp += 1;
                  if (state.xp >= 10) { state.xp -= 10; state.level += 1; openCards(); }
                }
                break;
              }
            }
          }

          for (const m of state.mobs) {
            if (m.cd > 0) m.cd -= dt;
            const dx = state.px-m.x, dy = state.py-m.y;
            const d = Math.hypot(dx,dy) || 1;
            m.x += (dx/d)*m.speed*dt; m.y += (dy/d)*m.speed*dt;
            if (d <= state.pr+m.r && m.cd <= 0) {
              state.hp -= m.dmg;
              m.cd = 1.0;
              spawnBurst(state.px, state.py, m.kind === "blue" ? "#60a5fa" : "#f87171", 10);
              if (state.hp <= 0) { state.hp = 0; state.gameOver = true; break; }
            }
          }
        }

        for (let i = state.particles.length-1; i >= 0; i--) {
          const p = state.particles[i];
          p.x += p.vx*dt; p.y += p.vy*dt; p.life -= dt;
          if (p.life <= 0) state.particles.splice(i,1);
        }

        // Render
        ctx.clearRect(0, 0, W, H);
        ctx.fillStyle = "rgba(148,163,184,0.12)";
        for (let x=40;x<W;x+=60){
          for (let y=40;y<H;y+=60){
            ctx.fillRect(x-1, y-1, 2, 2);
          }
        }

        // Partículas
        for (const p of state.particles) {
          ctx.globalAlpha = Math.max(0, p.life / p.maxLife);
          ctx.fillStyle = p.color;
          ctx.beginPath(); ctx.arc(p.x, p.y, p.r, 0, Math.PI*2); ctx.fill();
        }
        ctx.globalAlpha = 1;

        // Jogador + mira
        ctx.save();
        ctx.shadowColor = "#34d399";
        ctx.shadowBlur = 18;
        ctx.fillStyle = "#10b981";
        ctx.beginPath(); ctx.arc(state.px, state.py, state.pr, 0, Math.PI*2); ctx.fill();
        ctx.restore();
        ctx.strokeStyle = "#d1fae5"; ctx.lineWidth = 2;
        ctx.beginPath(); ctx.arc(state.px, state.py, state.pr + 5, 0, Math.PI*2); ctx.stroke();
        ctx.strokeStyle = "#fef08a"; ctx.lineWidth = 3;
        ctx.beginPath();
        ctx.moveTo(state.px, state.py);
        ctx.lineTo(state.px + state.aimX*(state.pr+16), state.py + state.aimY*(state.pr+16));
        ctx.stroke();

        // Balas
        ctx.fillStyle = "#facc15";
        for (const b of state.bullets) {
          ctx.beginPath(); ctx.arc(b.x, b.y, b.r, 0, Math.PI*2); ctx.fill();
        }

        // Mobs
        for (const m of state.mobs) {
          const isBlue = m.kind === "blue";
          ctx.save();
          ctx.shadowColor = isBlue ? "#3b82f6" : "#ef4444";
          ctx.shadowBlur = isBlue ? 18 : 10;
          ctx.fillStyle = isBlue ? "#2563eb" : "#dc2626";
          ctx.beginPath(); ctx.arc(m.x, m.y, m.r, 0, Math.PI*2); ctx.fill();
          ctx.restore();

          ctx.strokeStyle = isBlue ? "#93c5fd" : "#fca5a5";
          ctx.lineWidth = 2;
          ctx.stroke();

          const bw = isBlue ? 52 : 34;
          ctx.fillStyle = "rgba(15,23,42,0.85)";
          ctx.fillRect(m.x - bw/2, m.y - m.r - 14, bw, 7);
          ctx.fillStyle = isBlue ? "#60a5fa" : "#f87171";
          ctx.fillRect(m.x - bw/2, m.y - m.r - 14, bw * Math.max(0, m.hp/m.maxHp), 7);

          ctx.fillStyle = "#e2e8f0"; ctx.font = "11px monospace";
          ctx.textAlign = "center";
          ctx.fillText(isBlue ? `AZUL ${m.hp}` : `${m.hp}`, m.x, m.y - m.r - 18);
          ctx.textAlign = "left";
        }

        // HUD superior
        ctx.fillStyle = "rgba(15,23,42,0.78)";
        ctx.fillRect(14, 12, W - 28, 42);
        ctx.strokeStyle = "#334155"; ctx.lineWidth = 1;
        ctx.strokeRect(14, 12, W - 28, 42);
        ctx.fillStyle = "#f8fafc"; ctx.font = "16px monospace";
        const blueStatus = state.kills >= 15 ? "ATIVO" : `em ${15 - state.kills} abates`;
        ctx.fillText(
          `HP: ${state.hp}/${state.maxHp}  |  LVL: ${state.level}  |  XP: ${state.xp}/10  |  DMG: ${state.dmg}  |  ATK: ${state.atkSpeed}/s  |  ABATES: ${state.kills}  |  MOB AZUL: ${blueStatus}`,
          28, 39
        );

        cardRects = [];
        if (state.choosing) {
          ctx.fillStyle = "rgba(2,6,23,0.82)"; ctx.fillRect(0,0,W,H);
          ctx.fillStyle = "#fde047"; ctx.font = "32px monospace"; ctx.textAlign = "center";
          ctx.fillText(`NÍVEL ${state.level} — ESCOLHA 1 MELHORIA PERMANENTE`, W/2, 165);
          ctx.textAlign = "left";
          const cw=320, ch=220, gap=36, sx=(W-(cw*3+gap*2))/2;
          state.cards.forEach((c,i) => {
            const box = {x:sx+i*(cw+gap), y:225, w:cw, h:ch};
            cardRects.push(box);
            ctx.fillStyle="#1e293b"; ctx.fillRect(box.x,box.y,box.w,box.h);
            ctx.strokeStyle="#facc15"; ctx.lineWidth=2.5; ctx.strokeRect(box.x,box.y,box.w,box.h);
            ctx.fillStyle="#fde047"; ctx.font="23px monospace"; ctx.fillText(`[${i+1}] ${c.title}`, box.x+22, box.y+68);
            ctx.fillStyle="#e2e8f0"; ctx.font="17px monospace"; ctx.fillText(c.desc, box.x+22, box.y+128);
          });
        }

        if (state.gameOver) {
          ctx.fillStyle = "rgba(69,10,10,0.84)"; ctx.fillRect(0,0,W,H);
          ctx.fillStyle = "#fca5a5"; ctx.font = "46px monospace"; ctx.textAlign = "center";
          ctx.fillText("GAME OVER — Pressione B para reiniciar", W/2, H/2);
          ctx.textAlign = "left";
        }

        requestAnimationFrame(loop);
      }
      requestAnimationFrame(loop);
    })();
    </script>
    """


def run_streamlit() -> None:
    import pandas as pd
    import streamlit as st
    import streamlit.components.v1 as components

    st.set_page_config(page_title="roguelike01.teste", layout="wide")

    try:
        st.title("roguelike01.teste — Jogável no Navegador (Streamlit + Pandas)")
        components.html(_canvas_game_html(), height=760, scrolling=False)

        regras_df = pd.DataFrame(
            [
                {"Parâmetro": "Spawn", "Regra": "1 mob a cada 5s (progressão infinita)"},
                {"Parâmetro": "Mob Vermelho", "Regra": "2 HP | Velocidade 95 | 1 de dano"},
                {"Parâmetro": "Mob Azul (após 15 abates)", "Regra": "15 HP | Velocidade 52 (mais lento) | 5 de dano"},
                {"Parâmetro": "Combate e XP", "Regra": "Tiro infinito (1 dano inicial) | 1 XP/abate | 10 XP/nível | 10 HP inicial"},
                {"Parâmetro": "Cartas (3 aleatórias)", "Regra": "+1 de dano, +5 de vida, +1 de velocidade de ataque"},
            ]
        )
        st.dataframe(regras_df, use_container_width=True, hide_index=True)

        if _has_display():
            st.caption("Janela nativa (apenas execução local):")
            l1, l2 = st.columns(2)
            if l1.button("Abrir Pygame local"):
                subprocess.Popen([sys.executable, os.path.abspath(__file__), "--mode", "pygame"])
            if l2.button("Abrir Panda3D local"):
                subprocess.Popen([sys.executable, os.path.abspath(__file__), "--mode", "panda3d"])
    except Exception as exc:
        st.exception(exc)


def run_pygame() -> None:
    import pygame

    pygame.init()
    screen = pygame.display.set_mode((WIDTH, HEIGHT))
    pygame.display.set_caption("roguelike01.teste - Pygame")
    clock = pygame.time.Clock()

    font = pygame.font.Font(None, 26)
    font_big = pygame.font.Font(None, 48)
    font_card = pygame.font.Font(None, 26)

    state = GameState()
    card_rects: List[pygame.Rect] = []

    running = True
    while running:
        dt = clock.tick(60) / 1000.0
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                running = False
            elif event.type == pygame.KEYDOWN:
                if event.key == pygame.K_b:
                    state.reset()
                elif state.choosing_upgrade:
                    if event.key in (pygame.K_1, pygame.K_KP1):
                        state.apply_upgrade(0)
                    elif event.key in (pygame.K_2, pygame.K_KP2):
                        state.apply_upgrade(1)
                    elif event.key in (pygame.K_3, pygame.K_KP3):
                        state.apply_upgrade(2)
            elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1 and state.choosing_upgrade:
                for i, rect in enumerate(card_rects):
                    if rect.collidepoint(event.pos):
                        state.apply_upgrade(i)
                        break

        keys = pygame.key.get_pressed()
        move_x = (1 if keys[pygame.K_RIGHT] else 0) - (1 if keys[pygame.K_LEFT] else 0)
        move_y = (1 if keys[pygame.K_DOWN] else 0) - (1 if keys[pygame.K_UP] else 0)
        state.update(dt, move_x, move_y, keys[pygame.K_a])

        screen.fill((15, 19, 28))
        for x in range(40, WIDTH, 60):
            for y in range(40, HEIGHT, 60):
                pygame.draw.rect(screen, (38, 48, 66), (x - 1, y - 1, 3, 3))

        pygame.draw.circle(screen, (16, 185, 129), (int(state.player_x), int(state.player_y)), state.player_radius)
        pygame.draw.circle(screen, (209, 250, 229), (int(state.player_x), int(state.player_y)), state.player_radius + 5, 2)
        aim_end = (
            int(state.player_x + state.aim_dir[0] * (state.player_radius + 16)),
            int(state.player_y + state.aim_dir[1] * (state.player_radius + 16)),
        )
        pygame.draw.line(screen, (254, 240, 138), (int(state.player_x), int(state.player_y)), aim_end, 3)

        for bullet in state.bullets:
            pygame.draw.circle(screen, (250, 204, 21), (int(bullet.x), int(bullet.y)), bullet.radius)

        for mob in state.mobs:
            is_blue = mob.kind == "blue"
            color = (37, 99, 235) if is_blue else (220, 38, 38)
            border = (147, 197, 253) if is_blue else (252, 165, 165)
            pygame.draw.circle(screen, color, (int(mob.x), int(mob.y)), mob.radius)
            pygame.draw.circle(screen, border, (int(mob.x), int(mob.y)), mob.radius, 2)
            bw = 52 if is_blue else 34
            ratio = max(0.0, mob.hp / mob.max_hp)
            pygame.draw.rect(screen, (15, 23, 42), (mob.x - bw / 2, mob.y - mob.radius - 14, bw, 7))
            pygame.draw.rect(screen, border, (mob.x - bw / 2, mob.y - mob.radius - 14, bw * ratio, 7))

        hud_bar = pygame.Rect(14, 12, WIDTH - 28, 42)
        pygame.draw.rect(screen, (15, 23, 42), hud_bar, border_radius=6)
        pygame.draw.rect(screen, (51, 65, 85), hud_bar, width=1, border_radius=6)
        blue_status = "ATIVO" if state.kills >= BLUE_MOB_KILL_THRESHOLD else f"em {BLUE_MOB_KILL_THRESHOLD - state.kills}"
        hud = (
            f"HP: {state.hp}/{state.max_hp}  |  LVL: {state.level}  |  XP: {state.xp}/{XP_PER_LEVEL}  |  "
            f"DMG: {state.damage}  |  ATK: {state.attack_speed:.0f}/s  |  ABATES: {state.kills}  |  AZUL: {blue_status}"
        )
        screen.blit(font.render(hud, True, (248, 250, 252)), (26, 23))

        card_rects = []
        if state.choosing_upgrade:
            card_w, card_h, gap = 320, 220, 36
            start_x = (WIDTH - (card_w * 3 + gap * 2)) // 2
            for i, card in enumerate(state.current_cards):
                rect = pygame.Rect(start_x + i * (card_w + gap), 230, card_w, card_h)
                card_rects.append(rect)
                pygame.draw.rect(screen, (30, 41, 59), rect, border_radius=12)
                pygame.draw.rect(screen, (250, 204, 21), rect, width=3, border_radius=12)
                screen.blit(font_card.render(f"{i+1}", True, (253, 224, 71)), (rect.x + 22, rect.y + 54))
                screen.blit(font.render(card["desc"], True, (226, 232, 240)), (rect.x + 22, rect.y + 115))

        if state.game_over:
            go = font_big.render("GAME OVER — Pressione B para reiniciar", True, (252, 165, 165))
            screen.blit(go, go.get_rect(center=(WIDTH // 2, HEIGHT // 2)))

        pygame.display.flip()

    pygame.quit()


def run_panda3d() -> None:
    from direct.showbase.ShowBase import ShowBase
    from direct.task import Task
    from panda3d.core import TextNode

    class RoguelikePanda3D(ShowBase):
        def __init__(self) -> None:
            super().__init__()
            self.state = GameState()
            self.hud = TextNode("hud")
            hud_np = self.aspect2d.attachNewNode(self.hud)
            hud_np.setScale(0.05)
            hud_np.setPos(-1.2, 0, 0.85)
            self.last_time = time.time()
            self.taskMgr.add(self._loop, "game_loop")

        def _loop(self, task):
            now = time.time()
            dt = min(now - self.last_time, 0.1)
            self.last_time = now
            self.state.update(dt, 0.0, 0.0, False)
            self.hud.setText(f"HP: {self.state.hp}/{self.state.max_hp} | LVL: {self.state.level}")
            return Task.cont

    RoguelikePanda3D().run()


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
