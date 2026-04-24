import psycopg2
import csv

class SQLTable:
    def __init__(self, db_config, table_name):
        self.db_config = db_config
        self.table_name = table_name
        self.connection = psycopg2.connect(**db_config)
        self.cursor = self.connection.cursor()

    def _build_where_clause(self, filters, table_name=None):
        if not filters:
            return "", []
        prefix = f"{table_name}." if table_name else ""
        conditions = []
        values = []
        for key, value in filters.items():
            if isinstance(value, str) and '%' in value:
                conditions.append(f"{prefix}{key} LIKE %s")
            else:
                conditions.append(f"{prefix}{key} = %s")
            values.append(value)
        where_str = " WHERE " + " AND ".join(conditions)
        return where_str, values

    def create_table(self, columns):
        cols = ', '.join(f"{name} {dtype}" for name, dtype in columns.items())
        query = f"CREATE TABLE IF NOT EXISTS {self.table_name} ({cols})"
        self.cursor.execute(query)
        self.connection.commit()

    def insert(self, data):
        columns = ', '.join(data.keys())
        placeholders = ', '.join(['%s'] * len(data))
        query = f"INSERT INTO {self.table_name} ({columns}) VALUES ({placeholders}) RETURNING *"
        self.cursor.execute(query, tuple(data.values()))
        self.connection.commit()
        return self.cursor.fetchone()

    def select_all(self, filters=None):
        where_clause, values = self._build_where_clause(filters)
        query = f"SELECT * FROM {self.table_name}{where_clause}"
        self.cursor.execute(query, values)
        return self.cursor.fetchall()

    def update(self, data, filters):
        set_clause = ", ".join([f"{k} = %s" for k in data.keys()])
        where_clause, where_values = self._build_where_clause(filters)
        if not filters: return 0
        query = f"UPDATE {self.table_name} SET {set_clause}{where_clause}"
        self.cursor.execute(query, list(data.values()) + where_values)
        self.connection.commit()
        return self.cursor.rowcount

    def delete(self, filters):
        where_clause, values = self._build_where_clause(filters)
        if not filters: return 0
        query = f"DELETE FROM {self.table_name}{where_clause}"
        self.cursor.execute(query, values)
        self.connection.commit()
        return self.cursor.rowcount

    # 1. Сортировка столбца
    def select_column_sorted(self, column_name, ascending=True):
        order = "ASC" if ascending else "DESC"
        query = f"SELECT {column_name} FROM {self.table_name} ORDER BY {column_name} {order}"
        self.cursor.execute(query)
        return self.cursor.fetchall()

    # 2. Вывод диапазона строк по айди
    def select_id_range(self, id_col, start, end):
        query = f"SELECT * FROM {self.table_name} WHERE {id_col} BETWEEN %s AND %s"
        self.cursor.execute(query, (start, end))
        return self.cursor.fetchall()

    # 3. Удаление диапазона строк по айди
    def delete_id_range(self, id_col, start, end):
        query = f"DELETE FROM {self.table_name} WHERE {id_col} BETWEEN %s AND %s"
        self.cursor.execute(query, (start, end))
        self.connection.commit()
        return self.cursor.rowcount

    # 4. Вывод структуры таблицы
    def get_structure(self):
        query = """
            SELECT column_name, data_type 
            FROM information_schema.columns 
            WHERE table_name = %s
        """
        self.cursor.execute(query, (self.table_name,))
        return self.cursor.fetchall()

    # 5. Вывод строки содержащей конкретное значение
    def select_by_value(self, column, value):
        query = f"SELECT * FROM {self.table_name} WHERE {column} = %s"
        self.cursor.execute(query, (value,))
        return self.cursor.fetchall()

    # 6. Удаление таблицы
    def drop_table(self):
        self.cursor.execute(f"DROP TABLE IF EXISTS {self.table_name} CASCADE")
        self.connection.commit()

    # 7. Добавление и удаление нового столбца
    def add_column(self, name, dtype):
        self.cursor.execute(f"ALTER TABLE {self.table_name} ADD COLUMN {name} {dtype}")
        self.connection.commit()

    def drop_column(self, name):
        self.cursor.execute(f"ALTER TABLE {self.table_name} DROP COLUMN {name}")
        self.connection.commit()

    # 8. Экспорт и импорт в csv
    def export_csv(self, path):
        self.cursor.execute(f"SELECT * FROM {self.table_name}")
        rows = self.cursor.fetchall()
        cols = [d[0] for d in self.cursor.description]
        with open(path, 'w', newline='', encoding='utf-8') as f:
            writer = csv.writer(f)
            writer.writerow(cols)
            writer.writerows(rows)

    def import_csv(self, path):
        with open(path, 'r', encoding='utf-8') as f:
            reader = csv.DictReader(f)
            for row in reader:
                self.insert(row)

    def close(self):
        if self.cursor: self.cursor.close()
        if self.connection: self.connection.close()

if __name__ == "__main__":
    db_config = {
        'host': 'localhost',
        'port': 5432,
        'user': 'admin',
        'password': 'password',
        'database': 'postgres'
    }

    clients = None
    memberships = None
    temp_table = None

    try:
        temp_table = SQLTable(db_config, 'temp_test_table')
        clients = SQLTable(db_config, 'clients')
        memberships = SQLTable(db_config, 'client_memberships')
        print("\nСортировка (Метод 1)")
        sorted_res = clients.select_column_sorted('last_name', ascending=True)
        print(f"Первые 3 фамилии по алфавиту: {sorted_res[:3]}")

        print("\nДиапазон ID (Метод 2)")
        id_range = clients.select_id_range('id_client', 1, 5)
        for row in id_range:
            print(row)

        print("\nУдаление диапазона строк (Метод 3)")
        start_id = 5
        end_id = 8
        m_before = memberships.select_id_range('id_client', start_id, end_id)
        print(f"В диапазоне ID {start_id}-{end_id} найдено абонементов: {len(m_before)}")
        deleted_count = clients.delete_id_range('id_client', start_id, end_id)
        print(f"Удалено клиентов в диапазоне: {deleted_count}")
        m_after = memberships.select_id_range('id_client', start_id, end_id)
        print(f"Абонементов в этом диапазоне после удаления: {len(m_after)} (Ожидается 0)")

        print("\nАнализ структуры (Метод 4)")
        print(f"Колонки таблицы clients: {clients.get_structure()}")

        print("\n Поиск (Метод 5)")
        found = clients.select_by_value('email', 'elena.kuznetsova@mail.ru')
        print(f"Результат поиска по email: {found}")

        print("Удаление таблицы (Метод 6)")
        temp_table.create_table({'id': 'SERIAL PRIMARY KEY', 'test_name': 'VARCHAR(50)'})
        print("Тестовая таблица создана.")
        temp_table.drop_table()
        print("Тестовая таблица удалена успешно.")

        print("\nДобавление/удаление столбца (Метод 7)")
        clients.add_column('temp_status', 'VARCHAR(20)')
        print("Столбец добавлен.")
        clients.drop_column('temp_status')
        print("Столбец удален.")

        print("\nЭкспорт в CSV (Метод 8)")
        clients.export_csv('fitness_backup.csv')
        print("Файл fitness_backup.csv создан.")

    finally:
        if temp_table: temp_table.close()
        if clients: clients.close()
        if memberships: memberships.close()
        print("\nВсе соединения с базой данных закрыты.")