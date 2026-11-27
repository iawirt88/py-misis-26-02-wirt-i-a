import sys
from pathlib import Path
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
import pandas as pd
import numpy as np
from PIL import Image, ImageTk

BASE_DIR = Path(__file__).resolve().parent

CSV_FOLDER = BASE_DIR / 'data' / 'cvs_files'
IMAGES_FOLDER = BASE_DIR / 'data' / 'images'

CSV_FOLDER.mkdir(parents=True, exist_ok=True)
IMAGES_FOLDER.mkdir(parents=True, exist_ok=True)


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
    def __init__(self, parent, name, num, df):
        super().__init__(parent)
        self.name = name
        self.number = num
        self.df = df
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

        if (
            pd.notna(self.df.at[self.index, 'card_text'])
            and str(self.df.at[self.index, 'card_text']) != ''
            or pd.notna(self.df.at[self.index, 'true_answ'])
            and str(self.df.at[self.index, 'true_answ']) != ''
            or pd.notna(self.df.at[self.index, 'image'])
            and str(self.df.at[self.index, 'image']) != ''
        ):
            self.setup_data()

        self.save_but = tk.Button(
            self, text='Сохранить', command=self.check_and_save
        )
        self.save_but.pack(fill='x', padx=10, pady=(4, 10))

    def setup_data(self):
        text_val = self.df.at[self.index, 'card_text']
        answ_val = self.df.at[self.index, 'true_answ']
        self.card_text.setText(str(text_val) if pd.notna(text_val) else '')
        self.card_answ.setText(str(answ_val) if pd.notna(answ_val) else '')

        saved_img = str(self.df.at[self.index, 'image'])
        if pd.notna(self.df.at[self.index, 'image']) and saved_img != '':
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

    def save_card(self):
        return [self.card_text.text(), self.image_path, self.card_answ.text()]

    def accept(self):
        self.result = True
        self.destroy()

    def exec(self):
        self.wait_window(self)
        return self.result


class EditStackWindow(tk.Toplevel):
    def __init__(self, parent, name='', data=None):
        super().__init__(parent)
        self.name = name
        self.data = data.copy() if data is not None else pd.DataFrame()
        if not self.data.empty:
            self.df = (
                self.data[self.data['source_file'] == name]
                .copy()
                .reset_index(drop=True)
            )
        else:
            self.df = self.data.copy()

        self.result = False
        self.title('Новый набор')
        self.geometry('450x500')
        self.transient(parent)
        self.grab_set()
        self.n = 0

        self.stack_name = PlaceholderEntry(self, placeholder='Название набора')
        if self.name:
            clean_name = (
                self.name[:-4] if self.name.endswith('.csv') else self.name
            )
            self.stack_name.setText(clean_name)
        self.stack_name.pack(fill='x', padx=10, pady=(10, 4))

        self.button_add = tk.Button(self, text='+', command=self.add_new_card)
        self.button_add.pack(fill='x', padx=10, pady=4)

        self.cards = tk.Frame(self)
        self.cards.pack(fill='both', expand=True, padx=10, pady=4)

        if not (self.df.empty):
            self.setup_data()

        self.save_but = tk.Button(
            self, text='Сохранить', command=self.save_stack
        )
        self.save_but.pack(fill='x', padx=10, pady=(4, 10))

    def setup_data(self):
        for widget in self.cards.winfo_children():
            widget.destroy()

        self.df = self.df.reset_index(drop=True)
        self.n = len(self.df)
        for index, _ in self.df.iterrows():
            num = index + 1
            self.temp = tk.Button(
                self.cards,
                text=str(num),
                command=lambda n=num: self.open_card(n),
            )
            self.temp.pack(fill='x', pady=2)

    def add_new_card(self):
        self.n += 1
        card = {
            'num': self.n,
            'card_text': '',
            'image': '',
            'true_answ': '',
        }
        self.df = pd.concat([self.df, pd.DataFrame([card])], ignore_index=True)
        self.open_card(self.n)

    def open_card(self, num):
        self.opened_card = EditCardWindow(
            self, self.stack_name.text(), num, self.df
        )
        if self.opened_card.exec():
            self.df.loc[
                num - 1, ['card_text', 'image', 'true_answ', 'source_file']
            ] = list(self.opened_card.save_card()) + [self.stack_name.text()]
        self.setup_data()

    def save_stack(self):
        current_name = self.stack_name.text().strip()

        if not current_name:
            messagebox.showwarning(
                'Ошибка', 'Вы не назвали стопку карточек!', parent=self
            )
            return

        if self.df.empty:
            messagebox.showwarning(
                'Ошибка', 'Вы не добавили ни одной карточки!', parent=self
            )
            return

        self.df['source_file'] = current_name
        if not self.data.empty:
            self.data = self.data[self.data['source_file'] != self.name]
        self.data = pd.concat([self.data, self.df], ignore_index=True)
        self.accept()

    def accept(self):
        self.result = True
        self.destroy()

    def exec(self):
        self.wait_window(self)
        return self.result


