import sys
from pathlib import Path
import pandas as pd
import numpy as np
from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import QPixmap
from PyQt6.QtWidgets import (
    QApplication,
    QLabel,
    QMainWindow,
    QPushButton,
    QVBoxLayout,
    QWidget,
    QLineEdit,
    QFileDialog,
    QTabWidget,
    QDialog,
    QMessageBox,
    QSizePolicy,
)

BASE_DIR = Path(__file__).resolve().parent

CSV_FOLDER = BASE_DIR / 'data' / 'cvs_files'
IMAGES_FOLDER = BASE_DIR / 'data' / 'images'

CSV_FOLDER.mkdir(parents=True, exist_ok=True)
IMAGES_FOLDER.mkdir(parents=True, exist_ok=True)


class ScalableImageLabel(QLabel):
    def __init__(self, parent=None):
        super().__init__(parent)
        self._pixmap = None
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setSizePolicy(
            QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding
        )
        self.setMinimumSize(100, 100)

    def setPixmap(self, pixmap):
        self._pixmap = pixmap
        self._update_scaled_pixmap()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._update_scaled_pixmap()

    def _update_scaled_pixmap(self):
        if self._pixmap and not self._pixmap.isNull():
            scaled = self._pixmap.scaled(
                self.size(),
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
            super().setPixmap(scaled)


class EditCardWindow(QDialog):
    def __init__(self, name, num, df):
        super().__init__()
        self.name = name
        self.number = num
        self.df = df
        self.index = num - 1
        self.image_path = ''
        self.setWindowTitle(f'Карточка №{self.number}')
        self.resize(450, 500)
        layout = QVBoxLayout()

        self.stack_title = QLabel(self.name)
        self.stack_title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self.stack_title)

        self.card_text = QLineEdit()
        self.card_text.setPlaceholderText('Текст карточки')
        self.card_text.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self.card_text)

        self.add_image = QPushButton('Выбрать картинку')
        self.add_image.clicked.connect(self.open_img)
        layout.addWidget(self.add_image)

        self.img_label = ScalableImageLabel()
        layout.addWidget(self.img_label)

        self.card_answ = QLineEdit()
        self.card_answ.setPlaceholderText('Ответ')
        self.card_answ.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self.card_answ)

        if (
            pd.notna(self.df.at[self.index, 'card_text'])
            and str(self.df.at[self.index, 'card_text']) != ''
            or pd.notna(self.df.at[self.index, 'true_answ'])
            and str(self.df.at[self.index, 'true_answ']) != ''
            or pd.notna(self.df.at[self.index, 'image'])
            and str(self.df.at[self.index, 'image']) != ''
        ):
            self.setup_data()

        self.save_but = QPushButton('Сохранить')
        self.save_but.clicked.connect(self.check_and_save)
        layout.addWidget(self.save_but)

        self.setLayout(layout)

    def setup_data(self):
        text_val = self.df.at[self.index, 'card_text']
        answ_val = self.df.at[self.index, 'true_answ']
        self.card_text.setText(str(text_val) if pd.notna(text_val) else '')
        self.card_answ.setText(str(answ_val) if pd.notna(answ_val) else '')

        saved_img = str(self.df.at[self.index, 'image'])
        if pd.notna(self.df.at[self.index, 'image']) and saved_img != '':
            self.image_path = saved_img
            self.img_label.setPixmap(QPixmap(saved_img))
        else:
            self.img_label.setText('Изображение еще не выбрано')

    def open_img(self):
        file_path, _ = QFileDialog.getOpenFileName(
            self,
            'Выбрать изображение',
            '',
            'Изображения (*.png *.jpg *.jpeg *.bmp *.gif)',
        )
        if file_path:
            pixmap = QPixmap(file_path)
            self.image_path = file_path
            self.img_label.setPixmap(pixmap)

    def check_and_save(self):
        text = self.card_text.text().strip()
        answer = self.card_answ.text().strip()
        image = self.image_path.strip()
        if (not text and not image) or not answer:
            QMessageBox.warning(
                self,
                'Ошибка заполнения полей',
                'Вы должны указать либо картинку, либо текст для карточки и обязательно напишите ответ!',
            )
            return
        self.accept()

    def save_card(self):
        return [self.card_text.text(), self.image_path, self.card_answ.text()]


