import sys
import sqlite3
from pathlib import Path
from contextlib import closing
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
                # Удаляем наборы, которых больше нет в списке
                existing_names = set(stacks_data.keys())
                if existing_names:
                    placeholders = ','.join('?' for _ in existing_names)
                    conn.execute(
                        f'DELETE FROM stacks WHERE name NOT IN ({placeholders})',
                        tuple(existing_names),
                    )
                else:
                    conn.execute('DELETE FROM stacks')

                # Обновляем или создаем наборы и перезаписываем их карточки
                for stack_name, cards in stacks_data.items():
                    conn.execute(
                        'INSERT OR IGNORE INTO stacks (name) VALUES (?)',
                        (stack_name,),
                    )
                    stack_row = conn.execute(
                        'SELECT id FROM stacks WHERE name = ?', (stack_name,)
                    ).fetchone()
                    stack_id = stack_row['id']

                    # Очищаем старые карточки набора и записываем актуальный порядок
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
    def __init__(self, name: str, num: int, cards_list: list[dict]):
        super().__init__()
        self.name = name
        self.number = num
        self.cards_list = cards_list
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

        current_card = self.cards_list[self.index]
        if (
            current_card.get('card_text')
            or current_card.get('true_answ')
            or current_card.get('image')
        ):
            self.setup_data()

        self.save_but = QPushButton('Сохранить')
        self.save_but.clicked.connect(self.check_and_save)
        layout.addWidget(self.save_but)

        self.setLayout(layout)

    def setup_data(self):
        current_card = self.cards_list[self.index]
        text_val = current_card.get('card_text', '')
        answ_val = current_card.get('true_answ', '')
        self.card_text.setText(str(text_val) if text_val else '')
        self.card_answ.setText(str(answ_val) if answ_val else '')

        saved_img = str(current_card.get('image', '')).strip()
        if saved_img:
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

    def save_card(self) -> dict:
        return {
            'num': self.number,
            'card_text': self.card_text.text(),
            'image': self.image_path,
            'true_answ': self.card_answ.text(),
        }


class EditStackWindow(QDialog):
    card_saved = pyqtSignal()

    def __init__(self, name: str = '', data: dict[str, list[dict]] | None = None):
        super().__init__()
        self.name = name
        # Глубокая копия словаря наборов, чтобы отмена не портила исходные данные
        self.data = {
            k: [card.copy() for card in v] for k, v in (data or {}).items()
        }
        self.cards_list = (
            [card.copy() for card in self.data[name]]
            if name and name in self.data
            else []
        )

        self.setWindowTitle('Новый набор' if not name else f'Редактирование: {name}')
        self.resize(450, 500)
        self.layout = QVBoxLayout()
        self.n = 0

        self.stack_name = QLineEdit()
        self.stack_name.setPlaceholderText('Название набора')
        self.stack_name.setAlignment(Qt.AlignmentFlag.AlignCenter)
        if self.name:
            self.stack_name.setText(self.name)
        self.layout.addWidget(self.stack_name)

        self.button_add = QPushButton('+')
        self.button_add.clicked.connect(self.add_new_card)
        self.layout.addWidget(self.button_add)

        self.cards = QVBoxLayout()
        if self.cards_list:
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

        self.n = len(self.cards_list)
        for index, card in enumerate(self.cards_list):
            num = index + 1
            card['num'] = num
            temp = QPushButton(str(num))
            temp.clicked.connect(lambda checked, n=num: self.open_card(n))
            self.cards.addWidget(temp)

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
            self.stack_name.text(), num, self.cards_list
        )
        if self.opened_card.exec():
            self.cards_list[num - 1] = self.opened_card.save_card()
        elif is_new:
            # Если пользователь закрыл окно новой пустой карточки без сохранения — удаляем заготовку
            self.cards_list.pop()
        self.setup_data()

    def save_stack(self):
        current_name = self.stack_name.text().strip()

        if not current_name:
            QMessageBox.warning(self, 'Ошибка', 'Вы не назвали стопку карточек!')
            return

        if not self.cards_list:
            QMessageBox.warning(
                self, 'Ошибка', 'Вы не добавили ни одной карточки!'
            )
            return

        # Если набор был переименован — удаляем старый ключ
        if self.name and self.name != current_name and self.name in self.data:
            del self.data[self.name]

        self.data[current_name] = self.cards_list
        self.accept()


class ChangeWindow(QWidget):
    card_saved = pyqtSignal()

    def __init__(self, db: DatabaseManager, data: dict[str, list[dict]]):
        super().__init__()
        self.db = db
        self.data = {
            k: [card.copy() for card in v] for k, v in data.items()
        }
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
        self.save_but.clicked.connect(self.save_db_changes)
        layout.addWidget(self.save_but)

        self.setLayout(layout)

    def setup_data(self):
        while self.stacks.count():
            item = self.stacks.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.setParent(None)
                widget.deleteLater()

        if self.data:
            for stack_name in self.data.keys():
                temp = QPushButton(stack_name)
                temp.clicked.connect(
                    lambda checked, s=stack_name: self.open_edit_stack(s)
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

    def open_edit_stack(self, stack_name: str):
        self.opened_stack = EditStackWindow(stack_name, self.data)
        if self.opened_stack.exec():
            self.data = self.opened_stack.data
            self.setup_data()

    def save_db_changes(self):
        try:
            self.db.sync_all_stacks(self.data)
            self.card_saved.emit()
            self.close()
        except sqlite3.Error as e:
            QMessageBox.critical(
                self, 'Ошибка базы данных', f'Не удалось сохранить изменения:\n{e}'
            )


class CardWindow(QWidget):
    def __init__(self, card: dict):
        super().__init__()
        self.num = card['num']
        self.file_path = card.get('image', '')
        self.text = str(card.get('card_text', ''))
        self.answ = card.get('true_answ', '')
        self.res = None
        self.out_answ = None

        layout = QVBoxLayout()

        self.img_label = ScalableImageLabel()
        image = str(self.file_path).strip() if self.file_path else ''
        if image:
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

    def check(self, user: QLineEdit, answ: str):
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
    def __init__(self, stack_name: str, cards_list: list[dict]):
        super().__init__()
        self.cards_list = cards_list
        self.name = stack_name
        self.resize(500, 600)
        layout = QVBoxLayout()

        self.setWindowTitle(self.name)

        self.head = QLabel('Карточки:')
        self.head.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self.head)

        cards_tabs = QTabWidget()
        for card in self.cards_list:
            temp = CardWindow(card)
            cards_tabs.addTab(temp, f"Карточка №{card['num']}")

        layout.addWidget(cards_tabs)
        self.setLayout(layout)


class MainWindow(QMainWindow):
    card_saved = pyqtSignal()

    def __init__(self):
        super().__init__()
        self.setWindowTitle('Cards')
        self.resize(450, 500)
        self.db = DatabaseManager(DB_PATH)
        self.data = self.db.load_all_stacks()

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

        if self.data:
            for stack_name, cards_list in self.data.items():
                temp = QPushButton(stack_name)
                temp.clicked.connect(
                    lambda checked, s=stack_name, c=cards_list: self.open_stack(
                        s, c
                    )
                )
                self.stacks.addWidget(temp)
        else:
            empty_label = QLabel('Нет готовых стопок')
            empty_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            self.stacks.addWidget(empty_label)

    def refresh_data(self):
        self.data = self.db.load_all_stacks()
        self.setup_data()

    def open_stack(self, stack_name: str, cards_list: list[dict]):
        self.opened_stack = StackWindow(stack_name, cards_list)
        self.opened_stack.show()

    def open_edit_w(self, edit_data: dict[str, list[dict]]):
        self.edit_open = ChangeWindow(self.db, edit_data)
        self.edit_open.card_saved.connect(self.refresh_data)
        self.edit_open.show()


if __name__ == '__main__':
    app = QApplication(sys.argv)
    window = MainWindow()
    window.show()
    sys.exit(app.exec())