import arcade
from random import randint, choice

from config import (SCALE, SCREEN_HEIGHT, SCREEN_WIDTH, CAMERA_LERP,
                    PLAYER_COORDS, ENEMY_COORDS_TYPE)
from entities.tank import Player
from entities.explosion import Explosion
from entities.enemy_class import Enemy, Boss, purge_dead
from menues.pause_class import PauseView
from menues.menu_game_over import GameOverView
from menues.menu_win import WinView

MAX_STEP = 1 / 30          # предел шага: на лаге не телепортируем, а замедляем
TWIG_TEXTURES = ('assets/objects/treeGreen_twigs.png',
                 'assets/objects/treeBrown_twigs.png')


class GameView(arcade.View):
    def __init__(self, menu, color, turret, map):
        super().__init__()

        # --- 1. Ссылки и состояние вида ---
        self.menu = menu
        self.color = color
        self.map = map
        self.background_color = (57, 194, 114)
        self.timer = 0.0
        self.stop = False
        self.game_over = False
        self.win_scheduled = False

        # --- 2. Карта и слои ---
        self.tile_map = arcade.load_tilemap(
            f"assets/tank_map_{map}.tmx", SCALE, use_spatial_hash=True)
        self.scene = self.tile_map.sprite_lists['grass']
        self.static = self.tile_map.sprite_lists['statics']
        self.trees = self.tile_map.sprite_lists['trees']
        self.breaking = self.tile_map.sprite_lists['breaking']
        self.decorations = self.tile_map.sprite_lists['decorations']
        self.border = self.tile_map.sprite_lists['border']
        for layer in (self.scene, self.static, self.trees,
                      self.breaking, self.decorations, self.border):
            layer.enable_spatial_hashing()

        # --- 3. Производные списки стен ---
        self.walls = arcade.SpriteList(use_spatial_hash=True)      # физика танков
        self.walls.extend(self.static)
        self.walls.extend(self.breaking)
        self.walls.extend(self.border)

        self.ai_walls = arcade.SpriteList(use_spatial_hash=True)   # блокируют обзор
        self.ai_walls.extend(self.static)
        self.ai_walls.extend(self.trees)
        self.ai_walls.extend(self.breaking)
        self.ai_walls.extend(self.border)

        # --- 4. Динамические сущности ---
        self.bullets = arcade.SpriteList()
        self.explosions = arcade.SpriteList()
        self.emitters = []

        # --- 5. Игрок ---
        Px, Py = PLAYER_COORDS[map - 1]
        lives_multip = 2 if map == 4 else 1
        self.player = Player(Px * 64 * SCALE, Py * 64 * SCALE, color, turret,
                             lives_multip, self.bullets, self.walls, self.emitters)

        # --- 6. Враги ---
        self.enemies = []
        self.enemies_hulls = arcade.SpriteList()
        for x, y, enemy_type in ENEMY_COORDS_TYPE[map - 1]:
            if enemy_type < 4:
                enemy = Enemy(x * 64 * SCALE, y * 64 * SCALE, enemy_type,
                              self.player.hull, self.bullets, self.emitters)
            else:
                enemy = Boss(x * 64 * SCALE, y * 64 * SCALE,
                             self.player.hull, self.bullets, self.emitters)
            enemy.collision = arcade.PhysicsEngineSimple(enemy.hull, self.walls)
            self.enemies.append(enemy)
            self.enemies_hulls.append(enemy.hull)

        # --- 7. Физика (после того, как все тела созданы) ---
        self.collision = arcade.PhysicsEngineSimple(self.player.hull, self.walls)
        self.enemy_to_player_colis = arcade.PhysicsEngineSimple(
            self.player.hull, self.enemies_hulls)

        # --- 8. Ввод ---
        self.forward = self.backward = self.left = self.right = self.fire = False
        self.mouseXY = (0, 0)

        # --- 9. Камера сразу на игроке, без долёта из нуля ---
        self.world_camera = arcade.camera.Camera2D()
        self.world_width = SCREEN_WIDTH
        self.world_height = SCREEN_HEIGHT
        self.world_camera.position = (self.player.hull.center_x,
                                      self.player.hull.center_y)

        # --- 10. HUD и звук ---
        self.health_texture = arcade.load_texture("assets/health.png")
        self.reloud_texture = arcade.load_texture("assets/relouding.png")
        self.sound = arcade.play_sound(arcade.load_sound(
            'assets/sounds/kevin-macleod-8bit-dungeon-boss.mp3'), 0.0)

    # ------------------------------------------------------------------ отрисовка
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

    # ------------------------------------------------------------------ кадр
    def on_update(self, delta_time):
        if self.stop:
            return
        dt = min(delta_time, MAX_STEP)
        if dt <= 0:
            return
        self.timer += dt

        # 1. Ввод игрока: сначала выставляем скорости, потом их разрешает физика
        if not self.game_over:
            aim = self.world_camera.unproject(self.mouseXY)[:2]
            control = (self.forward, self.backward,
                   self.right, self.left, self.fire, aim)
            self.player.update(dt, control)

        # 2. Физика игрока (стены + корпуса врагов)
        colliding = self.collision.update()
        colliding += self.enemy_to_player_colis.update()
        self.player.hull.collid = len(colliding) > 0

        # 3. ИИ врагов: обзор -> корпус -> башня -> выстрел
        crushed_trees = []
        for enemy in list(self.enemies):
            enemy.update(dt, self.enemies, self.enemies_hulls,
                         self.explosions, self.ai_walls)
            if getattr(enemy, "dead", False):
                continue
            enemy.collision.update()
            crushed_trees += arcade.check_for_collision_with_list(
                enemy.hull, self.trees, 1)

        # 4. Деревья под игроком
        crushed_trees += arcade.check_for_collision_with_list(
            self.player.hull, self.trees, 1)

        # 5. Движение снарядов и анимаций
        self.bullets.update(dt)
        self.explosions.update(dt)

        # 6. Попадания: одна пуля — одна цель, удаления копим в список
        spent = []

        if not self.game_over:
            for bullet in arcade.check_for_collision_with_list(
                    self.player.hull, self.bullets):
                if bullet.player or bullet in spent:
                    continue
                self.player.lives = max(self.player.lives - bullet.damage, 0)
                spent.append(bullet)

        for bullet in list(self.bullets):
            if bullet in spent:
                continue

            broken = arcade.check_for_collision_with_list(bullet, self.breaking)
            static = arcade.check_for_collision_with_list(bullet, self.static)

            if broken:
                for elem in broken:
                    self._destroy_breaking(elem)
                spent.append(bullet)
                continue
            if static:
                spent.append(bullet)
                continue

            if bullet.player:
                for hull in arcade.check_for_collision_with_list(
                        bullet, self.enemies_hulls):
                    if getattr(hull, "dead", False):
                        continue                      # труп не мишень
                    hull.next_point(True)
                    hull.lives -= bullet.damage
                    spent.append(bullet)
                    break

        for bullet in spent:
            self.bullets.remove(bullet)

        # 7. Разрушенные деревья
        for tree in crushed_trees:
            if tree not in self.trees:
                continue
            self._destroy_tree(tree)

        # 8. Уборка мёртвых — один раз, вне всех итераций
        purge_dead(self.enemies, self.enemies_hulls)

        # 9. Частицы
        for emitter in list(self.emitters):
            emitter.update()
            if emitter.can_reap():
                self.emitters.remove(emitter)

        # 10. Камера — после того, как все позиции устоялись
        self.world_camera_update()

        # 11. Исходы — по актуальному состоянию кадра
        if self.player.lives <= 0 and not self.game_over:
            self.game_over = True
            self.player.hull.change_x = 0
            self.player.hull.change_y = 0
            self.player.hull.speed = 0
            self.explosions.append(
                Explosion(*self.player.hull.position, self.explosions))
            arcade.schedule_once(self.open_game_over, 2)

        if not self.enemies and not self.win_scheduled and not self.game_over:
            self.win_scheduled = True
            arcade.schedule_once(self.open_game_win, 2)

    # ------------------------------------------------------------------ разрушения
    def _destroy_breaking(self, elem):
        if elem in self.breaking:
            self.breaking.remove(elem)
        if elem in self.ai_walls:
            self.ai_walls.remove(elem)
        if elem in self.walls:
            self.walls.remove(elem)

    def _destroy_tree(self, tree):
        x, y = tree.position
        for _ in range(3):
            tx = x + randint(-30, 30) * SCALE
            ty = y + randint(-30, 30) * SCALE
            self.decorations.append(arcade.Sprite(
                choice(TWIG_TEXTURES), SCALE, tx, ty, randint(1, 360)))
        self.trees.remove(tree)
        if tree in self.ai_walls:
            self.ai_walls.remove(tree)

    # ------------------------------------------------------------------ HUD
    def draw_reloding_lives(self):
        lives, max_lives, reloudtime, reloudtimer = self.player.get_lives_relouding()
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
            x - self.width * 0.29, x - self.width * 0.26,
            y - self.height * 0.44, y - self.height * 0.40))
        arcade.draw_texture_rect(self.reloud_texture, arcade.rect.LRBT(
            x - self.width * 0.29, x - self.width * 0.26,
            y - self.height * 0.48, y - self.height * 0.44))

    # ------------------------------------------------------------------ переходы
    def open_game_over(self, event):
        if not self.stop:
            self.stop = True
            arcade.stop_sound(self.sound)
            self.window.show_view(GameOverView(self, self.menu))

    def open_game_win(self, event):
        if not self.stop:
            self.stop = True
            arcade.stop_sound(self.sound)
            self.window.show_view(WinView(self, self.menu, self.color,
                                          self.map, self.timer))

    def world_camera_update(self):
        position = (self.player.hull.center_x, self.player.hull.center_y)
        self.world_camera.position = arcade.math.lerp_2d(
            self.world_camera.position, position, CAMERA_LERP)

    # ------------------------------------------------------------------ ввод
    def on_key_press(self, key, modifiers):
        if key == arcade.key.W:
            self.forward = True
        elif key == arcade.key.S:
            self.backward = True
        elif key == arcade.key.A:
            self.left = True
        elif key == arcade.key.D:
            self.right = True
        elif key == arcade.key.ESCAPE:
            arcade.stop_sound(self.sound)
            self.window.show_view(PauseView(self, self.menu))

    def on_key_release(self, key, modifiers):
        if key == arcade.key.W:
            self.forward = False
        elif key == arcade.key.S:
            self.backward = False
        elif key == arcade.key.A:
            self.left = False
        elif key == arcade.key.D:
            self.right = False

    def on_mouse_motion(self, x, y, dx, dy):
        self.mouseXY = (x, y)

    def on_mouse_press(self, x, y, button, modifiers):
        if button == arcade.MOUSE_BUTTON_LEFT:
            self.fire = True

    def on_mouse_release(self, x, y, button, modifiers):
        if button == arcade.MOUSE_BUTTON_LEFT:
            self.fire = False

    def on_close(self):
        arcade.unschedule(self.open_game_over)
        arcade.unschedule(self.open_game_win)
        arcade.stop_sound(self.sound)