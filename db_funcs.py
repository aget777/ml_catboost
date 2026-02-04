#!/usr/bin/env python
# coding: utf-8

# In[1]:


import config
import pandas as pd
import os
import gc
from sqlalchemy import create_engine
from io import BytesIO
import requests
from urllib.parse import urlencode
import urllib
from requests.auth import HTTPBasicAuth
from requests.exceptions import ChunkedEncodingError
import json
from datetime import datetime, date, timedelta
import locale
from time import sleep
import shutil
import gc
import turbodbc
from turbodbc import connect, make_options
from pandas.api.types import is_string_dtype
import numpy as np
import pyodbc
import warnings

from turbodbc import Megabytes

pyodbc.pooling = False
options = make_options(read_buffer_size=Megabytes(1000),
                       parameter_sets_to_buffer=10000)


# In[2]:


db_name = config.db_name

host_mssql = config.host_mssql
port_mssql = config.port_mssql
user_mssql = config.db_mssql_login
password_mssql = config.db_mssql_pass


# In[3]:


"""
библиотека turbodbc
функция для подключения к MSSSQL
- по умолчанию указаны параметры подключения к БД, в которую загружаем данные (т.е. нашу собственную)
- при необходимости можно передать другие параметры и подключиться, например, к БД Медиаскоп (она тоже MSSQL)
"""

def get_mssql_connection(db_name, 
                         server=config.host_mssql, 
                         port=config.port_mssql, 
                         login=config.db_mssql_login, 
                         password=config.db_mssql_pass, 
                         print_logs=False):
    try:
        engine = connect(driver="SQL Server", server=server, port=port, database=db_name, uid=login, pwd=password, turbodbc_options=options)
        if engine:
            if print_logs:
                print('Все ок. Подключились!')
            return engine
    except:
        try:
            engine = connect(connection_string=f"""Driver={{ODBC Driver 18 for SQL Server}};SERVER={server},{port};DATABASE={db_name};UID={login};
            PWD={password};TrustServerCertificate=yes;Encrypt=yes;""")
            if engine:
                if print_logs:
                    print('Все ок. Подключились!')
                return engine
        except:
            print('Что-то пошло не так')


# In[4]:


"""
библиотека turbodbc
создаем функцию для удаления таблицы в БД
если скрипт требует полной перезаписи данных, то сначала удаляем таблицу в БД с помощью этой функции
а затем сохраняем таблицу с новыми данными
"""

def dropTable(db_name, table_name, print_logs=False, custom_conn=False):
    if custom_conn:
        conn = custom_conn
    else:
        conn = get_mssql_connection(db_name, print_logs=print_logs)
    cursor = conn.cursor()

    sql = f"""IF EXISTS(SELECT TOP(1)*
              FROM   [dbo].{table_name})
      TRUNCATE TABLE [dbo].{table_name}"""

    try:
        cursor.execute(sql)
        conn.commit()
        del sql

        if print_logs:
            print(f'Таблица: {table_name} успешно удалена в БД: {db_name}')
            print('#' * 10)

    except:
        cursor.close() 
        del sql
        gc.collect()
        # conn.close()
        print(f'Таблицы {table_name} не существует в БД {db_name}')


    cursor.close() 

    gc.collect()
    if not custom_conn:
        conn.close()



# In[5]:


"""
библиотека turbodbc
создаем функцию для удаления строк из таблицы в БД по условию
условие передаем БЕЗ инструкции WHERE
"""

def removeRowsFromDB(db_name, table_name, cond, print_logs=False, custom_conn=False):
    if custom_conn:
        conn = custom_conn
    else:
        conn = get_mssql_pyodbc_connection(db_name, print_logs=print_logs) #get_mssql_connection(db_name, print_logs=print_logs)
    cursor = conn.cursor()

    sql = f"""IF EXISTS(SELECT Top(1) *
              FROM   [dbo].{table_name} WHERE {cond})
      DELETE FROM [dbo].{table_name} WHERE {cond}"""

    try:
        cursor.execute(sql)
        conn.commit()
        del sql
        if print_logs:
            print(f'Строки с условием WHERE {cond} удалены из Таблицы: {table_name} в БД: {db_name}')
            print('#' * 10)

    except:
        cursor.close() 
        # conn.close()
        print(f'Таблицы {table_name} не существует в БД {db_name}')


    cursor.close()

    gc.collect()
    if not custom_conn:
        conn.close()


# In[6]:


"""
библиотека turbodbc
создаем функцию создания Представлений в БД по условию
условие передаем БЕЗ инструкции WHERE
"""

def createView(db_name, table_name, cond, print_logs=False, custom_conn=False):
    if custom_conn:
        conn = custom_conn
    else:
        conn = get_mssql_connection(db_name, print_logs=print_logs)
    cursor = conn.cursor()

    sql = f"""CREATE VIEW {table_name}_view as({cond})"""

    try:
        cursor.execute(sql)
        conn.commit()
        del sql
        if print_logs:
            print(f'Создано Представление {table_name}_view')
            print('#' * 10)

    except:
        cursor.close() 
        # conn.close()
        print(f'Ошибка при создании Представления {table_name}')

    cursor.close() 
    gc.collect()

    if not custom_conn:
        conn.close()


# In[ ]:





# In[7]:


"""
библиотека turbodbc
создаем таблицы через Быструю загрузку и определяем тип данных для каждого поля 
на входе наша функция принимает
- название таблицы, под которым она будет записана в БД
- список названий полей с типом данных 
- тип таблицы (video / banner) - от этого зависит кол-во полей
- флаг (create / drop) - создать таблицу с нуля / удалить старую таблицу и создать таблицу заново
"""

def createDBTable(db_name, table_name, vars_list, flag='create', print_logs=False, custom_conn=False):
    # conn = get_mssql_connection(db_name)

    # cursor = conn.cursor()

    if flag=='drop':
        dropTable(db_name, table_name, print_logs=print_logs, custom_conn=custom_conn)
        # try:
        #     dropTable(db_name, table_name)
        # except:
        #     print(f'Таблицы {table_name} не существует в БД {db_name}')
    if custom_conn:
        cursor = custom_conn.cursor()
    else:
        conn = get_mssql_connection(db_name, print_logs=print_logs)
        cursor = conn.cursor()

    vars_string = ', '.join(str(elem) for elem in vars_list)

    try:
        sql =  f"""
             IF NOT EXISTS 
         (SELECT * FROM sysobjects 
         WHERE id = object_id(N'[dbo].[{table_name}]') AND 
         OBJECTPROPERTY(id, N'IsUserTable') = 1) 
         CREATE TABLE [dbo].[{table_name}] (
            {vars_string}
         )
    """

        cursor.execute(sql)
        conn.commit()
        del sql

    except:
        cursor.close() 
        # conn.close()
        print(f'Ошибка в файле {table_name}')
        print(exception)

    cursor.close() 
    gc.collect()

    if not custom_conn:
        conn.close()

    if print_logs:
        print(f'Пустая таблица {table_name} успешно создана в БД {db_name}')


# In[8]:


"""
библиотека turbodbc
заливаем таблицы в БД
функция на входе принимает датаФрейм с данными и название таблицы, в которую записать данные
"""

def downloadTableToDB(db_name, table_name, df, print_logs=False, custom_conn=False):
    if custom_conn:
        conn = custom_conn
    else:
        conn = get_mssql_connection(db_name, print_logs=print_logs)
    cursor = conn.cursor()

    if print_logs:
        start_time = datetime.now()
        print(f'Скрипт запущен {start_time}') 


    try:

        values = [np.ma.MaskedArray(df[col].values, pd.isnull(df[col].values)) for col in df.columns]
        colunas = '('
        colunas += ', '.join(df.columns)
        colunas += ')'

        val_place_holder = ['?' for col in df.columns]
        sql_val = '('
        sql_val += ', '.join(val_place_holder)
        sql_val += ')'

        sql = f"""
        INSERT INTO {table_name} {colunas}
        VALUES {sql_val}
        """

        cursor.executemanycolumns(sql, values)
        conn.commit()
        del sql

    #         df.drop(df.index, inplace=True)
        if print_logs:
            print(f'Данные добавлены в БД: {db_name}, таблица: {table_name}')

    except:
        cursor.close()
        # conn.close()

        print(f'Ошибка в файле {table_name}')
        print(exception)

    cursor.close() 
    gc.collect()

    if not custom_conn:
        conn.close()

    if print_logs:
        finish_time = datetime.now()
        print(f'Скрипт отработал {finish_time}')

        print(f'Время выполнения задачи: {finish_time - start_time}')
        print(f'Загрузка завершена. Данные успешно добавлены в БД: {db_name}')
        print('#' * 50)
        print()


# In[9]:


"""
библиотека turbodbc
с помощью этой функции отправляем запрос в MSSQL
если передаем table_name - значит используется запрос Select *
в парметр query можем передать собсвенный Select, при этом table_name НЕ УКАЗЫВАЕМ
"""

def get_mssql_table(db_name, table_name='', query='', conn_lst=None, print_logs=False, custom_conn=False):
    if custom_conn:
        conn = custom_conn
    else:
        if conn_lst:
            conn = get_mssql_connection(db_name, server=conn_lst[0], port=conn_lst[1], login=conn_lst[2], password=conn_lst[3], print_logs=print_logs)
        else:
            conn = get_mssql_connection(db_name, print_logs=print_logs)

    # cursor = conn.cursor()

    if table_name:
        query = f'SELECT * FROM {table_name}'

    warnings.simplefilter(action='ignore', category=UserWarning)
    df = pd.read_sql(query, conn)

    del query
    gc.collect()
    # cursor.close() 
    if not custom_conn:
        conn.close()
    if print_logs:
        print('Загрузка завершена успешно')
    return df


# In[ ]:





# In[10]:


"""
библиотека pyodbc
В некоторых случаях при получении данных из MSSQL нам вместо русских символов приходят путсые строки
видимо это связано с кодировкой самой БД - функции представленные выше работают на библиотеке Turboodbc
в ней нет возможности решить эту проблему
В таком случае используем библиотеку pyodbc для получения данных из MSSQL
"""

def get_mssql_pyodbc_connection(
                                db_name, 
                                server=config.host_mssql, 
                                port=config.port_mssql, 
                                login=config.db_mssql_login, 
                                password=config.db_mssql_pass,
                                print_logs=False):
    try:
        conn = pyodbc.connect(f'DRIVER={{SQL Server}};SERVER={server};DATABASE={db_name};UID={login};PWD={password}')
        if conn:
            if print_logs:
                print('Все ок. Подключились!')
            return conn
    except:
        try:
            conn = pyodbc.connect(f"""Driver={{ODBC Driver 18 for SQL Server}};SERVER={server},{port};DATABASE={db_name};UID={login};
            PWD={password};TrustServerCertificate=yes;Encrypt=yes;""")
            if conn:
                if print_logs:
                    print('Все ок. Подключились!')
                return conn
        except:
            print('Что-то пошло не так')


# In[11]:


"""
библиотека pyodbc
с помощью этой функции отправляем запрос в MSSQL
если передаем table_name - значит используется запрос Select *
в парметр query можем передать собсвенный Select, при этом table_name НЕ УКАЗЫВАЕМ
"""

def get_mssql_russian_chars(db_name, table_name='', query='', conn_lst=None, print_logs=False):
    if conn_lst:
        conn = get_mssql_pyodbc_connection(db_name, server=conn_lst[0], port=conn_lst[1], login=conn_lst[2], password=conn_lst[3], print_logs=print_logs)
    else:
        conn = get_mssql_pyodbc_connection(db_name, print_logs=print_logs)

    # cursor = conn.cursor()

    if table_name:
        query = f'SELECT * FROM {table_name}'

    warnings.simplefilter(action='ignore', category=UserWarning)
    df = pd.read_sql(query, conn)

    del query
    gc.collect()
    conn.close()

    if print_logs:
        print('Загрузка завершена успешно')
    return df


# In[12]:


"""
Получаем название всех Баз данных на сервере MSSQL
"""
def get_mssql_all_db_names(db_name=config.db_name, print_logs=False):
    conn = get_mssql_pyodbc_connection(db_name, print_logs=print_logs)
    query = "select name FROM sys.databases;"
    df = pd.read_sql(query, conn)
    if print_logs:
        print()
        print('Название всех Баз данных получены')

    conn.close()
    return df


# In[13]:


"""
библиотека sqlalchemy
Функция для подключения к MySQL
"""

def get_mysql_connection(db_name, print_logs=False):
    try:
        engine = create_engine(f'mysql+pymysql://{user_mysql}:{password_mysql}@{host_mysql}:{port_mysql}/{db_name}', echo=False)
        if engine:
            if print_logs:
                print('Все ок. Подключились!')
            return engine
    except:
        print('Что-то пошло не так')


# In[ ]:





# In[14]:


"""
библиотека sqlalchemy
с помощью этой функции отправляем запрос в MySQL
используется запрос Select *
"""

def get_mysql_full_dict_table(db_name, table_name, print_logs=False):
    engine = get_mysql_connection(db_name, print_logs=print_logs)

    df = pd.read_sql_query(f'SELECT * FROM {table_name}', engine)
    engine.dispose()
    if print_logs:
        print('Данные загружены')
    return df


# In[15]:


"""
библиотека sqlalchemy
В некоторых случаях не получается создать подключение к MSSQL с помощью pyodbc или turbodbc
тогда приходится использовать sqlalchemy
"""

def get_mssql_alchemy_connection(
                                db_name, 
                                server=config.host_mssql, 
                                port=config.port_mssql, 
                                login=config.db_mssql_login, 
                                password=config.db_mssql_pass,
                                print_logs=False):
    try:
        conn = create_engine(f'mssql+pymssql://{login}:{password}@{server}:{port}/{db_name}')
        if conn:
            if print_logs:
                print('Все ок. Подключились!')
            return conn
    except:
        print('Что-то пошло не так')


# In[ ]:


"""
библиотека turbodbc
заливаем таблицы в БД
функция на входе принимает датаФрейм с данными и название таблицы, в которую записать данные
"""

def downloadTableToDBSQLAlchemy(db_name, table_name, df, print_logs=False):

    engine = get_mssql_alchemy_connection(db_name, print_logs=print_logs)
    conn = engine.connect()

    if print_logs:
        start_time = datetime.now()
        print(f'Скрипт запущен {start_time}') 


    try:
        df.to_sql(table_name, engine, if_exists='append', index=False)
        conn.close()
        engine.dispose()
        if print_logs:
            print(f'Данные добавлены в БД: {db_name}, таблица: {table_name}')

    except:
        conn.close()
        engine.dispose()

        print(f'Ошибка в файле {table_name}')
        print(exception)


    if print_logs:
        finish_time = datetime.now()
        print(f'Скрипт отработал {finish_time}')

        print(f'Время выполнения задачи: {finish_time - start_time}')
        print(f'Загрузка завершена. Данные успешно добавлены в БД: {db_name}')
        print('#' * 50)
        print()


# In[16]:


# """
# библиотека sqlalchemy
# В некоторых случаях не получается создать подключение к MSSQL с помощью pyodbc или turbodbc
# тогда приходится использовать sqlalchemy
# """

# def get_mssql_alchemy_connection(
#                                 db_name, 
#                                 server=config.host_mssql, 
#                                 port=config.port_mssql, 
#                                 login=config.db_mssql_login, 
#                                 password=config.db_mssql_pass,
#                                 print_logs=False):
#     try:
#         conn = create_engine(f'mssql+pymssql://{login}:{password}@{server}:{port}/{db_name}')
#         if conn:
#             if print_logs:
#                 print('Все ок. Подключились!')
#             return conn
#     except:
#         print('Что-то пошло не так')

