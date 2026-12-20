import arcade
from arcade.gui import (UIManager, UIAnchorLayout, UIBoxLayout, UILabel, UISpace)

from config import SCALE

COLOR_NAMES = {'red': 'КРАСНЫЙ', 'blue': 'СИНИЙ',
               'green': 'ЗЕЛЁНЫЙ', 'yellow': 'ЖЁЛТЫЙ'}
COLOR_RGB = {'red': arcade.color.RED, 'blue': arcade.color.BLUE,
             'green': arcade.color.GREEN, 'yellow': arcade.color.YELLOW}

PANEL_BG = (14, 17, 21, 225)
COUNTDOWN = 5


class GameOverView(arcade.View):
    def __init__(self, game_view, menu):
        super().__init__()
        self.game_view = game_view
        self.menu = menu

        self.color = getattr(game_view, 'color', 'red')
        self.level = getattr(game_view, 'map', 1)
        self.time = round(getattr(game_view, 'timer', 0), 2)
        self.enemies_left = len(getattr(game_view, 'enemies', []))

        self.text = COUNTDOWN
        self.time_passed = 0
        self._leaving = False

        self.gui_camera = arcade.camera.Camera2D()

        self.manager = UIManager()
        self.anchor_layout = UIAnchorLayout()
        self.box_layout = UIBoxLayout(vertical=True, space_between=8)
        self.setup_widgets()

        # одна панель-фон за всем текстом
        self.panel = self.box_layout.with_background(color=PANEL_BG)
        self.anchor_layout.add(self.panel, anchor_x="center", anchor_y="center")
        self.manager.add(self.anchor_layout)

    # ------------------------------------------------------------- виджеты
    def setup_widgets(self):
        self.box_layout.add(UISpace(width=1, height=12))

        title = UILabel(text="ВЫ ПРОИГРАЛИ!", font_size=40,
                        text_color=arcade.color.RED_DEVIL,
                        width=380, align="center")
        self.box_layout.add(title)

        tank_label = UILabel(
            text=f"{COLOR_NAMES.get(self.color, self.color.upper())} танк"
                 f"  ·  карта {self.level}",
            font_size=22,
            text_color=COLOR_RGB.get(self.color, arcade.color.WHITE),
            width=380, align="center")
        self.box_layout.add(tank_label)

        time_label = UILabel(text=f"Продержались {self.time} секунд",
                             font_size=26,
                             text_color=arcade.color.WHITE,
                             width=380, align="center")
        self.box_layout.add(time_label)

        enemies_label = UILabel(text=f"Осталось врагов: {self.enemies_left}",
                                font_size=22,
                                text_color=arcade.color.LIGHT_GRAY,
                                width=380, align="center")
        self.box_layout.add(enemies_label)

        hint = UILabel(text="НАЖМИТЕ НА ПРОБЕЛ, ЧТОБЫ ПРОПУСТИТЬ",
                       font_size=20,
                       text_color=arcade.color.RED_DEVIL,
                       width=380, align="center")
        self.box_layout.add(hint)

        self.countdown_label = UILabel(text=str(self.text),
                                       font_size=36,
                                       text_color=arcade.color.RED,
                                       width=380, align="center")
        self.box_layout.add(self.countdown_label)

        self.box_layout.add(UISpace(width=1, height=12))

    # ------------------------------------------------------------- цикл
    def on_show_view(self):
        self.manager.enable()
        self.background_color = arcade.color.SMOKY_BLACK
        self.text = COUNTDOWN
        self.time_passed = 0
        self._leaving = False
        self.countdown_label.text = str(self.text)

    def on_hide_view(self):
        self.manager.disable()

    def on_draw(self):
        self.clear()
        self.game_view.on_draw()

        self.gui_camera.use()
        arcade.draw_lbwh_rectangle_filled(
            0, 0, self.width, self.height, (0, 0, 0, 140))

        self.manager.draw()

    def on_key_press(self, key, modifiers):
        if key == arcade.key.SPACE:
            self.main_menu_button_click(None)

    def main_menu_button_click(self, event):
        if self._leaving:
            return
        self._leaving = True
        self.menu.__init__()
        self.window.show_view(self.menu)

    def on_update(self, delta_time):
        if self._leaving:
            return
        self.time_passed += delta_time
        if self.time_passed >= 1 and self.text > 0:
            self.text -= 1
            self.time_passed = 0
            self.countdown_label.text = str(self.text)
        if self.text <= 0:
            self.main_menu_button_click(None)


class MyGUIWindow(arcade.Window):
    def __init__(self, width, height, title):
        super().__init__(width, height, title)