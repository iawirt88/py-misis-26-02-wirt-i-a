import sqlite3
from pathlib import Path
from contextlib import closing
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
from PIL import Image, ImageTk

BASE_DIR = Path(__file__).resolve().parent
DATA_FOLDER = BASE_DIR / 'data'
IMAGES_FOLDER = DATA_FOLDER / 'images'
DB_PATH = DATA_FOLDER / 'cards.db'

DATA_FOLDER.mkdir(parents=True, exist_ok=True)
IMAGES_FOLDER.mkdir(parents=True, exist_ok=True)


class DatabaseManager:
    """СУБД-слой для управления наборами карточек в SQLite."""

    def __init__(self, db_path: Path = DB_PATH):
        self.db_path = db_path
        self._init_db()

    def _get_connection(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        conn.execute('PRAGMA foreign_keys = ON;')
        conn.execute('PRAGMA journal_mode = WAL;')
        return conn

    def _init_db(self) -> None:
        with closing(self._get_connection()) as conn:
            with conn:
                conn.execute(
                    """
                    CREATE TABLE IF NOT EXISTS stacks (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        name TEXT NOT NULL UNIQUE
                    )
                    """
                )
                conn.execute(
                    """
                    CREATE TABLE IF NOT EXISTS cards (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        stack_id INTEGER NOT NULL,
                        num INTEGER NOT NULL,
                        card_text TEXT DEFAULT '',
                        image TEXT DEFAULT '',
                        true_answ TEXT NOT NULL,
                        FOREIGN KEY (stack_id) REFERENCES stacks(id) ON DELETE CASCADE
                    )
                    """
                )

    def load_all_stacks(self) -> dict[str, list[dict]]:
        """Возвращает словарь вида {'Название набора': [список словарей карточек]}."""
        stacks_data: dict[str, list[dict]] = {}
        with closing(self._get_connection()) as conn:
            stacks = conn.execute(
                'SELECT id, name FROM stacks ORDER BY id ASC'
            ).fetchall()
            for stack in stacks:
                cards = conn.execute(
                    """
                    SELECT num, card_text, image, true_answ
                    FROM cards
                    WHERE stack_id = ?
                    ORDER BY num ASC
                    """,
                    (stack['id'],),
                ).fetchall()
                stacks_data[stack['name']] = [dict(c) for c in cards]
        return stacks_data

    def sync_all_stacks(self, stacks_data: dict[str, list[dict]]) -> None:
        """Атомарно синхронизирует состояние всех наборов в БД."""
        with closing(self._get_connection()) as conn:
            with conn:
                existing_names = set(stacks_data.keys())
                if existing_names:
                    placeholders = ','.join('?' for _ in existing_names)
                    conn.execute(
                        f'DELETE FROM stacks WHERE name NOT IN ({placeholders})',
                        tuple(existing_names),
                    )
                else:
                    conn.execute('DELETE FROM stacks')

                for stack_name, cards in stacks_data.items():
                    conn.execute(
                        'INSERT OR IGNORE INTO stacks (name) VALUES (?)',
                        (stack_name,),
                    )
                    stack_row = conn.execute(
                        'SELECT id FROM stacks WHERE name = ?', (stack_name,)
                    ).fetchone()
                    stack_id = stack_row['id']

                    conn.execute(
                        'DELETE FROM cards WHERE stack_id = ?', (stack_id,)
                    )
                    cards_to_insert = [
                        (
                            stack_id,
                            idx + 1,
                            card.get('card_text', ''),
                            card.get('image', ''),
                            card.get('true_answ', ''),
                        )
                        for idx, card in enumerate(cards)
                    ]
                    conn.executemany(
                        """
                        INSERT INTO cards (stack_id, num, card_text, image, true_answ)
                        VALUES (?, ?, ?, ?, ?)
                        """,
                        cards_to_insert,
                    )


class PlaceholderEntry(tk.Entry):
    def __init__(self, parent=None, placeholder='', **kwargs):
        super().__init__(parent, justify='center', **kwargs)
        self.placeholder = placeholder
        self.default_fg = self.cget('fg')
        self.placeholder_fg = 'gray'
        self.has_placeholder = False

        self.bind('<FocusIn>', self._on_focus_in)
        self.bind('<FocusOut>', self._on_focus_out)
        self._show_placeholder()

    def _show_placeholder(self):
        if not super().get() and self.placeholder:
            self.has_placeholder = True
            self.config(fg=self.placeholder_fg)
            self.insert(0, self.placeholder)

    def _on_focus_in(self, event=None):
        if self.has_placeholder:
            self.delete(0, tk.END)
            self.config(fg=self.default_fg)
            self.has_placeholder = False

    def _on_focus_out(self, event=None):
        self._show_placeholder()

    def text(self):
        if self.has_placeholder:
            return ''
        return super().get()

    def setText(self, value):
        self._on_focus_in()
        self.delete(0, tk.END)
        if value:
            self.config(fg=self.default_fg)
            self.insert(0, value)
            self.has_placeholder = False
        else:
            self._show_placeholder()


class ScalableImageLabel(tk.Frame):
    def __init__(self, parent=None):
        super().__init__(parent, width=100, height=100)
        self.pack_propagate(False)
        self._pixmap = None
        self._tk_image = None
        self.label = tk.Label(self, anchor='center')
        self.label.pack(fill='both', expand=True)
        self.bind('<Configure>', self.resizeEvent)

    def setPixmap(self, pixmap):
        self._pixmap = pixmap
        self.label.config(text='')
        self._update_scaled_pixmap()

    def setText(self, text):
        self._pixmap = None
        self._tk_image = None
        self.label.config(image='', text=text)

    def resizeEvent(self, event=None):
        self._update_scaled_pixmap()

    def _update_scaled_pixmap(self):
        if self._pixmap is not None:
            w = self.winfo_width()
            h = self.winfo_height()
            if w < 10 or h < 10:
                return
            img_w, img_h = self._pixmap.size
            ratio = min(w / img_w, h / img_h)
            new_size = (max(1, int(img_w * ratio)), max(1, int(img_h * ratio)))
            scaled = self._pixmap.resize(new_size, Image.Resampling.LANCZOS)
            self._tk_image = ImageTk.PhotoImage(scaled)
            self.label.config(image=self._tk_image, text='')


class EditCardWindow(tk.Toplevel):
    def __init__(self, parent, name: str, num: int, cards_list: list[dict]):
        super().__init__(parent)
        self.name = name
        self.number = num
        self.cards_list = cards_list
        self.index = num - 1
        self.image_path = ''
        self.result = False

        self.title(f'Карточка №{self.number}')
        self.geometry('450x500')
        self.transient(parent)
        self.grab_set()

        self.stack_title = tk.Label(self, text=self.name, anchor='center')
        self.stack_title.pack(fill='x', padx=10, pady=(10, 4))

        self.card_text = PlaceholderEntry(self, placeholder='Текст карточки')
        self.card_text.pack(fill='x', padx=10, pady=4)

        self.add_image = tk.Button(
            self, text='Выбрать картинку', command=self.open_img
        )
        self.add_image.pack(fill='x', padx=10, pady=4)

        self.img_label = ScalableImageLabel(self)
        self.img_label.pack(fill='both', expand=True, padx=10, pady=4)

        self.card_answ = PlaceholderEntry(self, placeholder='Ответ')
        self.card_answ.pack(fill='x', padx=10, pady=4)

        current_card = self.cards_list[self.index]
        if (
            current_card.get('card_text')
            or current_card.get('true_answ')
            or current_card.get('image')
        ):
            self.setup_data()

        self.save_but = tk.Button(
            self, text='Сохранить', command=self.check_and_save
        )
        self.save_but.pack(fill='x', padx=10, pady=(4, 10))

    def setup_data(self):
        current_card = self.cards_list[self.index]
        text_val = current_card.get('card_text', '')
        answ_val = current_card.get('true_answ', '')
        self.card_text.setText(str(text_val) if text_val else '')
        self.card_answ.setText(str(answ_val) if answ_val else '')

        saved_img = str(current_card.get('image', '')).strip()
        if saved_img:
            self.image_path = saved_img
            if Path(saved_img).exists():
                self.img_label.setPixmap(Image.open(saved_img))
        else:
            self.img_label.setText('Изображение еще не выбрано')

    def open_img(self):
        file_path = filedialog.askopenfilename(
            parent=self,
            title='Выбрать изображение',
            filetypes=[('Изображения', '*.png *.jpg *.jpeg *.bmp *.gif')],
        )
        if file_path:
            pixmap = Image.open(file_path)
            self.image_path = file_path
            self.img_label.setPixmap(pixmap)

    def check_and_save(self):
        text = self.card_text.text().strip()
        answer = self.card_answ.text().strip()
        image = self.image_path.strip()
        if (not text and not image) or not answer:
            messagebox.showwarning(
                'Ошибка заполнения полей',
                'Вы должны указать либо картинку, либо текст для карточки и обязательно напишите ответ!',
                parent=self,
            )
            return
        self.accept()

    def save_card(self) -> dict:
        return {
            'num': self.number,
            'card_text': self.card_text.text(),
            'image': self.image_path,
            'true_answ': self.card_answ.text(),
        }

    def accept(self):
        self.result = True
        self.destroy()

    def exec(self):
        self.wait_window(self)
        return self.result


class EditStackWindow(tk.Toplevel):
    def __init__(
        self, parent, name: str = '', data: dict[str, list[dict]] | None = None
    ):
        super().__init__(parent)
        self.name = name
        self.data = {
            k: [card.copy() for card in v] for k, v in (data or {}).items()
        }
        self.cards_list = (
            [card.copy() for card in self.data[name]]
            if name and name in self.data
            else []
        )

        self.result = False
        self.title('Новый набор' if not name else f'Редактирование: {name}')
        self.geometry('450x500')
        self.transient(parent)
        self.grab_set()
        self.n = 0

        self.stack_name = PlaceholderEntry(self, placeholder='Название набора')
        if self.name:
            self.stack_name.setText(self.name)
        self.stack_name.pack(fill='x', padx=10, pady=(10, 4))

        self.button_add = tk.Button(self, text='+', command=self.add_new_card)
        self.button_add.pack(fill='x', padx=10, pady=4)

        self.cards = tk.Frame(self)
        self.cards.pack(fill='both', expand=True, padx=10, pady=4)

        if self.cards_list:
            self.setup_data()

        self.save_but = tk.Button(
            self, text='Сохранить', command=self.save_stack
        )
        self.save_but.pack(fill='x', padx=10, pady=(4, 10))

    def setup_data(self):
        for widget in self.cards.winfo_children():
            widget.destroy()

        self.n = len(self.cards_list)
        for index, card in enumerate(self.cards_list):
            num = index + 1
            card['num'] = num
            temp = tk.Button(
                self.cards,
                text=str(num),
                command=lambda n=num: self.open_card(n),
            )
            temp.pack(fill='x', pady=2)

    def add_new_card(self):
        self.n += 1
        card = {
            'num': self.n,
            'card_text': '',
            'image': '',
            'true_answ': '',
        }
        self.cards_list.append(card)
        self.open_card(self.n, is_new=True)

    def open_card(self, num: int, is_new: bool = False):
        self.opened_card = EditCardWindow(
            self, self.stack_name.text(), num, self.cards_list
        )
        if self.opened_card.exec():
            self.cards_list[num - 1] = self.opened_card.save_card()
        elif is_new:
            self.cards_list.pop()
        self.setup_data()

    def save_stack(self):
        current_name = self.stack_name.text().strip()

        if not current_name:
            messagebox.showwarning(
                'Ошибка', 'Вы не назвали стопку карточек!', parent=self
            )
            return

        if not self.cards_list:
            messagebox.showwarning(
                'Ошибка', 'Вы не добавили ни одной карточки!', parent=self
            )
            return

        if self.name and self.name != current_name and self.name in self.data:
            del self.data[self.name]

        self.data[current_name] = self.cards_list
        self.accept()

    def accept(self):
        self.result = True
        self.destroy()

    def exec(self):
        self.wait_window(self)
        return self.result


class ChangeWindow(tk.Toplevel):
    def __init__(
        self,
        parent,
        db: DatabaseManager,
        data: dict[str, list[dict]],
        card_saved=None,
    ):
        super().__init__(parent)
        self.db = db
        self.data = {
            k: [card.copy() for card in v] for k, v in data.items()
        }
        self.card_saved = card_saved
        self.title('Cards')
        self.geometry('450x500')

        self.new_stack_but = tk.Button(self, text='+', command=self.new_stack)
        self.new_stack_but.pack(fill='x', padx=10, pady=(10, 4))

        objects_title = tk.Label(self, text='Наборы карточек:', anchor='center')
        objects_title.pack(fill='x', padx=10, pady=4)

        self.stacks = tk.Frame(self)
        self.stacks.pack(fill='both', expand=True, padx=10, pady=4)

        self.setup_data()

        self.save_but = tk.Button(
            self, text='Сохранить', command=self.save_db_changes
        )
        self.save_but.pack(fill='x', padx=10, pady=(4, 10))

    def setup_data(self):
        for widget in self.stacks.winfo_children():
            widget.destroy()

        if self.data:
            for stack_name in self.data.keys():
                temp = tk.Button(
                    self.stacks,
                    text=stack_name,
                    command=lambda s=stack_name: self.open_edit_stack(s),
                )
                temp.pack(fill='x', pady=2)
        else:
            empty_label = tk.Label(
                self.stacks, text='Нет готовых стопок', anchor='center'
            )
            empty_label.pack(fill='x', pady=10)

    def new_stack(self):
        self.opened_stack = EditStackWindow(self, data=self.data)
        if self.opened_stack.exec():
            self.data = self.opened_stack.data
            self.setup_data()

    def open_edit_stack(self, stack_name: str):
        self.opened_stack = EditStackWindow(self, stack_name, self.data)
        if self.opened_stack.exec():
            self.data = self.opened_stack.data
            self.setup_data()

    def save_db_changes(self):
        try:
            self.db.sync_all_stacks(self.data)
            if self.card_saved:
                self.card_saved()
            self.destroy()
        except sqlite3.Error as e:
            messagebox.showerror(
                'Ошибка базы данных',
                f'Не удалось сохранить изменения:\n{e}',
                parent=self,
            )


class CardWindow(tk.Frame):
    def __init__(self, parent, card: dict):
        super().__init__(parent)
        self.num = card['num']
        self.file_path = card.get('image', '')
        self.text = str(card.get('card_text', ''))
        self.answ = card.get('true_answ', '')
        self.res = None
        self.out_answ = None

        self.img_label = ScalableImageLabel(self)
        image = str(self.file_path).strip() if self.file_path else ''
        if image != '' and Path(image).exists():
            self.img_label.setPixmap(Image.open(image))
            self.img_label.pack(fill='both', expand=True, padx=10, pady=4)

        self.card_text = tk.Label(
            self, text=self.text, anchor='center', wraplength=440
        )
        self.card_text.pack(fill='x', padx=10, pady=4)

        self.asnw_box = PlaceholderEntry(self, placeholder='Ваш ответ')
        self.asnw_box.pack(fill='x', padx=10, pady=4)

        self.check_but = tk.Button(
            self,
            text='Проверить',
            command=lambda: self.check(self.asnw_box, self.answ),
        )
        self.check_but.pack(fill='x', padx=10, pady=4)

        self.to_know_answ_but = tk.Button(
            self, text='Узнать ответ', command=self.to_know
        )
        self.to_know_answ_but.pack(fill='x', padx=10, pady=4)

    def check(self, user: PlaceholderEntry, answ: str):
        user_text = user.text().strip().lower()
        correct_text = str(answ).strip().lower()
        if self.res is None:
            self.res = tk.Label(self, anchor='center')
            self.res.pack(fill='x', padx=10, pady=4)
        if user_text == correct_text:
            self.res.config(text='Верный ответ!')
        else:
            self.res.config(text='Вы ошиблись!')

    def to_know(self):
        if self.out_answ is None:
            self.out_answ = tk.Label(self, anchor='center')
            self.out_answ.pack(fill='x', padx=10, pady=4)
        self.out_answ.config(text=str(self.answ))


class StackWindow(tk.Toplevel):
    def __init__(self, parent, stack_name: str, cards_list: list[dict]):
        super().__init__(parent)
        self.cards_list = cards_list
        self.name = stack_name
        self.geometry('500x600')
        self.title(self.name)

        self.head = tk.Label(self, text='Карточки:', anchor='center')
        self.head.pack(fill='x', padx=10, pady=(10, 4))

        cards = ttk.Notebook(self)
        cards.pack(fill='both', expand=True, padx=10, pady=(4, 10))

        for card in self.cards_list:
            temp = CardWindow(cards, card)
            cards.add(temp, text=f"Карточка №{card['num']}")


class MainWindow(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title('Cards')
        self.geometry('450x500')
        self.db = DatabaseManager(DB_PATH)
        self.data = self.db.load_all_stacks()

        change_w_but = tk.Button(
            self, text='Изменить', command=lambda: self.open_edit_w(self.data)
        )
        change_w_but.pack(fill='x', padx=10, pady=(10, 4))

        self.stacks = tk.Frame(self)
        self.stacks.pack(fill='both', expand=True, padx=10, pady=4)
        self.setup_data()

    def setup_data(self):
        for widget in self.stacks.winfo_children():
            widget.destroy()

        if self.data:
            for stack_name, cards_list in self.data.items():
                temp = tk.Button(
                    self.stacks,
                    text=stack_name,
                    command=lambda s=stack_name, c=cards_list: self.open_stack(
                        s, c
                    ),
                )
                temp.pack(fill='x', pady=2)
        else:
            empty_label = tk.Label(
                self.stacks, text='Нет готовых стопок', anchor='center'
            )
            empty_label.pack(fill='x', pady=10)

    def refresh_data(self):
        self.data = self.db.load_all_stacks()
        self.setup_data()

    def open_stack(self, stack_name: str, cards_list: list[dict]):
        self.opened_stack = StackWindow(self, stack_name, cards_list)

    def open_edit_w(self, edit_data: dict[str, list[dict]]):
        self.edit_open = ChangeWindow(
            self, self.db, edit_data, card_saved=self.refresh_data
        )


if __name__ == '__main__':
    window = MainWindow()
    window.mainloop()