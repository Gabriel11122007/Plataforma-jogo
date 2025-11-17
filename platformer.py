"""
Platformer completo em Pygame
- Estruturado em classes
- Comentado em Português
- Mecânicas: movimento, correr, pular, double-jump, dash, wall-climb,
  plataformas móveis, plataformas que caem, inimigos, spikes, checkpoints,
  vida, moedas, tempo, partículas, parallax, HUD, níveis múltiplos, transições.
- Preparado para usar sprites/sons (opcionais).
- Sem bibliotecas externas além de pygame.

Controles:
- ← / → : andar
- SHIFT : correr (segure)
- Z : pular
- X : dash curto
- ↑ contra parede : escalada / agarrar parede
- C : interação (usar, pegar chave)
- R : reiniciar nível atual
- M : mutar música
- ESC : sair
"""

import pygame
import sys
import math
import random
from collections import deque

# ----------------------------
# CONFIGURAÇÕES GLOBAIS
# ----------------------------
WIDTH, HEIGHT = 1000, 640
FPS = 60

# Física
GRAVITY = 1800.0           # pixels/s^2
TERMINAL_VEL = 1200.0
FRICTION_GROUND = 18.0
ACCELERATION = 5000.0
MAX_WALK_SPEED = 220.0
MAX_RUN_SPEED = 360.0
JUMP_SPEED = 640.0
DOUBLE_JUMP_SPEED = 560.0
DASH_SPEED = 800.0
DASH_TIME = 0.16           # segundos
DASH_COOLDOWN = 0.5

# Mecânicas extras toggle
ENABLE_DOUBLE_JUMP = True
ENABLE_DASH = True
ENABLE_WALL_CLIMB = True

# Assets (coloque caminhos se quiser)
ASSET_PATH_MUSIC = None  # Ex: "assets/music/loop.ogg"
ASSET_PATH_JUMP = None
ASSET_PATH_DMG = None
ASSET_PATH_COIN = None
ASSET_PATH_DEATH = None

# Cores
WHITE = (255, 255, 255)
BLACK = (0, 0, 0)
SKY = (120, 180, 255)
GROUND_COLOR = (80, 40, 20)
PLATFORM_COLOR = (160, 110, 60)
PLAYER_COLOR = (200, 30, 60)
ENEMY_COLOR = (30, 30, 120)
SPIKE_COLOR = (30, 30, 30)
HUD_BG = (0, 0, 0, 180)

# Utility small functions
def clamp(n, a, b):
    return max(a, min(b, n))

def load_sound(path):
    if not path:
        return None
    try:
        return pygame.mixer.Sound(path)
    except Exception as e:
        print("Erro ao carregar som:", path, e)
        return None

# ----------------------------
# CLASSES DO JOGO
# ----------------------------

class Particle:
    """Partícula simples para efeitos (pulo, colisão, etc)."""
    def __init__(self, pos, vel, life, radius=3):
        self.pos = pygame.Vector2(pos)
        self.vel = pygame.Vector2(vel)
        self.life = life
        self.max_life = life
        self.radius = radius
        self.color = (255, 255, 255)

    def update(self, dt):
        self.pos += self.vel * dt
        self.life -= dt
        # gravidade leve
        self.vel.y += 900 * dt

    def draw(self, surf, camera):
        if self.life <= 0: return
        alpha = clamp(self.life / self.max_life, 0, 1)
        color = (int(self.color[0]*alpha), int(self.color[1]*alpha), int(self.color[2]*alpha))
        pygame.draw.circle(surf, color, (int(self.pos.x - camera.x), int(self.pos.y - camera.y)), max(1, int(self.radius*alpha)))


class ParticleSystem:
    """Gerencia partículas e pequenos efeitos visuais."""
    def __init__(self):
        self.particles = []

    def emit(self, pos, count=8, spread=120, speed=200, life=0.5, color=(255,255,255), radius=3):
        for i in range(count):
            angle = math.radians(random.uniform(-spread/2, spread/2))
            vel = pygame.Vector2(math.cos(angle), math.sin(angle)) * random.uniform(speed*0.4, speed)
            p = Particle(pos, vel, random.uniform(life*0.6, life*1.2), radius)
            p.color = color
            self.particles.append(p)

    def update(self, dt):
        for p in self.particles:
            p.update(dt)
        self.particles = [p for p in self.particles if p.life > 0]

    def draw(self, surf, camera):
        for p in self.particles:
            p.draw(surf, camera)


class Camera:
    """Câmera simples que segue o jogador com suavização."""
    def __init__(self, width, height):
        self.x = 0
        self.y = 0
        self.width = width
        self.height = height
        self.smooth = 10.0

    def follow(self, target_rect, dt):
        target_x = target_rect.centerx - self.width//2
        target_y = target_rect.centery - self.height//2
        self.x += (target_x - self.x) * clamp(self.smooth * dt, 0, 1)
        self.y += (target_y - self.y) * clamp(self.smooth * dt, 0, 1)
        # Boundaries could be applied per level
        if self.x < 0: self.x = 0
        if self.y < 0: self.y = 0


class Platform(pygame.sprite.Sprite):
    """Plataforma base (retângulo)"""
    def __init__(self, x, y, w, h, type="static"):
        super().__init__()
        self.rect = pygame.Rect(x, y, w, h)
        self.type = type  # 'static', 'moving', 'falling'
        # Movement for moving platforms
        self.move_axis = 'x'
        self.move_range = 0
        self.move_speed = 0
        self.start_pos = pygame.Vector2(x, y)
        self.t = 0.0
        # for falling platforms
        self.fall_when_stepped = False
        self.falling = False
        self.fall_timer = 0.0

    def update(self, dt):
        if self.type == 'moving':
            self.t += dt
            if self.move_axis == 'x':
                self.rect.x = int(self.start_pos.x + math.sin(self.t * self.move_speed) * self.move_range)
            else:
                self.rect.y = int(self.start_pos.y + math.sin(self.t * self.move_speed) * self.move_range)
        if self.type == 'falling' and self.falling:
            # simple drop after timer
            self.fall_timer += dt
            if self.fall_timer > 0.25:
                self.rect.y += int(600 * dt)
        # static does nothing

    def draw(self, surf, camera):
        pygame.draw.rect(surf, PLATFORM_COLOR, self.rect.move(-camera.x, -camera.y))


class Spike(pygame.sprite.Sprite):
    """Armadilha com dano. Desenhado como triângulos."""
    def __init__(self, x, y, w=32, h=16):
        super().__init__()
        self.rect = pygame.Rect(x, y, w, h)

    def draw(self, surf, camera):
        r = self.rect.move(-camera.x, -camera.y)
        # draw simple triangle spikes
        points = [(r.left, r.bottom), (r.centerx, r.top), (r.right, r.bottom)]
        pygame.draw.polygon(surf, SPIKE_COLOR, points)


class Coin:
    """Moeda coletável."""
    SIZE = 16
    def __init__(self, x, y):
        self.rect = pygame.Rect(x, y, Coin.SIZE, Coin.SIZE)
        self.collected = False

    def draw(self, surf, camera):
        if self.collected: return
        r = self.rect.move(-camera.x, -camera.y)
        pygame.draw.circle(surf, (255, 215, 0), r.center, Coin.SIZE//2)


class Checkpoint:
    """Checkpoint que salva posição do jogador."""
    def __init__(self, x, y):
        self.rect = pygame.Rect(x, y, 24, 48)
        self.active = False

    def draw(self, surf, camera):
        r = self.rect.move(-camera.x, -camera.y)
        color = (0, 200, 50) if self.active else (120, 120, 120)
        pygame.draw.rect(surf, color, r)


class Door:
    """Porta que pode ser aberta com chave."""
    def __init__(self, x, y, w=48, h=80, color=(90,50,20)):
        self.rect = pygame.Rect(x, y, w, h)
        self.open = False
        self.color = color

    def draw(self, surf, camera):
        r = self.rect.move(-camera.x, -camera.y)
        if self.open:
            # draw open doorway
            pygame.draw.rect(surf, (50,200,50), r)
        else:
            pygame.draw.rect(surf, self.color, r)


class Key:
    """Chave para abrir portas."""
    def __init__(self, x, y):
        self.rect = pygame.Rect(x, y, 20, 20)
        self.collected = False

    def draw(self, surf, camera):
        if self.collected: return
        r = self.rect.move(-camera.x, -camera.y)
        pygame.draw.rect(surf, (200,180,0), r)


class ItemPower:
    """Item que concede poder temporário (ex: invencibilidade ou super salto)."""
    def __init__(self, x, y, kind="invincible", duration=5.0):
        self.rect = pygame.Rect(x, y, 20, 20)
        self.kind = kind
        self.duration = duration
        self.taken = False

    def draw(self, surf, camera):
        if self.taken: return
        r = self.rect.move(-camera.x, -camera.y)
        color = (0,200,200) if self.kind=="invincible" else (150,50,255)
        pygame.draw.rect(surf, color, r)


class Projectile:
    """Projetil (opcional), disparado por inimigos."""
    def __init__(self, x, y, vel):
        self.pos = pygame.Vector2(x, y)
        self.vel = pygame.Vector2(vel)
        self.rect = pygame.Rect(x, y, 10, 10)
        self.dead = False

    def update(self, dt):
        self.pos += self.vel * dt
        self.rect.topleft = (int(self.pos.x), int(self.pos.y))

    def draw(self, surf, camera):
        r = self.rect.move(-camera.x, -camera.y)
        pygame.draw.rect(surf, (180, 40, 40), r)


class Enemy:
    """Inimigo básico com IA simples (patrulha ou persegue)."""
    def __init__(self, x, y, w=32, h=48, patrol_range=120, speed=80, aggressive=False):
        self.rect = pygame.Rect(x, y, w, h)
        self.start_x = x
        self.patrol_range = patrol_range
        self.speed = speed
        self.direction = 1
        self.health = 1
        self.dead = False
        self.aggressive = aggressive
        self.vel = pygame.Vector2(0,0)
        # For simple projectile attack
        self.projectiles = []
        self.shoot_timer = 0.0

    def update(self, dt, player_pos=None):
        if self.dead:
            return
        # basic patrol
        if self.aggressive and player_pos:
            # move towards player if close
            dist = player_pos.x - self.rect.centerx
            if abs(dist) < 400:
                self.direction = 1 if dist > 0 else -1
                self.vel.x = self.direction * self.speed * 1.2
            else:
                self.vel.x = 0
        else:
            self.vel.x = self.direction * self.speed
            # bounce within patrol range
            if abs(self.rect.x - self.start_x) > self.patrol_range:
                self.direction *= -1

        # apply movement
        self.rect.x += int(self.vel.x * dt)

        # update projectiles
        for p in self.projectiles:
            p.update(dt)
        self.projectiles = [p for p in self.projectiles if 0 <= p.pos.x <= 5000 and not p.dead]

    def draw(self, surf, camera):
        if self.dead: return
        r = self.rect.move(-camera.x, -camera.y)
        pygame.draw.rect(surf, ENEMY_COLOR, r)
        # draw projectiles
        for p in self.projectiles:
            p.draw(surf, camera)

    def shoot(self, target_pos):
        # simple projectile towards target
        dir_vec = pygame.Vector2(target_pos) - pygame.Vector2(self.rect.center)
        if dir_vec.length() == 0:
            dir_vec = pygame.Vector2(1,0)
        dir_vec = dir_vec.normalize()
        p = Projectile(self.rect.centerx, self.rect.centery, dir_vec * 320)
        self.projectiles.append(p)


class Player:
    """Jogador com física, animações simples e mecânicas extras."""
    WIDTH = 32
    HEIGHT = 56

    def __init__(self, x, y):
        self.rect = pygame.Rect(x, y, Player.WIDTH, Player.HEIGHT)
        self.pos = pygame.Vector2(x, y)
        self.vel = pygame.Vector2(0, 0)
        self.acc = pygame.Vector2(0, 0)
        self.on_ground = False
        self.facing = 1
        self.color = PLAYER_COLOR

        # state
        self.can_double_jump = ENABLE_DOUBLE_JUMP
        self.double_jumped = False

        self.dash_time = 0.0
        self.dash_cool = 0.0
        self.dashing = False

        self.wall_slide = False
        self.wall_dir = 0

        # life / HUD
        self.max_hp = 5
        self.hp = self.max_hp
        self.invincible_timer = 0.0
        self.blink = False

        # collectibles
        self.coins = 0
        self.keys = 0

        # time tracking
        self.time = 0.0

        # checkpoint respawn
        self.spawn_point = pygame.Vector2(x, y)

        # powerups
        self.power_state = None
        self.power_timer = 0.0

    def respawn(self):
        """Respawnar no checkpoint."""
        self.pos = pygame.Vector2(self.spawn_point)
        self.rect.topleft = (int(self.pos.x), int(self.pos.y))
        self.vel = pygame.Vector2(0,0)
        self.hp = self.max_hp
        self.invincible_timer = 0.0

    def apply_input(self, keys, dt):
        """Lê entrada e ajusta aceleração/velocidade."""
        # horizontal input
        desired_speed = 0
        if keys[pygame.K_LEFT] or keys[pygame.K_a]:
            desired_speed = -MAX_WALK_SPEED
        if keys[pygame.K_RIGHT] or keys[pygame.K_d]:
            desired_speed = MAX_WALK_SPEED
        # running with shift
        if keys[pygame.K_LSHIFT] or keys[pygame.K_RSHIFT]:
            desired_speed *= MAX_RUN_SPEED / MAX_WALK_SPEED

        # acceleration towards desired speed
        diff = desired_speed - self.vel.x
        accel = clamp(diff, -ACCELERATION*dt, ACCELERATION*dt)
        self.vel.x += accel

        # limit velocity
        self.vel.x = clamp(self.vel.x, -MAX_RUN_SPEED, MAX_RUN_SPEED)

    def jump(self):
        """Pular (inclui double jump)."""
        if self.on_ground:
            self.vel.y = -JUMP_SPEED
            self.on_ground = False
            self.double_jumped = False
            return True
        elif ENABLE_DOUBLE_JUMP and not self.double_jumped:
            self.vel.y = -DOUBLE_JUMP_SPEED
            self.double_jumped = True
            return True
        return False

    def dash(self):
        """Dash curto na direção atual, com cooldown."""
        if not ENABLE_DASH: 
            return False
        if self.dash_cool > 0 or self.dashing:
            return False
        self.dashing = True
        self.dash_time = DASH_TIME
        self.dash_cool = DASH_COOLDOWN
        # set dash velocity
        self.vel.x = DASH_SPEED * self.facing
        self.vel.y = 0
        return True

    def hurt(self, amt=1):
        """Recebe dano, aplica invencibilidade temporária."""
        if self.invincible_timer > 0:
            return
        self.hp -= amt
        self.invincible_timer = 1.0
        # blink effect for 1s
        self.blink = True

    def update(self, dt, level):
        """Atualiza física, timers e interações com o level (plataformas, inimigos, etc)"""
        self.time += dt
        # timers
        if self.invincible_timer > 0:
            self.invincible_timer -= dt
            if self.invincible_timer <= 0:
                self.blink = False
        if self.dash_cool > 0:
            self.dash_cool -= dt
        if self.dashing:
            self.dash_time -= dt
            if self.dash_time <= 0:
                self.dashing = False

        # gravity
        if not self.on_ground and not self.dashing:
            self.vel.y += GRAVITY * dt
            self.vel.y = min(self.vel.y, TERMINAL_VEL)

        # wall climb mechanic (very simple)
        if ENABLE_WALL_CLIMB and self.wall_slide:
            # slow descent
            self.vel.y = clamp(self.vel.y, -9999, 120)

        # apply movement with collision using level
        self.move_and_collide(self.vel * dt, level)

        # powerups
        if self.power_state:
            self.power_timer -= dt
            if self.power_timer <= 0:
                self.power_state = None

    def move_and_collide(self, movement, level):
        """Move o jogador e resolve colisões com plataformas e paredes (tileless)."""
        # move x
        self.pos.x += movement.x
        self.rect.x = int(self.pos.x)
        collided = []
        for p in level.platforms:
            if self.rect.colliderect(p.rect):
                collided.append(p)
        for p in collided:
            if movement.x > 0:
                # hit right side
                self.rect.right = p.rect.left
                self.pos.x = self.rect.x
                self.vel.x = 0
                # wall detection
                self.wall_slide = True
                self.wall_dir = -1
            elif movement.x < 0:
                self.rect.left = p.rect.right
                self.pos.x = self.rect.x
                self.vel.x = 0
                self.wall_slide = True
                self.wall_dir = 1
        if not collided:
            self.wall_slide = False
            self.wall_dir = 0

        # move y
        self.pos.y += movement.y
        self.rect.y = int(self.pos.y)
        collided = []
        self.on_ground = False
        for p in level.platforms:
            if self.rect.colliderect(p.rect):
                collided.append(p)

        for p in collided:
            # landing on top
            if movement.y > 0 and self.rect.bottom >= p.rect.top and self.rect.bottom - movement.y <= p.rect.top + 1:
                self.rect.bottom = p.rect.top
                self.pos.y = self.rect.y
                self.vel.y = 0
                self.on_ground = True
                self.double_jumped = False
                # if falling platform, trigger
                if p.type == 'falling' and not p.falling:
                    p.falling = True
                    p.fall_timer = 0.0
                # generate landing particles
                level.particles.emit((self.rect.centerx, self.rect.bottom + 2), count=8, spread=140, speed=160, life=0.35, color=(200,200,255), radius=3)
            # hit head
            elif movement.y < 0 and self.rect.top <= p.rect.bottom and self.rect.top - movement.y >= p.rect.bottom - 1:
                self.rect.top = p.rect.bottom
                self.pos.y = self.rect.y
                self.vel.y = 0
            # side collision already handled in x-phase
        # collisions with spikes
        for sp in level.spikes:
            if self.rect.colliderect(sp.rect):
                self.hurt(1)
                # spawn particles
                level.particles.emit(self.rect.center, count=10, spread=360, speed=200, life=0.5, color=(255,50,50), radius=4)

        # collisions with enemies (simplified)
        for e in level.enemies:
            if e.dead: continue
            if self.rect.colliderect(e.rect):
                # check if stomp
                if self.vel.y > 120 and self.rect.bottom - e.rect.top < 20:
                    # stomp enemy
                    e.dead = True
                    self.vel.y = -JUMP_SPEED * 0.7
                    level.particles.emit(e.rect.center, count=12, spread=360, speed=260, life=0.6, color=(255,220,60), radius=4)
                else:
                    self.hurt(1)

        # collision with enemy projectiles
        for e in level.enemies:
            for p in e.projectiles:
                if p.rect.colliderect(self.rect):
                    p.dead = True
                    self.hurt(1)

        # collect coins
        for c in level.coins:
            if not c.collected and self.rect.colliderect(c.rect):
                c.collected = True
                self.coins += 1
                level.particles.emit(c.rect.center, count=6, spread=180, speed=160, life=0.4, color=(255,215,0), radius=3)
                if level.sfx_coin:
                    level.sfx_coin.play()

        # collect keys
        for k in level.keys:
            if not k.collected and self.rect.colliderect(k.rect):
                k.collected = True
                self.keys += 1
                level.particles.emit(k.rect.center, count=8, spread=180, speed=160, life=0.5, color=(200,180,0), radius=4)

        # collect powerups
        for it in level.items:
            if not it.taken and self.rect.colliderect(it.rect):
                it.taken = True
                self.power_state = it.kind
                self.power_timer = it.duration
                # example effect: if super jump
                if it.kind == "superjump":
                    self.vel.y = -JUMP_SPEED * 1.1
                level.particles.emit(it.rect.center, count=12, spread=360, speed=220, life=0.7, color=(120,50,255), radius=5)

        # checkpoint activation
        for cp in level.checkpoints:
            if self.rect.colliderect(cp.rect):
                if not cp.active:
                    cp.active = True
                    # deactivate others
                    for other in level.checkpoints:
                        if other is not cp:
                            other.active = False
                    self.spawn_point = pygame.Vector2(cp.rect.x, cp.rect.y - self.rect.height)
                    # small feedback
                    level.particles.emit(cp.rect.center, count=16, spread=360, speed=220, life=0.9, color=(0,200,50), radius=5)

        # door interaction
        for d in level.doors:
            if self.rect.colliderect(d.rect):
                if d.open:
                    # level finished: advance
                    level.complete = True

        # water interaction (optional): small slow down region handled in level

        # update rect based on pos
        self.rect.topleft = (int(self.pos.x), int(self.pos.y))


class Level:
    """Representa um nível com plataformas, inimigos, moedas etc."""
    def __init__(self, idx=0):
        self.idx = idx
        self.platforms = []
        self.spikes = []
        self.enemies = []
        self.coins = []
        self.keys = []
        self.items = []
        self.doors = []
        self.checkpoints = []
        self.particles = ParticleSystem()
        self.width = 4000
        self.height = 2000
        self.complete = False
        self.time_limit = None  # segundos (opcional)

        # sounds
        self.sfx_jump = load_sound(ASSET_PATH_JUMP)
        self.sfx_coin = load_sound(ASSET_PATH_COIN)
        self.sfx_dmg = load_sound(ASSET_PATH_DMG)
        self.sfx_death = load_sound(ASSET_PATH_DEATH)

        # parallax layers simple config: list of speeds and colors
        self.parallax = [
            {'color': (100,160,255), 'speed': 0.2, 'height': HEIGHT},
            {'color': (80,130,220), 'speed': 0.4, 'height': HEIGHT//2},
            {'color': (40,100,180), 'speed': 0.7, 'height': HEIGHT//3},
        ]

    def update(self, dt):
        for p in self.platforms:
            p.update(dt)
        for e in self.enemies:
            e.update(dt)
        for sp in self.spikes:
            pass
        for it in self.items:
            pass
        self.particles.update(dt)

    def draw_parallax(self, surf, camera):
        # draw parallax layers as color bands for simplicity
        for i, layer in enumerate(self.parallax):
            offset_x = -camera.x * layer['speed'] % self.width
            rect = pygame.Rect(-offset_x, 0, self.width, layer['height'])
            surf.fill(layer['color'], rect)
            # duplicate to fill
            rect2 = rect.move(self.width, 0)
            surf.fill(layer['color'], rect2)

    def draw(self, surf, camera):
        # parallax background
        self.draw_parallax(surf, camera)
        # draw platforms
        for p in self.platforms:
            p.draw(surf, camera)
        # spikes
        for sp in self.spikes:
            sp.draw(surf, camera)
        # coins
        for c in self.coins:
            c.draw(surf, camera)
        # keys
        for k in self.keys:
            k.draw(surf, camera)
        # items
        for it in self.items:
            it.draw(surf, camera)
        # enemies
        for e in self.enemies:
            e.draw(surf, camera)
        # doors
        for d in self.doors:
            d.draw(surf, camera)
        # checkpoints
        for cp in self.checkpoints:
            cp.draw(surf, camera)
        # particles on top
        self.particles.draw(surf, camera)


class HUD:
    """Interface (vida, moedas, tempo, powerups)."""
    def __init__(self):
        pass

    def draw(self, surf, player, level, volume):
        # top-left: hearts and coins
        # draw semi-transparent background
        s = pygame.Surface((360, 72), pygame.SRCALPHA)
        s.fill((30,30,30,120))
        surf.blit(s, (10,10))
        # HP (hearts)
        heart_w = 24
        for i in range(player.max_hp):
            x = 20 + i*(heart_w + 6)
            y = 24
            rect = pygame.Rect(x, y, heart_w, heart_w)
            if i < player.hp:
                pygame.draw.rect(surf, (255,40,40), rect)
            else:
                pygame.draw.rect(surf, (80,80,80), rect)
        # coins
        pygame.draw.circle(surf, (255,215,0), (20+5*heart_w+40, 36), 10)
        font = pygame.font.SysFont("Arial", 20)
        txt = font.render(f"x {player.coins}", True, WHITE)
        surf.blit(txt, (20+5*heart_w+60, 24))
        # time
        time_txt = font.render(f"Time: {int(player.time)}s", True, WHITE)
        surf.blit(time_txt, (220, 20))
        # keys
        key_txt = font.render(f"Keys: {player.keys}", True, WHITE)
        surf.blit(key_txt, (220, 40))
        # powerup
        if player.power_state:
            p_txt = font.render(f"Power: {player.power_state} ({int(player.power_timer)}s)", True, WHITE)
            surf.blit(p_txt, (420, 24))
        # volume
        vol_txt = font.render(f"Vol: {int(volume*100)}%", True, WHITE)
        surf.blit(vol_txt, (WIDTH - 110, 24))


class UI:
    """Mensagens e telas (pause, game over, level complete)."""
    def __init__(self):
        self.font = pygame.font.SysFont("Arial", 36)
        self.small = pygame.font.SysFont("Arial", 20)
        self.transition_alpha = 0.0
        self.transition_speed = 3.0
        self.transitioning = False
        self.transition_dir = 1  # 1 fade out then in, -1 reverse

    def screen_text_center(self, surf, text, y=None, color=WHITE, size=36):
        font = pygame.font.SysFont("Arial", size)
        r = font.render(text, True, color)
        rect = r.get_rect(center=(WIDTH//2, (y if y else HEIGHT//2)))
        surf.blit(r, rect)

    def draw_game_over(self, surf):
        # overlay
        overlay = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
        overlay.fill((0,0,0,200))
        surf.blit(overlay, (0,0))
        self.screen_text_center(surf, "GAME OVER", HEIGHT//2 - 40, color=(255,60,60), size=72)
        self.screen_text_center(surf, "Press R to respawn or ESC to quit", HEIGHT//2 + 40, color=WHITE, size=28)

    def draw_level_complete(self, surf):
        overlay = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
        overlay.fill((0,0,0,180))
        surf.blit(overlay, (0,0))
        self.screen_text_center(surf, "LEVEL COMPLETE!", HEIGHT//2 - 40, color=(100,255,100), size=64)
        self.screen_text_center(surf, "Press C to continue", HEIGHT//2 + 40, color=WHITE, size=28)


# ----------------------------
# GERADOR DE NÍVEIS (exemplos)
# ----------------------------
def create_demo_level(idx=0):
    """Cria um nível de demonstração com múltiplas mecânicas."""
    level = Level(idx)
    # ground
    level.platforms.append(Platform(0, 560, 2000, 80))
    # floating platforms
    level.platforms.append(Platform(300, 460, 160, 20))
    level.platforms.append(Platform(520, 420, 120, 20))
    level.platforms.append(Platform(680, 350, 120, 20))
    # moving horizontal platform
    p = Platform(900, 500, 140, 20, type='moving')
    p.move_axis = 'x'
    p.move_range = 160
    p.move_speed = 1.2
    level.platforms.append(p)
    # moving vertical platform
    p2 = Platform(1200, 440, 120, 20, type='moving')
    p2.move_axis = 'y'
    p2.move_range = 80
    p2.move_speed = 1.8
    level.platforms.append(p2)
    # falling platform
    pf = Platform(1500, 380, 140, 20, type='falling')
    pf.fall_when_stepped = True
    level.platforms.append(pf)
    # some more platforms to make a path
    for i in range(5):
        level.platforms.append(Platform(1600 + i*140, 520 - i*80, 120, 20))

    # spikes
    level.spikes.append(Spike(760, 544, 96, 16))
    level.spikes.append(Spike(2000, 544, 96, 16))

    # coins
    level.coins.append(Coin(320, 420))
    level.coins.append(Coin(540, 380))
    level.coins.append(Coin(700, 310))
    level.coins.append(Coin(930, 460))
    level.coins.append(Coin(1220, 400))
    for i in range(5):
        level.coins.append(Coin(1700 + i*120, 480 - i*60))

    # enemies
    level.enemies.append(Enemy(760, 504, patrol_range=80, speed=70))
    level.enemies.append(Enemy(1400, 504, patrol_range=200, speed=90, aggressive=True))

    # keys and doors
    level.keys.append(Key(520, 380))
    level.doors.append(Door(2050, 480, 48, 80))

    # checkpoints
    level.checkpoints.append(Checkpoint(900, 420))
    level.checkpoints.append(Checkpoint(1700, 440))

    # items/powerups
    level.items.append(ItemPower(1220, 360, kind="invincible", duration=6.0))
    level.items.append(ItemPower(1900, 420, kind="superjump", duration=6.0))

    # level size
    level.width = 2400
    level.height = 1200

    return level

# ----------------------------
# JOGO (Game loop e gerencia estados)
# ----------------------------
class Game:
    def __init__(self):
        pygame.init()
        self.screen = pygame.display.set_mode((WIDTH, HEIGHT))
        pygame.display.set_caption("Platformer - Demo")
        self.clock = pygame.time.Clock()
        # mixers
        pygame.mixer.init()
        self.volume = 0.6
        pygame.mixer.music.set_volume(self.volume)
        # load music if present
        if ASSET_PATH_MUSIC:
            try:
                pygame.mixer.music.load(ASSET_PATH_MUSIC)
                pygame.mixer.music.play(-1)
            except Exception as e:
                print("Não foi possível carregar música:", e)

        # states
        self.running = True
        self.paused = False
        self.level_index = 0
        self.levels = [create_demo_level(0), create_demo_level(1)]
        # tweak second level to be harder
        self.levels[1].platforms = self.levels[0].platforms.copy()
        self.levels[1].enemies = [Enemy(760, 504, patrol_range=120, speed=100), Enemy(1400, 504, patrol_range=300, speed=120, aggressive=True)]

        # player
        self.player = Player(64, 420)
        # load first level
        self.current_level = self.levels[self.level_index]
        self.camera = Camera(WIDTH, HEIGHT)
        # HUD/UI
        self.hud = HUD()
        self.ui = UI()

        # debug
        self.show_fps = True

        # sound fallback if no sound files
        self.sfx_jump = load_sound(ASSET_PATH_JUMP)
        self.sfx_coin = load_sound(ASSET_PATH_COIN)

    def switch_level(self, idx):
        """Troca de nível, com ajuste de câmera e respawn do jogador."""
        if idx < 0 or idx >= len(self.levels): 
            return
        self.level_index = idx
        self.current_level = self.levels[idx]
        # position player at first checkpoint or beginning
        if self.current_level.checkpoints:
            cp = self.current_level.checkpoints[0]
            self.player.spawn_point = pygame.Vector2(cp.rect.x, cp.rect.y - self.player.rect.height)
        else:
            self.player.spawn_point = pygame.Vector2(64, 420)
        self.player.respawn()
        self.camera.x = 0
        self.camera.y = 0

    def handle_events(self):
        keys = pygame.key.get_pressed()
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                self.running = False
            elif event.type == pygame.KEYDOWN:
                if event.key == pygame.K_ESCAPE:
                    self.running = False
                if event.key == pygame.K_z:
                    jumped = self.player.jump()
                    if jumped and self.current_level.sfx_jump:
                        self.current_level.sfx_jump.play()
                    # particles on jump
                    if jumped:
                        self.current_level.particles.emit((self.player.rect.centerx, self.player.rect.bottom), count=10, spread=160, speed=140, life=0.45, color=(200,200,255), radius=3)
                if event.key == pygame.K_x:
                    # dash
                    if self.player.dash():
                        # dash particle burst
                        self.current_level.particles.emit(self.player.rect.center, count=12, spread=80, speed=300, life=0.3, color=(255,255,255), radius=3)
                if event.key == pygame.K_r:
                    # respawn
                    self.player.respawn()
                if event.key == pygame.K_m:
                    # toggle music
                    if pygame.mixer.music.get_busy():
                        pygame.mixer.music.stop()
                    else:
                        try:
                            pygame.mixer.music.play(-1)
                        except:
                            pass
                if event.key == pygame.K_c:
                    # if level complete advance
                    if self.current_level.complete:
                        next_idx = (self.level_index + 1) % len(self.levels)
                        self.switch_level(next_idx)
                if event.key == pygame.K_UP:
                    # climb wall: if wallslide, allow small cling
                    if self.player.wall_slide and ENABLE_WALL_CLIMB:
                        self.player.vel.y = -300
            elif event.type == pygame.MOUSEBUTTONDOWN:
                pass
        return keys

    def update(self, dt, keys):
        # volume control by mouse wheel or keys? allow + and - for quick adjust
        if keys[pygame.K_KP_PLUS] or keys[pygame.K_PLUS]:
            self.volume = clamp(self.volume + dt, 0.0, 1.0)
            pygame.mixer.music.set_volume(self.volume)
        if keys[pygame.K_KP_MINUS] or keys[pygame.K_MINUS]:
            self.volume = clamp(self.volume - dt, 0.0, 1.0)
            pygame.mixer.music.set_volume(self.volume)

        if self.player.hp <= 0:
            # game over state; wait for R or ESC handled in events
            return

        # player input
        self.player.apply_input(keys, dt)

        # update level and entities
        self.current_level.update(dt)
        # update player
        self.player.update(dt, self.current_level)

        # enemy actions: some shoot occasionally
        for e in self.current_level.enemies:
            e.shoot_timer += dt
            if e.shoot_timer > 2.0:
                e.shoot_timer = 0.0
                if e.aggressive:
                    e.shoot(self.player.rect.center)

        # open door if key available
        for d in self.current_level.doors:
            if not d.open and self.player.keys > 0:
                d.open = True
                self.player.keys -= 1

        # update camera to follow player
        self.camera.follow(self.player.rect, dt)

    def draw(self):
        # background
        self.current_level.draw(self.screen, self.camera)
        # player
        # draw player with blink effect when invincible
        if not (self.player.blink and int(self.player.invincible_timer * 10) % 2 == 0):
            r = self.player.rect.move(-self.camera.x, -self.camera.y)
            pygame.draw.rect(self.screen, self.player.color, r)
        # draw level overlays
        # draw HUD
        self.hud.draw(self.screen, self.player, self.current_level, self.volume)
        # particles above all
        # (already drawn inside level)
        # draw debug fps
        if self.show_fps:
            font = pygame.font.SysFont("Arial", 16)
            fps = int(self.clock.get_fps())
            txt = font.render(f"FPS: {fps}", True, WHITE)
            self.screen.blit(txt, (WIDTH - 80, HEIGHT - 28))
        # game over screen
        if self.player.hp <= 0:
            self.ui.draw_game_over(self.screen)
        # level complete
        if self.current_level.complete:
            self.ui.draw_level_complete(self.screen)

    def run(self):
        dt = 0
        while self.running:
            dt = self.clock.tick(FPS) / 1000.0
            keys = self.handle_events()
            if not self.paused:
                self.update(dt, keys)
            # clear screen
            self.screen.fill(SKY)
            # draw everything
            self.draw()
            pygame.display.flip()
        pygame.quit()
        sys.exit()


if __name__ == "__main__":
    Game().run()
