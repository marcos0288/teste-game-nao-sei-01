"""
roguelike01.teste (app.py)
Arquivo único combinando:
- Streamlit + Pandas (painel web e simulador jogável no navegador)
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


def run_streamlit() -> None:
    import pandas as pd
    import streamlit as st

    st.set_page_config(page_title="roguelike01.teste", layout="wide")

    try:
        st.title("roguelike01.teste — Painel e Simulador (Streamlit + Pandas)")

        if "game_state" not in st.session_state:
            st.session_state.game_state = GameState()

        state: GameState = st.session_state.game_state

        c1, c2, c3, c4, c5, c6 = st.columns(6)
        c1.metric("HP", f"{state.hp}/{state.max_hp}")
        c2.metric("Nível", state.level)
        c3.metric("XP", f"{state.xp}/{XP_PER_LEVEL}")
        c4.metric("Dano", state.damage)
        c5.metric("Vel. Ataque", f"{state.attack_speed:.0f}/s")
        c6.metric("Abates", state.kills)

        if state.choosing_upgrade:
            st.warning(f"Nível {state.level}! Escolha 1 melhoria permanente:")
            cols = st.columns(3)
            for idx, card in enumerate(state.current_cards):
                with cols[idx]:
                    if st.button(f"{idx + 1}", key=f"up_{idx}", use_container_width=True):
                        state.apply_upgrade(idx)
                        st.rerun()
                    st.caption(card["desc"])

        if state.game_over:
            st.error("Game Over! Use Reiniciar (B) para começar de novo.")

        col_dir, col_act = st.columns([2, 1])
        move_x, move_y = 0.0, 0.0
        shoot_pressed = False
        step_pressed = False

        with col_dir:
            st.subheader("Movimento (Setas)")
            _, u2, _ = st.columns(3)
            if u2.button("↑ Cima", use_container_width=True):
                move_y = -1.0
            d1, d2, d3 = st.columns(3)
            if d1.button("← Esq", use_container_width=True):
                move_x = -1.0
            if d2.button("↓ Baixo", use_container_width=True):
                move_y = 1.0
            if d3.button("→ Dir", use_container_width=True):
                move_x = 1.0

        with col_act:
            st.subheader("Ações (A / B)")
            shoot_pressed = st.button("A — Atirar", use_container_width=True)
            step_pressed = st.button("Avançar 1s (Spawn/Combate)", use_container_width=True)
            if st.button("B — Reiniciar Jogo", use_container_width=True):
                state.reset()
                st.rerun()

        if move_x != 0 or move_y != 0 or shoot_pressed or step_pressed:
            ticks = 10 if step_pressed else 2
            for _ in range(ticks):
                state.update(0.1, move_x, move_y, shoot_pressed)
            st.rerun()

        st.subheader("Telemetria de Mobs (Pandas)")
        if state.mobs:
            mobs_df = pd.DataFrame(
                [{"x": round(m.x, 1), "y": round(m.y, 1), "hp": m.hp, "max_hp": m.max_hp} for m in state.mobs]
            )
            st.dataframe(mobs_df, use_container_width=True, hide_index=True)
        else:
            st.info("Nenhum mob ativo no momento. Avance o tempo para testar o spawn a cada 5s.")

        st.divider()
        if not _has_display():
            st.caption("Ambiente sem servidor gráfico (Streamlit Cloud): use o simulador web acima.")
        else:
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