class EditStackWindow(QDialog):
    card_saved = pyqtSignal()

    def __init__(self, name='', data=None):
        super().__init__()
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
        self.setWindowTitle('Новый набор')
        self.resize(450, 500)
        self.layout = QVBoxLayout()
        self.n = 0

        self.stack_name = QLineEdit()
        self.stack_name.setPlaceholderText('Название набора')
        self.stack_name.setAlignment(Qt.AlignmentFlag.AlignCenter)
        if self.name:
            clean_name = (
                self.name[:-4] if self.name.endswith('.csv') else self.name
            )
            self.stack_name.setText(clean_name)
        self.layout.addWidget(self.stack_name)

        self.button_add = QPushButton('+')
        self.button_add.clicked.connect(self.add_new_card)
        self.layout.addWidget(self.button_add)

        self.cards = QVBoxLayout()

        if not (self.df.empty):
            self.setup_data()

        self.layout.addLayout(self.cards)

        self.save_but = QPushButton('Сохранить')
        self.save_but.clicked.connect(self.save_stack)
        self.layout.addWidget(self.save_but)

        self.setLayout(self.layout)

    def setup_data(self):
        while self.cards.count():
            item = self.cards.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.setParent(None)
                widget.deleteLater()
        self.df = self.df.reset_index(drop=True)
        self.n = len(self.df)
        for index, _ in self.df.iterrows():
            num = index + 1
            self.temp = QPushButton(str(num))
            self.temp.clicked.connect(lambda checked, n=num: self.open_card(n))
            self.cards.addWidget(self.temp)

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
        self.opened_card = EditCardWindow(self.stack_name.text(), num, self.df)
        if self.opened_card.exec():
            self.df.loc[
                num - 1, ['card_text', 'image', 'true_answ', 'source_file']
            ] = list(self.opened_card.save_card()) + [self.stack_name.text()]
        self.setup_data()

    def save_stack(self):
        current_name = self.stack_name.text().strip()

        if not current_name:
            QMessageBox.warning(self, 'Ошибка', 'Вы не назвали стопку карточек!')
            return

        if self.df.empty:
            QMessageBox.warning(
                self, 'Ошибка', 'Вы не добавили ни одной карточки!'
            )
            return

        self.df['source_file'] = current_name
        if not self.data.empty:
            self.data = self.data[self.data['source_file'] != self.name]
        self.data = pd.concat([self.data, self.df], ignore_index=True)
        self.accept()


class ChangeWindow(QWidget):
    card_saved = pyqtSignal()

    def __init__(self, data):
        super().__init__()
        self.data = data
        self.setWindowTitle('Cards')
        self.resize(450, 500)
        layout = QVBoxLayout()

        self.new_stack_but = QPushButton('+')
        self.new_stack_but.clicked.connect(self.new_stack)
        layout.addWidget(self.new_stack_but)

        objects_title = QLabel('Наборы карточек:')
        objects_title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(objects_title)

        self.stacks = QVBoxLayout()

        self.setup_data()

        layout.addLayout(self.stacks)

        self.save_but = QPushButton('Сохранить')
        self.save_but.clicked.connect(self.save_files_changes)
        layout.addWidget(self.save_but)

        self.setLayout(layout)

    def setup_data(self):
        while self.stacks.count():
            item = self.stacks.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.setParent(None)
                widget.deleteLater()
        if not self.data.empty:
            source_files = self.data['source_file'].dropna().unique()
            for stack in source_files:
                display_name = stack[:-4] if stack.endswith('.csv') else stack
                temp = QPushButton(display_name)
                temp.clicked.connect(
                    lambda checked, s=stack: self.open_edit_stack(s)
                )
                self.stacks.addWidget(temp)
        else:
            empty_label = QLabel('Нет готовых стопок')
            empty_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            self.stacks.addWidget(empty_label)

    def new_stack(self):
        self.opened_stack = EditStackWindow(data=self.data)
        if self.opened_stack.exec():
            self.data = self.opened_stack.data
            self.setup_data()

    def open_edit_stack(self, stack):
        self.opened_stack = EditStackWindow(stack, self.data)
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
        self.card_saved.emit()
        self.close()


