#!/usr/bin/env python
# coding: utf-8

# In[1]:


import pandas as pd
import numpy as np
import warnings
import gc

from datetime import datetime, date, timedelta, time
import time
from dateutil.relativedelta import relativedelta


import config
import config_tv_index
import normalize_funcs
# import media_costs
from db_funcs import createDBTable, downloadTableToDB, get_mssql_table, get_mssql_russian_chars
# from normalize_funcs import normalize_columns_types


# In[2]:


# Включаем отображение всех колонок
pd.set_option('display.max_columns', None)
# Задаем ширину столбцов по контенту
pd.set_option('display.max_colwidth', None)
pd.set_option('display.max_rows', None)

warnings.simplefilter(action='ignore', category=FutureWarning)
# убираем лишние предупреждения
pd.set_option('mode.chained_assignment', None)

sep_str = '*' * 50


# In[3]:


"""
Эту функцию используем в двух случаях
- При первой загрузке
- В самом конце при обновлении справичника размеров аудиторий - т.к.базы -  Рег ТВ
нам необходимо знать, в каких весах были изменения и какие аудитории были удалены из гугл докса.
Мы сравниваем таблицы весов в БД и свежий гугл докс. Таким образом перезапись таблиц весов в БД
производится в самом конце, после обнолвения всех данных

создаем пустую таблицу с весами
- ключ - название нужной таблицы
- значение - это список, который содержит:
[0] - название таблицы в базе данных
[1] - список полей с типами данных для нашей БД mssql
[2] - список полей с целочисленными значениями для нормализации
[3] - список полей с десятичными значениями для нормализации
[4] - таблица с дисконтами, которую мы забрали из гугл докс и сохранили в файле config
[5] - список полей, по которым осуществляется join с таблицей фактов
"""
def create_new_weights_tables(download_flag=False, print_logs=False, custom_conn=False):

# создаем справочники по умолчанию, которые используются для ВСЕХ типов медиа, т.е. являются общими
    for key, value in config_tv_index.additional_tables.items():
        table_name = value[0]
        vars_cols_lst = value[1]
        # удаляем справочник из БД и заливаем с новыми значениями
        createDBTable(config.db_name, table_name, vars_cols_lst, flag='drop', print_logs=print_logs, custom_conn=custom_conn)
        # если это сценарий обновления дисконтов, то активируем перезапись таблиц
        if download_flag:
            # получаем новые дисконты по конкретному медиа из гугл докса
            df, drop_rows_df = get_new_weights_tables()
            if 'has_changes' in df.columns: 
                df = df.drop(['has_changes'], axis=1)

            downloadTableToDB(config.db_name, table_name, df, print_logs=print_logs, custom_conn=custom_conn)


# In[ ]:





# In[4]:


def get_drop_weights_rows_df(drop_rows_df, df):
    # соединяем ДФ из базы с Гугл доксом
    # оставляем строки, которые есть в БД и нет в Гугл доксе
    db_drop_rows_df = drop_rows_df.merge(df, indicator='i', how='outer').query('i == "left_only"').drop('i', axis=1)
    # ранее удаленная строка, может обратно вернуться в гугл докс, в этом случае
    # тоже активируем логику для вернувшихся аудиторий
    # return_rows_df = df.merge(drop_rows_df, indicator='i', how='outer').query('i == "left_only"').drop('i', axis=1)
    db_drop_rows_df = db_drop_rows_df.reset_index(drop=True)

    # дисконт = 0, т.к мы НЕ будем его использовать, здесь нам важно узнать для какого 
    # advertiser_main или regionId были удалены строки, чтобы в дальнейшем пересчитать дисконт для них по общим правилам
    db_drop_rows_df['w_sample'] = 0

    # return_rows_df = return_rows_df.reset_index(drop=True)
    # drop_rows_df = pd.concat([db_drop_rows_df, return_rows_df])
    drop_rows_df = db_drop_rows_df
    drop_rows_df = drop_rows_df.reset_index(drop=True)
    # переименовываем поля и присваиваем новые значения
    drop_rows_df = drop_rows_df.drop(['old_w_sample'], axis=1)
    drop_rows_df['has_changes'] = 2

    drop_rows_df['has_changes'] = drop_rows_df['has_changes'].astype('int64')

    return drop_rows_df


# In[ ]:





# In[ ]:





# In[5]:


"""
Функция для рачета нормализации гугл докса с аудиториями, определения изменений и поиска удаленных строк
- df - датаФрейм из гугл докса с размерами аудиторий
- table_name - название таблицы с аудиториями в БД
- new_cols_lst - поля, которые нам нужны из БД
- group_cols_lst - поля, по которым мы будем делать merge (к гугл доксу присоединять таблицу из БД)
- print_log - флаг для печати логов True / False
- custom_conn - по умолчанию под капотом создается подключение к БД. Оно закрывается после каждой операции. Иногда треуется выполнить
большое кол-во операций и нет необходимости постоянно отрывать и закрывать соединение. В этом случае мы можем передать собстванное
соединение с БД, выполнить это большое кол-во операци, а затем самостоятельно его закрыть
"""
def get_google_weights_data(df, table_name, new_cols_lst, group_cols_lst, 
                     print_logs=False, custom_conn=False):

    new_cols = ','.join(new_cols_lst)
    # отправляем запрос в БД для получения существующей таблицы с размерами аудиторий
    query = f"""select {new_cols} from {table_name}"""
    database_df = get_mssql_table(config.db_name, query=query, print_logs=print_logs, custom_conn=custom_conn)
    # если в БД нет записей (первая загрузка), то возвращаем датаФрейм, который у нас был на входе (из гугл докса)
    if database_df is None or database_df.empty:
        return df, 'empty'
    # иначе запускаем логику поиска изменений
    database_df = database_df.rename(columns={'w_sample': 'old_w_sample'})
    # берем ДФ из гугл докса, слева ставим ДФ из БД
    df = df.merge(database_df, how='left', left_on=group_cols_lst, right_on=group_cols_lst)
    # находим строки с аудиториями, где произошли изменения
    df['has_changes'] = df.apply(lambda x: 1 if x['w_sample'] - x['old_w_sample']!=0 else 0, axis=1)
    df = df.drop(['old_w_sample'], axis=1)
    df = df.reset_index(drop=True)
    # вызываем функцию для поиска удаленных строк (которые есть в БД, но теперь нет в гугл доксе)
    drop_rows_df = get_drop_weights_rows_df(database_df, df)

    return df, drop_rows_df


# In[6]:


"""
Функция забирает данные из гугл доксов о новых размерах аудитории по каждому месяцу
- ключ - название нужной таблицы
- значение - это список, который содержит:
[0] - название таблицы в базе данных
[1] - список полей с типами данных для нашей БД mssql
[2] - список полей с целочисленными значениями для нормализации
[3] - список полей с десятичными значениями для нормализации
[4] - таблица с дисконтами, которую мы забрали из гугл докс и сохранили в файле config
[5] - список полей, по которым осуществляется join с таблицей фактов
"""

def get_new_weights_tables(print_logs=False, custom_conn=False):
    # забираем параметры для пересчета рейтингов
    # забираем гугл длокс с аудиториями по каждому месяцу
    for key, value in config_tv_index.additional_tables.items():
        if 'samples' in key:
            main_key = key
            table_name = config_tv_index.additional_tables[main_key][0]
            vars_list = config_tv_index.additional_tables[main_key][1]
            int_lst = config_tv_index.additional_tables[main_key][2]
            float_lst = config_tv_index.additional_tables[main_key][3]
            df = config_tv_index.additional_tables[main_key][4]
            group_cols_lst = config_tv_index.additional_tables[main_key][5]


    # поднимаем из 1-ой строки названия в заголовки
    df = df.rename(columns=df.iloc[0]).drop(df.index[0])
    df = df.dropna()
    # приводим к верхнему регистру названия аудиторий
    df['prj_name'] = df['prj_name'].str.upper()
    # удаляем дубликаты
    df = df.drop_duplicates(group_cols_lst)
    # приводим дату к стандартаному формату
    # на всякий случай дополнительно меняем дату на начало месяца
    df['start_month'] =  df['start_month'].apply(lambda x: str(datetime.strptime(x, '%d.%m.%Y').replace(day=1).strftime('%Y-%m-%d')))

    # забираем список полей, которые созданы в БД в таблице фактов Simple
    new_cols_lst = [col[:col.find(' ')] for col in vars_list] 
    df = df[new_cols_lst]
    # чтобы защититья от длиных строк, ставим защиту и обрезаем строку в соответствии с длиной, которая указана при создании таблицы
    len_text_dict = {i[:i.find(' ')]: int(i[i.find('(')+1: i.find(')')]) for i in vars_list if 'nvarchar' in i}
    # перебираем наш словарь
    for key, value in len_text_dict.items():
        # если поле есть в датаФрейме, то применяем правила 
        if key in df.columns:
            df[key] = df[key].str.slice(0, value)

    # нормализуемттипы данных
    df = normalize_funcs.normalize_columns_types(df, int_lst, float_lst)
    # передаем в функцию, для того, чтобы определить новые значения аудиторий
    # функция возвращает 2 датаФрейма
    # df - это главный датаФрейм, который в итоге запишем в БД, в нем проставлены флаги для строк, где были изменения по аудиториям
    # если изменение было ставим флаг 1, иначе 0
    # drop_rows_df - здесь находятся строки, которые раньше были в БД, но при обновлении их НЕ оказалось в Гугл доксе
    # в этом случае необходимо в таблицах фактов пересчитать рейтинги - вместо перевзвешенных запишем тоже самое значение
    # которое находится в поле Rtg000 (в другом блоке логики)
    df, drop_rows_df = get_google_weights_data(df, table_name, new_cols_lst, 
                                        group_cols_lst, print_logs=print_logs, custom_conn=custom_conn)



    df = normalize_funcs.normalize_columns_types(df, int_lst, float_lst)
    # удалляем лищнее поле
    if 'has_changes' in df.columns:
        df['has_changes'] = df['has_changes'].astype('int64')

    return df, drop_rows_df


# In[7]:


"""
Функция, считает перевзвешенные рейтинги (если config.sample_flag=='new')
иначе просто добавляем поле 'start_month'(если его нет), в поле 'Rtg000_sample' записываем 0
- df - таблица фактов reg_tv_simple, которую получаем от источника
"""
def get_new_weights(df):
    # если в датаФрейме нет поля start_month, то добавляем его
    if not 'start_month' in df.columns:
        df['start_month'] =  df['researchDate'].apply(lambda x: str(datetime.strptime(x, '%Y-%m-%d').replace(day=1).date()))
    # если включен сценарий перевзвеса, то считаем для каждого месяца и каждой аудитории 
    # перевзвешеннык рейтинги по полю 'Rtg000'
    if config.sample_flag=='new':
        # забираем из гугл таблицы 2 справочника
        # - google_disc_df - текущее состояние размера аудиторий по месяцам
        # - drop_rows_df - удаленные строки (здесь это просто заглушка)
        google_disc_df, drop_rows_df = get_new_weights_tables()
        # удаляем не нужное поле
        if 'has_changes' in google_disc_df.columns:
            google_disc_df = google_disc_df.drop(['has_changes'], axis=1)
        # забираем названия полей, по которым нужно сделать соединение слева

        for key, value in config_tv_index.additional_tables.items():
            if 'samples' in key:
                main_key = key
                group_cols_lst = config_tv_index.additional_tables[main_key][5]
        # удаляем дубликаты из справочника аудиторий гугл докс
        google_disc_df = google_disc_df.drop_duplicates(group_cols_lst)
        # на всякий случай приводим к верхнему регистру название аудиторий из таблицы фактов
        df['prj_name'] = df['prj_name'].str.upper()
        # к таблице фактов присоединяем размер аудитории для каждого месяца
        df = df.merge(google_disc_df, how='left', left_on=group_cols_lst, right_on=group_cols_lst)
        # считаем новое значение для перевзвешенных рейтингов
        df['RtgPer_w'] = df.apply(lambda x: (x['Rtg000'] * 100) / x['w_sample'] if x['w_sample'] else 0, axis=1)
        # если на данный месяц / аудиторию нет значения, то просто ставим 0
        df['RtgPer_w'] = df['RtgPer_w'].fillna(0)

        df['adStandardDuration'] = df['adStandardDuration'].replace('', '0')
        df['adStandardDuration'] = df['adStandardDuration'].astype('int')
        df['adStandardDuration'] = df['adStandardDuration'].fillna(0)

        df['StandRtgPer_w'] = df.apply(lambda x: (x['RtgPer_w'] / 20) * x['adStandardDuration'] if x['w_sample'] else 0, axis=1)
        df['StandRtgPer_w'] = df['StandRtgPer_w'].fillna(0)
    # если для данного проекта НЕ требуется перевзвес, то просто записываем 0
    else:
        df['RtgPer_w'] = 0
        df['w_sample'] = 0
        df['StandRtgPer_w'] = 0
    return df


# In[ ]:




