#!/usr/bin/env python
# coding: utf-8

# In[1]:


import pandas as pd
import numpy as np

from mediascope_api.core import utils

import config
import config_tv_index


# In[2]:


"""
Здесь прописываем логические условия ad_filter 
Они применяются для получения статистики в отчетах Simple и Buying
"""

big_tv_ad_filter = config.nat_tv_ad_filter


# In[3]:


# Задаем опции расчета
# big_tv_options = config_tv_index.nat_tv_options
# big_tv_options.update({'bigTv': True})

"""
Задаем опции расчета
"""

big_tv_options = {
    "kitId": 7, # набора данных (1-Russia all, 2-Russia 100+, 3-Cities, # 4-TVI+ Russia all, 5-TVI+ Russia 100+, 6-Moscow) 
    # "totalType": "TotalChannels" #база расчета тотал статистик: Total Channels. Возможны опции: TotalTVSet, TotalChannelsThem
    'bigTv': True,
    "standRtg" : {
      "useRealDuration" : False,
      "standardDuration" : 20
    }
}


# In[4]:


"""
Берем правила Таргетингов из ТВ индекс
Меяем название группы доходов, чтобы оно соответсвовало названиям из Гродов России
cats.get_tv_grp_type()
"""

big_tv_targets = config_tv_index.nat_tv_targets


# In[ ]:





# In[5]:


"""
При получении статистики по Big TV можно создать словарь с условиями локаций
В дальнейшем при обработке таблицы фактов мы заменим эти слова на ИД.
При этом будем проверять вхождени
'home'=1
'dacha'=2
'vne'=4
"""
# big_tv_locations = {
#     # 'Home': 'locationId IN (1)',
#     # 'Dacha': 'locationId IN (2)',
#     'Vne_dom': 'locationId IN (4)',
# }
big_tv_locations = {
    'Home, Dacha': 'locationId IN (1,2)',
    'Vne_dom': 'locationId IN (4)',
}


# In[6]:


# """
# При получении статистики по Big TV можно создать словарь с условиями локаций
# В дальнейшем при обработке таблицы фактов мы заменим эти слова на ИД.
# При этом будем проверять вхождени
# 'tv'=1
# 'desktop'=2
# 'mobile'=3
# """
# big_tv_platforms = {
#     'TV': 'platformId IN (1)',
#     'Desktop': 'platformId IN (2)',
#     'Mobile': 'platformId IN (3)',
# }


# In[7]:


# Задаем необходимые группы
big_tv_playbacks = {
    'playBack_0_7' : 'playBackTypeId IN (0, 1, 2, 3, 4, 5, 6, 7)',
}


# In[8]:


"""
Для получения статистики Big TV необходимо сначала сконкатенировать справочники,
а затем передать в переменные соответствующие элементы списка
location_filter = v[0] # место просмотра
playbacktype_filter = v[1] # Playback 
basedemo_filter = v[2] # целевая аудитория
platform_filter = v[3] # платформа

Поэтому словари с условиями фильтрации добавляем именно в таком порядке
в данном случае мы не используем фильтр по платформам, поэтому его НЕ передаем
"""

big_simple_tv_combinations = utils.combine_dicts(big_tv_targets, big_tv_locations, big_tv_playbacks)
big_simple_tv_split_cols = ['target_audience','location','playback']

big_buying_tv_combinations = utils.combine_dicts(big_tv_locations, big_tv_playbacks)
big_buying_tv_split_cols = ['location','playback']


# In[ ]:





# In[9]:


"""
Указываем список статистик для расчета
"""

# Статистики для отчета Simple
big_tv_simple_statistics = config_tv_index.nat_tv_simple_statistics

# Статистики для отчета Buying
big_tv_bying_statistics = config_tv_index.nat_tv_bying_statistics


# In[ ]:





# In[10]:


"""
Срезы для отчета Simple и Buying по сути одинаковые
Поэтому задаем их только 1 раз здесь
ЗДЕСЬ НИЧЕГО НЕ МЕНЯЕМ 
эти срезы зашиты в таблицы БД, если их изменить
Создаем список срезов по Nat_tv
Указываем список срезов - в задаче не может быть больше 25 срезов
"""

big_tv_slices = config_tv_index.nat_tv_slices #+ ['locationId', 'platformId']
big_tv_buying_slices = config_tv_index.nat_tv_buying_slices #+ ['locationId', 'platformId']


# In[11]:


"""
таблица фактов по отчету Simple

При создании 2-х таблиц БД - отчет Simple / отчет Buying
берем группировки из nat_tv_simple_vars_list и удаляем лишние поля
"""

big_tv_simple = 'big_tv_simple'

big_tv_simple_vars_list = config_tv_index.nat_tv_simple_vars_list #+ ['locationId tinyint', 'platformId tinyint']
big_tv_simple_int_lst = config_tv_index.nat_tv_simple_int_lst #+ ['locationId', 'platformId']

big_tv_simple_float_lst = config_tv_index.nat_tv_simple_float_lst


# In[12]:


"""
таблица фактов по отчету Buying
берем группировки из nat_tv_buying_vars_list и удаляем лишние поля
"""

big_tv_buying = 'big_tv_buying'

big_tv_buying_vars_list = config_tv_index.nat_tv_buying_vars_list #+ ['locationId tinyint', 'platformId tinyint']


big_tv_buying_int_lst = config_tv_index.nat_tv_buying_int_lst  #+ ['locationId', 'platformId']
big_tv_buying_float_lst = config_tv_index.nat_tv_buying_float_lst


# In[ ]:





# In[13]:


"""
для каждого тип Медиа отдельный ключ tv / ra / od / pr - это префикс из Медиаскопа
Список параметров словарей ТВ Индекс для создания таблиц в БД и нормализации данных
Название таблицы / Список названий полей  в БД и типы данных / Список целочисденных полей
"""

big_tv_fact = {
    'simple': [big_tv_simple, big_tv_simple_vars_list, big_tv_simple_int_lst, big_tv_simple_float_lst],
    'buying': [big_tv_buying, big_tv_buying_vars_list, big_tv_buying_int_lst, big_tv_buying_float_lst],
}


# In[14]:


"""
словарь с характеристиками Объявлений
забираем через отчет Simple

пересоздаем пустую таблицу Справочников в БД
"""

big_tv_ad_dict = 'big_tv_ad_dict'

big_tv_ad_dict_vars_list = config_tv_index.nat_tv_ad_dict_vars_list

big_tv_ad_dict_int_lst = config_tv_index.nat_tv_ad_dict_int_lst


# In[15]:


"""
Словарь Место просмотра Big_TV 
1 - Дом / 2 - Дача / 4 - Вне дома
"""

big_tv_locations_dict = 'big_tv_locations_dict'

big_tv_locations_dict_vars_list = [
            'locationId tinyint',
            'locationName nvarchar(50)',
            'locationEname nvarchar(50)',
]

big_tv_locations_dict_int_lst = ['locationId']


# In[16]:


"""
Словарь Место просмотра Big_TV 
1 - ТВ / 2 - Десктоп / 3 - Мобайл
"""

big_tv_platforms_dict = 'big_tv_platforms_dict'

big_tv_platforms_dict_vars_list = [
            'platformId tinyint',
            'platformName nvarchar(50)',
            'platformEname nvarchar(50)',
]

big_tv_platforms_dict_int_lst = ['platformId']


# In[17]:


"""
Список словарей, которые НЕ требуют обновления
Они загружается только 1 раз при первой загрузке Проекта
"""

big_tv_default_dicts = {
    'locationId': [big_tv_locations_dict, big_tv_locations_dict_vars_list, big_tv_locations_dict_int_lst],
    'platformId': [big_tv_platforms_dict, big_tv_platforms_dict_vars_list, big_tv_platforms_dict_int_lst],

}

