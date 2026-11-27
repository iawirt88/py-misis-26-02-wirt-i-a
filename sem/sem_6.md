'''
к одной из ГУИ привязать две БД + СУБД

БД - база данных, структурированная упорядоченная система хранения таблиц
СУБД - система управления БД (множество разных таблиц, связанных какими-то
отношениями между собой) SQLite, PostgreSQL

виды СУБД:
- локальные (SQLite)
- промышленные (выбираются в зависимости от задач; )

структуры хранения данных: словари, списки. проблема: при росте проекта, процесс
занимает очень много времени)

SQL (Structured Query Language)

С какими СУБД вы работали?
два аспекта:
- понимание цели создания определенного языка SQL
- опыт использования при конкретных задачах

навыки:
1. подключение к БД
2. обращение к БД
3. написание оптимальных запросов
4.

SELECT FROM WHERE

Как связывать таблицы?
PK - primary key; уникальные атрибуты
FK - foreign key; внешний/вторичный ключ (не уникален, связь таблиц между собой)

    PK      customer          FK
    id    |     ФИО        |    ЗП
    1       Иванов И.И.         30
    2       Петров В.В.        40
    3
связь id и customer.id
    PK        orders  FK
    id    |     customer.id   |     product      |      price


1. connect()
2. cursor()
3. execute()
4. close()

ожидаем отсутствие пустых значений

SELECT * FROM customers WHERE id = 2;

CREATE TABLE customers(
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    email TEXT UNIQUE NOT NULL
    );


CREATE TABLE orders(
    id INTEGER PRIMARY KEY,
    customer_id INTEGER NOT NULL,
    product TEXT NOT NULL,
    quan INTEGER NOT NULL CHECK(quan > 0),
    FOREIGN KEY(customer_id) REFERENCES customers(id)
    );


HOMEWORK
добавить в ГУИ таблицы и СУБД
'''