class ChangeWindow(tk.Toplevel):
    def __init__(self, parent, data, card_saved=None):
        super().__init__(parent)
        self.data = data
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
            self, text='Сохранить', command=self.save_files_changes
        )
        self.save_but.pack(fill='x', padx=10, pady=(4, 10))

    def setup_data(self):
        for widget in self.stacks.winfo_children():
            widget.destroy()

        if not self.data.empty:
            source_files = self.data['source_file'].dropna().unique()
            for stack in source_files:
                display_name = stack[:-4] if stack.endswith('.csv') else stack
                temp = tk.Button(
                    self.stacks,
                    text=display_name,
                    command=lambda s=stack: self.open_edit_stack(s),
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

    def open_edit_stack(self, stack):
        self.opened_stack = EditStackWindow(self, stack, self.data)
        if self.opened_stack.exec():
            self.data = self.opened_stack.data
            self.setup_data()

    def save_files_changes(self):
        if not (self.data.empty):
            source_files = np.unique(self.data['source_file'])
            for filename in source_files:
                file_df = self.data[self.data['source_file'] == filename].copy()
                file_df = file_df.drop(columns=['source_file'])
                save_name = (
                    filename if filename.endswith('.csv') else f'{filename}.csv'
                )
                file_df.to_csv(CSV_FOLDER / save_name, index=False)
        if self.card_saved:
            self.card_saved()
        self.destroy()


class CardWindow(tk.Frame):
    def __init__(self, parent, card):
        super().__init__(parent)
        self.num = card.num
        self.file_path = card.image
        self.text = str(card.card_text) if pd.notna(card.card_text) else ''
        self.answ = card.true_answ
        self.res = None
        self.out_answ = None

        self.img_label = ScalableImageLabel(self)
        image = str(self.file_path).strip() if pd.notna(self.file_path) else ''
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

    def check(self, user, answ):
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
    def __init__(self, parent, stack, df):
        super().__init__(parent)
        self.df = df
        self.name = stack
        self.geometry('500x600')
        self.title(self.name)

        self.head = tk.Label(self, text='Карточки:', anchor='center')
        self.head.pack(fill='x', padx=10, pady=(10, 4))

        cards = ttk.Notebook(self)
        cards.pack(fill='both', expand=True, padx=10, pady=(4, 10))

        for card in df.itertuples():
            self.temp = CardWindow(cards, card)
            cards.add(self.temp, text=f'Карточка №{card.num}')


class MainWindow(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title('Cards')
        self.geometry('450x500')
        self.data = self.load_all_csv()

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

        if not (self.data.empty):
            source_files = np.unique(self.data['source_file'])
            for stack in source_files:
                display_name = (
                    stack[:-4] if str(stack).endswith('.csv') else stack
                )
                temp = tk.Button(
                    self.stacks,
                    text=display_name,
                    command=lambda s=stack: self.open_stack(
                        s, self.data[self.data['source_file'] == s].copy()
                    ),
                )
                temp.pack(fill='x', pady=2)
        else:
            empty_label = tk.Label(
                self.stacks, text='Нет готовых стопок', anchor='center'
            )
            empty_label.pack(fill='x', pady=10)

    def refresh_data(self):
        self.data = self.load_all_csv()
        self.setup_data()

    def open_stack(self, stack, open_df):
        self.opened_stack = StackWindow(self, stack, open_df)

    def open_edit_w(self, edit_df):
        self.edit_open = ChangeWindow(
            self, edit_df, card_saved=self.refresh_data
        )

    def load_all_csv(self):
        dfs = []
        for file in CSV_FOLDER.glob('*.csv'):
            df = pd.read_csv(file).assign(source_file=file.name)
            dfs.append(df)
        return pd.concat(dfs, ignore_index=True) if dfs else pd.DataFrame()


window = MainWindow()
window.mainloop()
