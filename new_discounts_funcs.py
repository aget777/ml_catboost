#!/usr/bin/env python
# coding: utf-8

# In[1]:


import pandas as pd
import numpy as np
import warnings
import gc

import config
import config_media_costs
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
- В самом конце при обновлении дисконтов - т.к. для каждого типа базы - Медиаинвестиции, ТВ индекс, Рег ТВ
нам необходимо знать, в каких дисконтах были изменения и какие объявления были удалены.
Мы сравниваем таблицы дисконтов в БД и свежий гугл докс. Таким образом перезапись таблиц дисконтов в БД
производится в самом конце, после обнолвения всех данных

создаем пустые таблицы с дисконтами для каждого типа медиа
через цикл забираем из файла media_new_discounts - словарь, где 
- ключ - это тип медиа tv / ra / od / pr
- значение - это список, который содержит:
[0] - название таблицы в нашей БД
[1] - список полей с типами данных для нашей БД mssql
[2] - список полей с целочисленными значениями для нормализации
[3] - список полей с десятичными значениями для нормализации
[4] - таблица с дисконтами, которую мы забрали из гугл докс и сохранили в файле config
[5] - список полей для группировки по каждому медиа
"""
def create_new_discounts_tables(download_flag=False, print_logs=False, custom_conn=False):

# создаем справочники по умолчанию, которые используются для ВСЕХ типов медиа, т.е. являются общими
    for key, value in config_media_costs.media_new_discounts.items():
        media_type = key
        table_name = value[0]
        vars_cols_lst = value[1]
        # удаляем справочник из БД и заливаем с новыми значениями
        createDBTable(config.db_name, table_name, vars_cols_lst, flag='drop', print_logs=print_logs, custom_conn=custom_conn)
        # если это сценарий обновления дисконтов, то активируем перезапись таблиц
        if download_flag:
            # получаем новые дисконты по конкретному медиа из гугл докса
            df, drop_rows_df = get_new_discounts_tables(media_type=media_type)
            if 'has_changes' in df.columns: 
                df = df.drop(['has_changes'], axis=1)

            downloadTableToDB(config.db_name, table_name, df, print_logs=print_logs, custom_conn=custom_conn)


# In[4]:


"""
для 2-х типов медиа используются расширенные условия присвоения дисконтов
regionId и advertiser_main могут появляться и исчезать из гугл докса с дисконтами
в этом случае комиссию нужно будет пересчитывать по обычным правилам
чтобы какие то образом контролировать такие ситуации, мы создаем вспомогательный ДФ
здесь остануться только те записи, которые были в БД, но при обновлении теперь их нет в гугл доксе
и именно для тих строк мы пересчитаем комиссию по базовым условиям
как только по конкретному типу медиа комиссия пересчитается, в словаре new_discounts все будет перезаписано
таблицы будут точно такими же, как гугл докс, флаг has_changes обнулится

Функция принимает след. паргументы
- media_type - тип медиа tv / ra / od / pr
- drop_rows_df - датаФрейм с удаленными строками (которые есть в БД, но нет в Гугл доксе)
- df - датаФрейм из Гугл докса
"""
def get_drop_rows_df(media_type, drop_rows_df, df):
    # для некоторых типов медиа делаем дополнительную фильрацию от не нужных строк
    # т.к. строки могут удалить только advertiser_main или regionId. поэтому проверяем только те, где были НЕ пустые записи
    # 'advertiser_main'='BLANK' - это заглушка для строк, где advertiser_main не был заполнен (такие строки нем не нужны)
    # 'regionId'=0 - аналогично, 0 - это заглушка
    if media_type.lower()=='tv':
        drop_rows_df = drop_rows_df[drop_rows_df['advertiser_main']!='BLANK']

    if media_type.lower()=='ra':
       drop_rows_df = drop_rows_df[drop_rows_df['regionId']!=0]

    # соединяем ДФ из базы с Гугл доксом
    # оставляем строки, которые есть в БД и нет в Гугл доксе
    drop_rows_df = drop_rows_df.merge(df, indicator='i', how='outer').query('i == "left_only"').drop('i', axis=1)
    # переименовываем поля и присваиваем новые значения
    drop_rows_df = drop_rows_df.drop(['old_disc'], axis=1)
    # дисконт = 0, т.к мы НЕ будем его использовать, здесь нам важно узнать для какого 
    # advertiser_main или regionId были удалены строки, чтобы в дальнейшем пересчитать дисконт для них по общим правилам
    drop_rows_df['disc'] = 0
    drop_rows_df['has_changes'] = 2
    drop_rows_df['has_changes'] = drop_rows_df['has_changes'].astype('int64')
    drop_rows_df = drop_rows_df.reset_index(drop=True)

    return drop_rows_df


# In[5]:


"""
Функция для рачета нового дисконта, определения изменений в дисконтах и поиска удаленных строк из гугл докса
- df - датаФрейм из гугл докса с нговыми дисконтами
- media_type - тип медиа tv / ra / od / pr
- table_name - название таблицы с дисконтами в БД
- new_discounts_cols - поля, которые нам нужны из БД. в зависимости от типа медиа набор полей разный config_m
edia_costs.media_new_discounts
- group_cols_lst - поля, по которым мы будем делать merge (к гугл доксу присоединять таблицу из БД)
- print_log - флаг для печати логов True / False
- custom_conn - по умолчанию под капотом создается подключение к БД. Оно закрывается после каждой операции. Иногда треуется выполнить
большое кол-во операций и нет необходимости постоянно отрывать и закрывать соединение. В этом случае мы можем передать собстванное
соединение с БД, выполнить это большое кол-во операци, а затем самостоятельно его закрыть
"""
def get_google_discount_data(df, media_type, table_name, new_discounts_cols, group_cols_lst, 
                     print_logs=False, custom_conn=False):
    media_type = media_type.lower()
    # забираем гугл длокс с комиссией по определенному типу медиа
    table_name = config_media_costs.media_new_discounts[media_type][0]
    # определяем поля, которые нам нужно забрать из БД
    new_discounts_cols = set(new_discounts_cols + ['media_type_long'])
    # приводим список к обычной строке
    new_discounts_cols = config.get_lst_to_str(new_discounts_cols)
    # отправляем запрос в БД для получения существующей таблицы с дисконтами по конкретному типу медиа
    query = f"""select {new_discounts_cols} from {table_name}"""
    database_df = get_mssql_table(config.db_name, query=query, print_logs=print_logs, custom_conn=custom_conn)
    # если в БД нет записей (первая загрузка), то возвращаем датаФрейм, который у нас был на входе (из гугл докса)
    if database_df is None or database_df.empty:
        return df, 'empty'
    # иначе запускаем логику поиска изменений
    database_df = database_df.rename(columns={'disc': 'old_disc'})
    df = df.drop(['media_type_long'], axis=1)
    # берем ДФ из гугл докса, слева ставим ДФ из БД
    df = df.merge(database_df, how='left', left_on=group_cols_lst, right_on=group_cols_lst)
    # если в гугл доксе появились новые строки, которых не было в БД, заполняем для них media type long вниз
    df['media_type_long'] = df['media_type_long'].ffill()
    # находим строки с коммиссией, где произошли изменения
    df['has_changes'] = df.apply(lambda x: 1 if x['disc'] - x['old_disc']!=0 else 0, axis=1)
    # df['has_changes'] = df['has_changes'].astype('int64')
    df = df.drop(['old_disc'], axis=1)
    df = df.reset_index(drop=True)
    # вызываем функцию для поиска удаленных строк (которые есть в БД, но теперь нет в гугл доксе)
    drop_rows_df = get_drop_rows_df(media_type, database_df, df)

    return df, drop_rows_df


# In[6]:


"""
Функция забирает данные из гугл доксов о новых дисконтах по каждому типу медиа
для каждого типа медиа своя таблица, у них разный набор полей. но общая идея одинаковая
media_type - для каждого тип Медиа отдельный ключ tv / ra / od / pr 
- ключ - это тип медиа tv / ra / od / pr
- значение - это список, который содержит:
[0] - название таблицы в нашей БД
[1] - список полей с типами данных для нашей БД mssql
[2] - список полей с целочисленными значениями для нормализации
[3] - список полей с десятичными значениями для нормализации
[4] - таблица с дисконтами, которую мы забрали из гугл докс и сохранили в файле config
[5] - список полей для группировки по каждому медиа
"""

def get_new_discounts_tables(media_type='tv', print_logs=False, custom_conn=False):
    media_type = media_type.lower()
    # забираем параметры для наполнения таблиц новых дисконтов
    table_name = config_media_costs.media_new_discounts[media_type][0]
    vars_list = config_media_costs.media_new_discounts[media_type][1]
    int_lst = config_media_costs.media_new_discounts[media_type][2]
    float_lst = config_media_costs.media_new_discounts[media_type][3]
    df = config_media_costs.media_new_discounts[media_type][4] 
    group_cols_lst = config_media_costs.media_new_discounts[media_type][5]
    media_type_long = config.media_type_full_dict[media_type].upper()
    media_type = media_type.upper()

    # поднимаем из 1-ой строки названия в заголовки
    df = df.rename(columns=df.iloc[0]).drop(df.index[0])
    # если поле Медиа или Год не заполнено, убираем такие строки
    df = df[df['media_type']!='']
    df = df[df['year']!='']
    df['media_type'] = df['media_type'].str.upper()
    # если значение дисконта не заполнено, ставим 0
    df['disc'] = df['disc'].fillna(0)
    # по умолчанию ставим has_changes=0, как будто изменений нет
    # df['has_changes'] = 0
    # переименовываем поля в датаФрейме, в соответсвии с логикой нашей БД
    df = df[df['media_type']==media_type_long]
    df['media_type_long'] = media_type_long
    df['media_type'] = media_type

    # В зависимости от типа медиа ставим защиту от дублей
    if media_type.lower()=='tv':
        df['advertiser_main'] = df['advertiser_main'].fillna('blank')

    if media_type.lower()=='ra':
        df['regionId'] = df['regionId'].fillna(0)

    df = df.drop_duplicates(group_cols_lst)

    # забираем список полей, которые созданы в БД в таблице фактов Simple
    new_discounts_cols_lst = [col[:col.find(' ')] for col in vars_list] 
    df = df[new_discounts_cols_lst]
    # чтобы защититья от длиных строк, ставим защиту и обрезаем строку в соответствии с длиной, которая указана при создании таблицы
    len_text_dict = {i[:i.find(' ')]: int(i[i.find('(')+1: i.find(')')]) for i in vars_list if 'nvarchar' in i}
    # перебираем наш словарь
    for key, value in len_text_dict.items():
        # если поле есть в датаФрейме, то применяем правила 
        if key in df.columns:
            df[key] = df[key].str.slice(0, value)

    # нормализуемттипы данных
    df = normalize_funcs.normalize_columns_types(df, int_lst, float_lst)
    # df = normalize_columns_types(df, int_lst, float_lst)



    # передаем в функцию, для того, чтобы определить новые значения дисконтов
    # функция возвращает 2 датаФрейма
    # df - это главный датаФрейм, который в итоге запишем в БД, в нем проставлены флаги для строк, где были изменения по дисконтам
    # если изменение было ставим флаг 1, иначе 0
    # drop_rows_df - здесь находятся строки, которые раньше были в БД, но при обновлении их НЕ оказалось в Гугл доксе
    # в этом случае необходимо в таблицах фактов расчитать комиссию по обычным правилам (без адвертайсер или регион)
    df, drop_rows_df = get_google_discount_data(df, media_type, table_name, new_discounts_cols_lst, 
                                        group_cols_lst, print_logs=print_logs, custom_conn=custom_conn)


    df['media_type_long'] = media_type_long

    df = normalize_funcs.normalize_columns_types(df, int_lst, float_lst)
    # df = normalize_columns_types(df, int_lst, float_lst)


    if 'has_changes' in df.columns:
        df['has_changes'] = df['has_changes'].astype('int64')
    # df = pd.concat([df, drop_rows_df])
    return df, drop_rows_df


# In[7]:


"""
Функция, которая объединяет логику расчета дисконта в зависимости от типа медиа
- media_type - tv / ra / od / pr
- df - таблица фактов, которую получаем от источника
"""
def get_media_new_discounts(media_type, df):
    # забираем 2 датаФрейма с новыми дисконтами
    # - drop_rows_df - датаФрейм с удаленными строками (которые есть в БД, но нет в Гугл доксе)
    # - df - датаФрейм из Гугл докса
    google_disc_df, drop_rows_df = get_new_discounts_tables(media_type=media_type.lower())
    google_disc_df = google_disc_df.drop(['media_type_long'], axis=1)
    if 'has_changes' in google_disc_df.columns:
        google_disc_df = google_disc_df.drop(['has_changes'], axis=1)

    # из данных Медиа инвестиций забираем значение Года, чтобы отфильтровать не нужные дисконты
    year_lst = list(df['year'].unique())
    # оставляем строки с нужными адвертайсерами
    google_disc_df = google_disc_df.query('year in @year_lst')

    if media_type.lower()=='tv':
        df = get_new_discount_tv(df=df, google_disc_df=google_disc_df)

    if media_type.lower()=='ra':
        df = get_new_discount_radio(df, google_disc_df)

    if media_type.lower() in ['od', 'pr']:
        df = get_new_discount_base(df, google_disc_df)

    return df


# In[8]:


"""
Функция для расчета размера дисконта по ТВ
Аргументы функции
- df - таблица фактов из Медиаинвестиций
- google_disc_df - таблица дисконтов из гугл докса

