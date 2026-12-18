"""
roguelike01.teste (app.py)
Arquivo único combinando:
- Streamlit + Pandas + HTML5 Canvas jogável no navegador (setas, A, B, 3 cartas)
- Pygame-CE (jogo 2D em janela nativa)
- Panda3D (modo 3D opcional via --mode panda3d, quando instalado localmente)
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

WIDTH, HEIGHT = 900, 600
SPAWN_INTERVAL = 5.0
MOB_BASE_HP = 2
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
    hp: int = MOB_BASE_HP
    max_hp: int = MOB_BASE_HP
    speed: float = 95.0
    radius: int = 18
    attack_cooldown: float = 0.0


@dataclass
class GameState:
    player_x: float = WIDTH / 2
    player_y: float = HEIGHT / 2
    player_radius: int = 18
    player_speed: float = 260.0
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
        margin = 20
        if side == "top":
            x, y = random.uniform(margin, WIDTH - margin), margin
        elif side == "bottom":
            x, y = random.uniform(margin, WIDTH - margin), HEIGHT - margin
        elif side == "left":
            x, y = margin, random.uniform(margin, HEIGHT - margin)
        else:
            x, y = WIDTH - margin, random.uniform(margin, HEIGHT - margin)
        self.mobs.append(Mob(x=x, y=y, hp=MOB_BASE_HP, max_hp=MOB_BASE_HP))

    def shoot(self) -> None:
        if self.fire_timer > 0 or self.game_over or self.choosing_upgrade:
            return
        dx, dy = self.aim_dir
        length = math.hypot(dx, dy) or 1.0
        nx, ny = dx / length, dy / length
        bullet_speed = 560.0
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
                self.hp -= 1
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
    <div style="display:flex;flex-direction:column;align-items:center;gap:8px;font-family:monospace;color:#eee;">
      <canvas id="game" width="900" height="560" style="background:#16181e;border:2px solid #353a4a;border-radius:8px;max-width:100%;"></canvas>
      <div style="font-size:13px;color:#b8c0d4;">
        Clique dentro do canvas para focar • Setas: Mover • A: Atirar • B: Reiniciar • 1/2/3 ou clique: Carta de Level Up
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
          px: W / 2, py: H / 2, pr: 18, speed: 260,
          aimX: 1, aimY: 0,
          hp: 10, maxHp: 10, dmg: 1, atkSpeed: 2,
          xp: 0, level: 1, kills: 0,
          spawnTimer: 0, fireTimer: 0,
          bullets: [], mobs: [],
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

      function spawnMob() {
        const side = ["top","bottom","left","right"][Math.floor(Math.random()*4)];
        const m = 20;
        let x = m, y = m;
        if (side === "top") { x = Math.random()*(W-2*m)+m; y = m; }
        if (side === "bottom") { x = Math.random()*(W-2*m)+m; y = H-m; }
        if (side === "left") { x = m; y = Math.random()*(H-2*m)+m; }
        if (side === "right") { x = W-m; y = Math.random()*(H-2*m)+m; }
        state.mobs.push({ x, y, hp: 2, maxHp: 2, speed: 95, r: 18, cd: 0 });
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
              x: state.px + state.aimX*(state.pr+6),
              y: state.py + state.aimY*(state.pr+6),
              vx: state.aimX*560, vy: state.aimY*560,
              dmg: state.dmg, r: 5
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
                state.bullets.splice(i,1);
                if (m.hp <= 0) {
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
              state.hp -= 1; m.cd = 1.0;
              if (state.hp <= 0) { state.hp = 0; state.gameOver = true; break; }
            }
          }
        }

        // Render
        ctx.fillStyle = "#16181e"; ctx.fillRect(0,0,W,H);
        ctx.strokeStyle = "#20232c";
        for (let x=0;x<W;x+=50){ctx.beginPath();ctx.moveTo(x,0);ctx.lineTo(x,H);ctx.stroke();}
        for (let y=0;y<H;y+=50){ctx.beginPath();ctx.moveTo(0,y);ctx.lineTo(W,y);ctx.stroke();}

        ctx.fillStyle = "#50c878";
        ctx.beginPath(); ctx.arc(state.px, state.py, state.pr, 0, Math.PI*2); ctx.fill();

        ctx.fillStyle = "#ffdc46";
        for (const b of state.bullets) { ctx.beginPath(); ctx.arc(b.x, b.y, b.r, 0, Math.PI*2); ctx.fill(); }

        for (const m of state.mobs) {
          ctx.fillStyle = "#dc4650";
          ctx.beginPath(); ctx.arc(m.x, m.y, m.r, 0, Math.PI*2); ctx.fill();
          ctx.fillStyle = "#ff6b6b";
          ctx.fillRect(m.x-15, m.y-m.r-10, 30*(m.hp/m.maxHp), 5);
        }

        ctx.fillStyle = "#ebebf0"; ctx.font = "16px monospace";
        ctx.fillText(`HP:${state.hp}/${state.maxHp} | LVL:${state.level} | XP:${state.xp}/10 | DMG:${state.dmg} | ATK:${state.atkSpeed}/s | ABATES:${state.kills}`, 16, 26);

        cardRects = [];
        if (state.choosing) {
          ctx.fillStyle = "rgba(0,0,0,0.75)"; ctx.fillRect(0,0,W,H);
          ctx.fillStyle = "#ffdc5a"; ctx.font = "26px monospace";
          ctx.fillText(`NÍVEL ${state.level} — ESCOLHA 1 CARTA`, 220, 130);
          const cw=240, ch=190, gap=30, sx=(W-(cw*3+gap*2))/2;
          state.cards.forEach((c,i) => {
            const box = {x:sx+i*(cw+gap), y:180, w:cw, h:ch};
            cardRects.push(box);
            ctx.fillStyle="#282c3a"; ctx.fillRect(box.x,box.y,box.w,box.h);
            ctx.strokeStyle="#ffdc5a"; ctx.lineWidth=2; ctx.strokeRect(box.x,box.y,box.w,box.h);
            ctx.fillStyle="#ffdc5a"; ctx.font="20px monospace"; ctx.fillText(`[${i+1}] ${c.title}`, box.x+16, box.y+55);
            ctx.fillStyle="#d0d6e6"; ctx.font="15px monospace"; ctx.fillText(c.desc, box.x+16, box.y+105);
          });
        }

        if (state.gameOver) {
          ctx.fillStyle = "rgba(60,0,0,0.78)"; ctx.fillRect(0,0,W,H);
          ctx.fillStyle = "#ff5a5a"; ctx.font = "38px monospace";
          ctx.fillText("GAME OVER — Pressione B", 215, H/2);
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
        components.html(_canvas_game_html(), height=620, scrolling=False)

        regras_df = pd.DataFrame(
            [
                {"Parâmetro": "Spawn", "Regra": "1 mob a cada 5s (progressão infinita)"},
                {"Parâmetro": "Combate", "Regra": "Mob 2 HP | Tiro infinito 1 dano | Ataque mob 1 dano"},
                {"Parâmetro": "Progressão", "Regra": "1 XP/abate | 10 XP/nível | Jogador 10 HP inicial"},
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

    font = pygame.font.Font(None, 24)
    font_big = pygame.font.Font(None, 42)
    font_card = pygame.font.Font(None, 22)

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

        screen.fill((22, 24, 30))
        pygame.draw.circle(screen, (80, 200, 120), (int(state.player_x), int(state.player_y)), state.player_radius)
        for bullet in state.bullets:
            pygame.draw.circle(screen, (255, 220, 70), (int(bullet.x), int(bullet.y)), bullet.radius)
        for mob in state.mobs:
            pygame.draw.circle(screen, (220, 70, 80), (int(mob.x), int(mob.y)), mob.radius)

        hud = (
            f"HP: {state.hp}/{state.max_hp} | LVL: {state.level} | XP: {state.xp}/{XP_PER_LEVEL} | "
            f"DMG: {state.damage} | ATK: {state.attack_speed:.0f}/s | ABATES: {state.kills}"
        )
        screen.blit(font.render(hud, True, (235, 235, 240)), (18, 14))

        card_rects = []
        if state.choosing_upgrade:
            card_w, card_h, gap = 240, 220, 30
            start_x = (WIDTH - (card_w * 3 + gap * 2)) // 2
            for i, card in enumerate(state.current_cards):
                rect = pygame.Rect(start_x + i * (card_w + gap), 190, card_w, card_h)
                card_rects.append(rect)
                pygame.draw.rect(screen, (40, 44, 58), rect, border_radius=10)
                screen.blit(font_card.render(f"{i+1}", True, (255, 220, 90)), (rect.x + 16, rect.y + 30))

        if state.game_over:
            go = font_big.render("GAME OVER - Pressione B", True, (255, 90, 90))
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
