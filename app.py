"""
roguelike01.teste
Arquivo único combinando:
- Pygame (jogo 2D interativo principal)
- Panda3D (modo 3D opcional via --mode panda3d)
- Streamlit + Pandas (painel de controle/telemetria quando executado com `streamlit run`)

Instalação:
    pip install pygame streamlit pandas panda3d

Execução:
    python roguelike01_teste.py                # Modo Pygame (padrão)
    python roguelike01_teste.py --mode panda3d # Modo Panda3D (opcional)
    streamlit run roguelike01_teste.py         # Painel Streamlit + Pandas
"""

from __future__ import annotations

import math
import random
import subprocess
import sys
import time
from dataclasses import dataclass, field
from typing import List, Optional, Tuple


# ============================================================================
# REGRAS E ESTADO DO JOGO (CORE DESACOPLADO)
# ============================================================================

WIDTH, HEIGHT = 900, 600
SPAWN_INTERVAL = 5.0  # 1 novo mob a cada 5 segundos
MOB_BASE_HP = 2
PLAYER_BASE_HP = 10
PLAYER_BASE_DMG = 1
PLAYER_BASE_ATK_SPEED = 2.0  # tiros por segundo (melhoria soma +1)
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
        self.__init__()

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
        # Sorteia 3 cartas aleatórias (com reposição caso queira permitir repetição,
        # ou sample sem reposição para sempre exibir as 3 distintas embaralhadas)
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

        # Movimento do jogador
        if move_x != 0 or move_y != 0:
            length = math.hypot(move_x, move_y)
            nx, ny = move_x / length, move_y / length
            self.aim_dir = (nx, ny)
            self.player_x += nx * self.player_speed * dt
            self.player_y += ny * self.player_speed * dt
            self.player_x = max(self.player_radius, min(WIDTH - self.player_radius, self.player_x))
            self.player_y = max(self.player_radius, min(HEIGHT - self.player_radius, self.player_y))

        # Tiro (tecla A)
        if shooting:
            self.shoot()

        # Spawn infinito a cada 5 segundos
        self.spawn_timer += dt
        if self.spawn_timer >= SPAWN_INTERVAL:
            self.spawn_timer -= SPAWN_INTERVAL
            self.spawn_mob()

        # Atualiza balas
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

        # Atualiza mobs e dano ao jogador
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


# ============================================================================
# MODO 1: PYGAME (JOGO 2D COMPLETO)
# ============================================================================

