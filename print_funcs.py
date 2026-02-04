#!/usr/bin/env python
# coding: utf-8

# In[3]:


import pandas as pd
import warnings
import numpy as np
from IPython.display import display

from sklearn.metrics import confusion_matrix, average_precision_score
from sklearn.metrics import precision_score, recall_score, f1_score, accuracy_score, precision_recall_curve, roc_curve, auc


import matplotlib.pyplot as plt
from matplotlib.ticker import MaxNLocator
import seaborn as sns
from tabulate import tabulate


from config import  db_name
from config_ml import all_media_query
from db_funcs import get_mssql_russian_chars


# In[ ]:


# Включаем отображение всех колонок
pd.set_option('display.max_columns', None)
# Задаем ширину столбцов по контенту
pd.set_option('display.max_colwidth', None)
pd.set_option('display.max_rows', None)

warnings.simplefilter(action='ignore', category=FutureWarning)
# убираем лишние предупреждения
pd.set_option('mode.chained_assignment', None)

sep_str = '*' * 50


# In[2]:


"""
# Функция для быстрого вывода на печать размеров датаФреймов 
# исходного и после разделения
# нам нужно понять - все ли хорошо? Размер исходного совпадает с размером после разделения?
# base_df - исходный НЕ разделенный на трейн и тест датаФрейм
# train_list_df - можно передать список тренировочных датаФреймов, например train_list_df = [tv_X_train, od_X_train, ra_X_train,  pr_X_train]
# test_list_df - список тестовых датаФреймов, например test_list_df = [tv_X_test, od_X_test, ra_X_test, pr_X_test]
# как показано - Y здесь НЕ НУЖЕН, т.к. нас интересует только кол-во строк
"""
def print_base_train_test(base_df, train_list_df=list(), test_list_df=None):
    base_shape = base_df.shape[0]
    print(f'Общий размер дата фрейма: {base_shape}')
    if train_list_df:
        train_shape = 0
        test_shape = 0
        for i in range(len(train_list_df)):
            train_shape += train_list_df[i].shape[0]
            if test_list_df:
                test_shape += test_list_df[i].shape[0]

        print(f'Тренировочная: {train_shape} / Тестовая: {test_shape}')
        print(base_shape==(train_shape+test_shape))


# In[2]:


"""
# пишем функцию для отрисовки функционала качества
# на вход она принимает
# pipe - обученная модель
# x_test, y_test - данные для замера
# flag - есть 2 варианта, что мы хотим от нашей модель
# - base - вернуть просто предсказание (predict)
# - proba - вернуть вероятность (predict_proba) - если мы меняем порог отсечения (говорим, что к 1 засчитывается результат
# предсказания, для которого вероятность, например больше 0,3
# threshold - по умолчанию None - это означает, что мы хотим узнать при каком значении threshold достигается лучший результат
# print - по умолчанию Печатаем. Но можем отключить печать результаттов и получить только сами результаты tn, fp, fn, tp
# мы можем передать конкретное значение threshold, например для расчета функционала ошибок на новых данных
# на выходе функция возвращает tn, fp, fn, tp
Ошибки: 
False Positive errors - сказали очищено, но на самом деле удалено 
False Negative errors - сказали удалено, но объявление очищено

Правильные ответы: 
True Negative - удаленные объявления
True Positive - очищенные


метрика F1 считается, как f1_scores = (1 + weight) * precision * recall / ((weight * precision) + recall)
weight - это вес, который регулирует баланс между precision и recall

При weight = 1 получаем стандартную F1-меру. 
Если weight < 1, то больший вес придаётся Precision (точность) — показывает, какая доля объектов, 
выделенных как положительные, действительно являются положительными.  Формула: Precision = TP / (TP + FP)
при weight > 1 — Recall (полнота) — измеряет долю верно предсказанных положительных случаев среди всех реальных положительных. 
Формула: Recall = TP / (TP + FN)

print_pr_recall - отрисовать precision recall кривую

print_roc_curve - чтобы отрисовать Roc кривую указываем True
"""
def print_confusion_matrix(pipe, x_test, y_test, 
                           flag='base', weight=1, threshold=None, 
                           print_pr_recall=False,
                           print_roc_curve=False, print_flag=True):
    if flag=='base':
        tn, fp, fn, tp = confusion_matrix(y_test, pipe.predict(x_test)).ravel()
    if flag=='proba' and not threshold:
        precision, recall, thresholds = precision_recall_curve(y_test, pipe.predict_proba(x_test)[:, 1])
        f1_scores = (1 + weight) * precision * recall / ((weight * precision) + recall)
        threshold = thresholds[np.argmax(f1_scores)]
        y_pred = (pipe.predict_proba(x_test)[:, 1] > threshold).astype('float')

        tn, fp, fn, tp = confusion_matrix(y_test, y_pred).ravel()

        print(f'Best F-score: {round(np.max(f1_scores), 2)}')
        print(f'Threshold: {threshold}')
        print()



    if flag=='proba' and threshold:
        y_pred = (pipe.predict_proba(x_test)[:, 1] > threshold).astype('float')
        tn, fp, fn, tp = confusion_matrix(y_test, y_pred).ravel()



    if print_flag:
        print(f'Всего объектов в выборке: {tn + fp + fn + tp}')
        print()
        print(f'Ошибки: {fp + fn}')
        if fp:
            print(f'False Positive errors (поставили 1, на самом деле 0): {fp}')
        if fn:
            print(f'False Negative errors (сказали удалено, но ошиблись): {fn}')
        print()
        print(f'Правильные ответы: {tn + tp}')
        if tn:
            print(f'True Negative (удаленные объявления): {tn}')
        if tp:
            print(f'True Positive (очищенные): {tp}')



    if print_roc_curve:

        fprs, tprs, thrs = roc_curve(y_test, pipe.predict_proba(x_test)[:, 1])
        roc_auc = auc(fprs, tprs)

        plt.plot(fprs, tprs, 'b', label='AUC=%0.2f'%roc_auc)
        plt.legend(loc='lower right')
        plt.plot([0, 1], [0, 1], 'r--')
        plt.ylabel('True positive rate')
        plt.xlabel('False positive rate')
        plt.grid(True)
        plt.show()


    if print_pr_recall:
        avg_pr_score = average_precision_score(y_test, y_pred)
        print(f'Average precision score: {avg_pr_score}')
        print()

        plt.plot(recall, precision, label='score')
        plt.xlabel('Recall')
        plt.ylabel('Precision')
        plt.legend()
        plt.show()


    return tn, fp, fn, tp


# In[3]:


"""
# функция для сравнения качества модели на тренировочных данных и новых
# считаем и отрисовываем метрики качества
# на вход она принимает
# pipe - обученная модель
# x_test, y_test - Тестовые данные для замера
# x_new, y_new - Новые данные, которые модель еще не видела
# flag - есть 2 варианта, что мы хотим от нашей модель
# - base - вернуть просто предсказание (predict)
# - proba - вернуть вероятность (predict_proba) - если мы меняем порог отсечения (говорим, что к 1 засчитывается результат
# предсказания, для которого вероятность, например больше 0,3
# threshold - новый порог отсечения
"""
def print_score_metrics(pipe, x_test, y_test, x_new, y_new, flag='base', threshold=None):
    if flag=='base':
        y_pred = pipe.predict(x_test)
        y_pred_new = pipe.predict(x_new)
    if flag=='proba' and threshold:
        y_pred = (pipe.predict_proba(x_test)[:, 1] > threshold).astype('float')
        y_pred_new = (pipe.predict_proba(x_new)[:, 1] > threshold).astype('float')

    print(f"""Accuracy - Общая доля правильных ответов 
    на тестовых данных: {accuracy_score(y_test, y_pred):.2%} / на новых данных: {accuracy_score(y_new, y_pred_new):.2%}""")
    print()
    print(f"""Precision - Точность - TP / TP+FP - из всех объявлений, которые мы сказали Очищены, действительно такие
    на тестовых данных: {precision_score(y_test, y_pred):.2%} / на новых данных: {precision_score(y_new, y_pred_new):.2%}""")
    print()
    print(f"""Recall - Полнота - TP / TP+FN - сколько мы нашли Очищенных объявлений из всех, которые являются таковыми
    на тестовых данных: {recall_score(y_test, y_pred):.2%} / на новых данных: {recall_score(y_new, y_pred_new):.2%}""")
    print()
    print(f"""F1 мера - баланс между Precision и Recall - 
    на тестовых данных: {f1_score(y_test, y_pred):.2%} / на новых данных: {f1_score(y_new, y_pred_new):.2%}""")


# In[ ]:


"""
# функция, чтобы посчитать ошибки в общем по всем типам медиа и вывести на печать итоговый результат по всему датаФрейму
# - pipe_lst - список с обученными моделями по каждому типу медиа
# - x_lst - список датаФреймов X в том же порядке, как идут обученные модели
# - y_lst - список датаФрйемов Таргетов в том же порядке, как идут обученные модели
"""
def print_total(pipe_lst, x_lst, y_lst):
    tn_lst = []
    fp_lst = []
    fn_lst = []
    tp_lst = []
    len_df = 0
    for i, pipe in enumerate(pipe_lst):
        tn, fp, fn, tp = confusion_matrix(y_lst[i], pipe.predict(x_lst[i])).ravel()
        tn_lst.append(tn)
        fp_lst.append(fp)
        fn_lst.append(fn)
        tp_lst.append(tp)

        len_df += x_lst[i].shape[0]

    tn = sum(tn_lst)
    fp = sum(fp_lst)
    fn = sum(fn_lst)
    tp = sum(tp_lst)

    accuracy = (tn + tp) / len_df
    precision = tp / (tp + fp)
    recall = tp / (tp + fn)
    f1 = (2 * precision * recall) / (precision + recall)
    errors = fp + fn

    print(f'Всего объвлений: {len_df}')
    print()
    print(f'Ошибки: {errors}')
    if fp:
        print(f'False Positive errors (поставили 1, на самом деле 0): {fp}')
    if fn:
        print(f'False Negative errors (сказали удалено, но ошиблись): {fn}')
    print()
    print(f'Accuracy - Общая доля правильных ответов: {accuracy:.2%}')
    print(f'Precision - из всех объявлений, которые мы сказали Очищены, действительно такие: {precision:.2%}')
    print(f'Recall - Полнота -сколько мы нашли Очищенных объявлений из всех, которые являются таковыми: {recall:.2%}')
    print(f'F1 мера - баланс между Precision и Recall: {f1:.2%}')


# In[ ]:





# In[ ]:


"""
Функция разбивает проверочный датаФрейм с полем предсказанием и ошибкой на 2 датаФрейма
- датаФрейм только строки с ошибкой
- датаФрейм без ошибок (когда предсказание равно таргету)


Параметры функции
- df - датаФрейм с с полем предсказанием и ошибкой
- error_col - название поля, в котором содержится ошибка
"""
def get_split_errors(df, error_col='error'):
    df_0_errors = df[df[error_col]==0]
    df_1_errors = df[df[error_col]==1]

    return df_0_errors, df_1_errors


# In[ ]:


""" создаем функцию, которая может выполнять несколько вариантов действий
1. Добавить к проверочному датаФрйему поле с предсказанием и ошибкой
2. Разбить проверочный датаФрейм с полем предсказанием и ошибкой на 2 датаФрейма
- датаФрейм только строки с ошибкой
- датаФрейм без ошибок (когда предсказание равно таргету)
На вход принимает след. параметры
- pipe - обученная модель
- df_X_new - датаФрейм без таргета
- df_Y_new - только таргет
- target_col - название поля, в котором находится таргет. По умолчанию 'target'
- stplit_flag - вернуть разбивку на 2 датаФрейма с ошибками по отдельности
    - flag=False - по умолчанию. Вернет 1 датаФрейм с предсказанием и ошибкой
    - flag=True - Разбить проверочный датаФрейм с полем предсказанием и ошибкой на 2 датаФрейма
"""
def get_df_pred(pipe, df_X_new, df_Y_new, target_col:str='target', stplit_flag:bool=False):
    df_new = pd.concat([df_X_new, df_Y_new], axis=1)
    df_new['y_pred'] = pipe.predict(df_X_new)
    df_new['error'] = (df_new[target_col]==df_new['y_pred'])*1

    if stplit_flag:
        df_0_errors, df_1_errors = get_split_errors(df_new)       
        return df_0_errors, df_1_errors

    return df_new


# In[ ]:


"""
Создаем функцию, которая визуализирует ТОП 10 категорий с ошибками 0 и 1
и при необходимости выводит в таблице 
распределение ошибок по заданной категории
- df_only_error - датаФрейм только с ошибками
- groupping_col - название поля (категории), по которому нам нужно визуализировать распределение ошибки. Вывод в виде гистограммы
- target - название поля с тагретом. По умолчанию target
- join_group_target - флаг, который добавляет таргет в условие группировки. Это означает в некоторых случаях (например бинарная классификация
    нам нужно при группировки датаФрейма передать таргет в поля группировки
    df_TV_errors_new[df_TV_errors_new['target']==0].groupby(['articleList4Name'])['target'].agg(['count'])
    в этом случае используется join_group_target=True - установлен по умолчанию
    Но если мы используем линейную регрессию и предсказываем вещественное число, то такая группировка не нужна и ставим False
- split_pred_col - название поля, в котором находится предикт. если мы передаем датаФрейм только с ошибками и нам нужно отделить
неправильные предсказания 0 от 1, то по этому полю мы и определяем
- print_table_flag - после визуализации распечатать таблицу 
    - union - распечатать объединенную таблицу. Используется по умолчанию
    - single - распечатьать отдельные таблицы для каждого типа ошибки 
"""
def print_cat_error(df_only_error, groupping_col:str, target:str='error', 
                    join_group_target:bool=True, split_pred_col:str='y_pred',
                    print_table_flag:str='union'):
    # исходя из указанного флага формируем список полей, которые используем при группировке
    grouping_lst = [groupping_col, target] if join_group_target else [groupping_col]
    # разбиваем датаФрейм только с ошибками на 2 датаФрейма
    # с ошибками 0 и ошибками 1
    tmp_df_0, tmp_df_1 = get_split_errors(df_only_error, error_col=split_pred_col)

    # ТОП 10 - сказали Очищенно, а оно удалено - tmp_df_1
    # отсортируем получишвшися датаФрейм по убыванию - от самого большого кол-ва ошибок к меньшему
    tmp_df_1 = tmp_df_1.groupby(grouping_lst)[target].agg(['count']).sort_values(by=['count'], ascending=False).reset_index()
    # оставим ТОП 10 строк с ошибками
    tmp_df_1 = tmp_df_1.head(10)
    # название категории может быть очень длинным, поэтому будем выводить первые 20 символов
    tmp_df_1[groupping_col] = tmp_df_1[groupping_col].astype('str').str[:20]
    # но это может привести к тому, что уникальное название категории из-за такого сокращения может повторится
    # для этого искусственно создадим спец. индекс, который добавим к названию и вернем ему уникальность
    tmp_df_1 = tmp_df_1.reset_index()
    # создаем грантированную уникальность названия
    tmp_df_1[groupping_col] = tmp_df_1.apply(lambda x: f"{x[groupping_col]}_{x['index']}", axis=1)

    # создаем общее полотно для отрисовки гистограмм
    fig = plt.figure()
    fig.set_size_inches(10, 7)

    # ТОП 10 - сказали Очищенно, а оно удалено
    # инициализируем первый блок визуализации
    ax1 = fig.add_subplot(2, 2, 1)
    ax1.set_title(f'{groupping_col}', fontsize=7)
    ax1.xaxis.set_major_locator(MaxNLocator(integer=True)) 
    # чтобы отсортировать значения на гисограмме по убыванию необходимо сделать некоторый трюк
    # - в параметр width - передаеем список значений отсортированный от меньшего к большему
    # - а затем ставим обратный порядок на уровне визуализации ax1.invert_yaxis()
    plt.barh(y=tmp_df_1[groupping_col], width=sorted(tmp_df_1['count'], reverse=True))
    ax1.invert_yaxis()
    # для того, чтобы добавить подпись к каждому стобику на гистограмме
    # переберем через цикл все значения подписей и выведем их
    val_lst = list(tmp_df_1['count'])
    for index, value in enumerate(val_lst):  
        plt.text(value, index, str(value), va='baseline', color='black', backgroundcolor='yellow', fontsize=7)

    plt.yticks(fontsize=7)
    plt.xlabel('ТОП 10 - сказали Очищенно, а оно удалено', fontsize=7)
    plt.grid()



    # ТОП 10 - сказали Удалено, а оно очищенно - tmp_df_0
    # отсортируем получишвшися датаФрейм по убыванию - от самого большого кол-ва ошибок к меньшему
    tmp_df_0 = tmp_df_0.groupby(grouping_lst)[target].agg(['count']).sort_values(by=['count'], ascending=False).reset_index()
    # оставим ТОП 10 строк с ошибками
    tmp_df_0 = tmp_df_0.head(10)
    # название категории может быть оченьдлинным, поэтому будем выводить первые 20 символов
    tmp_df_0[groupping_col] = tmp_df_0[groupping_col].astype('str').str[:20]
    # но это может привести к тому, что уникальное название категории из-за такого сокращения может повторится
    # для этого искусственно создадим спец. индекс, который добавим к названию и вернем ему уникальность
    tmp_df_0 = tmp_df_0.reset_index()
    # создаем грантированную уникальность названия
    tmp_df_0[groupping_col] = tmp_df_0.apply(lambda x: f"{x[groupping_col]}_{x['index']}", axis=1)

    ax2 = fig.add_subplot(2, 2, 2)
    ax2.set_title(f'{groupping_col}', fontsize=7)
    ax2.xaxis.set_major_locator(MaxNLocator(integer=True))

    # чтобы отсортировать значения на гисограмме по убыванию необходимо сделать некоторый трюк
    # - в параметр width - передаеем список значений отсортированный от меньшего к большему
    # - а замтем ставим обратный порядок на уровне визуализации ax1.invert_yaxis()
    plt.barh(y=tmp_df_0[groupping_col], width=sorted(tmp_df_0['count'], reverse=True), color='red')
    ax2.invert_yaxis()

    # для того, чтобы добавить подпись к каждому стобику на гистограмме
    # переберем через цикл все значения подписей и выведем их
    val_lst = list(tmp_df_0['count'])
    for index, value in enumerate(val_lst):  
        plt.text(value, index, str(value),  va='baseline', color='black', backgroundcolor='yellow', fontsize=7)

    plt.yticks(fontsize=7)
    plt.xlabel('ТОП 10 - сказали Удалено, а оно очищенно', fontsize=7)
    fig.tight_layout(pad=4.0)
    plt.grid()
    plt.show()

    if print_table_flag=='union':
        pivot_df = pd.concat([tmp_df_1, tmp_df_0], axis=1).fillna(0).reset_index(drop=True)
        print(tabulate(pivot_df, headers='keys', tablefmt='psql'))
        print()
        print()
        print(sep_str)

    # if print_table_flag=='single':
    #     cm = sns.light_palette('red', as_cmap=True)
    #     display(tmp_df_1.style.background_gradient(cmap=cm, subset=['count']))
    #     display(tmp_df_0.style.background_gradient(cmap=cm, subset=['count']))


# In[ ]:


"""
Функция показывает 2 гистограммы и таблицу ТОП 10 ошибок в разбивке по выбранным категориям
- check_df - датаФрейм по всем медиа, в котором остались только строчки с ошибками
- media (tv, od, ra, pr) - тип медиа, который оставить в датаФрейме
- target - название поля с таргетом
- check_list - список полей, по которым вывести гистограммы
"""
def check_one_media(check_df, media='tv', target='ml_pred', check_list=['advertiserListName', 'brandListName', 'articleList2Name']):
    # приводим тип медиа к верхнему регистру
    media = media.upper()
    # оставляем в датаФрейме только нужное медиа
    df = check_df[(check_df['media_type']==media) & (check_df['check']==0)]
    # считаем 2 типа ошибок
    # False Positive errors - сказали очищено, но на самом деле удалено 
    # False Negative errors - сказали удалено, но объявление очищено
    tn, fp, fn, tp = confusion_matrix(df['cleaning_flag'], df['ml_pred']).ravel()

    print(f'Всего объектов в выборке: {tn + fp + fn + tp}')
    print()
    print(f'Ошибки: {fp + fn}')
    if fp:
        print(f'False Positive errors (поставили 1, на самом деле 0): {fp}')
    if fn:
        print(f'False Negative errors (сказали удалено, но ошиблись): {fn}')

    # для отрисовки гистограммы оставляем только нужные поля
    df = df[['media_key_id', 'ml_pred', 'check']]

    # создаем список уникальных ИД, которые хотим получить из БД
    # на всякий случай пропускаем через set, чтобы исключить дубли
    unique_id_tup = list(set(df['media_key_id']))
    if unique_id_tup:
        # если кол-во ИД равно 1, мы НЕ будем использовать обычный Тюпл
        if len(unique_id_tup)==1:
            unique_id_tup = f"media_key_id=('{unique_id_tup[0]}')"
        # если объявлений больше , то преобразуем set в tuple
        else:
            unique_id_tup = f"media_key_id in {tuple(unique_id_tup)}"
    # формируем запрос 
    query = f'{all_media_query['list_name']} and {unique_id_tup}'

    """
    забираем данные из БД для обучения модели
    берем только те параметры, которые отдает Медиаскоп
    по всем медиа (объединяем в одну таблицу данные из Медиаинвестиций и ТВ индекс)
    """
    df_full = get_mssql_russian_chars(db_name, query=query)
    # к нашему датаФрейму с ошибками добавляем датаФрейм из БД с характеристиками объявлений
    df = df.merge(df_full, how='left', left_on=['media_key_id'], right_on=['media_key_id'])
    # проходим через цикл по списку полей для отрисовки ТОП 10 гистограмм
    for col in check_list:
        print_cat_error(df, groupping_col=col, target=target, print_table_flag='union')


# In[3]:


"""
Функция показывает гистограмму по 1 выбранному параметру  с разбивкой  по Очищенным и удаленным объявлениям


- check_df - датаФрейм по всем медиа, либо по 1 конкретному
- media_type - если False, то датаФрейм не фильтруется, можно указать конкретное медиа - tv, od, ra, pr, который оставить в датаФрейме
- grouped_col - название поля, по которому сделать группировку
- target - название поля с таргетом
- top - ТОП в разбивке по выбранным категориям
"""
def eda_check_df(check_df:pd.DataFrame, media_type=False, grouped_col:str='media_type', target:str='target', top:int=10):
    if media_type:
        check_df = check_df[check_df['media_type'].str.lower()==media_type]
    # группируем по типам медиа и считаем кол-во ошибок и правильных предсказаний
    total_check = check_df.groupby([grouped_col, target]).agg(total=(target, 'count')).reset_index()

    # # # поворачиваем таблицу для более удобного восприятия
    # total_check = total_check.pivot(index=grouped_col, columns=target, values='total').reset_index()
    total_check = total_check.pivot(index=grouped_col, columns=target, values='total').reset_index()

    total_check.columns.name = None

    # # # переименовываем поля с ошибками и правильными предсказаниями
    total_check = total_check.rename(columns={0: 'exclude', 1: 'include'})



    total_check['exclude_pct'] = total_check['exclude'] /(total_check['exclude'] + total_check['include'])
    total_check['include_pct'] = total_check['include'] /(total_check['exclude'] + total_check['include'])
    total_check['total_pct'] = (total_check['exclude'] + total_check['include']) / check_df.shape[0]

    total_check = total_check.sort_values(by=['total_pct'], ascending=False)
    # # оставим ТОП строк
    total_check = total_check.head(top)

    data = np.array(total_check[[grouped_col, 'exclude', 'include']])
    labels = [item[0] for item in data]  
    values = np.array([item[1:] for item in data])

    x = np.arange(len(labels))  
    width = 0.35
    fig, ax = plt.subplots(figsize=(8, 6))

    for i in range(values.shape[1]):
        offset = values.shape[1] / 2 - 0.5
        bars = ax.bar(x + (i - offset) * width, values[:, i], width, label=['exclude', 'include'][i])
        ax.bar_label(bars, fmt='%d')

    ax.set_xticks(x)  # Позиции всех категорий
    ax.set_xticklabels(labels, rotation=90, fontsize=8)  # Подписи
    ax.set_xlabel(f'Категории {', '.join(labels[:15])}', fontsize=5)
    ax.set_ylabel('Кол-во объявлений')
    ax.set_title(f'Распределение удаленных и очищенных объявлений по {grouped_col}')
    # ax.set_yticks([0, 60000])
    ax.legend()
    plt.tight_layout()
    # plt.subplots_adjust(top=0.85)
    plt.show()

    styled = total_check.style.format({'exclude': '{:.0f}', 'include': '{:.0f}', 
                                       'exclude_pct': '{:.0%}', 'include_pct': '{:.0%}',
                                       'total_pct': '{:.2%}',})
    display(styled)


# In[2]:


"""
Функция разбмвает Листы на отдельные части по разделителю ;
- например для ИД 'OUTDOOR_178423 articleList3Name  = 'ТОРГОВЫЕ ОРГАНИЗАЦИИ; ШОКОЛАДНЫЕ ИЗДЕЛИЯ'
- после применения функции мы получим 2 строки для этой ИД
    OUTDOOR_178423	ТОРГОВЫЕ ОРГАНИЗАЦИИ
    OUTDOOR_178423	ШОКОЛАДНЫЕ ИЗДЕЛИЯ
далее при необходимости, можем сделать one_hot_encoding

df - исходный датаФрейм с данными
cat_col - название категориальной колонки, которую нужно разбить по разделителю
one_hot_df=True - возвращает датаФрейм с применненым one_hot_encoding
если укажем False, то вернется датаФрейм, где в 1 строке будет только ИД и 1 значение
"""
def get_one_hot_df(df:pd.DataFrame, cat_col:str, one_hot_df=True):
    # оставляем в исходном датаФрейме ИД и нужную колонку
    df_split = np.array(df[['media_key_id', cat_col]])
    # создаем временные списки, в которых сохраним повторяющийся ИД для каждого разбитого значения
    keys_lst = []
    cats_lst = []
    # проходим через цикл по датаФрейму
    for num, cat in enumerate(df_split):
        # разбиваем категорию по  разделителю
        tmp_cats = cat[1].split('; ')
        # для каждого разбитого значения дублируем ИД
        tmp_keys = [cat[0] for i in range(len(tmp_cats))]
        # собираем в итоговые списки
        keys_lst += tmp_keys
        cats_lst += tmp_cats
    # преобразуем итоговые списки в датаФрейм
    df_cats_split = pd.DataFrame({'media_key_id': keys_lst, f'split_{cat_col}': cats_lst})
    # если one hot encoding НЕ нужен, то возвращаем этот датаФрейм
    if not one_hot_df:
        return df_cats_split
    # добавляем one_hot_encoding
    df_one_hot = pd.get_dummies(df_cats_split, columns=[f'split_{cat_col}'], dtype=int, drop_first=True,  prefix='', prefix_sep = '')*1
    # сгруппируем по ИД и сложим значения из one_hot_encoding, таким образом убираем дубликаты строк
    df_one_hot = df_one_hot.groupby(['media_key_id']).sum().reset_index()

    return df_one_hot


# In[ ]:




