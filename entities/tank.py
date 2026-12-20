import math
import arcade

from config import (SCALE, LIVES, MAX_SPEED, ACCELERATION, BRAKINGFORCE,
                    HULLROTATIONSPEED, TURRETROTATIONSPEED, RELOUDTIME)
from entities.bullet_class import Bullet
from entities.particles import make_smoke_puff

REVERSE_K = 0.55           # задний ход медленнее переднего
COLLISION_DAMP = 0.35      # гасим скорость об препятствие, без отскока-вибрации
BARREL_OFFSET = 11 * SCALE
MUZZLE_OFFSET = 15 * SCALE

# turret_id: (урон, множитель скорости пули)
BULLET_MODIFIERS = {1: (1, 1), 2: (2.5, 0.6), 3: (2, 1.75)}

# color: (перезарядка, жизни, макс. скорость)
MODIFICATIONS = {
    'red':    (RELOUDTIME,       LIVES,                  MAX_SPEED),
    'blue':   (RELOUDTIME / 1.5, LIVES,                  MAX_SPEED / 1.5),
    'green':  (RELOUDTIME * 1.5, LIVES * 2,              MAX_SPEED),
    'yellow': (RELOUDTIME,       LIVES / 1.5,            MAX_SPEED * 1.5),
}

_SMOKE_TEXTURE = None


def smoke_texture():
    global _SMOKE_TEXTURE
    if _SMOKE_TEXTURE is None:
        _SMOKE_TEXTURE = arcade.make_soft_circle_texture(
            20 * SCALE, arcade.color.LIGHT_GRAY, 255, 80)
    return _SMOKE_TEXTURE


def angle_diff(target, current):
    """Кратчайшая разница углов: (-180, 180]."""
    return (target - current + 180) % 360 - 180


class Tank_hull(arcade.Sprite):
    def __init__(self, x, y, path, max_speed):
        super().__init__(path, center_x=x, center_y=y, scale=SCALE, angle=180)
        self.max_speed = max_speed
        self.speed = 0.0
        self.collid = False

    def update(self, delta_time, control):
        forward, backward, right, left = control

        # линейный разгон/торможение в px/с² — не зависит от частоты кадров
        if forward and not backward:
            if self.speed < 0:                      # разворот через тормоз
                self.speed = min(0.0, self.speed + BRAKINGFORCE * 2 * delta_time)
            else:
                self.speed = min(self.speed + ACCELERATION * delta_time,
                                 self.max_speed)
        elif backward and not forward:
            if self.speed > 0:
                self.speed = max(0.0, self.speed - BRAKINGFORCE * 2 * delta_time)
            else:
                self.speed = max(self.speed - ACCELERATION * delta_time,
                                 -self.max_speed * REVERSE_K)
        else:
            brake = BRAKINGFORCE * delta_time
            if self.speed > 0:
                self.speed = max(0.0, self.speed - brake)
            else:
                self.speed = min(0.0, self.speed + brake)

        if right != left:
            turn = HULLROTATIONSPEED * delta_time * (1 if right else -1)
            self.angle = (self.angle + turn) % 360

        if self.collid:
            self.speed *= COLLISION_DAMP   # физика сама откатит ось → скользим

        a = math.radians(self.angle + 180)
        self.change_x = self.speed * math.sin(a) * delta_time
        self.change_y = self.speed * math.cos(a) * delta_time


class Tank_turret(arcade.Sprite):
    def __init__(self, path, bullet_path, bullets, hull, reloudtime,
                 turret_id, emitters):
        super().__init__(path, scale=SCALE,
                         center_x=hull.center_x, center_y=hull.center_y)
        self.bullet_path = bullet_path
        self.smoke_texture = smoke_texture()
        self.shoot_sound = arcade.load_sound("assets/sounds/shoot.wav")
        self.bullets = bullets
        self.emitters = emitters
        self.hull = hull
        self.bullet_damage, self.bullet_speed = BULLET_MODIFIERS[turret_id]
        self.reloudtimer = 0.0
        self.reloudtime = reloudtime

    def update(self, delta_time, control):
        self.turret_update(delta_time, control[1])
        self.tank_shooting(delta_time, control[0])

    def turret_update(self, delta_time, aim_point):
        Hx, Hy = self.hull.position
        Ax, Ay = aim_point                      # мировые координаты курсора

        if Ax != Hx or Ay != Hy:
            target = math.degrees(math.atan2(Hx - Ax, Hy - Ay))
        else:
            target = self.angle

        diff = angle_diff(target, self.angle)
        turn = TURRETROTATIONSPEED * delta_time
        self.angle = (self.angle + max(-turn, min(turn, diff))) % 360

        a = math.radians(self.angle)
        self.position = (Hx - BARREL_OFFSET * math.sin(a),
                         Hy - BARREL_OFFSET * math.cos(a))

    def tank_shooting(self, delta_time, fire):
        self.reloudtimer = max(self.reloudtimer - delta_time, 0.0)
        if fire and self.reloudtimer <= 0:
            self.shoot_sound.play(0.5)
            self.reloudtimer = self.reloudtime
            angle = self.angle
            a = math.radians(angle)
            Bx = self.center_x - MUZZLE_OFFSET * math.sin(a)
            By = self.center_y - MUZZLE_OFFSET * math.cos(a)
            self.bullets.append(Bullet(
                self.bullet_path, Bx, By, angle - 180, self.bullet_speed,
                self.bullet_damage, self.bullets, True))
            self.emitters.append(make_smoke_puff(Bx, By, self.smoke_texture))


class Player(arcade.SpriteList):
    def __init__(self, x, y, color, turret_id, lives_multip, bullets,
                 walls, emitters):
        super().__init__()
        self.bullets = bullets
        self.walls = walls
        self.tank_color = color
        self.turret_id = turret_id

        reloudtime, lives, max_speed = MODIFICATIONS[color]
        self.lives = lives * lives_multip
        self.max_lives = self.lives

        self.turret_path = f"assets/sprites/barrels/tank{color.capitalize()}_barrel{turret_id}.png"
        self.hull_path = f"assets/sprites/bodyes/tankBody_{color}_outline.png"
        self.bullet_path = f"assets/sprites/bullets/bullet{color.capitalize()}{turret_id}_outline.png"

        self.hull = Tank_hull(x, y, self.hull_path, max_speed)
        self.turret = Tank_turret(self.turret_path, self.bullet_path, bullets,
                                  self.hull, reloudtime, turret_id, emitters)
        self.append(self.hull)
        self.append(self.turret)

    def get_lives_relouding(self):
        return (self.lives, self.max_lives, self.turret.reloudtime,
                self.turret.reloudtimer)

    def update(self, delta_time, control):
        self.hull.update(delta_time, control[:4])
        self.turret.update(delta_time, control[4:])