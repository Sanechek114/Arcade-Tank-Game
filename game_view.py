import arcade
from random import randint, choice, uniform
from config import (SCALE, SCREEN_HEIGHT, SCREEN_WIDTH, RELOUDTIME,
                    CAMERA_LERP)
from arcade.particles import Emitter, FadeParticle, EmitBurst
from config import PLAYER_COORDS, ENEMY_COORDS_TYPE
from tank import Player
from explosion import Explosion
from pause_class import PauseView
from enemy_class import Enemy, Boss
from menu_game_over import GameOverView
from menu_win import WinView
import time


class GameView(arcade.View):
    def __init__(self, menu, color, turret, map):
        super().__init__()
        self.menu = menu
        self.background_color = (57, 194, 114)
        self.world_camera = arcade.camera.Camera2D()
        self.world_width = SCREEN_WIDTH
        self.world_height = SCREEN_HEIGHT
        self.color = color
        self.map = map
        self.timer = 0
        self.stop = False
        # загрузка карты
        self.tile_map = arcade.load_tilemap(
            f"assets/tank_map_{map}.tmx", SCALE, use_spatial_hash=True)
        self.scene = self.tile_map.sprite_lists['grass']  # Трава Песок
        self.static = self.tile_map.sprite_lists['statics']  # Статичные Объекты
        self.trees = self.tile_map.sprite_lists['trees']  # Деревья
        self.breaking = self.tile_map.sprite_lists['breaking']  # Разрушаемые Объекты
        self.decorations = self.tile_map.sprite_lists['decorations']  # Грязь Ветки
        self.border = self.tile_map.sprite_lists['border']  # Статичные но проходят пули
        
        self.scene.enable_spatial_hashing()
        self.static.enable_spatial_hashing()
        self.trees.enable_spatial_hashing()
        self.breaking.enable_spatial_hashing()
        self.decorations.enable_spatial_hashing()
        self.border.enable_spatial_hashing()
        
        self.health_texture = arcade.load_texture("assets/health.png")
        self.reloud_texture = arcade.load_texture("assets/relouding.png")

        self.sound = arcade.play_sound(arcade.load_sound('assets/sounds/kevin-macleod-8bit-dungeon-boss.mp3'), 0.0)

        self.emitters = []

        # стены сквозь которые не видят боты
        self.ai_walls = arcade.SpriteList(True)
        self.ai_walls.extend(self.static)
        self.ai_walls.extend(self.trees)
        self.ai_walls.extend(self.breaking)
        self.ai_walls.extend(self.border)

        self.reloudtimer = 0
        self.mouseXY = (0, 0)
        self.bullets = arcade.SpriteList()
        self.explosions = arcade.SpriteList()
        self.forward = False
        self.backward = False
        self.left = False
        self.right = False
        self.fire = False

        self.game_over = False
        # Стены для коллизиии
        self.walls = arcade.SpriteList(True)
        self.walls.extend(self.static)
        self.walls.extend(self.breaking)
        self.walls.extend(self.border)

        Px, Py = PLAYER_COORDS[map - 1]

        if map == 4:
            lives_multip = 2
        else:
            lives_multip = 1
        self.player = Player(Px * 64 * SCALE, Py * 64 * SCALE, color, turret, lives_multip, self.bullets, self.walls, self.emitters)

        self.enemies = []
        for x, y, enemy_type in ENEMY_COORDS_TYPE[map - 1]:
            if enemy_type < 4:
                enemy = Enemy(x * 64 * SCALE, y * 64 * SCALE, enemy_type, self.player.hull, self.bullets, self.emitters)
            else:
                enemy = Boss(x * 64 * SCALE, y * 64 * SCALE, self.player.hull, self.bullets, self.emitters)
            enemy.collision = arcade.PhysicsEngineSimple(
                enemy.hull, self.walls)
            self.enemies.append(enemy)

        self.collision = arcade.PhysicsEngineSimple(
            self.player.hull, self.walls)

        self.enemies_hulls = arcade.SpriteList()
        self.enemies_hulls_collision = []
        for enemy in self.enemies:
            self.enemies_hulls.append(enemy.hull)

        self.enemy_to_player_colis = arcade.PhysicsEngineSimple(
            self.player.hull, self.enemies_hulls)
        time.sleep(1)

    # Отрисовка Всего
    def on_draw(self):
        self.clear()
        self.world_camera.use()
        self.scene.draw(pixelated=True)
        self.decorations.draw(pixelated=True)
        self.static.draw(pixelated=True)
        self.breaking.draw(pixelated=True)
        self.border.draw(pixelated=True)
        self.bullets.draw(pixelated=True)
        self.player.draw(pixelated=True)
        for enemy in self.enemies:
            enemy.draw(pixelated=True)
        for emitter in self.emitters:
            emitter.draw()
        self.trees.draw(pixelated=True)
        self.explosions.draw(pixelated=True)
        self.draw_reloding_lives()

    def on_update(self, delta_time):
        if delta_time > 1 / 15:
            delta_time = 0
        self.timer += delta_time
        control = (self.forward, self.backward,
                   self.right, self.left, self.fire, self.mouseXY)
        # Game Over и Game Win
        if not self.game_over:
            self.player.update(delta_time, control)
            if self.player.lives <= 0:
                self.game_over = True
                self.player.hull.change_x = 0
                self.player.hull.change_y = 0
                self.player.hull.speed = 0
                arcade.schedule_once(self.open_game_over, 2)
        if len(self.enemies) == 0:
            arcade.schedule_once(self.open_game_win, 2)

        #  Обновление врагов
        trees = []
        for enemy in self.enemies:
            enemy.update(delta_time, self.enemies, self.enemies_hulls, self.explosions, self.ai_walls)
            enemy.collision.update()
            trees += (arcade.check_for_collision_with_list(enemy.hull, self.trees, 1))  # Проверка коллизия ботов и деревьев

        trees += (arcade.check_for_collision_with_list(self.player.hull, self.trees, 1))  # Проверка коллизия игрока и деревьев
        print('начало деревьев')
        for tree in trees:
            x, y = tree.position
            for _ in range(3):
                tx, ty = x + randint(-30, 30) * SCALE, y + randint(-30, 30) * SCALE
                self.decorations.append(arcade.Sprite(
                    choice(['assets/objects/treeGreen_twigs.png',
                            'assets/objects/treeBrown_twigs.png']),
                    SCALE, tx, ty, randint(1, 360)))  # Спавн 3 веток рядом с разрушеным деревом
            self.trees.remove(tree)  # Удаление дерева
            self.ai_walls.remove(tree)
        print('конец деревьев')
        colliding = self.enemy_to_player_colis.update()  # Обновление коллизии игрока и ботов
        colliding += self.collision.update()  # Обновление коллизии игрока и стен

        if len(colliding):
            self.player.hull.speed = 0  # Остоновка игрока при столкновениях
        print('Обновление врагов')
        # Все проверки связаные с пулями

        self.bullets.update(delta_time)
        self.explosions.update(delta_time)
        self.world_camera_update()
        bullets = arcade.check_for_collision_with_list(
            self.player.hull, self.bullets)
        if bullets:
            for bullet in bullets:
                if not bullet.player:
                    self.player.lives = max(self.player.lives - bullet.damage, 0)
                    self.bullets.remove(bullet)
                    if self.player.lives <= 0:
                        self.explosions.append(
                            Explosion(*self.player.hull.position,
                                      self.explosions))
        for bullet in self.bullets:
            broken = arcade.check_for_collision_with_list(
                bullet, self.breaking)
            static = arcade.check_for_collision_with_list(
                bullet, self.static)
            enemies_hulls = arcade.check_for_collision_with_list(
                bullet, self.enemies_hulls)

            if broken:
                for elem in broken:
                    self.breaking.remove(elem)
                    self.ai_walls.remove(elem)
                    self.walls.remove(elem)

            elif enemies_hulls and bullet.player:
                for hull in enemies_hulls:
                    hull.next_point(True)
                    hull.lives -= bullet.damage

            if any((broken, enemies_hulls and bullet.player, static)):
                self.bullets.remove(bullet)
        print('пули ОК')

        for emitter in self.emitters:
            emitter.update()
        for emitter in self.emitters:
            if emitter.can_reap():
                self.emitters.remove(emitter)
        print('конец')

    # Отрисовка перезарядки и здоровья
    def draw_reloding_lives(self):
        lives, max_lives, reloudtime, reloudtimer =\
            self.player.get_lives_relouding()
        dx = (reloudtime - reloudtimer) / reloudtime
        x, y = self.world_camera.position
        arcade.draw_lbwh_rectangle_filled(
            x - self.width * 0.15, y - self.height * 0.47,
            self.width * 0.3 * dx, SCALE * 10, arcade.color.GREEN)
        arcade.draw_lbwh_rectangle_filled(
            x + self.width * 0.15, y - self.height * 0.47,
            -self.width * 0.3 * (1 - dx), SCALE * 10, arcade.color.RED)

        dx = lives / max_lives
        arcade.draw_lbwh_rectangle_filled(
                x - self.width * 0.25, y - self.height * 0.43,
                self.width * 0.5, SCALE * 10, arcade.color.BLACK)
        arcade.draw_lbwh_rectangle_filled(
                x - self.width * 0.25, y - self.height * 0.43,
                self.width * 0.5 * dx, SCALE * 10, arcade.color.RED)
        arcade.draw_texture_rect(self.health_texture, arcade.rect.LRBT(
            x - self.width * 0.29, x - self.width * 0.26, y - self.height * 0.44, y - self.height * 0.40))
        arcade.draw_texture_rect(self.reloud_texture, arcade.rect.LRBT(
            x - self.width * 0.29, x - self.width * 0.26, y - self.height * 0.48, y - self.height * 0.44))

    def open_game_over(self, event):
        if not self.stop:
            self.window.show_view(GameOverView(self, self.menu))
            arcade.stop_sound(self.sound)
            self.stop = True

    def open_game_win(self, event):
        if not self.stop:
            self.window.show_view(WinView(self, self.menu, self.color,
                                          self.map, self.timer))
            arcade.stop_sound(self.sound)
            self.stop = True

    def world_camera_update(self):
        position = (
            self.player.hull.center_x,
            self.player.hull.center_y
        )
        self.world_camera.position = arcade.math.lerp_2d(
            self.world_camera.position,
            position,
            CAMERA_LERP,
        )

    def on_key_press(self, key, modifiers):
        if key == arcade.key.W:
            self.forward = True
        if key == arcade.key.S:
            self.backward = True
        if key == arcade.key.A:
            self.left = True
        if key == arcade.key.D:
            self.right = True
        if key == arcade.key.ESCAPE:
            pause_view = PauseView(self, self.menu)
            self.window.show_view(pause_view)
            arcade.stop_sound(self.sound)

    def on_key_release(self, key, modifiers):
        if key == arcade.key.W:
            self.forward = False
        if key == arcade.key.S:
            self.backward = False
        if key == arcade.key.A:
            self.left = False
        if key == arcade.key.D:
            self.right = False

    def on_close(self):
        arcade.unschedule(self.open_game_over)

    def on_mouse_motion(self, x, y, dx, dy):
        self.mouseXY = (x, y)

    def on_mouse_press(self, x, y, button, modifiers):
        if button == arcade.MOUSE_BUTTON_LEFT:
            self.fire = True

    def on_mouse_release(self, x, y, button, modifiers):
        if button == arcade.MOUSE_BUTTON_LEFT:
            self.fire = False
