import math
import arcade

from config import (SCALE, ENEMY_VIEW, MAX_SPEED, BULLET_SPEED,
                    HULLROTATIONSPEED, TURRETROTATIONSPEED, RELOUDTIME)
from entities.bullet_class import Bullet
from entities.explosion import Explosion
from entities.particles import make_smoke_puff

# --- поведение ---
STOP_DISTANCE = 100 * SCALE      # дистанция удержания до живого игрока
ARRIVE_DISTANCE = 30 * SCALE     # к последней замеченной точке доезжаем плотно
CHASE_LIMIT = 12.0               # дольше не смогли доехать — бросаем цель
HULL_TURN_RATE = HULLROTATIONSPEED
FIRE_CONE = 8
BARREL_OFFSET = 11 * SCALE
MUZZLE_OFFSET = 10 * SCALE
BOSS_MOUNT_OFFSET = 16 * SCALE   # разнос пушек босса вдоль корпуса
LOS_RESOLUTION = 4
LOS_HALF_WIDTH = 10 * SCALE
MAX_LEAD_TIME = 1.0

# --- объезд препятствий ---
LOOK_AHEAD = 60 * SCALE          # длина «усиков»
SAFE_GAP = 30 * SCALE            # минимальный зазор для годного курса
HULL_HALF_WIDTH = 18 * SCALE     # половина ширины корпуса для усиков
PROBE_STEP = 6                   # шаг трассировки усика, px
AVOID_OFFSETS = (0, -25, 25, -50, 50, -80, 80)
AVOID_COMMIT = 0.8               # держим выбранную сторону, сек
ESCAPE_TIME = 0.55               # задний ход при клине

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


def mount_offset(angle_deg, forward=0.0, side=0.0):
    a = math.radians(angle_deg)
    fx, fy = -math.sin(a), -math.cos(a)
    sx, sy = -fy, fx
    return forward * fx + side * sx, forward * fy + side * sy


def ray_free_distance(x, y, angle_deg, length, walls, step=PROBE_STEP):
    """Свободная дистанция вперёд: три параллельных луча — центр и края корпуса."""
    a = math.radians(angle_deg)
    dx, dy = -math.sin(a), -math.cos(a)
    pa = math.radians(angle_deg + 90)
    ox = -math.sin(pa) * HULL_HALF_WIDTH
    oy = -math.cos(pa) * HULL_HALF_WIDTH

    free = length
    for sx, sy in ((0.0, 0.0), (ox, oy), (-ox, -oy)):
        d = step
        while d <= length:
            if arcade.get_sprites_at_point(
                    (x + sx + dx * d, y + sy + dy * d), walls):
                free = min(free, d - step)
                break
            d += step
    return free


def has_line_of_sight(observer, target, walls, max_distance,
                      check_resolution=LOS_RESOLUTION) -> bool:
    if max_distance <= 0:
        raise ValueError("max_distance must be greater than zero")
    if check_resolution <= 0:
        raise ValueError("check_resolution must be greater than zero")

    distance = arcade.math.get_distance(observer[0], observer[1],
                                        target[0], target[1])
    if distance > max_distance:
        return False
    if distance == 0:
        return True

    ux = (target[0] - observer[0]) / distance
    uy = (target[1] - observer[1]) / distance
    ox, oy = uy * LOS_HALF_WIDTH, -ux * LOS_HALF_WIDTH

    steps = int(distance // check_resolution)
    for step in range(steps + 1):
        u = step * check_resolution / distance
        x, y = arcade.math.lerp_2d(observer, target, u)
        if (arcade.get_sprites_at_point((x, y), walls)
                or arcade.get_sprites_at_point((x + ox, y + oy), walls)
                or arcade.get_sprites_at_point((x - ox, y - oy), walls)):
            return False

    if arcade.get_sprites_at_point(target, walls):
        return False
    return True


def _kill(unit, enemies, enemies_hulls, explosions):
    if unit.dead:
        return
    unit.dead = True
    unit.hull.dead = True
    unit.hull.lives = 0
    explosions.append(Explosion(*unit.hull.position, explosions))


def purge_dead(enemies, enemies_hulls):
    for unit in [u for u in enemies if getattr(u, "dead", False)]:
        if unit.hull in enemies_hulls:
            enemies_hulls.remove(unit.hull)
        if unit in enemies:
            enemies.remove(unit)


class Enemy_hull(arcade.Sprite):
    def __init__(self, path, x, y, player, lives):
        super().__init__(path, scale=SCALE, center_x=x, center_y=y)
        self.player = player
        self.speed = MAX_SPEED / 2
        self.speed_x = self.speed_y = 0.0
        self.on_point = True
        self.player_point = self.position
        self.target_angle = self.angle
        self.lives = lives
        self.dead = False
        self.timer = 0.0
        self.stuck = 0.0
        self.escape = 0.0
        self.escape_side = 1
        self.avoid_off = 0.0
        self.avoid_timer = 0.0

    # --- цель ---
    def next_point(self, player_in_sight, delta_time=0.0):
        Hx, Hy = self.position
        if player_in_sight:
            self.timer = 0.0
            self.player_point = self.player.position
            radius = STOP_DISTANCE
        else:
            self.timer += delta_time
            radius = ARRIVE_DISTANCE
            if self.timer > CHASE_LIMIT:
                self.player_point = self.position

        Px, Py = self.player_point
        self.target_angle = math.degrees(math.atan2(Hx - Px, Hy - Py))
        self.on_point = arcade.math.get_distance(Hx, Hy, Px, Py) < radius

    # --- объезд ---
    def _probe(self, walls):
        Hx, Hy = self.position
        free = {0: ray_free_distance(Hx, Hy, self.angle, LOOK_AHEAD, walls)}
        if free[0] >= LOOK_AHEAD:
            return free                      # чисто — веер не считаем
        for off in AVOID_OFFSETS[1:]:
            free[off] = ray_free_distance(Hx, Hy, self.angle + off,
                                          LOOK_AHEAD, walls)
        return free

    def _choose_heading(self, free, delta_time):
        self.avoid_timer = max(self.avoid_timer - delta_time, 0.0)

        if free.get(0, 0.0) >= LOOK_AHEAD:
            if self.avoid_timer <= 0:
                self.avoid_off = 0.0
                return self.target_angle
            # доезжаем мимо угла, не дёргаемся обратно к цели
            return self.angle + self.avoid_off * 0.5

        best = None
        for off in AVOID_OFFSETS:
            if free.get(off, 0.0) < SAFE_GAP:
                continue
            heading = self.angle + off
            cost = abs(angle_diff(self.target_angle, heading)) + abs(off) * 0.35
            if self.avoid_timer > 0:
                if off == self.avoid_off:
                    cost -= 30.0             # держим выбранную сторону
                elif off != 0 and self.avoid_off * off < 0:
                    cost += 30.0             # запрет метаться на другую сторону
            if best is None or cost < best[0]:
                best = (cost, off, heading)

        if best is None:
            return None                      # клин — нужен задний ход
        if best[1] != 0:
            self.avoid_off = best[1]
            self.avoid_timer = AVOID_COMMIT
        return best[2]

    def _escape_side(self, free):
        left = max(free.get(-25, 0), free.get(-50, 0), free.get(-80, 0))
        right = max(free.get(25, 0), free.get(50, 0), free.get(80, 0))
        return -1 if left > right else 1

    def _try_move(self, dx, dy, walls):
        moved = False
        if dx:
            self.center_x += dx
            if walls is not None and arcade.check_for_collision_with_list(self, walls):
                self.center_x -= dx
            else:
                moved = True
        if dy:
            self.center_y += dy
            if walls is not None and arcade.check_for_collision_with_list(self, walls):
                self.center_y -= dy
            else:
                moved = True
        return moved

    def update(self, delta_time, player_in_sight, walls=None):
        self.next_point(player_in_sight, delta_time)
        self.escape = max(self.escape - delta_time, 0.0)

        if self.escape > 0:                  # клин: назад с доворотом
            self.angle += HULL_TURN_RATE * delta_time * self.escape_side
            a = math.radians(self.angle)
            self._try_move(self.speed * 0.6 * math.sin(a) * delta_time,
                           self.speed * 0.6 * math.cos(a) * delta_time, walls)
            if self.escape <= 0:
                # сдали назад — жёстко уходим в свободную сторону, не в ту же точку
                self.avoid_off = 90.0 * self.escape_side
                self.avoid_timer = AVOID_COMMIT * 2
            return

        heading = self.target_angle
        if walls is not None and not self.on_point:
            free = self._probe(walls)
            chosen = self._choose_heading(free, delta_time)
            if chosen is None:
                self.escape = ESCAPE_TIME
                self.escape_side = self._escape_side(free)
                return
            heading = chosen
        else:
            self.avoid_timer = 0.0
            self.avoid_off = 0.0

        turn = HULL_TURN_RATE * delta_time
        self.angle += max(-turn, min(turn, angle_diff(heading, self.angle)))

        if self.on_point:
            self.speed_x = self.speed_y = 0.0
            return

        k = max(0.0, math.cos(math.radians(angle_diff(heading, self.angle))))
        a = math.radians(self.angle + 180)
        dx = self.speed * k * math.sin(a) * delta_time
        dy = self.speed * k * math.cos(a) * delta_time

        px, py = self.position
        self.speed_x, self.speed_y = dx, dy
        self._try_move(dx, dy, walls)

        if arcade.math.get_distance(px, py, self.center_x, self.center_y) < \
                self.speed * delta_time * 0.25:
            self.stuck += delta_time
            if self.stuck > 0.4:
                self.stuck = 0.0
                self.escape = ESCAPE_TIME
                free = self._probe(walls) if walls is not None else {}
                self.escape_side = self._escape_side(free)
        else:
            self.stuck = 0.0


class Enemy_turret(arcade.Sprite):
    def __init__(self, path, bullet_path, player, bullets,
                 bullet_speed_coef, bullet_damage, emitters, x=0, y=0):
        super().__init__(path, scale=SCALE, center_x=x, center_y=y)
        self.shoot_sound = arcade.load_sound("assets/sounds/shoot.wav")
        self.smoke_texture = smoke_texture()
        self.reloudtime = RELOUDTIME
        self.bullet_path = bullet_path
        self.bullet_speed_coef = bullet_speed_coef
        self.bullet_damage = bullet_damage
        self.player = player
        self.bullets = bullets
        self.emitters = emitters
        self.reloudtimer = 0.0
        self.fire = False
        self._prev_px, self._prev_py = player.position
        self.pvx = self.pvy = 0.0

    def update(self, delta_time, hull, player_in_sight, mount=(0.0, 0.0)):
        self.turret_update(delta_time, hull, player_in_sight, mount)
        self.tank_shooting(delta_time)

    def turret_update(self, delta_time, hull, player_in_sight, mount=(0.0, 0.0)):
        Hx, Hy = hull.position
        Mx, My = Hx + mount[0], Hy + mount[1]

        px, py = self.player.position
        if delta_time > 0:
            limit = MAX_SPEED * 1.5
            nvx = max(-limit, min(limit, (px - self._prev_px) / delta_time))
            nvy = max(-limit, min(limit, (py - self._prev_py) / delta_time))
            k = min(1.0, delta_time * 12)
            self.pvx += (nvx - self.pvx) * k
            self.pvy += (nvy - self.pvy) * k
        self._prev_px, self._prev_py = px, py

        if player_in_sight:
            bs = self.bullet_speed_coef * BULLET_SPEED
            t = 0.0
            for _ in range(2):
                t = min(arcade.math.get_distance(
                    Mx, My, px + self.pvx * t, py + self.pvy * t) / bs,
                    MAX_LEAD_TIME)
            Px, Py = px + self.pvx * t, py + self.pvy * t
            angle_to_player = math.degrees(math.atan2(Mx - Px, My - Py))
        else:
            angle_to_player = hull.angle

        diff = angle_diff(angle_to_player, self.angle)
        self.fire = player_in_sight and abs(diff) < FIRE_CONE
        turn = TURRETROTATIONSPEED * delta_time
        self.angle += max(-turn, min(turn, diff))

        a = math.radians(self.angle)
        self.position = (Mx - BARREL_OFFSET * math.sin(a),
                         My - BARREL_OFFSET * math.cos(a))

    def tank_shooting(self, delta_time):
        self.reloudtimer = max(self.reloudtimer - delta_time, 0.0)
        if self.fire and self.reloudtimer <= 0:
            self.shoot_sound.play(0.1)
            self.reloudtimer = self.reloudtime
            x, y = self.center_x, self.center_y
            angle = self.angle
            a = math.radians(angle)
            Bx, By = x - MUZZLE_OFFSET * math.sin(a), y - MUZZLE_OFFSET * math.cos(a)
            newBullet = Bullet(self.bullet_path, Bx, By, angle - 180,
                               self.bullet_speed_coef, self.bullet_damage,
                               self.bullets)
            self.bullets.append(newBullet)
            self.emitters.append(make_smoke_puff(Bx, By, self.smoke_texture))


class Enemy(arcade.SpriteList):
    def __init__(self, x, y, enemy_id, player, bullets, emitters):
        super().__init__()
        self.player = player
        self.bullets = bullets
        self.dead = False
        self.player_in_sight = False

        enemy_lives, bullet_damage, bullet_speed = {
            1: (2, 1, 1.25),
            2: (3, 2, 1),
            3: (6, 2, 1.25)}[enemy_id]

        self.turret_path = f"assets/sprites/barrels/enemy/specialBarrel{enemy_id}.png"
        self.hull_path = f"assets/sprites/bodyes/enemy/tankBody_{enemy_id}.png"
        self.bullet_path = f"assets/sprites/bullets/enemy/bulletDark{enemy_id}_outline.png"

        self.hull = Enemy_hull(self.hull_path, x, y, player, enemy_lives)
        self.turret = Enemy_turret(
            self.turret_path, self.bullet_path,
            player, bullets, bullet_speed, bullet_damage, emitters, x=x, y=y)
        self.append(self.hull)
        self.append(self.turret)

    def update(self, delta_time, enemies, enemies_hulls, explosions, walls):
        if self.dead:
            return
        self.player_in_sight = has_line_of_sight(
            self.player.position, self.hull.position,
            walls, ENEMY_VIEW, LOS_RESOLUTION)
        self.hull.update(delta_time, self.player_in_sight, walls)
        self.turret.update(delta_time, self.hull, self.player_in_sight)
        if self.hull.lives <= 0:
            _kill(self, enemies, enemies_hulls, explosions)


class Boss(arcade.SpriteList):
    def __init__(self, x, y, player, bullets, emitters):
        super().__init__()
        self.player = player
        self.bullets = bullets
        self.dead = False
        self.player_in_sight = False
        lives = 20

        bullet_speed1, bullet_damage1 = 1.5, 2
        bullet_speed2, bullet_damage2 = 1, 4

        self.turret_path1 = "assets/sprites/barrels/enemy/specialBarrel2.png"
        self.turret_path2 = "assets/sprites/barrels/enemy/specialBarrel3.png"
        self.hull_path = "assets/sprites/bodyes/enemy/tankBody_4.png"
        self.bullet_path1 = "assets/sprites/bullets/enemy/bulletDark3_outline.png"
        self.bullet_path2 = "assets/sprites/bullets/enemy/bulletDark2_outline.png"

        self.hull = Enemy_hull(self.hull_path, x, y, player, lives)
        self.turret1 = Enemy_turret(
            self.turret_path1, self.bullet_path1,
            player, bullets, bullet_speed1, bullet_damage1, emitters, x=x, y=y)
        self.turret1.reloudtime = RELOUDTIME * 1.5
        self.turret2 = Enemy_turret(
            self.turret_path2, self.bullet_path2,
            player, bullets, bullet_speed2, bullet_damage2, emitters, x=x, y=y)

        self.append(self.hull)
        self.append(self.turret2)
        self.append(self.turret1)

    def update(self, delta_time, enemies, enemies_hulls, explosions, walls):
        if self.dead:
            return
        self.player_in_sight = has_line_of_sight(
            self.player.position, self.hull.position,
            walls, ENEMY_VIEW * 3, LOS_RESOLUTION)
        self.hull.update(delta_time, self.player_in_sight, walls)

        m1 = mount_offset(self.hull.angle, forward=+BOSS_MOUNT_OFFSET)
        m2 = mount_offset(self.hull.angle, forward=-BOSS_MOUNT_OFFSET)
        self.turret1.update(delta_time, self.hull, self.player_in_sight, m1)
        self.turret2.update(delta_time, self.hull, self.player_in_sight, m2)

        if self.hull.lives <= 0:
            _kill(self, enemies, enemies_hulls, explosions)