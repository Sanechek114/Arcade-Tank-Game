import arcade
from arcade.gui import (UIManager, UIAnchorLayout, UIBoxLayout, UILabel, UISpace)

from config import SCALE

COLOR_NAMES = {'red': 'КРАСНЫЙ', 'blue': 'СИНИЙ',
               'green': 'ЗЕЛЁНЫЙ', 'yellow': 'ЖЁЛТЫЙ'}
COLOR_RGB = {'red': arcade.color.RED, 'blue': arcade.color.BLUE,
             'green': arcade.color.GREEN, 'yellow': arcade.color.YELLOW}

COLORS = ('red', 'blue', 'green', 'yellow')
PANEL_BG = (14, 17, 21, 225)
COUNTDOWN = 5


class WinView(arcade.View):
    def __init__(self, game_view, menu, color, level, time):
        super().__init__()
        self.game_view = game_view
        self.menu = menu
        self.color = color
        self.level = level
        self.time = round(time, 2)

        self.text = COUNTDOWN
        self.time_passed = 0
        self._leaving = False

        self.gui_camera = arcade.camera.Camera2D()

        self._save_record()
        self._unlock_next()

        self.manager = UIManager()
        self.anchor_layout = UIAnchorLayout()
        self.box_layout = UIBoxLayout(vertical=True, space_between=8)
        self.setup_widgets()

        # одна панель-фон за всем текстом
        self.panel = self.box_layout.with_background(color=PANEL_BG)
        self.anchor_layout.add(self.panel, anchor_x="center", anchor_y="center")
        self.manager.add(self.anchor_layout)

    # ------------------------------------------------------------- прогресс
    def _save_record(self):
        try:
            with open('records.txt', 'a', encoding='utf-8') as f:
                f.write(f"color: {self.color}, level: {self.level}, "
                        f"time: {self.time}\n")
        except OSError:
            pass

    def _unlock_next(self):
        data = {}
        try:
            with open('progress.txt', 'r', encoding='utf-8') as f:
                for line in f:
                    if ':' in line:
                        key, value = line.strip().split(':', 1)
                        try:
                            data[key.strip()] = int(value.strip())
                        except ValueError:
                            pass
        except OSError:
            pass
        for c in COLORS:
            data.setdefault(c, 1)
        data[self.color] = min(4, max(self.level + 1, data.get(self.color, 1)))
        try:
            with open('progress.txt', 'w', encoding='utf-8') as f:
                for key, value in data.items():
                    f.write(f"{key}: {value}\n")
        except OSError:
            pass

    # ------------------------------------------------------------- виджеты
    def setup_widgets(self):
        self.box_layout.add(UISpace(width=1, height=12))

        title = UILabel(text="ВЫ ВЫИГРАЛИ!", font_size=40,
                        text_color=arcade.color.GREEN,
                        width=380, align="center")
        self.box_layout.add(title)

        tank_label = UILabel(
            text=f"{COLOR_NAMES.get(self.color, self.color.upper())} танк"
                 f"  ·  карта {self.level}",
            font_size=22,
            text_color=COLOR_RGB.get(self.color, arcade.color.WHITE),
            width=380, align="center")
        self.box_layout.add(tank_label)

        time_label = UILabel(text=f"Время: {self.time} секунд",
                             font_size=26,
                             text_color=arcade.color.WHITE,
                             width=380, align="center")
        self.box_layout.add(time_label)

        enemies_label = UILabel(text="Все враги уничтожены!",
                                font_size=22,
                                text_color=arcade.color.LIGHT_GRAY,
                                width=380, align="center")
        self.box_layout.add(enemies_label)

        hint = UILabel(text="НАЖМИТЕ НА ПРОБЕЛ, ЧТОБЫ ПРОПУСТИТЬ",
                       font_size=20,
                       text_color=arcade.color.GREEN,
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