В зависимости от условия для ТВ сущесвует 2 сценария определения дисконта
- Первый - На основании Адвертайсера 'media_type', 'adDistributionType', 'advertiser_main', 'year'
- Второй - На основании Дистрибуции 'media_type', 'adDistributionType', 'year'

1. Исходя из этой логики разделим датаФрейм с дисконтами на 2 части и оставим только нужный нам год
2. К таблице фактов добавим advertiser_main из гугл докса чистки
3. К таблице фактов добавим дисконты по Первому правилу
4. Если в таблице фактов в поле disc значение NaN, значит строка не нашла сопосталения и применяем Второе правило
"""
def get_new_discount_tv(df, google_disc_df):
    # формируем датаФрейм с дисконтами, которые нам нужны для присвоения по конткретному медиа в конкретном месяце
    # здесь нам нужен будет список advertiser_main или region_id для определения кастомных дисконтов
    custom_cond_disc = google_disc_df[google_disc_df['advertiser_main']!='BLANK']
    # ставим еще одну защиту от дублей
    custom_cond_disc = custom_cond_disc.drop_duplicates(['media_type', 'adDistributionType', 'advertiser_main', 'year'])
    # здесь нам нужен датаФрейм применения стандартных условий дисконтов
    base_cond_disc = google_disc_df[google_disc_df['advertiser_main']=='BLANK']
    base_cond_disc = base_cond_disc.drop(['advertiser_main'], axis=1)
    # ставим еще одну защиту от дублей
    base_cond_disc = base_cond_disc.drop_duplicates(['media_type', 'adDistributionType', 'year'])

    # из значений в датаФрйеме с новыми дисконтами по Адвертайсерам 
    # забираем в список уникальные значения advertiser_main по ним будем фильтровать гугл докс чистку
    # нам нужно получить конкретные ИД объявлений, для которых мы присвоим новые значения дисконтов
    advertiser_main_lst = list(custom_cond_disc['advertiser_main'].unique())

    # забираем гугл докс с чисткой
    df_cleaning_dict = normalize_funcs.get_cleaning_dict(media_type='tv')
    # оставляем только нужные поля
    df_cleaning_dict = df_cleaning_dict[['media_key_id', 'advertiser_main']]
    # оставляем строки с нужными адвертайсерами
    df_cleaning_dict = df_cleaning_dict.query('advertiser_main in @advertiser_main_lst')
    # к таблице фактов слевой стороны добавляем название advertiser_main из гугл докса чистки
    df = df.merge(df_cleaning_dict, how='left', left_on=['media_key_id'], right_on=['media_key_id'])
    # теперь есть все, чтобы добавить кастомные дисконты к табице фактов
    # слевой стороны присоединяем таблицу с кастомными дисконтами
    df = df.merge(custom_cond_disc, how='left', left_on=['media_type', 'adDistributionType', 'advertiser_main', 'year'],
                                                 right_on=['media_type', 'adDistributionType', 'advertiser_main', 'year'])

    # выделяем строки, котрые НЕ нашли сопоставления. Для них применим обычные условия расчета дисконтов
    df_cost_base_rules = df[df['disc'].isna()]
    df_cost_base_rules = df_cost_base_rules.drop(['disc'], axis=1)
    df_cost_base_rules = df_cost_base_rules.reset_index(drop=True)
    # а из основного датаФрейма убираем такие Пустые строки
    df = df.dropna()
    df = df.reset_index(drop=True)
    # добавляем дисконты по обычным условиям
    df_cost_base_rules = df_cost_base_rules.merge(base_cond_disc, how='left', left_on=['media_type', 'adDistributionType', 'year'],
                                                 right_on=['media_type', 'adDistributionType', 'year'])
    # объединяем обратно в один датаФрейм
    df = pd.concat([df, df_cost_base_rules])

    del df_cost_base_rules
    gc.collect()

    df = df.reset_index(drop=True)
    # на всякий случай заполняем 0 пустые строки дисконтов, елси они есть
    df['disc'] = df['disc'].fillna(0)

    return df


# In[9]:


"""
Функция для расчета размера дисконта по Радио
Аргументы функции
- df - таблица фактов из Медиаинвестиций
- google_disc_df - таблица дисконтов из гугл докса

В зависимости от условия для ТВ сущесвует 2 сценария определения дисконта
- Первый - На основании Региона 'media_type', 'rid', 'year'
- Второй - На основании Года 'media_type', 'year'

1. Исходя из этой логики разделим датаФрейм с дисконтами на 2 части и оставим только нужный нам год
2. К таблице фактов добавим дисконты по Первому правилу
3. Если в таблице фактов в поле disc значение NaN, значит строка не нашла сопосталения и применяем Второе правило
"""
def get_new_discount_radio(df, google_disc_df):

    google_disc_df = google_disc_df.rename(columns={'regionId': 'rid'})
    # формируем датаФрейм с дисконтами, которые нам нужны для присвоения по конткретному медиа в конкретном месяце
    # здесь нам нужен будет список advertiser_main или region_id для определения кастомных дисконтов
    custom_cond_disc = google_disc_df[google_disc_df['rid']!=0]
    # ставим еще одну защиту от дублей
    custom_cond_disc = custom_cond_disc.drop_duplicates(['media_type', 'rid', 'year'])
    # здесь нам нужен датаФрейм применения стандартных условий дисконтов
    base_cond_disc = google_disc_df[google_disc_df['rid']==0]
    base_cond_disc = base_cond_disc.drop(['rid'], axis=1)
    # ставим еще одну защиту от дублей
    base_cond_disc = base_cond_disc.drop_duplicates(['media_type', 'year'])

    # слевой стороны присоединяем таблицу с кастомными дисконтами
    df = df.merge(custom_cond_disc, how='left', left_on=['media_type', 'rid', 'year'],
                                             right_on=['media_type', 'rid', 'year'])

    # выделяем строки, котрые НЕ нашли сопоставления. Для них применим обычные условия расчета дисконтов
    df_cost_base_rules = df[df['disc'].isna()]
    df_cost_base_rules = df_cost_base_rules.drop(['disc'], axis=1)
    df_cost_base_rules = df_cost_base_rules.reset_index(drop=True)
    # а из основного датаФрейма убираем такие Пустые строки
    df = df.dropna()
    df = df.reset_index(drop=True)
    # добавляем дисконты по обычным условиям
    df_cost_base_rules = df_cost_base_rules.merge(base_cond_disc, how='left', left_on=['media_type', 'year'],
                                                 right_on=['media_type', 'year'])
    # объединяем обратно в один датаФрейм
    df = pd.concat([df, df_cost_base_rules])
    del df_cost_base_rules
    gc.collect()

    df = df.reset_index(drop=True)
    # на всякий случай заполняем 0 пустые строки дисконтов, елси они есть
    df['disc'] = df['disc'].fillna(0)

    return df


# In[10]:


"""
Функция для расчета размера дисконта по Радио
Аргументы функции
- df - таблица фактов из Медиаинвестиций
- google_disc_df - таблица дисконтов из гугл докса

Реализация базового сценария, дисконты присваиваем на На основании Года 'media_type', 'year'
К таблице фактов добавим дисконты по правилу Базового сценария
"""
def get_new_discount_base(df, google_disc_df):
    # ставим еще одну защиту от дублей
    base_cond_disc = google_disc_df.drop_duplicates(['media_type', 'year'])
    df = df.merge(base_cond_disc, how='left', left_on=['media_type', 'year'], right_on=['media_type', 'year'])
    df['disc'] = df['disc'].fillna(0)

    return df


# In[ ]:




