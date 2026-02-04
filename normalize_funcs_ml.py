#!/usr/bin/env python
# coding: utf-8

# In[1]:


import os
import pandas as pd
import numpy as np
import re
from datetime import datetime

from sklearn.model_selection import train_test_split

from config_ml import scip_cols, df_approve_cols

np.object = np.object_


# In[2]:


# создаем функция, чтобы забрать из поля с датой - год
def parse_year(text):
    year = None
    # мы предполагаем, что всего может быть 3 разделителя
    sign_lst = ['.', '/', '-']
    # если в поле дата написано, что-то не понятное, дальше не обрабатываем и возвращаем None
    # иначе запускаем логику проверки даты
    if len(str(text))>7:
        for sign in sign_lst:
            # если разделителя НЕТ в дате, мы получим индекс -1, в этом случае цикл уходит на след. круг
            idx = text.find(sign)
            # если разделитель присутствует в дате, запускаем логику парсинга года
            if idx > 0:
                # если дата начинается с года, например 2025.01.01
                # забираем первые 4 символа
                if idx==4:
                    year = text[:4]
                # некоторые даты могут быть представлены в формате 3/20/1997 или 01-01-2023
                # в этом случае находим первое вхождение символа в текст с конца
                # и от него уже забираем все
                else:
                    idx = text.rfind(sign)
                    year = text[idx+1:]

    return year


# In[ ]:


# для того, чтобы закодировать описание Объявления и его название будем использовать TF-IDF
# но для этого нужно очистить текст от не нужных знаков
def text_cleaning(base_text):
    if base_text:
        base_text = str(base_text)
        new_text = re.sub('[!–"—#$%&;()*+,-./:;<=>?@\\^_`{|}~«»]+', ' ', base_text)
        new_text = re.sub(r'\[\]', ' ', new_text)
        new_text = re.sub("'", '', new_text)
        new_text = re.sub(' +', ' ', new_text)
        new_text = new_text.strip()
    else:
        new_text = 'unknown'
    return new_text


# In[ ]:


"""
Функция на вход принимает 
- датаФрейм 
- mean_cols - список полей, к которым применить Mean Target Encoding
- one_hot_cols - список полей, к которым применить One Hot Encoding
- text_cols - текстовые поля, в которых нужно убрать все знаки препинания
"""

def learning_normalization(df, mean_cols=None, one_hot_cols=None, text_cols=None, scip_cols=[]):
    # приводим дату публикации ролика к типу дата время
    df['year'] = df['adFirstIssueDate'].apply(parse_year)
    # чтобы заполнить пропуски - находим год с наибольшим кол-во записей
    # его берем за основу и заполняем пустые значения этим номером года
    most_popular_year = df['year'].value_counts().index[0]
    # если по каким-то причинам нет значения самого популярного года
    # берем прошлый год
    if not most_popular_year:
        most_popular_year = datetime.now().year - 1
    df['year'] = df['year'].fillna(most_popular_year)
    df['year'] = df['year'].astype('int')

    # удаляем лишние поля
    df = df.drop(['adFirstIssueDate'], axis=1)
    # приводим все в нижний регистр
    # # создаем список категориальных колонок
    categorical_cols = df.loc[:,df.dtypes==np.object].columns
    for col in categorical_cols:
        df[col] = df[col].str.lower().str.strip()
        df[col] = df[col].str.replace(r'n/a', 'unknown')
        df[col] = df[col].str.replace('none', 'unknown')
        df[col] = df[col].fillna('unknown')
        if col not in scip_cols:
            df[col] = df[col].apply(text_cleaning)

    df = df.rename(columns={'cleaning_flag': 'target'})
    df['target'] = df['target'].astype('int')

    # # создаем список категориальных колонок, но с числовым значением
    numeric_cols = df.loc[:,df.dtypes!=np.object].columns

    # заново определеяем категориальные и вещественные поля, т.к. в процессе нормализации
    # мы могли удалить некоторые из тех, что были изначально
    categorical_cols = df.loc[:,df.dtypes==np.object].columns
    for col in categorical_cols:
        df[col] = df[col].fillna('unknown')


    numeric_cols = df.loc[:,df.dtypes==np.object].columns
    for col in numeric_cols:
        df[col] = df[col].fillna(0)

    return df


# In[3]:


"""
# функция для того, чтобы разбить / склеить датаФрейм
# df - на вход принимает датаФрейм, делает его копию и разбивает или соединяет его в зависимости от выбранного флага
# target_col - название поля, в котором содержится таргет
# media_type - при необходимости можем указать название медиа и разбить по ним - tv, ooutdoor, radio, press
# flag - что нужно сделать с датаФреймом
# - target - отделить таргет от основных данных, возвращает 2 датаФрейма - X - данные БЕЗ таргета / Y - только таргет
# - split - разбить датаФрейм на тренировочную и тестовую выборки, возвращает 4 датаФрейма - X_train, X_test, Y_train, Y_test
# join - склеивает статистику и таргет и возвращает 2 датаФрейма - тренировочный и тестовый - True / False
media_key='drop' / 'save' - удалить или оставить media_key_id
# drop_media - если нам нужно просто получить датаФрейм по отдельному медиа
# test_size - доля тестовой выборки. По умолчанию 0.2
# shuffle - перемешать выборку. по умолчанию True
# stratify - по умолчению None, но можно передать в нее Таргет. 
# Этот параметр стратификации выполняет разделение таким образом, что доля значений в полученной выборке будет такой же, 
# как доля значений, предоставленных параметром стратификации.
# БЕЗ разбивки на трейн и тест, НО с отделенным таргетом, в этом случае указываем drop_media=True
"""
def get_split_join_df(df, target_col='target', media_type=None, flag='target', join=False, drop_media=False, test_size=0.2, 
                      media_key='drop', shuffle=True, stratify_flag=False):
    # если указано название медиа, то сразу отфильтровываем входящий датаФрейм

    if media_type:
        copy_df = df[df['media_type']==media_type].copy()


    else:
        copy_df = df.copy()

    if drop_media:
        copy_df = copy_df.drop('media_type', axis=1)

    if flag=='target':
        X = copy_df.drop(target_col, axis=1)
        if media_type: 
            if media_key=='drop':
                X = X.drop(['media_key_id'], axis=1)
            if media_type in ['od', 'pr', 'ra']:
                if ('audioSloganName' or 'videoSloganName') in X.columns:
                    X = X.drop(['audioSloganName', 'videoSloganName'], axis=1)

        Y = copy_df[target_col]
        return X, Y

    if flag=='split':
        # создаем рекурсию - вызываем эту же функцию, чтобы от датаФрейма Таргет
        X, Y = get_split_join_df(df, target_col=target_col, media_type=media_type, flag='target')

        stratify = Y if stratify_flag else None
        X_train, X_test, Y_train, Y_test = train_test_split(X, Y, test_size=test_size, random_state=42, shuffle=shuffle, stratify=stratify)


        # если флаг join==True, то склаеиваем статистику тренировочной выборки и тестовой с таргетами и возвращаем 2 датаФрейма
        if join:
            df_train = pd.concat((X_train, Y_train), axis=1)
            df_test = pd.concat((X_test, Y_test), axis=1)
            return df_train, df_test

        # если для разбивки датаФрейма мы передали значение media_type
        # значит мы хотим получить отдельные датаФреймы по каждому типу медиа
        # следовательно media_type - становится константой и от этого поля можно избавиться
        if media_type:
            X_train = X_train.drop(['media_type',], axis=1)
            X_test = X_test.drop(['media_type',], axis=1)
            if media_type!='tv':
                if ('audioSloganName' or 'videoSloganName') in X_train.columns:
                    X_train = X_train.drop(['audioSloganName', 'videoSloganName'], axis=1)
                if ('audioSloganName' or 'videoSloganName') in X_test.columns:
                    X_test = X_test.drop(['audioSloganName', 'videoSloganName'], axis=1)



        return X_train, X_test, Y_train, Y_test


# In[ ]:




