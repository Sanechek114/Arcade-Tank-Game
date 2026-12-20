import arcade
from config import (SCALE, SCREEN_WIDTH, SCREEN_HEIGHT, LIVES,
                    MAX_SPEED,
                    HULLROTATIONSPEED, TURRETROTATIONSPEED, RELOUDTIME)
import math
from entities.bullet_class import Bullet
from entities.particles import make_smoke_puff


# Класс корпуса
class Tank_hull(arcade.Sprite):
    def __init__(self, x, y, path, max_speed):
        super().__init__(path, center_x=x, center_y=y, scale=SCALE, angle=180)
        self.max_speed = max_speed
        self.speed = 0
        self.collid = False

    def update(self, delta_time, control):
        forward, backward, right, left = control

        if forward and not backward:
            self.speed += (self.max_speed - self.speed) * delta_time

        elif not forward and backward:
            self.speed += (-self.max_speed - self.speed) * delta_time

        else:
            self.speed += (0 - self.speed) * delta_time

        if right and not left:
            self.angle = self.angle + HULLROTATIONSPEED * delta_time

        if not right and left:
            self.angle = self.angle - HULLROTATIONSPEED * delta_time

        if not self.collid:
            self.change_x = self.speed * math.sin(
                math.radians(self.angle + 180)) * delta_time
            self.change_y = self.speed * math.cos(
                math.radians(self.angle + 180)) * delta_time
        else:
            self.change_x, self.change_y = 0, 0
            self.speed = -self.speed * 0.5


# Класс Пушки
class Tank_turret(arcade.Sprite):
    def __init__(self, path, bullet_path, bullets, hull, reloudtime, turret_id, emitters):
        super().__init__(path, scale=SCALE)
        self.bullet_path = bullet_path
        self.smoke_texture = arcade.make_soft_circle_texture(20 * SCALE, arcade.color.LIGHT_GRAY, 255, 80)
        self.shoot_sound = arcade.load_sound("assets/sounds/shoot.wav")
        self.bullets = bullets
        self.emitters = emitters
        self.hull = hull
        # Урон от попадания, Множитель скорости
        bullet_modifers = {1: (1, 1),
                           2: (2.5, 0.6),
                           3: (2, 1.75)}
        self.bullet_damage, self.bullet_speed = bullet_modifers[turret_id]
        self.reloudtimer = 0
        self.reloudtime = reloudtime

    def update(self, delta_time, control):
        self.turret_update(delta_time, control[1])
        self.tank_shooting(delta_time, control[0])

    def turret_update(self, delta_time, mouseXY):
        Wx, Wy = SCREEN_WIDTH // 2, SCREEN_HEIGHT // 2
        Mx, My = mouseXY
        Hx, Hy = self.hull.position
        atan = math.atan2(-Wx + Mx, -Wy + My)
        if atan < 0:
            atan += 2 * math.pi
        mouse_angle = math.degrees(atan)
        if 0 < abs((mouse_angle - self.angle + 180) % 360) < 180:
            self.angle += TURRETROTATIONSPEED * delta_time
        if 360 > abs((mouse_angle - self.angle + 180) % 360) > 180:
            self.angle -= TURRETROTATIONSPEED * delta_time

        Tx = Hx - (11) * SCALE * math.sin(
            math.radians((self.angle) % 360))
        Ty = Hy - (11) * SCALE * math.cos(
            math.radians((self.angle) % 360))
        self.position = Tx, Ty

    def tank_shooting(self, delta_time, fire):
        self.reloudtimer = max(self.reloudtimer - delta_time, 0)
        if fire and self.reloudtimer == 0:
            self.shoot_sound.play(0.5)
            self.reloudtimer = self.reloudtime
            x, y = self.center_x, self.center_y
            angle = self.angle
            Bx, By = (x + -SCALE * 15 * math.sin(math.radians(angle)),
                      y + -SCALE * 15 * math.cos(math.radians(angle)))
            newBullet = Bullet(
                self.bullet_path, Bx, By, angle - 180, self.bullet_speed,
                self.bullet_damage, self.bullets, True)
            self.bullets.append(newBullet)
            self.emitters.append(make_smoke_puff(Bx, By, self.smoke_texture))


class Player(arcade.SpriteList):
    def __init__(self, x, y, color, turret_id, lives_multip, bullets, walls, emitters):
        super().__init__()
        self.bullets = bullets
        self.walls = walls
        self.tank_color = color
        self.turret_id = turret_id
        # color: reloud time, lives, speed
        modifications = {'red': (
                             RELOUDTIME, LIVES * lives_multip, MAX_SPEED),
                         'blue': (
                             RELOUDTIME / 1.5, LIVES * lives_multip,
                             MAX_SPEED / 1.5),
                         'green': (
                             RELOUDTIME * 1.5, LIVES * 2 * lives_multip,
                             MAX_SPEED),
                         'yellow': (
                             RELOUDTIME, LIVES / 1.5 * lives_multip,
                             MAX_SPEED * 1.5)}

        reloudtime, self.lives, max_speed = modifications[color]
        self.max_lives = self.lives
        self.turret_path = f"assets/sprites/barrels/tank{color.capitalize()}_barrel{turret_id}.png"
        self.hull_path = f"assets/sprites/bodyes/tankBody_{color}_outline.png"
        self.bullet_path = f"assets/sprites/bullets/bullet{color.capitalize()}{turret_id}_outline.png"

        self.hull = Tank_hull(x, y, self.hull_path, max_speed)
        self.turret = Tank_turret(self.turret_path, self.bullet_path, bullets, self.hull, reloudtime, turret_id, emitters)
        self.append(self.hull)
        self.append(self.turret)

    def get_lives_relouding(self):
        return (self.lives, self.max_lives, self.turret.reloudtime,
                self.turret.reloudtimer)

    def update(self, delta_time, control):
        self.hull.update(delta_time, control[:4])
        self.turret.update(delta_time, control[4:])