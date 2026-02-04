#!/usr/bin/env python
# coding: utf-8

# In[1]:


import pandas as pd
import numpy as np
from datetime import datetime, date, timedelta, time
import time
from dateutil.relativedelta import relativedelta



import config
import config_tv_index
import config_media_costs


from db_funcs import createDBTable, downloadTableToDB, get_mssql_table
from config_search_funcs import get_outdoor_regions, get_outdoor_detail_regions
import new_discounts_funcs

regions_id = get_outdoor_regions()
media_reg_ooh_dict = get_outdoor_detail_regions()
np.object = np.object_

# db_name = config.db_name
# ссылка на гугл csv Словарь чистки объявлений
# full_cleaning_link = config.full_cleaning_link


# In[ ]:





# In[2]:


"""
функция забирает гугл докс с чисткой Объявлений
можем передать в нее список с названиями типов медиа, по которым отфильтровать датаФрейм
по умолчанию забираем все
"""

def get_cleaning_dict(media_type='tv'):
    media_type = media_type.upper()
    # т.к. забираем csv по ссылке, чтобы исключить ошибки при добавлении новых столбцов
    # формируем список из номеров колонок от 0 до 45
    # cols_count = [i for i in range(45)]
    # Нужные нам заголовки находятся в строке с индексом 1. Поэтому строку с индексом 0 пропускаем
    # опускаем заголовки на 1-ую строку датаФрейма и передаем номера столбцов, которые нам нужны
    df = config.df_base_cleaning_dict
    # поднимаем из 1-ой строки названия в заголовки
    df = df.rename(columns=df.iloc[0]).drop(df.index[0])
    df['media_type'] = df['media_type'].str.upper()
    df = df.fillna('')

    df = df[df['media_type']==media_type]
    # на всякий случай пересоздаем ключ для связи с таблицами из Рейтингов и Расходов
    df['media_key_id'] = df['media_type'] + '_' + df['adId'].astype('str')
# удаляем дубликаты
    df = df.drop_duplicates('media_key_id')
# создаем флаг для очищенных / удаленных объявлений
    df['cleaning_flag'] = df['include_exclude'].apply(lambda x: 1 if x.lower()=='include' else 0)
    use_cols = [i[:i.find(' ')] for i in config.custom_ad_dict_vars_list if i[:i.find(' ')] in list(df.columns)]
    df = df[use_cols]
    # чтобы избежать ошибок из-за слишком длинных строк, приводим их длину в соответсвии с нормой
    # параметры указаны в словаре config.custom_ad_dict_vars_list
    # для полей с типом данных Текст, создаем словарь, где ключ - это название поля / значение - это длина строки
    len_text_dict = {i[:i.find(' ')]: int(i[i.find('(')+1: i.find(')')]) for i in config.custom_ad_dict_vars_list if 'nvarchar' in i}
    # перебираем наш словарь
    for key, value in len_text_dict.items():
        # если поле есть в датаФрейме, то применяем правила 
        if key in df.columns:
            df[key] = df[key].str.slice(0, value)

# приводим строки в верхний регистр, нормализуем цифры и тд.
    custom_ad_dict_int_lst = config.custom_ad_dict_int_lst
    df = normalize_columns_types(df, custom_ad_dict_int_lst)

    return df


# In[ ]:





# In[ ]:





# In[3]:


"""
создаем функцию для получения Дисконтов по типам медиа
можем передать в нее список с названиями типов медиа, по которым отфильтровать датаФрейм
по умолчанию забираем все
"""

def get_media_discounts(media_type='tv'):
    media_type = media_type.upper()
    # cols_count = [i for i in range(3)]
    # опускаем заголовки на 1-ую строку датаФрейма и передаем номера столбцов, которые нам нужны
    df = config.df_base_discounts
    df = df.rename(columns=df.iloc[0]).drop(df.index[0])
    df = df[df['media_type']==media_type]
    df = normalize_columns_types(df, ['year'], ['disc'])

    return df


# In[ ]:





# In[ ]:





# In[4]:


"""
функция для нормализации данных - приводим в нижний регистр, заполняем пропуски и округляем до 2-х знаков после запятой
принимает на вход:
- датаФрейм
- список из названий полей с типом данных Int (по умолчанию пустой список)
- список из названий полей с типом данных Float (по умолчанию пустой список)
"""

def normalize_columns_types(df, int_lst=list(), float_lst=list()):
    varchar_lst = list(df.columns) #df.loc[:,df.dtypes==np.object].columns # Через всторенный метод находим поля с текстовыми данными
    varchar_lst = list(set(varchar_lst) - set(int_lst) - set(float_lst)) # исключаем из списка с текстовыми данными поля Int и Float
    df[varchar_lst] = df[varchar_lst].apply(lambda x: x.astype('str').str.upper().str.strip())
    df[varchar_lst] = df[varchar_lst].apply(lambda x: x.str.replace("'", " "))



    # Обрабатываем поля с типом данных Int
    df[int_lst] = df[int_lst].fillna('0')
    df[int_lst] = df[int_lst].apply(lambda x: x.astype('str').str.replace('\xa0', '').str.replace(',', '.').str.replace(' ', '').str.replace('*', '0'))
    df[int_lst] = df[int_lst].apply(lambda x: x.astype('float64').astype('int64'))
    # Обрабатываем поля с типом данных Float
    df[float_lst] = df[float_lst].fillna('0.0')
    df[float_lst] = df[float_lst].apply(lambda x: x.astype('str').str.replace('\xa0', '').str.replace(',', '.').str.replace(' ', '').str.replace('р.', '').str.replace('*', '0'))
    df[float_lst] = df[float_lst].apply(lambda x: x.astype('float64').round(5))

# возвращаем нормализованный датаФрейм
    return df


# In[ ]:





# In[5]:


"""
функция для добавления флага чистки
на вход принимает основной датаФрейм
и сокращенный датаФрейм из гугл диска, в котором оставили только ИД объявления и флаг чистки
если объявления нет в гуглдоксе, то ставим флаг 2
report - тип отчета 
base - выполняется для всех. просто добавляем media_key_id и другие кастомные ключи (если они есть)
simple - добавляем флаг чистки
buying - добавляем дисконт к расходам
"""

def append_custom_columns(df, report, nat_tv_ad_dict=None, media_type='tv', disc_type=config.disc_type):
    # здесь записываем сокращенное название медиа tv-ra-pr-od
    df['media_type'] = media_type.upper()
    media_type_short = media_type
    # забираем полное название
    media_type = config.media_type_full_dict[media_type.lower()].upper()
    # добавляем поле с типом мелиа - TV
    # создаем спец ключ для объединения со справочником чистка объявлений
    df['media_type_long'] = media_type
    # для отчетов Фактов в таблицах передается тип дистрибуции (Локальный, Орбитальный и тд)
    # так же передается тип объявления (Спонсор, Ролик и тд)
    # с помощью этих полей мы можем определить более расширенный тип Медиа (Нат тв, Рег тв и тд)
    # в справочниках объявлений НЕТ понятия Дистрибуция, т.к. один и тот же ролик может быть и Локальным и Орбитальным и тд
    if report.lower() in ('buying', 'simple'):
        df['media_type_detail'] = df.apply(getMediaTypeDetail,  media_type=media_type, axis=1)

    if 'vid' in list(df.columns):
        df = df.rename(columns={'vid': 'adId'})

    if 'adId' in list(df.columns):
        df['media_key_id'] = df['media_type_long'] + '_' + df['adId'].astype('str')

    # для таблиц из Медиаскоп в поля cid, nid, atid необходимо добавить префикс с названием медиа
    # чтобы некторые талицы можно было объединить в одну
    for key, value in config.custom_cols_dict.items():
        if key in list(df.columns):
            df[value] = media_type + '_' + df[key].astype(str)


    if report.lower()=='buying':
        # забираем Год из даты отчета, чтобы добавить дисконт
        df['year'] = df['researchDate'].str.slice(0, 4)
        df['year'] = df['year'].astype('int64')
        if disc_type=='old':
        # забираем таблицу Медиа дисконтов
            media_discounts = get_media_discounts(media_type)
            media_discounts = media_discounts.rename(columns={'media_type': 'media_type_tmp'})
            df = df.merge(media_discounts, how='left', left_on=['media_type_long', 'year'], right_on=['media_type_tmp', 'year'])

        if disc_type=='new':
            df = new_discounts_funcs.get_media_new_discounts(media_type=media_type_short.lower(), df=df)

        df['ConsolidatedCostRUB_disc'] = df['ConsolidatedCostRUB'] - df['ConsolidatedCostRUB']* df['disc']


    if report.lower()=='ad':
        df_cleaning_dict = get_cleaning_dict(media_type)
        custom_cols_list = [col[:col.find(' ')] for col in config.custom_ad_dict_vars_list]
        custom_cols_list = list(set(custom_cols_list) - set(['adId', 'media_type', 'media_type_long']))
        # оставляем только нужные поля
        df_cleaning_dict = df_cleaning_dict[custom_cols_list]
        # объединяем справочник из БД с таблицей чистки
        df = df.merge(df_cleaning_dict, how='left', left_on=['media_key_id'], right_on=['media_key_id'])
        # ставим флаг чистки = 2 для ИД новый неочищенных объявлений
        df['cleaning_flag'] = df['cleaning_flag'].fillna(2)
        df = df.fillna('')

    return df


# In[6]:


def getMediaTypeDetail(row, media_type='tv'):
    media_type = media_type.lower()
    atid = int(row['adTypeId'])
    distr = row['adDistributionType'].upper()
    if  media_type=='outdoor':
        rid =  int(row['rid'])
# если ИД города находится в списке, то присваиваем типу медиа новое название не более 20-ти символов
        if rid in regions_id:
            for key in media_reg_ooh_dict.keys():
                if rid in media_reg_ooh_dict[key]:
                    return key[:19]
            return 'Outdoor_new_cites'
        else:
            return 'Outdoor'

    if  media_type=='press':
        return media_type

    if  media_type=='radio':
        return media_type

        # здесь просто руками переписал условия из гугл докс
    if  media_type=='tv':

        if (distr=='O' and atid==1) or (distr=='N' and atid==1):
            return 'tv_nat'

        if  distr=='L' and atid==1:
            return 'tv_reg'

        if atid in (5, 23, 24, 25, 15):
            return 'tv_spon'

        else:
            return 'tv'


# In[7]:


"""
- если media_type=tv прописываем adTypeName 
- если media_type=ooh и region=МОСКВА пишем МОСКВА
- если media_type=ooh и  region=МОСКОВСКАЯ ОБЛАСТЬ пишем МОСКОВСКАЯ ОБЛАСТЬ
"""

def get_tv_type_ooh_reg(df, media_type='tv', report='ratings'):
    media_type = media_type.upper()
    if media_type=='TV':
         # формируем запрос к справочнику объявлений, из которого нам нужно достать характеристику
        # Забираем из справочник Тип объявления из таблиц ТВ Индекс
        if report.lower()=='ratings':
            query = f"select adTypeId, adTypeName from tv_index_ad_type_dict"
        # Забираем из справочник Тип объявления из таблиц Медиаскоп
        if report.lower()=='media':
            query = f"select adTypeId, adTypeName from adex_ad_type_dict_tv"

        ad_type_df = get_mssql_table(config.db_name, query=query)
        df['adTypeId'] = df['adTypeId'].astype('int64')
        ad_type_df['adTypeId'] = ad_type_df['adTypeId'].astype('int64')
        df = df.merge(ad_type_df, how='left', left_on=['adTypeId'], right_on=['adTypeId'])
        df = df.rename(columns={'adTypeName': 'tv_type_ooh_reg'})

        return df

    if media_type=='OUTDOOR':
        tmp_dict = {1: 'МОСКВА', 123: 'МОСКОВСКАЯ ОБЛАСТЬ'}
        df['tv_type_ooh_reg'] = df['rid'].apply(lambda x: tmp_dict[x] if x in (1, 123) else '')

    else:
        df['tv_type_ooh_reg'] = ''

    return df


# In[13]:


"""
Функция для получения даты начала и окончания загрузки данных
При еженедельном обновлении нам нужно автоматически считать эти даты
Для ТВ индекс есть договоренность, что 
- days_shift - обновляем последние 2 недели. По умолчанию 14
- upd_day_num - обновляемся по средам это 3 день недели
- данные загружаем до конца прошлой недели, т.е. до воскресенья
- Берем минус 14 дней назад минус итого 17 дней назад все перезаписываем

# Если start_date НЕ передается в функцию - мы считаем, что это еженедельное обновление
# Данные в БД TV Index идут с отставанием 3 дня от текущей даты
# Нам необходимо перезаписать последние 14 дней
# Из текуще даты мы вычитаем 3 дня задержки и 14 дней для перезаписи
# это будет считаться датой начала загрузки
# удалаем в БД все строки ничиная с этой даты
"""
def get_start_end_date(start_date='', end_date='', days_shift=14, upd_day_num=3, tv_report='nat'):
    if not start_date:
        start_date = (datetime.now().date()  - timedelta(days=days_shift+upd_day_num-1))
        # для отчетов Рег тв определяем начало кастомной недели
        if tv_report=='reg':
            start_date, _ = get_start_of_week(cur_date=start_date, flag='full')

        if tv_report=='big':
            if start_date.year<2025:
                start_date = datetime.strptime(str('2025-01-01'), '%Y-%m-%d').date()
    # Если дата окончани загрузки НЕ задана, то мы считаем минус 3 дня от текущей даты (последняя дата со статистикой из тв индекс)
    # Если дата окончани загрузки НЕ задана, то мы считаем минус 3 дня от текущей даты
    if not end_date:
        end_date = (datetime.now().date()  - timedelta(days=upd_day_num))
        if tv_report=='reg':
            _, end_date = get_start_of_week(cur_date=end_date, flag='full')

        if tv_report=='big':
            if start_date > end_date:
                end_date = datetime.strptime(str('2025-01-01'), '%Y-%m-%d').date()
    start_date = datetime.strptime(str(start_date), '%Y-%m-%d').date()
    end_date = datetime.strptime(str(end_date), '%Y-%m-%d').date()
    # если конец недели больше или равен текущей даты, то считаем, что конец недели сегодня минус 3 дня
    if  end_date >= datetime.now().date():
        end_date = end_date = (datetime.now().date()  - timedelta(days=upd_day_num))
    return start_date, end_date


# In[9]:


"""
Функция для расчета начала и окончания кастомной недели
Принимает на вход
- cur_date - текущая дата
- week_start_num_day - номер дня недели, с которого начинаяется кастомная неделя / 1 - ПН / 7 - ВС
- flag - что именно нам нужно получить на выходе. По умолчанию full
    full - возвращает список [start_of_the_week, end_of_the_week]
    start - дата начала кастомной недели start_of_the_week
    end - дата окончания кастомной недели end_of_the_week
- global_date - по умолчанию False. специальный флаг, который сравнивает дату начала и окончания недели с глобальной датой начала
если указан флаг True, то проверка активируется. Если дата начала недели  меньше глобальной начальной даты, 
то дата начала недели будет равна глобальной начальной дате
тоже самое относится и к дате конца недели. если она меньше глобальной даты старта, то конец недели приравниваем к глобаьной начальной дате
# определяем номер дня недели
# например, мы считаем начало недели по средам / номер дня недели=3


-- Если наш старт больше номера текущего дня

--- Расчет начала недели
# приходит дата '2025-09-08' - это понедельник / номер дня недели=1
# начало недели для этой даты = 7 - 3 + 1  = 5 / 2025-09-08 минус 5 = 2025-09-03 - среда прошлой недели
# если номер кастомного начала недели больше, то такая дата относится к прошлой неделе
--- Расчет окончания недели
# окончание недели для этой даты = 3 - 1 - 1 = 1 / 2025-09-08 плюс 1 = 2025-09-09 - вторник текущей недели (день до начала новой кастом недели)

--- Расчет начала недели
# приходит дата '2025-09-13' - это суббота / номер дня недели=6
# начало недели для этой даты = 6 - 3 = 3 / 2025-09-13 минус 3 = 2025-09-10 - среда текущей недели
--- Расчет окончания недели
# окончание недели для этой даты = 6 - 6 + 3 = 3 / 2025-09-13 плюс 3 = 2025-09-16 - - вторник след. недели (день до начала новой кастом недели)
"""
def get_start_of_week(cur_date, week_start_num_day=config.week_start_num_day, flag='full', global_date=False):
    cur_date = datetime.strptime(str(cur_date), '%Y-%m-%d').date()

    # определяем номер дня недели
    day_num = cur_date.isocalendar().weekday
    # Расчет начала недели
    if week_start_num_day > day_num:
        days = 7 - week_start_num_day + day_num
        end_days =  week_start_num_day - day_num - 1
    # Расчет окончания недели
    else:
        days = day_num - week_start_num_day
        end_days = 6 - day_num + week_start_num_day

    start_of_the_week =  cur_date - relativedelta(days=days)
    end_of_the_week =  cur_date + relativedelta(days=end_days)

    if global_date:
        global_base_start=config.global_base_start
        global_base_start = datetime.strptime(str(global_base_start), '%Y-%m-%d').date() 
        if start_of_the_week <= global_base_start:
            start_of_the_week = global_base_start
        if end_of_the_week <= global_base_start:
            end_of_the_week = global_base_start

    if flag=='full':
        return [start_of_the_week, end_of_the_week]

    if flag=='start':
        return str(start_of_the_week)

    if flag=='end':
        return str(end_of_the_week)


# In[ ]:





# In[10]:


"""
Функция для получени списка из tuple с двумя элементами начало и конец кастомной недели
- global_base_start - глобальная дата начала загрузки данных. Она всегда считается точкой отсчета и раньше нее НЕ может быть дат
- start_date - текущая дата начала загрузки данных
- end_date - итоговая дата окончания загрузки
- создаем 2 списка для сохранения дат
# - weeks_range_lst - сохраняем уникальные даты начала недели
# при этом учитываем глобальную дату начала загрузки. 
# - final_lst - в этом списке сохраняем tuple из 2 элементов - начало недели и конец
# именно этот tuple мы будем подавать для загрузки диапазона дат по конкретному региону
"""

def get_tuple_date_lst(start_date, end_date, week_start_num_day=config.week_start_num_day, global_base_start=config.global_base_start):

    global_base_start = datetime.strptime(str(global_base_start), '%Y-%m-%d').date()
    start_date = datetime.strptime(str(start_date), '%Y-%m-%d').date()
    end_date = datetime.strptime(str(end_date), '%Y-%m-%d').date()

    count_days = (end_date - start_date).days

    weeks_range_lst = list()
    final_lst = list()
    # передираем каждую дату по отедльности, чтобы определить начало и окончание кастомной недели
    for i in range(count_days+1):
        cur_date = start_date + relativedelta(days=i)
        # получаем начало кастомной недели относительно конкретной даты
        start_of_the_week = get_start_of_week(cur_date)[0]
        # проверяем, если начало недели меньше или равно глобальной даты начала
        # то считаем, что начало недели равно глобальной дате
        if start_of_the_week <= global_base_start:
            start_of_the_week = global_base_start
        # в списке дат начала нам нужны только уникальные значения
        # поэтому проверяем, если такого значения нет в списке, то добавляем его
        if str(start_of_the_week) not in weeks_range_lst:
            weeks_range_lst.append(str(start_of_the_week))

    # теперь определим конец кастомной недели 
    # если конец кастомной недели будет больше, чем конечная дата загрузки 
    # то концом недели считаем конечную дату загрузки
    # из пары начало-конец недели формируем tuple и сохраняем в список
    for i in weeks_range_lst:
        cur_date = datetime.strptime(str(i), '%Y-%m-%d').date()
        end_of_the_week = get_start_of_week(cur_date)[1]

        if end_of_the_week >= end_date:
            end_of_the_week = end_date
        # если случилось так, что глобальная дата начала больше конца недели
        # то используем в качестве конца недели глобальную дату начала
        # в этом случае данные загрузятся только за 1 день и все
        if global_base_start >= end_of_the_week:
            end_of_the_week = global_base_start

        final_lst.append(tuple([str(cur_date), str(end_of_the_week)]))

    return final_lst


# In[11]:


"""
Функция считает кол-во дней от начала до конца периода и делит их на равные отрезки с определенным шагом
- days_in_range - шаг с которым делим период. Например, сейчас шаг равен 7, 
период с 2025-08-01 по 2025-09-03 - это 35 дней
соответственно получаем след отрезки
0, 7, 14, 21, 28
"""
def get_count_days_slices(start_date, end_date, days_in_range=config.days_in_range, print_logs=False):
    start_date, end_date = get_start_end_date(start_date, end_date)
    start_date = datetime.strptime(str(start_date), '%Y-%m-%d').date()
    end_date = datetime.strptime(str(end_date), '%Y-%m-%d').date()
    count_days = (end_date - start_date).days

    slices = [i for i in range(0, count_days, days_in_range)]

    if print_logs:
        print(slices)
    return slices


# In[12]:


"""
Функция для создания списков из tuple с началом и окончанием недели исходя из кастомного начала недели
- start_date - дата начала загрузки данных 
- end_date - дата окончания загрузки (это всегда будет конец недели в последнем отрезке)
- flag - первая или регулярная - first / regular
- global_base_start - глобальная дата начала загрузки (она всегда будет наалом недели в первом отрезке 
- print_logs - печать логов. По умолчанию False
Пример
период с 2025-08-01 по 2025-09-03 - это 35 дней
соответственно получаем след отрезки  [0, 7, 14, 21, 28]
Теперь из них формируем список тюплов 
[('2025-07-28', '2025-08-03'), ('2025-08-04', '2025-08-10'), ('2025-08-11', '2025-08-17'), ('2025-08-18', '2025-08-24'), ('2025-08-25', '2025-09-03')]

Здесь видно, что последний отрезок по размеру больше недели ('2025-08-25', '2025-09-03')
так и задуманно - это норм
"""
def get_dates_slices(start_date, end_date, flag, global_base_start=config.global_base_start, print_logs=False):
    slices = get_count_days_slices(start_date, end_date, print_logs=print_logs)
    start_date, end_date = get_start_end_date(start_date, end_date)
    start_date = datetime.strptime(str(start_date), '%Y-%m-%d').date()
    end_date = datetime.strptime(str(end_date), '%Y-%m-%d').date()
    global_base_start = datetime.strptime(str(global_base_start), '%Y-%m-%d').date()  

    if start_date <= global_base_start:
        start_date = global_base_start

    dates_slices = list()
    for i in range(len(slices)):
        if i==0:
            start_range = start_date + relativedelta(days=slices[i])
            start_range = get_start_of_week(start_range, flag='full')[0]
        else:
            start_range = dates_slices[i-1][1]
            start_range = datetime.strptime(str(start_range), '%Y-%m-%d').date()
            start_range = start_range + relativedelta(days=1)
        if start_date >= start_range:
            start_range = start_date
        if i < len(slices)-1:
            end_range = start_date + relativedelta(days=slices[i])
            end_range = get_start_of_week(end_range, flag='full')[1]
        else:
            end_range = end_date

        dates_slices.append(tuple([str(start_range), str(end_range)]))

    if not dates_slices:
        dates_slices = [(str(start_date), str(start_date))]
    if print_logs:
        print(dates_slices)

    return dates_slices

