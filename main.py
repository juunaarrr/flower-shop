import sys, os, traceback
from datetime import date, datetime, time
from decimal import Decimal, InvalidOperation
from PyQt6.QtCore import Qt, QDate, QDateTime
from PyQt6.QtGui import QFont, QPalette, QColor
from PyQt6.QtWidgets import *
from .db import Database
from .security import verify_password, hash_password

NAV = ['Авторизация','Справочники','Учет товаров','Поступления','Продажи','Заказы','Списания','Отчеты']
BLUE = '#123F82'
STYLE = f'''
QWidget {{ font-family: Arial; font-size: 10pt; color:#18324f; }}
QMainWindow,QDialog {{ background:#f4f7fc; }}
QFrame#sidebar {{ background:{BLUE}; border-radius:12px; }}
QLabel#brand {{ color:white; font-weight:800; font-size:13pt; padding:12px 8px; }}
QPushButton {{ background:#e8f0fc; border:1px solid #cbdcf3; border-radius:7px; padding:8px 13px; color:#17477f; }}
QPushButton:hover {{ background:#d7e7fb; }}
QPushButton:pressed {{ background:#b9d4f7; }}
QPushButton#primary,QPushButton#navActive {{ background:{BLUE}; color:white; border:0; font-weight:600; }}
QPushButton#nav {{ background:transparent; color:white; text-align:left; border:0; padding:9px 10px; }}
QPushButton#nav:disabled {{ color:#8fa9cf; }}
QPushButton#nav:hover,QPushButton#navActive {{ background:#2670c8; }}
QLineEdit,QComboBox,QDateEdit,QTimeEdit,QSpinBox,QDoubleSpinBox,QTextEdit {{ background:white; border:1px solid #cbd8e8; border-radius:6px; padding:7px; min-height:20px; }}
QTableWidget {{ background:white; alternate-background-color:#f4f8fd; color:#18324f; border:1px solid #d5e0ee; border-radius:8px; gridline-color:#e4ebf4; selection-background-color:{BLUE}; selection-color:#ffffff; }}
QTableView::item {{ color:#18324f; }}
QTableView::item:selected {{ background:{BLUE}; color:#ffffff; }}
QTableView::item:selected:!active {{ background:{BLUE}; color:#ffffff; }}
QTableCornerButton::section {{ background:#e5effc; border:0; }}
QHeaderView::section {{ background:#e5effc; color:#17477f; padding:8px; border:0; font-weight:700; }}
QGroupBox {{ background:white; border:1px solid #d8e4f2; border-radius:9px; margin-top:12px; padding:12px; font-weight:700; }}
QGroupBox::title {{ subcontrol-origin:margin; left:12px; padding:0 5px; color:#17477f; }}
QLabel#pageTitle {{ font-size:17pt; font-weight:800; color:#173e70; }}
QLabel#muted {{ color:#71839a; }}
'''

# Ссылки на виджеты текущей страницы; сбрасываются при смене страницы
PAGE_REFS = ('stock_search','stock_store','stock_category','stock_table',
             'order_search','order_store','order_table','users_table','role_combo',
             'permission_checks','report_from','report_to','report_store','report_result')

class AppError(Exception): pass

class SortItem(QTableWidgetItem):
    """Ячейка таблицы с числовой сортировкой."""
    def __init__(self,text,key=None):
        super().__init__(text); self.key=key
    def __lt__(self,other):
        if isinstance(other,SortItem) and self.key is not None and other.key is not None:
            return self.key<other.key
        return super().__lt__(other)

class LoginDialog(QDialog):
    def __init__(self, db):
        super().__init__(); self.db=db; self.user=None
        self.setWindowTitle('Авторизация'); self.setMinimumWidth(390)
        lay=QVBoxLayout(self); title=QLabel('Вход в систему'); title.setObjectName('pageTitle'); lay.addWidget(title)
        form=QFormLayout(); self.login=QLineEdit('admin'); self.password=QLineEdit(); self.password.setEchoMode(QLineEdit.EchoMode.Password)
        form.addRow('Логин',self.login); form.addRow('Пароль',self.password); lay.addLayout(form)
        self.msg=QLabel(''); self.msg.setStyleSheet('color:#c0392b'); lay.addWidget(self.msg)
        b=QPushButton('Войти'); b.setObjectName('primary'); b.clicked.connect(lambda _=False: self.auth()); lay.addWidget(b)
        self.password.returnPressed.connect(self.auth)
        hint=QLabel('Первый вход: admin / admin123'); hint.setObjectName('muted'); lay.addWidget(hint)
    def auth(self):
        try:
            rows=self.db.query('''SELECT u.id,u.username,u.password_hash,u.is_active,u.employee_id,r.id role_id,r.name role_name,e.full_name
                FROM users u JOIN roles r ON r.id=u.role_id LEFT JOIN employees e ON e.id=u.employee_id WHERE u.username=%s''',(self.login.text().strip(),))
            if not rows or not rows[0]['is_active'] or not verify_password(self.password.text(),rows[0]['password_hash']):
                self.msg.setText('Неверный логин или пароль, либо учетная запись отключена'); return
            self.user=rows[0]; self.accept()
        except Exception as e: QMessageBox.critical(self,'Ошибка подключения',str(e))

class MainWindow(QMainWindow):
    def __init__(self, db, user):
        super().__init__(); self.db=db; self.user=user; self.login_again=False
        for attr in PAGE_REFS: setattr(self,attr,None)
        self.permissions={r['section'] for r in db.query('SELECT section FROM role_permissions WHERE role_id=%s',(user['role_id'],))}
        self.setWindowTitle('Информационная система сети цветочных магазинов'); self.resize(1440,900); self.setMinimumSize(1280,720)
        root=QWidget(); self.setCentralWidget(root); outer=QHBoxLayout(root); outer.setContentsMargins(12,12,12,12); outer.setSpacing(12)
        self.sidebar=QFrame(); self.sidebar.setObjectName('sidebar'); self.sidebar.setFixedWidth(190); sl=QVBoxLayout(self.sidebar); sl.setContentsMargins(10,12,10,12)
        brand=QLabel('FLOWER\nNETWORK'); brand.setObjectName('brand'); sl.addWidget(brand)
        self.nav_buttons={}
        for name in NAV:
            b=QPushButton(name); b.setObjectName('nav'); b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.clicked.connect(lambda _=False,n=name:self.show_page(n)); sl.addWidget(b); self.nav_buttons[name]=b
            if name not in ('Авторизация','Выход') and name not in self.permissions:
                b.setEnabled(False); b.setToolTip('Недостаточно прав доступа')
        sl.addStretch(); user_label=QLabel(f"Пользователь: {user['username']}\nРоль: {user['role_name']}"); user_label.setStyleSheet('color:white;padding:8px;'); sl.addWidget(user_label)
        out=QPushButton('Выход'); out.setObjectName('nav'); out.setCursor(Qt.CursorShape.PointingHandCursor); out.clicked.connect(self.logout); sl.addWidget(out)
        outer.addWidget(self.sidebar)
        self.content=QWidget(); self.content_layout=QVBoxLayout(self.content); self.content_layout.setContentsMargins(4,4,4,4); outer.addWidget(self.content,1)
        start='Учет товаров' if 'Учет товаров' in self.permissions else next((n for n in NAV[1:] if n in self.permissions),'Авторизация')
        self.show_page(start)

    def clear(self):
        self._clear_layout(self.content_layout)
        for attr in PAGE_REFS: setattr(self,attr,None)

    def _clear_layout(self,layout):
        # Удаляем все виджеты, включая вложенные layout, иначе старые элементы остаются на экране
        while layout.count():
            item=layout.takeAt(0)
            w=item.widget()
            if w is not None:
                w.hide(); w.deleteLater()
            elif item.layout() is not None:
                sub=item.layout(); self._clear_layout(sub); sub.deleteLater()

    def header(self,title,subtitle=''):
        row=QHBoxLayout(); t=QLabel(title.upper()); t.setObjectName('pageTitle'); row.addWidget(t); row.addStretch()
        if subtitle:
            sub=QLabel(subtitle); sub.setObjectName('muted'); row.addWidget(sub)
        self.content_layout.addLayout(row)

    def show_page(self,name):
        if name!='Авторизация' and name not in self.permissions:
            QMessageBox.warning(self,'Доступ запрещен','У вашей роли нет доступа к этому разделу.'); return
        self.clear()
        # Подсвечиваем только текущий раздел
        for n,b in self.nav_buttons.items():
            b.setObjectName('navActive' if n==name else 'nav')
            b.style().unpolish(b); b.style().polish(b)
        try:
            if name=='Авторизация': self.page_login_info()
            elif name=='Справочники': self.page_directories()
            elif name=='Учет товаров': self.page_stock()
            elif name in ('Поступления','Продажи','Списания'): self.page_document(name)
            elif name=='Заказы': self.page_orders()
            elif name=='Отчеты': self.page_reports()
        except Exception as e:
            traceback.print_exc(); QMessageBox.critical(self,'Ошибка',f'Не удалось открыть раздел «{name}».\n{e}')

    def page_login_info(self):
        self.header('Авторизация и пользователи')
        if self.user['role_name']!='Администратор':
            info=QLabel('Вы успешно авторизованы. Управление пользователями и правами доступно только администратору.')
            info.setWordWrap(True); self.content_layout.addWidget(info); self.content_layout.addStretch(); return
        box=QGroupBox('Управление пользователями'); lay=QVBoxLayout(box)
        self.users_table=QTableWidget(); self.fill_table(self.users_table,self.db.query('''SELECT u.id,u.username AS "Логин",COALESCE(e.full_name,'—') AS "Сотрудник",r.name AS "Роль",u.is_active AS "Статус" FROM users u JOIN roles r ON r.id=u.role_id LEFT JOIN employees e ON e.id=u.employee_id ORDER BY u.id''')); lay.addWidget(self.users_table)
        row=QHBoxLayout(); add=QPushButton('Добавить пользователя'); add.setObjectName('primary'); add.clicked.connect(self.add_user); row.addWidget(add); toggle=QPushButton('Изменить статус'); toggle.clicked.connect(self.toggle_user); row.addWidget(toggle); row.addStretch(); lay.addLayout(row); self.content_layout.addWidget(box,2)
        access=QGroupBox('Роли и доступ'); form=QFormLayout(access); self.role_combo=QComboBox()
        for r in self.db.query('SELECT id,name FROM roles ORDER BY id'): self.role_combo.addItem(r['name'],r['id'])
        form.addRow('Роль',self.role_combo); self.permission_checks={}
        checks=QHBoxLayout()
        for section in ['Справочники','Учет товаров','Поступления','Продажи','Заказы','Списания','Отчеты','Пользователи']:
            cb=QCheckBox(section); self.permission_checks[section]=cb; checks.addWidget(cb)
        form.addRow('Разрешенные разделы',checks); save=QPushButton('Сохранить доступ'); save.setObjectName('primary'); save.clicked.connect(self.save_permissions); form.addRow(save)
        self.role_combo.currentIndexChanged.connect(self.load_permissions); self.load_permissions(); self.content_layout.addWidget(access)

    def load_permissions(self,*_):
        rid=self.role_combo.currentData()
        allowed={r['section'] for r in self.db.query('SELECT section FROM role_permissions WHERE role_id=%s',(rid,))}
        for name,cb in self.permission_checks.items(): cb.setChecked(name in allowed)

    def save_permissions(self):
        if self.user['role_name']!='Администратор': QMessageBox.warning(self,'Доступ','Изменять права может только администратор.'); return
        rid=self.role_combo.currentData()
        try:
            with self.db.transaction() as conn:
                cur=conn.cursor(); cur.execute('DELETE FROM role_permissions WHERE role_id=%s',(rid,))
                for name,cb in self.permission_checks.items():
                    if cb.isChecked(): cur.execute('INSERT INTO role_permissions(role_id,section) VALUES(%s,%s)',(rid,name))
            QMessageBox.information(self,'Сохранено','Права роли обновлены.')
        except Exception as e: QMessageBox.critical(self,'Ошибка',str(e))

    def add_user(self):
        if self.user['role_name']!='Администратор': QMessageBox.warning(self,'Доступ','Создавать пользователей может только администратор.'); return
        dlg=QDialog(self); dlg.setWindowTitle('Добавить пользователя'); form=QFormLayout(dlg); login=QLineEdit(); password=QLineEdit(); password.setEchoMode(QLineEdit.EchoMode.Password); employee=QComboBox(); employee.addItem('Не указан',None)
        for e in self.db.query('SELECT id,full_name FROM employees ORDER BY full_name'): employee.addItem(e['full_name'],e['id'])
        role=QComboBox()
        for r in self.db.query('SELECT id,name FROM roles ORDER BY id'): role.addItem(r['name'],r['id'])
        active=QCheckBox(); active.setChecked(True); form.addRow('Логин',login); form.addRow('Пароль',password); form.addRow('Сотрудник',employee); form.addRow('Роль',role); form.addRow('Активен',active); save=QPushButton('Создать'); form.addRow(save)
        def submit():
            if not login.text().strip() or len(password.text())<8: QMessageBox.warning(dlg,'Проверка','Укажите логин и пароль не короче 8 символов.'); return
            try:
                self.db.execute('INSERT INTO users(username,password_hash,employee_id,role_id,is_active) VALUES(%s,%s,%s,%s,%s)',(login.text().strip(),hash_password(password.text()),employee.currentData(),role.currentData(),active.isChecked())); dlg.accept()
            except Exception as e: QMessageBox.critical(dlg,'Ошибка',str(e))
        save.clicked.connect(submit)
        if dlg.exec(): self.show_page('Авторизация')

    def toggle_user(self):
        row=self.users_table.currentRow()
        if row<0: QMessageBox.information(self,'Выбор','Выберите пользователя.'); return
        uid=int(self.users_table.item(row,0).text())
        if uid==self.user['id']: QMessageBox.warning(self,'Проверка','Нельзя отключить текущую учетную запись.'); return
        try: self.db.execute('UPDATE users SET is_active=NOT is_active WHERE id=%s',(uid,)); self.show_page('Авторизация')
        except Exception as e: QMessageBox.critical(self,'Ошибка',str(e))

    def card(self,title,description,open_cb,add_cb=None):
        box=QGroupBox(title); v=QVBoxLayout(box); desc=QLabel(description); desc.setWordWrap(True); v.addWidget(desc); row=QHBoxLayout()
        # Сигнал clicked передает аргумент checked; без обертки он попадал бы в параметры обработчика
        a=QPushButton('Открыть'); a.clicked.connect(lambda _=False: open_cb()); row.addWidget(a)
        if add_cb:
            b=QPushButton('Добавить'); b.clicked.connect(lambda _=False: add_cb()); row.addWidget(b)
        v.addLayout(row); return box

    def page_directories(self):
        self.header('Справочники','Единые справочные данные сети')
        grid=QGridLayout(); self.content_layout.addLayout(grid)
        configs=[('Товары','products','Наименование, категория, цены и минимальный остаток'),('Категории','categories','Группы цветочной продукции'),('Клиенты','clients','Контактные данные покупателей'),('Поставщики','suppliers','Поставщики продукции'),('Торговые точки','stores','Магазины сети'),('Сотрудники','employees','Сотрудники и торговые точки'),('Должности','positions','Должности сотрудников'),('Статусы заказов','order_statuses','Этапы выполнения заказа')]
        for i,(title,table,desc) in enumerate(configs):
            grid.addWidget(self.card(title,desc,lambda t=table,n=title:self.open_directory(t,n),lambda t=table,n=title:self.add_directory(t,n)),i//4,i%4)
        grid.setRowStretch(2,1)

    def open_directory(self,table,title):
        self.clear(); self.header(title)
        specs={
          'products':('SELECT p.id,p.name AS "Товар",COALESCE(c.name,\'—\') AS "Категория",p.sku AS "Артикул",p.purchase_price AS "Закупочная цена",p.retail_price AS "Розничная цена",p.min_stock AS "Минимальный остаток" FROM products p LEFT JOIN categories c ON c.id=p.category_id ORDER BY p.name', ['name','category_id','sku','unit','purchase_price','retail_price','min_stock']),
          'categories':('SELECT id,name AS "Название",description AS "Описание" FROM categories ORDER BY name',['name','description']),
          'clients':('SELECT id,full_name AS "ФИО",phone AS "Телефон",email AS "Email" FROM clients ORDER BY full_name',['full_name','phone','email']),
          'suppliers':('SELECT id,name AS "Поставщик",contact_person AS "Контактное лицо",phone AS "Телефон",email AS "Email",address AS "Адрес" FROM suppliers ORDER BY name',['name','contact_person','phone','email','address']),
          'stores':('SELECT id,name AS "Торговая точка",address AS "Адрес",phone AS "Телефон",is_active AS "Активна" FROM stores ORDER BY name',['name','address','phone','is_active']),
          'employees':('SELECT e.id,e.full_name AS "ФИО",COALESCE(p.name,\'—\') AS "Должность",COALESCE(s.name,\'—\') AS "Торговая точка",e.phone AS "Телефон",e.is_active AS "Активен" FROM employees e LEFT JOIN positions p ON p.id=e.position_id LEFT JOIN stores s ON s.id=e.store_id ORDER BY e.full_name',['full_name','position_id','store_id','phone','is_active']),
          'positions':('SELECT id,name AS "Должность" FROM positions ORDER BY name',['name']),
          'order_statuses':('SELECT id,name AS "Статус" FROM order_statuses ORDER BY id',['name'])}
        sql,fields=specs[table]; self.generic_table(title,sql,(table,fields))

    def add_directory(self,table,title,after=None):
        forms={
          'categories':[('Название','text'),('Описание','text')], 'clients':[('ФИО','text'),('Телефон','text'),('Email','text')],
          'suppliers':[('Название','text'),('Контактное лицо','text'),('Телефон','text'),('Email','text'),('Адрес','text')],
          'stores':[('Название','text'),('Адрес','text'),('Телефон','text')], 'positions':[('Название','text')], 'order_statuses':[('Название','text')],
          'products':[('Наименование','text'),('Категория','category'),('Артикул','text'),('Единица','text'),('Закупочная цена','number'),('Розничная цена','number'),('Минимальный остаток','number')],
          'employees':[('ФИО','text'),('Должность','position'),('Торговая точка','store'),('Телефон','text')]}
        fields={'categories':['name','description'],'clients':['full_name','phone','email'],'suppliers':['name','contact_person','phone','email','address'],'stores':['name','address','phone'],'positions':['name'],'order_statuses':['name'],'products':['name','category_id','sku','unit','purchase_price','retail_price','min_stock'],'employees':['full_name','position_id','store_id','phone']}
        dlg=QDialog(self); dlg.setWindowTitle('Добавить: '+title); form=QFormLayout(dlg); widgets=[]
        for label,kind in forms[table]:
            if kind in ('category','position','store'):
                w=QComboBox(); source={'category':('categories','name'),'position':('positions','name'),'store':('stores','name')}[kind]
                for r in self.db.query(f'SELECT id,{source[1]} name FROM {source[0]} ORDER BY name'): w.addItem(r['name'],r['id'])
            elif kind=='number': w=QDoubleSpinBox(); w.setMaximum(999999999); w.setDecimals(2); w.setMinimum(0)
            else: w=QLineEdit()
            form.addRow(label,w); widgets.append(w)
        btn=QPushButton('Сохранить'); btn.setObjectName('primary'); form.addRow(btn)
        def save():
            vals=[]
            for w in widgets:
                if isinstance(w,QComboBox): vals.append(w.currentData())
                elif isinstance(w,QDoubleSpinBox): vals.append(w.value())
                else: vals.append(w.text().strip() or None)   # пустые необязательные поля сохраняем как NULL
            if not vals[0]: QMessageBox.warning(dlg,'Проверка','Заполните обязательное поле.'); return
            try:
                cols=fields[table]; self.db.execute(f"INSERT INTO {table}({','.join(cols)}) VALUES ({','.join(['%s']*len(cols))})",vals); dlg.accept()
            except Exception as e: QMessageBox.critical(dlg,'Ошибка сохранения',str(e))
        btn.clicked.connect(save)
        if dlg.exec():
            if after: after()
            else: self.open_directory(table,title)

    def generic_table(self,title,query,editable):
        wrap=QWidget(); v=QVBoxLayout(wrap); bar=QHBoxLayout(); search=QLineEdit(); search.setPlaceholderText('Поиск'); bar.addWidget(search)
        if editable:
            add=QPushButton('Добавить запись'); add.setObjectName('primary'); add.clicked.connect(lambda:self.add_directory(editable[0],title)); bar.addWidget(add)
        v.addLayout(bar); table=QTableWidget(); v.addWidget(table); rows=self.db.query(query); self.fill_table(table,rows)
        search.textChanged.connect(lambda text:self.filter_table(table,text))
        if editable:
            row=QHBoxLayout(); edit=QPushButton('Изменить'); delete=QPushButton('Удалить'); row.addWidget(edit); row.addWidget(delete); row.addStretch(); v.addLayout(row)
            edit.clicked.connect(lambda:self.edit_selected(editable[0],editable[1],table,title)); delete.clicked.connect(lambda:self.delete_selected(editable[0],table,title))
        self.content_layout.addWidget(wrap,1)

    def make_item(self,val):
        if val is None: return SortItem('')
        if isinstance(val,bool): return SortItem('Да' if val else 'Нет')
        if isinstance(val,(int,float,Decimal)): return SortItem(str(val),float(val))
        return SortItem(str(val))

    def fill_table(self,table,rows):
        table.setSortingEnabled(False)   # иначе строки перемешиваются при заполнении
        table.setRowCount(len(rows)); table.setColumnCount(len(rows[0]) if rows else 0)
        table.setHorizontalHeaderLabels(list(rows[0].keys()) if rows else [])
        for i,row in enumerate(rows):
            for j,val in enumerate(row.values()): table.setItem(i,j,self.make_item(val))
        table.setAlternatingRowColors(True)
        table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        h=table.horizontalHeader()
        h.setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)   # заголовки не обрезаются
        h.setStretchLastSection(True)
        table.setSortingEnabled(True)

    def filter_table(self,table,text):
        for r in range(table.rowCount()):
            visible=any(text.lower() in (table.item(r,c).text().lower() if table.item(r,c) else '') for c in range(table.columnCount()))
            table.setRowHidden(r,not visible)

    def selected_id(self,table):
        row=table.currentRow()
        if row<0 or table.item(row,0) is None: return None
        return int(table.item(row,0).text())

    def delete_selected(self,table_name,table,title):
        ident=self.selected_id(table)
        if ident is None: QMessageBox.information(self,'Выбор','Выберите запись.'); return
        if QMessageBox.question(self,'Подтверждение','Удалить выбранную запись?')!=QMessageBox.StandardButton.Yes: return
        try: self.db.execute(f'DELETE FROM {table_name} WHERE id=%s',(ident,)); self.open_directory(table_name,title)
        except Exception as e: QMessageBox.warning(self,'Невозможно удалить',str(e))

    def edit_selected(self,table_name,fields,table,title):
        ident=self.selected_id(table)
        if ident is None: QMessageBox.information(self,'Выбор','Выберите запись.'); return
        cols=','.join(fields)
        row=self.db.query(f'SELECT {cols} FROM {table_name} WHERE id=%s',(ident,))
        if not row: return
        data=row[0]; dlg=QDialog(self); dlg.setWindowTitle('Изменить: '+title); form=QFormLayout(dlg); widgets=[]
        labels={'name':'Название','description':'Описание','full_name':'ФИО','phone':'Телефон','email':'Email','contact_person':'Контактное лицо','address':'Адрес','sku':'Артикул','unit':'Единица','purchase_price':'Закупочная цена','retail_price':'Розничная цена','min_stock':'Минимальный остаток','is_active':'Активен','position_id':'Должность','store_id':'Торговая точка','category_id':'Категория'}
        for field in fields:
            if field in ('category_id','position_id','store_id'):
                src={'category_id':('categories','name'),'position_id':('positions','name'),'store_id':('stores','name')}[field]; w=QComboBox(); w.addItem('Не указано',None)
                for x in self.db.query(f'SELECT id,{src[1]} name FROM {src[0]} ORDER BY name'): w.addItem(x['name'],x['id'])
                idx=w.findData(data[field]); w.setCurrentIndex(max(0,idx))
            elif field in ('purchase_price','retail_price','min_stock'):
                w=QDoubleSpinBox(); w.setMaximum(999999999); w.setDecimals(3 if field=='min_stock' else 2); w.setValue(float(data[field] or 0))
            elif field=='is_active': w=QCheckBox(); w.setChecked(bool(data[field]))
            else: w=QLineEdit('' if data[field] is None else str(data[field]))
            form.addRow(labels.get(field,field),w); widgets.append(w)
        save=QPushButton('Сохранить'); save.setObjectName('primary'); form.addRow(save)
        def submit():
            vals=[]
            for w in widgets:
                if isinstance(w,QComboBox): vals.append(w.currentData())
                elif isinstance(w,QDoubleSpinBox): vals.append(w.value())
                elif isinstance(w,QCheckBox): vals.append(w.isChecked())
                else: vals.append(w.text().strip() or None)
            try:
                assignments=','.join(f'{f}=%s' for f in fields); self.db.execute(f'UPDATE {table_name} SET {assignments} WHERE id=%s',vals+[ident]); dlg.accept()
            except Exception as e: QMessageBox.critical(dlg,'Ошибка сохранения',str(e))
        save.clicked.connect(submit)
        if dlg.exec(): self.open_directory(table_name,title)

    def page_stock(self):
        self.header('Учет товаров','Остатки по торговым точкам')
        bar=QHBoxLayout(); self.stock_search=QLineEdit(); self.stock_search.setPlaceholderText('Поиск товара'); bar.addWidget(self.stock_search)
        self.stock_store=QComboBox(); self.stock_store.addItem('Все торговые точки',None)
        for r in self.db.query('SELECT id,name FROM stores ORDER BY name'): self.stock_store.addItem(r['name'],r['id'])
        bar.addWidget(self.stock_store); self.stock_category=QComboBox(); self.stock_category.addItem('Все категории',None)
        for r in self.db.query('SELECT id,name FROM categories ORDER BY name'): self.stock_category.addItem(r['name'],r['id'])
        bar.addWidget(self.stock_category); transfer=QPushButton('Переместить товар'); transfer.clicked.connect(self.transfer_form); bar.addWidget(transfer)
        add_product=QPushButton('Добавить товар'); add_product.setObjectName('primary'); add_product.clicked.connect(lambda:self.add_directory('products','Товары',after=self.refresh_stock)); bar.addWidget(add_product)
        refresh=QPushButton('Обновить'); refresh.clicked.connect(self.refresh_stock); bar.addWidget(refresh); self.content_layout.addLayout(bar)
        self.stock_table=QTableWidget(); self.content_layout.addWidget(self.stock_table,1)
        self.stock_search.textChanged.connect(self.refresh_stock); self.stock_store.currentIndexChanged.connect(self.refresh_stock); self.stock_category.currentIndexChanged.connect(self.refresh_stock)
        self.refresh_stock()

    def refresh_stock(self,*_):
        if self.stock_table is None: return
        store=self.stock_store.currentData(); category=self.stock_category.currentData(); search=self.stock_search.text().strip()
        # Товар показывается в каждой торговой точке; отсутствующий в stock остаток равен 0
        sql='''
            SELECT
                p.id,
                p.name AS "Товар",
                COALESCE(c.name, '—') AS "Категория",
                s.name AS "Торговая точка",
                COALESCE(st.quantity, 0) AS "Остаток",
                p.min_stock AS "Минимальный остаток",
                p.purchase_price AS "Закупочная цена",
                p.retail_price AS "Розничная цена"
            FROM products p
            CROSS JOIN stores s
            LEFT JOIN stock st ON st.product_id = p.id AND st.store_id = s.id
            LEFT JOIN categories c ON c.id = p.category_id
            WHERE (%s::integer IS NULL OR s.id = %s)
              AND (%s::integer IS NULL OR p.category_id = %s)
              AND p.name ILIKE %s
            ORDER BY p.name, s.name
        '''
        params=(store,store,category,category,f'%{search}%')
        self.fill_table(self.stock_table,self.db.query(sql,params))

    def transfer_form(self):
        dlg=QDialog(self); dlg.setWindowTitle('Перемещение товара между магазинами'); dlg.resize(560,320); form=QFormLayout(dlg)
        def stores():
            c=QComboBox()
            for x in self.db.query('SELECT id,name FROM stores WHERE is_active ORDER BY name'): c.addItem(x['name'],x['id'])
            return c
        source=stores(); destination=stores(); product=QComboBox()
        for p in self.db.query('SELECT id,name FROM products WHERE is_active ORDER BY name'): product.addItem(p['name'],p['id'])
        qty=QDoubleSpinBox(); qty.setMinimum(.001); qty.setMaximum(100000); qty.setDecimals(3); d=QDateEdit(QDate.currentDate()); d.setCalendarPopup(True)
        form.addRow('Откуда',source); form.addRow('Куда',destination); form.addRow('Дата',d); form.addRow('Товар',product); form.addRow('Количество',qty)
        available=QLabel('Доступно: —'); form.addRow(available)
        def update_available(*_):
            n=self.db.scalar('SELECT quantity FROM stock WHERE store_id=%s AND product_id=%s',(source.currentData(),product.currentData()),0)
            available.setText(f'Доступно: {n}')
            qty.setMaximum(max(float(n or 0),.001))
        source.currentIndexChanged.connect(update_available); product.currentIndexChanged.connect(update_available); update_available()
        save=QPushButton('Провести перемещение'); save.setObjectName('primary'); form.addRow(save)
        def submit():
            if source.currentData()==destination.currentData(): QMessageBox.warning(dlg,'Проверка','Выберите разные торговые точки.'); return
            q=Decimal(str(qty.value()))
            try:
                with self.db.transaction() as conn:
                    cur=conn.cursor(); cur.execute('SELECT quantity FROM stock WHERE store_id=%s AND product_id=%s FOR UPDATE',(source.currentData(),product.currentData())); row=cur.fetchone()
                    if not row or row['quantity']<q: raise AppError('Недостаточно товара в исходной торговой точке.')
                    cur.execute('INSERT INTO stock_transfers(source_store_id,destination_store_id,doc_date,employee_id) VALUES(%s,%s,%s,%s) RETURNING id',(source.currentData(),destination.currentData(),d.date().toPyDate(),self.user.get('employee_id'))); transfer_id=cur.fetchone()['id']
                    cur.execute('INSERT INTO stock_transfer_items(transfer_id,product_id,quantity) VALUES(%s,%s,%s)',(transfer_id,product.currentData(),q))
                    cur.execute('UPDATE stock SET quantity=quantity-%s,updated_at=CURRENT_TIMESTAMP WHERE store_id=%s AND product_id=%s',(q,source.currentData(),product.currentData()))
                    cur.execute('INSERT INTO stock(store_id,product_id,quantity) VALUES(%s,%s,%s) ON CONFLICT(store_id,product_id) DO UPDATE SET quantity=stock.quantity+EXCLUDED.quantity,updated_at=CURRENT_TIMESTAMP',(destination.currentData(),product.currentData(),q))
                QMessageBox.information(dlg,'Готово',f'Перемещение №{transfer_id} проведено.'); dlg.accept()
            except Exception as e: QMessageBox.critical(dlg,'Ошибка перемещения',str(e))
        save.clicked.connect(submit)
        if dlg.exec(): self.refresh_stock()

    def document_form(self,kind):
        title={'Поступления':'Поступление','Продажи':'Продажа','Списания':'Списание'}[kind]
        dlg=QDialog(self); dlg.setWindowTitle(title); dlg.resize(850,600); main=QVBoxLayout(dlg)
        form=QFormLayout(); main.addLayout(form)
        def combo(sql):
            c=QComboBox()
            for r in self.db.query(sql): c.addItem(r['name'],r['id'])
            return c
        if kind=='Поступления': first=combo('SELECT id,name FROM suppliers ORDER BY name'); first_label='Поставщик'
        elif kind=='Продажи': first=combo('SELECT id,full_name name FROM clients ORDER BY full_name'); first_label='Клиент'; first.insertItem(0,'Без указания клиента',None)
        else: first=combo('SELECT id,name FROM writeoff_reasons ORDER BY name'); first_label='Причина списания'
        store=combo('SELECT id,name FROM stores WHERE is_active ORDER BY name')
        emp=combo("SELECT id,full_name name FROM employees WHERE is_active ORDER BY full_name"); emp.insertItem(0,'Не указан',None)
        d=QDateEdit(QDate.currentDate()); d.setCalendarPopup(True)
        form.addRow(first_label,first); form.addRow('Торговая точка',store); form.addRow('Дата',d); form.addRow('Ответственный',emp)
        table=QTableWidget(0,5); table.setHorizontalHeaderLabels(['Товар','Количество','Цена','Сумма','Действие']); table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch); main.addWidget(table)
        controls=QHBoxLayout(); add=QPushButton('Добавить товар'); controls.addWidget(add); controls.addStretch(); total=QLabel('Итого: 0,00 ₽'); total.setStyleSheet('font-size:14pt;font-weight:bold;color:#123f82'); controls.addWidget(total); main.addLayout(controls)
        products=self.db.query('SELECT id,name,retail_price,purchase_price FROM products WHERE is_active ORDER BY name')
        def calc(*_):
            s=Decimal('0')
            for r in range(table.rowCount()):
                q=Decimal(str(table.cellWidget(r,1).value())); p=Decimal(str(table.cellWidget(r,2).value())); amount=q*p
                table.item(r,3).setText(f'{amount:.2f}'); s+=amount
            total.setText(f'Итого: {s:.2f} ₽')
        def remove_row(btn):
            for r in range(table.rowCount()):
                if table.cellWidget(r,4) is btn: table.removeRow(r); break
            calc()
        def addrow(*_):
            r=table.rowCount(); table.insertRow(r); prod=QComboBox()
            for p in products: prod.addItem(p['name'],p)
            qty=QDoubleSpinBox(); qty.setMinimum(.001); qty.setMaximum(1000000); qty.setDecimals(3)
            price=QDoubleSpinBox(); price.setMaximum(10000000); price.setDecimals(2)
            def setprice(*_):
                p=prod.currentData()
                if not p: return
                price.setValue(float(p['purchase_price'] if kind=='Поступления' else p['retail_price']))
                if kind=='Продажи':
                    available=self.db.scalar('SELECT quantity FROM stock WHERE store_id=%s AND product_id=%s',(store.currentData(),p['id']),0)
                    qty.setMaximum(max(float(available or 0),.001))
            prod.currentIndexChanged.connect(setprice); store.currentIndexChanged.connect(setprice); setprice()
            table.setCellWidget(r,0,prod); table.setCellWidget(r,1,qty); table.setCellWidget(r,2,price); table.setItem(r,3,QTableWidgetItem('0.00'))
            rem=QPushButton('Удалить'); rem.clicked.connect(lambda _=False,b=rem: remove_row(b)); table.setCellWidget(r,4,rem)
            qty.valueChanged.connect(calc); price.valueChanged.connect(calc); calc()
        add.clicked.connect(addrow)
        def save():
            if table.rowCount()==0: QMessageBox.warning(dlg,'Проверка','Добавьте хотя бы один товар.'); return
            lines=[]; names={}
            for r in range(table.rowCount()):
                p=table.cellWidget(r,0).currentData(); q=Decimal(str(table.cellWidget(r,1).value())); price=Decimal(str(table.cellWidget(r,2).value()))
                if not p or q<=0 or price<0: QMessageBox.warning(dlg,'Проверка','Проверьте товар, количество и цену.'); return
                lines.append((p['id'],q,price)); names[p['id']]=p['name']
            try:
                with self.db.transaction() as conn:
                    cur=conn.cursor(); totalv=sum(q*p for _,q,p in lines)
                    if kind=='Поступления':
                        cur.execute('INSERT INTO receipts(supplier_id,store_id,doc_date,employee_id,total) VALUES(%s,%s,%s,%s,%s) RETURNING id',(first.currentData(),store.currentData(),d.date().toPyDate(),emp.currentData(),totalv)); docid=cur.fetchone()['id']; head='receipt_id'; item='receipt_items'; stock_delta=1
                    elif kind=='Продажи':
                        cur.execute('INSERT INTO sales(client_id,store_id,doc_date,employee_id,total) VALUES(%s,%s,%s,%s,%s) RETURNING id',(first.currentData(),store.currentData(),d.date().toPyDate(),emp.currentData(),totalv)); docid=cur.fetchone()['id']; head='sale_id'; item='sale_items'; stock_delta=-1
                    else:
                        cur.execute('INSERT INTO writeoffs(reason_id,store_id,doc_date,employee_id,total) VALUES(%s,%s,%s,%s,%s) RETURNING id',(first.currentData(),store.currentData(),d.date().toPyDate(),emp.currentData(),totalv)); docid=cur.fetchone()['id']; head='writeoff_id'; item='writeoff_items'; stock_delta=-1
                    if stock_delta<0:
                        # Проверяем суммарное количество по каждому товару (товар может повторяться в строках)
                        need={}
                        for pid,q,_ in lines: need[pid]=need.get(pid,Decimal('0'))+q
                        for pid,q in need.items():
                            cur.execute('SELECT quantity FROM stock WHERE store_id=%s AND product_id=%s FOR UPDATE',(store.currentData(),pid)); got=cur.fetchone()
                            available=got['quantity'] if got else Decimal('0')
                            if available<q: raise AppError(f'Недостаточный остаток товара «{names[pid]}». Доступно: {available}, требуется: {q}.')
                    for pid,q,price in lines:
                        cur.execute(f'INSERT INTO {item}({head},product_id,quantity,price) VALUES(%s,%s,%s,%s)',(docid,pid,q,price))
                        if stock_delta>0:
                            cur.execute('INSERT INTO stock(store_id,product_id,quantity) VALUES(%s,%s,%s) ON CONFLICT(store_id,product_id) DO UPDATE SET quantity=stock.quantity+EXCLUDED.quantity,updated_at=CURRENT_TIMESTAMP',(store.currentData(),pid,q))
                        else:
                            cur.execute('UPDATE stock SET quantity=quantity-%s,updated_at=CURRENT_TIMESTAMP WHERE store_id=%s AND product_id=%s',(q,store.currentData(),pid))
                QMessageBox.information(dlg,'Готово',f'{title} №{docid} успешно проведен. Остатки обновлены.'); dlg.accept()
            except Exception as e: QMessageBox.critical(dlg,'Операция не выполнена',str(e))
        btn=QPushButton({'Поступления':'Провести поступление','Продажи':'Оформить продажу','Списания':'Провести списание'}[kind]); btn.setObjectName('primary'); btn.clicked.connect(save); main.addWidget(btn)
        # show_page очищает экран; вызов page_document напрямую дублировал бы содержимое страницы
        if dlg.exec(): self.show_page(kind)

    def page_document(self,kind):
        self.header(kind)
        info=QLabel({'Поступления':'После проведения остатки увеличиваются.','Продажи':'После оформления остатки уменьшаются.','Списания':'После проведения остатки уменьшаются.'}[kind]); info.setObjectName('muted'); self.content_layout.addWidget(info)
        b=QPushButton({'Поступления':'Создать поступление','Продажи':'Оформить продажу','Списания':'Создать списание'}[kind]); b.setObjectName('primary'); b.clicked.connect(lambda:self.document_form(kind)); self.content_layout.addWidget(b,alignment=Qt.AlignmentFlag.AlignLeft)
        queries={'Поступления':'SELECT r.id AS "№",s.name AS "Торговая точка",sp.name AS "Поставщик",r.doc_date AS "Дата",r.total AS "Сумма" FROM receipts r JOIN stores s ON s.id=r.store_id JOIN suppliers sp ON sp.id=r.supplier_id ORDER BY r.id DESC',
        'Продажи':'SELECT a.id AS "№",s.name AS "Торговая точка",COALESCE(c.full_name,\'—\') AS "Клиент",a.doc_date AS "Дата",a.total AS "Сумма" FROM sales a JOIN stores s ON s.id=a.store_id LEFT JOIN clients c ON c.id=a.client_id ORDER BY a.id DESC',
        'Списания':'SELECT w.id AS "№",s.name AS "Торговая точка",r.name AS "Причина",w.doc_date AS "Дата",w.total AS "Сумма" FROM writeoffs w JOIN stores s ON s.id=w.store_id JOIN writeoff_reasons r ON r.id=w.reason_id ORDER BY w.id DESC'}
        table=QTableWidget(); self.fill_table(table,self.db.query(queries[kind])); self.content_layout.addWidget(table,1)

    def page_orders(self):
        self.header('Заказы','Управление заказами покупателей')
        top=QHBoxLayout(); self.order_search=QLineEdit(); self.order_search.setPlaceholderText('Поиск по номеру или клиенту'); top.addWidget(self.order_search)
        self.order_store=QComboBox(); self.order_store.addItem('Все торговые точки',None)
        for s in self.db.query('SELECT id,name FROM stores ORDER BY name'): self.order_store.addItem(s['name'],s['id'])
        top.addWidget(self.order_store); create=QPushButton('Создать заказ'); create.setObjectName('primary'); create.clicked.connect(self.create_order); top.addWidget(create); self.content_layout.addLayout(top)
        self.order_table=QTableWidget(); self.content_layout.addWidget(self.order_table,1)
        self.order_search.textChanged.connect(self.refresh_orders); self.order_store.currentIndexChanged.connect(self.refresh_orders); self.refresh_orders()
        row=QHBoxLayout(); status=QPushButton('Изменить статус'); status.clicked.connect(self.choose_order_status)
        ready=QPushButton('Выдать заказ'); cancel=QPushButton('Отменить заказ')
        ready.clicked.connect(lambda:self.change_order_status('Выдан')); cancel.clicked.connect(lambda:self.change_order_status('Отменен'))
        row.addWidget(status); row.addWidget(ready); row.addWidget(cancel); row.addStretch(); self.content_layout.addLayout(row)

    def choose_order_status(self):
        row=self.order_table.currentRow()
        if row<0: QMessageBox.information(self,'Выбор','Выберите заказ.'); return
        dlg=QDialog(self); dlg.setWindowTitle('Изменить статус'); form=QFormLayout(dlg); cb=QComboBox()
        for x in self.db.query('SELECT name FROM order_statuses ORDER BY id'): cb.addItem(x['name'])
        form.addRow('Новый статус',cb); b=QPushButton('Сохранить'); form.addRow(b)
        b.clicked.connect(lambda:(self.change_order_status(cb.currentText()),dlg.accept()))
        dlg.exec()

    def refresh_orders(self,*_):
        if self.order_table is None: return
        st=self.order_store.currentData(); q=self.order_search.text().strip()
        sql='''SELECT o.id AS "Заказ",COALESCE(c.full_name,'—') AS "Клиент",string_agg(p.name||' × '||oi.quantity,', ') AS "Состав заказа",o.ready_at AS "Дата и время готовности",os.name AS "Статус",o.total AS "Сумма",s.name AS "Торговая точка"
            FROM customer_orders o
            LEFT JOIN clients c ON c.id=o.client_id
            JOIN stores s ON s.id=o.store_id
            JOIN order_statuses os ON os.id=o.status_id
            LEFT JOIN order_items oi ON oi.order_id=o.id
            LEFT JOIN products p ON p.id=oi.product_id
            WHERE (%s::integer IS NULL OR o.store_id=%s) AND (CAST(o.id AS TEXT) ILIKE %s OR COALESCE(c.full_name,'') ILIKE %s)
            GROUP BY o.id,c.full_name,os.name,s.name
            ORDER BY o.id DESC'''
        self.fill_table(self.order_table,self.db.query(sql,(st,st,f'%{q}%',f'%{q}%')))

    def create_order(self):
        dlg=QDialog(self); dlg.setWindowTitle('Создать заказ'); dlg.resize(760,520); main=QVBoxLayout(dlg); form=QFormLayout(); main.addLayout(form)
        def cb(sql):
            c=QComboBox()
            for x in self.db.query(sql): c.addItem(x['name'],x['id'])
            return c
        client=cb('SELECT id,full_name name FROM clients ORDER BY full_name'); store=cb('SELECT id,name FROM stores ORDER BY name')
        status=cb("SELECT id,name FROM order_statuses WHERE name='Новый'")
        ready=QDateTimeEdit(QDateTime.currentDateTime().addDays(1)); ready.setCalendarPopup(True)
        form.addRow('Клиент',client); form.addRow('Торговая точка',store); form.addRow('Дата и время готовности',ready); form.addRow('Статус',status)
        table=QTableWidget(0,4); table.setHorizontalHeaderLabels(['Товар','Количество','Цена','Сумма']); table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch); main.addWidget(table)
        products=self.db.query('SELECT id,name,retail_price FROM products WHERE is_active ORDER BY name')
        total=QLabel('Итого: 0,00 ₽'); total.setStyleSheet('font-size:14pt;font-weight:bold;color:#123f82')
        def recalc(*_):
            amount=Decimal('0')
            for i in range(table.rowCount()):
                q=Decimal(str(table.cellWidget(i,1).value())); p=Decimal(str(table.cellWidget(i,2).value())); line=q*p
                table.item(i,3).setText(f'{line:.2f}'); amount+=line
            total.setText(f'Итого: {amount:.2f} ₽')
        def add_line(*_):
            i=table.rowCount(); table.insertRow(i); product=QComboBox()
            for p in products: product.addItem(p['name'],p)
            qty=QDoubleSpinBox(); qty.setMinimum(.001); qty.setMaximum(100000); qty.setDecimals(3)
            price=QDoubleSpinBox(); price.setMinimum(0); price.setMaximum(10000000); price.setDecimals(2)
            def set_price(*_):
                p=product.currentData()
                if p: price.setValue(float(p['retail_price']))
            product.currentIndexChanged.connect(set_price); set_price()
            table.setCellWidget(i,0,product); table.setCellWidget(i,1,qty); table.setCellWidget(i,2,price); table.setItem(i,3,QTableWidgetItem('0.00'))
            qty.valueChanged.connect(recalc); price.valueChanged.connect(recalc); recalc()
        controls=QHBoxLayout(); add=QPushButton('Добавить товар'); add.clicked.connect(add_line); controls.addWidget(add)
        remove=QPushButton('Удалить выбранную строку')
        remove.clicked.connect(lambda: (table.removeRow(table.currentRow()) if table.currentRow()>=0 else None, recalc()))
        controls.addWidget(remove); controls.addStretch(); controls.addWidget(total); main.addLayout(controls)
        add_line(); save=QPushButton('Создать заказ'); save.setObjectName('primary'); main.addWidget(save)
        def submit():
            if table.rowCount()==0: QMessageBox.warning(dlg,'Проверка','Добавьте товары в заказ.'); return
            lines=[]
            for i in range(table.rowCount()):
                product=table.cellWidget(i,0).currentData(); qty=Decimal(str(table.cellWidget(i,1).value())); price=Decimal(str(table.cellWidget(i,2).value()))
                if not product or qty<=0: QMessageBox.warning(dlg,'Проверка','Количество должно быть больше нуля.'); return
                lines.append((product['id'],qty,price))
            total_value=sum(q*p for _,q,p in lines)
            try:
                with self.db.transaction() as conn:
                    cur=conn.cursor()
                    cur.execute('INSERT INTO customer_orders(client_id,store_id,ready_at,status_id,total) VALUES(%s,%s,%s,%s,%s) RETURNING id',(client.currentData(),store.currentData(),ready.dateTime().toPyDateTime(),status.currentData(),total_value)); oid=cur.fetchone()['id']
                    for pid,qty,price in lines: cur.execute('INSERT INTO order_items(order_id,product_id,quantity,price) VALUES(%s,%s,%s,%s)',(oid,pid,qty,price))
                dlg.accept()
            except Exception as e: QMessageBox.critical(dlg,'Ошибка',str(e))
        save.clicked.connect(submit)
        if dlg.exec(): self.refresh_orders()

    def change_order_status(self,status):
        row=self.order_table.currentRow()
        if row<0: QMessageBox.information(self,'Выбор','Выберите заказ.'); return
        oid=int(self.order_table.item(row,0).text())
        try:
            with self.db.transaction() as conn:
                cur=conn.cursor(); cur.execute('SELECT status_id,store_id FROM customer_orders WHERE id=%s FOR UPDATE',(oid,)); order=cur.fetchone()
                if not order: raise AppError('Заказ не найден.')
                cur.execute('SELECT name FROM order_statuses WHERE id=%s',(order['status_id'],)); current=cur.fetchone()['name']
                if current=='Выдан': raise AppError('Выданный заказ нельзя повторно проводить или изменять.')
                if status=='Выдан' and current not in ('Готов','В работе'): raise AppError('Выдать можно заказ со статусом «Готов» или «В работе».')
                if status=='Выдан':
                    cur.execute('SELECT product_id,quantity FROM order_items WHERE order_id=%s',(oid,))
                    need={}
                    for it in cur.fetchall(): need[it['product_id']]=need.get(it['product_id'],Decimal('0'))+it['quantity']
                    for pid,q in need.items():
                        cur.execute('SELECT quantity FROM stock WHERE store_id=%s AND product_id=%s FOR UPDATE',(order['store_id'],pid)); stock=cur.fetchone()
                        if not stock or stock['quantity']<q: raise AppError('Недостаточно товара для выдачи заказа.')
                    for pid,q in need.items():
                        cur.execute('UPDATE stock SET quantity=quantity-%s,updated_at=CURRENT_TIMESTAMP WHERE store_id=%s AND product_id=%s',(q,order['store_id'],pid))
                cur.execute('UPDATE customer_orders SET status_id=(SELECT id FROM order_statuses WHERE name=%s) WHERE id=%s',(status,oid))
            self.refresh_orders()
        except Exception as e: QMessageBox.warning(self,'Не удалось изменить статус',str(e))

    def page_reports(self):
        self.header('Отчеты','Отчетность по сети и отдельным магазинам')
        bar=QHBoxLayout(); self.report_from=QDateEdit(QDate.currentDate().addMonths(-1)); self.report_from.setCalendarPopup(True); self.report_to=QDateEdit(QDate.currentDate()); self.report_to.setCalendarPopup(True)
        self.report_store=QComboBox(); self.report_store.addItem('Вся сеть',None)
        for s in self.db.query('SELECT id,name FROM stores ORDER BY name'): self.report_store.addItem(s['name'],s['id'])
        bar.addWidget(QLabel('Дата начала')); bar.addWidget(self.report_from); bar.addWidget(QLabel('Дата окончания')); bar.addWidget(self.report_to); bar.addWidget(QLabel('Торговая точка')); bar.addWidget(self.report_store); self.content_layout.addLayout(bar)
        cards=QGridLayout(); self.content_layout.addLayout(cards)
        reports=['Продажи за период','Остатки','Поступления','Списания','Заказы','Продажи по магазинам','Сводный отчет по сети','Отчет по магазину']
        for i,name in enumerate(reports):
            box=QGroupBox(name); v=QVBoxLayout(box); desc=QLabel('Сформировать аналитические данные за выбранный период.'); desc.setWordWrap(True); v.addWidget(desc)
            b=QPushButton('Открыть'); b.clicked.connect(lambda _=False,n=name:self.run_report(n)); v.addWidget(b); cards.addWidget(box,i//4,i%4)
        self.report_result=QTableWidget(); self.content_layout.addWidget(self.report_result,1)

    def run_report(self,name):
        start=self.report_from.date().toPyDate(); end=self.report_to.date().toPyDate(); store=self.report_store.currentData()
        if start>end: QMessageBox.warning(self,'Проверка','Дата начала позже даты окончания.'); return
        if name=='Остатки':
            sql='SELECT p.name AS "Товар",s.name AS "Торговая точка",COALESCE(st.quantity,0) AS "Остаток",p.min_stock AS "Минимум" FROM products p CROSS JOIN stores s LEFT JOIN stock st ON st.product_id=p.id AND st.store_id=s.id WHERE (%s::integer IS NULL OR s.id=%s) ORDER BY s.name,p.name'; params=(store,store)
        elif name in ('Продажи за период','Продажи по магазинам','Сводный отчет по сети','Отчет по магазину'):
            sql='SELECT s.name AS "Торговая точка",COUNT(a.id) AS "Количество продаж",COALESCE(SUM(a.total),0) AS "Выручка" FROM sales a JOIN stores s ON s.id=a.store_id WHERE a.doc_date BETWEEN %s AND %s AND (%s::integer IS NULL OR s.id=%s) GROUP BY s.name ORDER BY s.name'; params=(start,end,store,store)
        elif name=='Поступления': sql='SELECT r.id AS "Документ",s.name AS "Торговая точка",r.doc_date AS "Дата",r.total AS "Сумма" FROM receipts r JOIN stores s ON s.id=r.store_id WHERE r.doc_date BETWEEN %s AND %s AND (%s::integer IS NULL OR s.id=%s) ORDER BY r.doc_date DESC'; params=(start,end,store,store)
        elif name=='Списания': sql='SELECT w.id AS "Документ",s.name AS "Торговая точка",wr.name AS "Причина",w.doc_date AS "Дата",w.total AS "Сумма" FROM writeoffs w JOIN stores s ON s.id=w.store_id JOIN writeoff_reasons wr ON wr.id=w.reason_id WHERE w.doc_date BETWEEN %s AND %s AND (%s::integer IS NULL OR s.id=%s) ORDER BY w.doc_date DESC'; params=(start,end,store,store)
        else: sql='SELECT o.id AS "Заказ",COALESCE(c.full_name,\'—\') AS "Клиент",s.name AS "Торговая точка",o.ready_at AS "Готовность",os.name AS "Статус",o.total AS "Сумма" FROM customer_orders o JOIN stores s ON s.id=o.store_id LEFT JOIN clients c ON c.id=o.client_id JOIN order_statuses os ON os.id=o.status_id WHERE o.ready_at::date BETWEEN %s AND %s AND (%s::integer IS NULL OR s.id=%s) ORDER BY o.ready_at'; params=(start,end,store,store)
        try: self.fill_table(self.report_result,self.db.query(sql,params))
        except Exception as e: QMessageBox.critical(self,'Ошибка отчета',str(e))

    def logout(self):
        self.login_again=True
        self.close()


def excepthook(exc_type, exc, tb):
    # Ошибка в обработчике интерфейса не должна закрывать программу: показываем сообщение
    print(''.join(traceback.format_exception(exc_type,exc,tb)),file=sys.stderr)
    QMessageBox.critical(QApplication.activeWindow(),'Ошибка',f'Произошла ошибка:\n{exc}')

def make_palette():
    # Светлая палитра не зависит от темы Windows, поэтому текст в таблицах всегда читаем
    pal=QPalette()
    pal.setColor(QPalette.ColorRole.Window,QColor('#f4f7fc'))
    pal.setColor(QPalette.ColorRole.WindowText,QColor('#18324f'))
    pal.setColor(QPalette.ColorRole.Base,QColor('#ffffff'))
    pal.setColor(QPalette.ColorRole.AlternateBase,QColor('#f4f8fd'))
    pal.setColor(QPalette.ColorRole.Text,QColor('#18324f'))
    pal.setColor(QPalette.ColorRole.Button,QColor('#e8f0fc'))
    pal.setColor(QPalette.ColorRole.ButtonText,QColor('#17477f'))
    pal.setColor(QPalette.ColorRole.Highlight,QColor(BLUE))
    pal.setColor(QPalette.ColorRole.HighlightedText,QColor('#ffffff'))
    return pal

def main():
    app=QApplication(sys.argv); app.setStyle('Fusion'); app.setPalette(make_palette()); app.setStyleSheet(STYLE)
    sys.excepthook=excepthook
    db=Database()
    try:
        db.ensure_admin()
    except Exception as e:
        QMessageBox.critical(None,'Нет соединения с PostgreSQL',f'Не удалось подключиться к базе данных. Проверьте PostgreSQL и файл .env.\n\n{e}'); return 1
    while True:
        login=LoginDialog(db)
        if login.exec()!=QDialog.DialogCode.Accepted: break
        win=MainWindow(db,login.user); win.show(); app.exec()
        if not getattr(win,'login_again',False): break
    return 0

if __name__=='__main__': sys.exit(main())