class CardWindow(QWidget):
    def __init__(self, card):
        super().__init__()
        self.num = card.num
        self.file_path = card.image
        self.text = str(card.card_text) if pd.notna(card.card_text) else ''
        self.answ = card.true_answ
        self.res = None
        self.out_answ = None

        layout = QVBoxLayout()

        self.img_label = ScalableImageLabel()
        image = str(self.file_path).strip() if pd.notna(self.file_path) else ''
        if image != '':
            self.img_label.setPixmap(QPixmap(image))
        else:
            self.img_label.hide()
        layout.addWidget(self.img_label)

        self.card_text = QLabel(self.text)
        self.card_text.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.card_text.setWordWrap(True)
        layout.addWidget(self.card_text)

        self.asnw_box = QLineEdit()
        self.asnw_box.setPlaceholderText('Ваш ответ')
        self.asnw_box.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self.asnw_box)

        self.check_but = QPushButton('Проверить')
        self.check_but.clicked.connect(
            lambda: self.check(self.asnw_box, self.answ)
        )
        layout.addWidget(self.check_but)

        self.to_know_answ_but = QPushButton('Узнать ответ')
        self.to_know_answ_but.clicked.connect(self.to_know)
        layout.addWidget(self.to_know_answ_but)

        self.setLayout(layout)

    def check(self, user, answ):
        user_text = user.text().strip().lower()
        correct_text = str(answ).strip().lower()
        if self.res is None:
            self.res = QLabel()
            self.res.setAlignment(Qt.AlignmentFlag.AlignCenter)
            self.layout().addWidget(self.res)
        if user_text == correct_text:
            self.res.setText('Верный ответ!')
        else:
            self.res.setText('Вы ошиблись!')

    def to_know(self):
        if self.out_answ is None:
            self.out_answ = QLabel()
            self.out_answ.setAlignment(Qt.AlignmentFlag.AlignCenter)
            self.layout().addWidget(self.out_answ)
        self.out_answ.setText(str(self.answ))


class StackWindow(QWidget):
    def __init__(self, stack, df):
        super().__init__()
        self.df = df
        self.name = stack
        self.resize(500, 600)
        layout = QVBoxLayout()

        self.setWindowTitle(self.name)

        self.head = QLabel('Карточки:')
        self.head.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self.head)

        cards = QTabWidget()

        for card in df.itertuples():
            self.temp = CardWindow(card)
            cards.addTab(self.temp, f'Карточка №{card.num}')

        layout.addWidget(cards)

        self.setLayout(layout)


class MainWindow(QMainWindow):
    card_saved = pyqtSignal()

    def __init__(self):
        super().__init__()
        self.setWindowTitle('Cards')
        self.resize(450, 500)
        self.data = self.load_all_csv()

        layout = QVBoxLayout()

        change_w_but = QPushButton('Изменить')
        change_w_but.clicked.connect(lambda: self.open_edit_w(self.data))
        layout.addWidget(change_w_but)

        self.stacks = QVBoxLayout()
        self.setup_data()
        layout.addLayout(self.stacks)

        widget = QWidget()
        widget.setLayout(layout)
        self.setCentralWidget(widget)

    def setup_data(self):
        while self.stacks.count():
            item = self.stacks.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.setParent(None)
                widget.deleteLater()

        if not (self.data.empty):
            source_files = np.unique(self.data['source_file'])
            for stack in source_files:
                display_name = (
                    stack[:-4] if str(stack).endswith('.csv') else stack
                )
                temp = QPushButton(display_name)
                temp.clicked.connect(
                    lambda checked, s=stack: self.open_stack(
                        s, self.data[self.data['source_file'] == s].copy()
                    )
                )
                self.stacks.addWidget(temp)
        else:
            empty_label = QLabel('Нет готовых стопок')
            empty_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            self.stacks.addWidget(empty_label)

    def refresh_data(self):
        self.data = self.load_all_csv()
        self.setup_data()

    def open_stack(self, stack, open_df):
        self.opened_stack = StackWindow(stack, open_df)
        self.opened_stack.show()

    def open_edit_w(self, edit_df):
        self.edit_open = ChangeWindow(edit_df)
        self.edit_open.card_saved.connect(self.refresh_data)
        self.edit_open.show()

    def load_all_csv(self):
        dfs = []
        for file in CSV_FOLDER.glob('*.csv'):
            df = pd.read_csv(file).assign(source_file=file.name)
            dfs.append(df)
        return pd.concat(dfs, ignore_index=True) if dfs else pd.DataFrame()


app = QApplication(sys.argv)
window = MainWindow()
window.show()

app.exec()
