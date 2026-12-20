import math
import os
import arcade
from arcade.gui import (UITextureButton, UIManager, UIAnchorLayout,
                        UIBoxLayout, UILabel, UIDropdown, UIImage)

try:
    from PIL import Image, ImageDraw
except ImportError:
    Image = ImageDraw = None

from menues.game_view import GameView

PROGRESS_FILE = 'progress.txt'
SELECTION_FILE = 'selection.txt'
RECORDS_FILE = 'records.txt'

COLORS = ['red', 'blue', 'green', 'yellow']
MAPS = ["1 карта", "2 карта", "3 карта", "4 карта"]
MAX_MAPS = len(MAPS)

BARREL_MOUNT = 11          # вынос ствола от центра корпуса, как в игре
PREVIEW_K = 3              # масштаб пиксель-арта внутри превью

COLOR_NAMES = {'red': 'КРАСНЫЙ', 'blue': 'СИНИЙ',
               'green': 'ЗЕЛЁНЫЙ', 'yellow': 'ЖЁЛТЫЙ'}
COLOR_RGB = {'red': arcade.color.RED, 'blue': arcade.color.BLUE,
             'green': arcade.color.GREEN, 'yellow': arcade.color.YELLOW}
COLOR_DARK = {'red': arcade.color.DARK_RED, 'blue': arcade.color.DARK_BLUE,
              'green': arcade.color.DARK_GREEN, 'yellow': arcade.color.DARK_YELLOW}


# это для цвета кнопок если что
def get_color_tex(color, alpha=255):
    return arcade.make_soft_square_texture(
        60, color, center_alpha=alpha, outer_alpha=alpha)


def load_progress():
    """Сколько карт открыто у каждого цвета (минимум 1)."""
    data = {c: 1 for c in COLORS}
    try:
        with open(PROGRESS_FILE, 'r', encoding='utf-8') as f:
            for line in f:
                if ':' not in line:
                    continue
                key, value = line.strip().split(':', 1)
                key = key.strip()
                if key in data:
                    try:
                        data[key] = max(1, min(MAX_MAPS, int(value.strip())))
                    except ValueError:
                        pass
    except FileNotFoundError:
        save_progress(data)
    return data


def save_progress(data):
    with open(PROGRESS_FILE, 'w', encoding='utf-8') as f:
        for c in COLORS:
            f.write(f"{c}: {data.get(c, 1)}\n")


def load_selection():
    """Цвет, своя пушка, своя карта и число пройденных карт для каждого цвета."""
    sel = {'color': COLORS[0],
           'turrets': {c: 1 for c in COLORS},
           'maps': {c: 1 for c in COLORS},
           'cleared': {c: 0 for c in COLORS},
           'fresh': True}
    found = False
    try:
        with open(SELECTION_FILE, 'r', encoding='utf-8') as f:
            for line in f:
                if ':' not in line:
                    continue
                key, value = line.strip().split(':', 1)
                key, value = key.strip(), value.strip()
                if key == 'color' and value in COLORS:
                    sel['color'] = value
                    found = True
                elif key.startswith('turret_') and key[7:] in COLORS:
                    try:
                        sel['turrets'][key[7:]] = max(1, min(3, int(value)))
                        found = True
                    except ValueError:
                        pass
                elif key.startswith('map_') and key[4:] in COLORS:
                    try:
                        sel['maps'][key[4:]] = max(1, min(MAX_MAPS, int(value)))
                        found = True
                    except ValueError:
                        pass
                elif key.startswith('cleared_') and key[8:] in COLORS:
                    try:
                        sel['cleared'][key[8:]] = max(0, min(MAX_MAPS, int(value)))
                        found = True
                    except ValueError:
                        pass
    except FileNotFoundError:
        pass
    sel['fresh'] = not found
    return sel


def save_selection(color, turrets, maps, cleared):
    with open(SELECTION_FILE, 'w', encoding='utf-8') as f:
        f.write(f"color: {color}\n")
        for c in COLORS:
            f.write(f"turret_{c}: {turrets.get(c, 1)}\n")
            f.write(f"map_{c}: {maps.get(c, 1)}\n")
            f.write(f"cleared_{c}: {cleared.get(c, 0)}\n")


class MenuView(arcade.View):
    def __init__(self):
        super().__init__()
        self.background_color = arcade.color.SMOKY_BLACK
        self.colors = COLORS
        self.all_maps = MAPS

        self.data = load_progress()

        sel = load_selection()
        self.color = sel['color']
        self.turrets = sel['turrets']
        self.maps = sel['maps']
        self.cleared = sel['cleared']
        if sel['fresh']:
            for c in COLORS:
                self.maps[c] = self.data[c]
                self.cleared[c] = self.data[c] - 1

        self.turret = self.turrets[self.color]
        self.selected_map = self.maps[self.color]
        self._clamp_selection()

        self.customfont = 'Arial'
        try:
            arcade.load_font('assets/south_park.ttf')
            self.customfont = 'South Park EXT'
        except Exception:
            pass

        self.style = {
            state: UITextureButton.UIStyle(font_name=self.customfont, font_size=20)
            for state in ("normal", "press", "hover", "pressed")
        }

        self.available_maps = self.all_maps[:self.data[self.color]]
        self._preview_cache = {}
        self._t = 0.0

        self.manager = UIManager()
        self.anchor_layout = UIAnchorLayout()
        self.box_layout = UIBoxLayout(vertical=True, space_between=8)
        self.status_label = None
        self.dropdown = None
        self.preview_widget = None

        self._build_widgets()
        self.anchor_layout.add(self.box_layout, anchor_x="center", anchor_y="center")
        self.manager.add(self.anchor_layout)

    # ------------------------------------------------------------------ выбор
    def _clamp_selection(self):
        opened = self.data.get(self.color, 1)
        self.turret = max(1, min(self.turret, min(3, opened)))
        self.selected_map = max(1, min(self.selected_map, opened))
        self.turrets[self.color] = self.turret
        self.maps[self.color] = self.selected_map

    def _apply_unlock(self, color):
        """Появилась новая карта — сразу делаем её выбранной в списке."""
        opened = self.data.get(color, 1)
        done = opened - 1
        if done > self.cleared.get(color, 0):
            self.cleared[color] = done
            self.maps[color] = opened
            return True
        return False

    def _save_selection(self):
        self.turrets[self.color] = self.turret
        self.maps[self.color] = self.selected_map
        save_selection(self.color, self.turrets, self.maps, self.cleared)

    def _sync_from_dropdown(self):
        if self.dropdown is not None and self.dropdown.value in self.all_maps:
            self.selected_map = self.all_maps.index(self.dropdown.value) + 1
            self.maps[self.color] = self.selected_map

    def _update_status(self):
        if self.status_label is not None:
            self.status_label.text = (
                f"{COLOR_NAMES[self.color]}  ·  пушка №{self.turret}  ·  "
                f"открыто {self.data[self.color]}/{MAX_MAPS}")

    # ------------------------------------------------------------------ превью
    def _preview_size(self):
        return max(110, min(200, int(self.height * 0.22)))

    def _preview_texture(self, size):
        key = (self.color, self.turret, size)
        if key in self._preview_cache:
            return self._preview_cache[key]
        if Image is None:
            return None
        try:
            base = 280
            img = Image.new("RGBA", (base, base), (0, 0, 0, 0))
            draw = ImageDraw.Draw(img)
            c = base // 2
            r = 132
            rgb = COLOR_RGB[self.color]
            draw.ellipse((c - r, c - r, c + r, c + r), fill=(22, 26, 32, 255))
            draw.ellipse((c - r + 10, c - r + 10, c + r - 10, c + r - 10),
                         outline=(56, 64, 76, 255), width=2)
            draw.ellipse((c - r, c - r, c + r, c + r),
                         outline=(rgb[0], rgb[1], rgb[2], 255), width=4)

            hull = Image.open(
                f"assets/sprites/bodyes/tankBody_{self.color}_outline.png").convert("RGBA")
            barrel = Image.open(
                f"assets/sprites/barrels/tank{self.color.capitalize()}"
                f"_barrel{self.turret}.png").convert("RGBA")

            hull = hull.rotate(180).resize(
                (hull.width * PREVIEW_K, hull.height * PREVIEW_K), Image.NEAREST)
            barrel = barrel.rotate(180).resize(
                (barrel.width * PREVIEW_K, barrel.height * PREVIEW_K), Image.NEAREST)

            img.alpha_composite(hull, (c - hull.width // 2, c - hull.height // 2))
            img.alpha_composite(barrel, (c - barrel.width // 2,
                                         max(0, c - barrel.height // 2
                                             - BARREL_MOUNT * PREVIEW_K)))

            img = img.resize((size, size), Image.NEAREST)
            name = f"preview_{self.color}_{self.turret}_{size}"
            try:
                texture = arcade.Texture(img, name=name)
            except TypeError:
                texture = arcade.Texture(name, image=img)
            self._preview_cache[key] = texture
            return texture
        except Exception:
            return None

    # ------------------------------------------------------------------ виджеты
    def _build_widgets(self):
        self.box_layout.clear()
        self.available_maps = self.all_maps[:self.data[self.color]]

        compact = self.height < 700
        self.box_layout.space_between = 6 if compact else 8
        title_size = 34 if self.height < 620 else (44 if compact else 56)

        texture_normal = arcade.load_texture(
            ":resources:/gui_basic_assets/button/red_normal.png")
        texture_hovered = arcade.load_texture(
            ":resources:/gui_basic_assets/button/red_hover.png")
        texture_pressed = arcade.load_texture(
            ":resources:/gui_basic_assets/button/red_press.png")

        def big_button(text, handler):
            btn = UITextureButton(text=text, style=self.style,
                                  texture=texture_normal,
                                  texture_hovered=texture_hovered,
                                  texture_pressed=texture_pressed, scale=1.0)
            btn.on_click = handler
            return btn

        # 1. Заголовок и запуск
        self.box_layout.add(UILabel(text="Танчики", font_size=title_size,
                                    font_name=self.customfont,
                                    text_color=arcade.color.WHITE,
                                    width=320, align="center"))
        self.box_layout.add(big_button('Начать игру', self.start_game_click))
        self.box_layout.add(big_button('Рекорды', self.records_click))

        # 2. Выбор цвета
        color_row = UIBoxLayout(vertical=False, space_between=10)
        for name in self.colors:
            chosen = name == self.color
            size = 44 if chosen else 36
            btn = UITextureButton(
                text="", width=size, height=size,
                texture=get_color_tex(COLOR_RGB[name], 255 if chosen else 110),
                texture_hovered=get_color_tex(COLOR_RGB[name], 200),
                texture_pressed=get_color_tex(COLOR_DARK[name], 255))
            btn.on_click = lambda event, n=name: self.change_color_click(event, n)
            color_row.add(btn)
        self.box_layout.add(color_row)

        # 3. Выбор пушки
        self.barel_row = UIBoxLayout(vertical=False, space_between=10)
        for barrel_id in range(1, min(3, self.data[self.color]) + 1):
            btn = UITextureButton(
                text="", scale=1.9 if barrel_id == self.turret else 1.5,
                texture=arcade.load_texture(
                    f"assets/sprites/barrels/tank{self.color.capitalize()}"
                    f"_barrel{barrel_id}.png"))
            btn.on_click = lambda event, i=barrel_id: self.change_turret_click(event, i)
            self.barel_row.add(btn)
        self.box_layout.add(self.barel_row)

        # 4. Превью танка — сразу под выбором цвета и пушки
        self.preview_widget = None
        texture = self._preview_texture(self._preview_size())
        if texture is not None:
            size = self._preview_size()
            self.preview_widget = UIImage(width=size, height=size, texture=texture)
            self.box_layout.add(self.preview_widget)

        # 5. Выбор карты — под превью
        self.dropdown = UIDropdown(
            default=self.all_maps[self.selected_map - 1],
            options=self.available_maps,
            width=190, height=30)
        self.box_layout.add(self.dropdown)

        self.status_label = UILabel(text="", font_size=13,
                                    font_name=self.customfont,
                                    text_color=COLOR_RGB[self.color],
                                    width=340, align="center")
        self.box_layout.add(self.status_label)
        self._update_status()

        self.exit_button = big_button('Выход', self.exit_click)
        self.box_layout.add(self.exit_button)

    # ------------------------------------------------------------------ жизненный цикл
    def on_show_view(self):
        self.manager.enable()

        disk = load_progress()
        for c in self.colors:
            disk[c] = max(disk[c], self.data.get(c, 1))
        self.data = disk
        save_progress(self.data)

        self._apply_unlock(self.color)
        self.turret = self.turrets.get(self.color, 1)
        self.selected_map = self.maps.get(self.color, 1)
        self._clamp_selection()

        self._build_widgets()
        self._save_selection()

    def on_hide_view(self):
        self.manager.disable()

    def on_resize(self, width, height):
        self._build_widgets()

    def on_update(self, delta_time):
        self._t += delta_time
        if self.dropdown is not None and self.dropdown.value in self.all_maps:
            index = self.all_maps.index(self.dropdown.value) + 1
            if index != self.selected_map:
                self.selected_map = index
                self.maps[self.color] = index
                self._update_status()
                self._save_selection()

    # ------------------------------------------------------------------ обработчики
    def start_game_click(self, event):
        self._sync_from_dropdown()
        self._clamp_selection()
        self._save_selection()
        self.game_view = GameView(self, self.color, self.turret, self.selected_map)
        self.window.show_view(self.game_view)

    def change_color_click(self, event, color):
        self._sync_from_dropdown()
        self._save_selection()

        self.color = color
        self._apply_unlock(color)
        self.turret = self.turrets.get(color, 1)
        self.selected_map = self.maps.get(color, 1)
        self._clamp_selection()

        self._build_widgets()
        self._save_selection()

    def change_turret_click(self, event, turret):
        self._sync_from_dropdown()
        self.turret = turret
        self._clamp_selection()
        self._build_widgets()
        self._save_selection()

    def exit_click(self, event):
        arcade.exit()

    def records_click(self, event):
        if not os.path.exists(RECORDS_FILE):
            with open(RECORDS_FILE, 'w', encoding='utf-8') as f:
                f.write("Рекорды пока пусты\n")
        try:
            os.startfile(RECORDS_FILE)
        except Exception:
            pass

    def on_key_press(self, symbol, modifiers):
        if symbol == arcade.key.ESCAPE:
            arcade.exit()

    # ------------------------------------------------------------------ отрисовка
    def on_draw(self):
        self.clear()

        rgb = COLOR_RGB[self.color]
        cx, cy = self.width / 2, self.height * 0.52
        pulse = 1.0 + 0.04 * math.sin(self._t * 1.4)
        for radius, alpha in ((470, 9), (365, 11), (270, 13), (185, 16)):
            arcade.draw_circle_filled(cx, cy, radius * pulse,
                                      (rgb[0], rgb[1], rgb[2], alpha))

        self.manager.draw()