def run_pygame() -> None:
    import pygame

    pygame.init()
    screen = pygame.display.set_mode((WIDTH, HEIGHT))
    pygame.display.set_caption("roguelike01.teste - Pygame")
    clock = pygame.time.Clock()

    font = pygame.font.SysFont("consolas", 20)
    font_big = pygame.font.SysFont("consolas", 36, bold=True)
    font_card = pygame.font.SysFont("consolas", 18, bold=True)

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
            elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                if state.choosing_upgrade:
                    for i, rect in enumerate(card_rects):
                        if rect.collidepoint(event.pos):
                            state.apply_upgrade(i)
                            break

        keys = pygame.key.get_pressed()
        move_x = (1 if keys[pygame.K_RIGHT] else 0) - (1 if keys[pygame.K_LEFT] else 0)
        move_y = (1 if keys[pygame.K_DOWN] else 0) - (1 if keys[pygame.K_UP] else 0)
        shooting = keys[pygame.K_a]

        state.update(dt, move_x, move_y, shooting)

        # Renderização
        screen.fill((22, 24, 30))

        # Grade sutil
        for x in range(0, WIDTH, 50):
            pygame.draw.line(screen, (32, 35, 44), (x, 0), (x, HEIGHT))
        for y in range(0, HEIGHT, 50):
            pygame.draw.line(screen, (32, 35, 44), (0, y), (WIDTH, y))

        # Jogador
        pygame.draw.circle(
            screen,
            (80, 200, 120),
            (int(state.player_x), int(state.player_y)),
            state.player_radius,
        )
        # Indicador de mira
        aim_x = int(state.player_x + state.aim_dir[0] * (state.player_radius + 10))
        aim_y = int(state.player_y + state.aim_dir[1] * (state.player_radius + 10))
        pygame.draw.line(screen, (220, 255, 220), (int(state.player_x), int(state.player_y)), (aim_x, aim_y), 3)

        # Balas
        for bullet in state.bullets:
            pygame.draw.circle(screen, (255, 220, 70), (int(bullet.x), int(bullet.y)), bullet.radius)

        # Mobs
        for mob in state.mobs:
            pygame.draw.circle(screen, (220, 70, 80), (int(mob.x), int(mob.y)), mob.radius)
            # Barra de vida do mob
            bar_w = 30
            ratio = max(0, mob.hp / mob.max_hp)
            pygame.draw.rect(screen, (60, 20, 20), (mob.x - bar_w / 2, mob.y - mob.radius - 10, bar_w, 5))
            pygame.draw.rect(screen, (255, 90, 90), (mob.x - bar_w / 2, mob.y - mob.radius - 10, bar_w * ratio, 5))

        # HUD
        hud_text = (
            f"HP: {state.hp}/{state.max_hp}   |   "
            f"LVL: {state.level}   |   "
            f"XP: {state.xp}/{XP_PER_LEVEL}   |   "
            f"DMG: {state.damage}   |   "
            f"ATK SPD: {state.attack_speed:.0f}/s   |   "
            f"ABATES: {state.kills}"
        )
        screen.blit(font.render(hud_text, True, (235, 235, 240)), (18, 14))
        controls = "Setas: Mover | A: Atirar | B: Reiniciar"
        screen.blit(font.render(controls, True, (150, 155, 170)), (18, HEIGHT - 32))

        # Overlay de escolha de cartas ao subir de nível
        card_rects = []
        if state.choosing_upgrade:
            overlay = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
            overlay.fill((0, 0, 0, 185))
            screen.blit(overlay, (0, 0))

            title = font_big.render(f"NÍVEL {state.level}! ESCOLHA 1 CARTA (1, 2, 3 ou clique)", True, (255, 220, 90))
            screen.blit(title, title.get_rect(center=(WIDTH // 2, 130)))

            card_w, card_h, gap = 240, 260, 30
            start_x = (WIDTH - (card_w * 3 + gap * 2)) // 2
            y = 200
            for i, card in enumerate(state.current_cards):
                rect = pygame.Rect(start_x + i * (card_w + gap), y, card_w, card_h)
                card_rects.append(rect)
                pygame.draw.rect(screen, (40, 44, 58), rect, border_radius=12)
                pygame.draw.rect(screen, (255, 220, 90), rect, width=3, border_radius=12)

                num_surf = font_big.render(f"[{i + 1}]", True, (255, 220, 90))
                screen.blit(num_surf, num_surf.get_rect(center=(rect.centerx, rect.y + 45)))

                c_title = font_card.render(card["title"], True, (255, 255, 255))
                screen.blit(c_title, c_title.get_rect(center=(rect.centerx, rect.y + 115)))

                # Quebra simples da descrição
                words = card["desc"].split()
                lines, line = [], ""
                for w in words:
                    if len(line + " " + w) > 22:
                        lines.append(line.strip())
                        line = w
                    else:
                        line += " " + w
                if line:
                    lines.append(line.strip())

                for j, l_txt in enumerate(lines):
                    d_surf = font.render(l_txt, True, (200, 205, 220))
                    screen.blit(d_surf, d_surf.get_rect(center=(rect.centerx, rect.y + 165 + j * 24)))

        # Overlay de Game Over
        if state.game_over:
            overlay = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
            overlay.fill((40, 0, 0, 190))
            screen.blit(overlay, (0, 0))
            go_text = font_big.render("GAME OVER", True, (255, 90, 90))
            sub_text = font.render("Pressione B para reiniciar o jogo", True, (240, 240, 240))
            screen.blit(go_text, go_text.get_rect(center=(WIDTH // 2, HEIGHT // 2 - 20)))
            screen.blit(sub_text, sub_text.get_rect(center=(WIDTH // 2, HEIGHT // 2 + 28)))

        pygame.display.flip()

    pygame.quit()


# ============================================================================
# MODO 2: PANDA3D (EXEMPLO DE INTEGRAÇÃO OPCIONAL)
# ============================================================================

def run_panda3d() -> None:
    from direct.showbase.ShowBase import ShowBase
    from direct.task import Task
    from panda3d.core import TextNode

    class RoguelikePanda3D(ShowBase):
        def __init__(self) -> None:
            super().__init__()
            self.disableMouse()
            self.camera.setPos(0, -18, 12)
            self.camera.lookAt(0, 0, 0)

            self.state = GameState()
            self.hud = TextNode("hud")
            self.hud_np = self.aspect2d.attachNewNode(self.hud)
            self.hud_np.setScale(0.055)
            self.hud_np.setPos(-1.25, 0, 0.88)

            self.keys = {"left": False, "right": False, "up": False, "down": False, "a": False}
            for k in ["arrow_left", "arrow_right", "arrow_up", "arrow_down", "a"]:
                short = k.replace("arrow_", "")
                self.accept(k, self._set_key, [short, True])
                self.accept(f"{k}-up", self._set_key, [short, False])

            self.accept("b", self.state.reset)
            self.accept("1", lambda: self.state.apply_upgrade(0))
            self.accept("2", lambda: self.state.apply_upgrade(1))
            self.accept("3", lambda: self.state.apply_upgrade(2))

            self.last_time = time.time()
            self.taskMgr.add(self._loop, "game_loop")

        def _set_key(self, key: str, value: bool) -> None:
            self.keys[key] = value

        def _loop(self, task):
            now = time.time()
            dt = min(now - self.last_time, 0.1)
            self.last_time = now

            mx = (1 if self.keys["right"] else 0) - (1 if self.keys["left"] else 0)
            my = (1 if self.keys["up"] else 0) - (1 if self.keys["down"] else 0)
            self.state.update(dt, mx, -my, self.keys["a"])

            self.hud.setText(
                f"roguelike01.teste (Panda3D)\n"
                f"HP: {self.state.hp}/{self.state.max_hp} | LVL: {self.state.level} | "
                f"XP: {self.state.xp}/{XP_PER_LEVEL} | Mobs: {len(self.state.mobs)}\n"
                f"DMG: {self.state.damage} | Vel. Ataque: {self.state.attack_speed:.0f}/s\n"
                f"Setas: Mover | A: Atirar | B: Reiniciar | 1/2/3: Upgrade"
            )
            return Task.cont

    RoguelikePanda3D().run()


# ============================================================================
# MODO 3: STREAMLIT + PANDAS (PAINEL WEB)
# ============================================================================

def run_streamlit() -> None:
    import pandas as pd
    import streamlit as st

    st.set_page_config(page_title="roguelike01.teste", layout="centered")
    st.title("🎮 roguelike01.teste")
    st.caption("Painel de regras e launcher (Streamlit + Pandas + Pygame + Panda3D)")

    regras_df = pd.DataFrame(
        [
            {"Mecânica": "Spawn de mobs", "Valor": "1 novo inimigo a cada 5 segundos"},
            {"Mecânica": "Vida do mob", "Valor": "2"},
            {"Mecânica": "Dano do tiro inicial", "Valor": "1 (balas ilimitadas)"},
            {"Mecânica": "XP por abate / Nível", "Valor": "1 XP / 10 XP para subir"},
            {"Mecânica": "Vida inicial do jogador", "Valor": "10 (inimigo causa 1 de dano)"},
            {"Mecânica": "Controles", "Valor": "Setas: mover | A: atirar | B: reiniciar"},
        ]
    )
    st.dataframe(regras_df, use_container_width=True, hide_index=True)

    st.subheader("Cartas de melhoria (Level Up)")
    upgrades_df = pd.DataFrame(UPGRADE_POOL)[["title", "desc"]]
    upgrades_df.columns = ["Melhoria", "Efeito permanente"]
    st.table(upgrades_df)

    col1, col2 = st.columns(2)
    with col1:
        if st.button("▶ Iniciar em Pygame"):
            subprocess.Popen([sys.executable, __file__, "--mode", "pygame"])
            st.success("Janela Pygame iniciada!")
    with col2:
        if st.button("🧊 Iniciar em Panda3D"):
            subprocess.Popen([sys.executable, __file__, "--mode", "panda3d"])
            st.success("Janela Panda3D iniciada!")


# ============================================================================
# ENTRYPOINT
# ============================================================================

if __name__ == "__main__":
    # Detecta se está rodando via `streamlit run`
    running_in_streamlit = "streamlit" in sys.modules and any(
        "streamlit" in arg.lower() for arg in sys.argv
    )
    if running_in_streamlit:
        run_streamlit()
    elif "--mode" in sys.argv and "panda3d" in sys.argv:
        run_panda3d()
    else:
        run_pygame()
