#!/usr/bin/env python
# coding: utf-8

# In[1]:


import os
import pandas as pd
import warnings
import numpy as np
import re
from datetime import datetime, date, timedelta, time


from sklearn.compose import ColumnTransformer
from sklearn.feature_extraction.text import TfidfVectorizer, BaseEstimator,TransformerMixin
import itertools

import config

np.object = np.object_


# In[2]:


class CustomFunctionTransformer(BaseEstimator, TransformerMixin):

    def __init__(self,
                 mean_cols:list=list(), 
                 one_hot_cols:list=list(), 
                 tf_idf_cols:list=list(),
                 target_name:str='target', 
                 C:float=0.006):

        self.mean_cols = mean_cols
        self.one_hot_cols = one_hot_cols
        self.tf_idf_cols = tf_idf_cols
        self.target_name = 'target' #target_name
        self.C=C
        self.dict_of_tf_idf = dict()

    def fit(self, X, y):

        X_fit = X.copy()
        y_fit = y.copy()

        self.numeric_columns = [x for x in X_fit.columns if x not in set(self.mean_cols + self.one_hot_cols + self.tf_idf_cols)]

        X_with_target = pd.concat((X_fit, y_fit), axis=1)

        np.random.seed(42)
        def get_noise(x):
            return np.sum(x) / x.size + self.C * np.random.normal(loc = 0.0, scale = 1.0, size =1)[0]

        def get_tf_idf(df, tfidf, col_name='ad_description'):
        # для очистки описания объявлеий используем модель tfidf_desc
            tmp_df = pd.DataFrame(tfidf.transform([df[col_name]]).T.todense(), 
                                 index=tfidf.get_feature_names_out(),
                                 columns=['tfidf'])

            return np.mean(tmp_df[tmp_df.values>0])

        if self.one_hot_cols:
            ### Запомним все ohe колонки и их названия!
            self.ohe_names = {col : sorted([f"{col}_{value}" for value in X_with_target[col].unique()])
                              for col in self.one_hot_cols}

        if self.mean_cols:
            ### Посчитаем на валидации средние значения таргета
            self.dict_of_means = {col : X_with_target.groupby(col)[self.target_name].apply(get_noise)
                                  for col in self.mean_cols}

        if self.tf_idf_cols:
            for col in self.tf_idf_cols:
                tfidf = TfidfVectorizer()
                tfidf.fit(X_with_target[col])

                tmp_df_tfidf = X_with_target[[col]]
                tmp_df_tfidf['tf_idf'] = tmp_df_tfidf[[col]].apply(get_tf_idf, tfidf=tfidf, col_name=col, axis=1)
                self.dict_of_tf_idf[col] = tmp_df_tfidf.groupby(col)['tf_idf'].mean()

        return self

    def transform(self, X, y=None):

        X_ = X.copy()

        if self.one_hot_cols:
            for col in self.one_hot_cols:
                data_part = pd.get_dummies(X_[col], prefix=col, dtype=int, drop_first=True)
                data_part_cols = data_part.columns
                X_ = X_.drop(col, axis=1)
                X_ = pd.concat((X_, data_part), axis=1)

        if self.mean_cols:
            for col in self.mean_cols:
                X_[col] = X_[col].map(self.dict_of_means[col])
                mean_value = self.dict_of_means[col].values.mean()
                X_[col] = X_[col].fillna(mean_value)

        if self.tf_idf_cols:
            for col in self.tf_idf_cols:
                X_[col] = X_[col].map(self.dict_of_tf_idf[col])
                X_[col] = X_[col].fillna(0)

        if self.one_hot_cols:
            all_ohe = list(itertools.chain(*list(self.ohe_names.values())))

            missing_columns = [x 
                               for x in all_ohe
                               if x not in X_.columns
                               and
                               x not in self.numeric_columns]

            extra_columns = [x
                             for x in data_part_cols
                             if x not in all_ohe]

            ### Новые категории необходимо убрать
            X_ = X_.drop(extra_columns, axis=1)

            ### Отсутствующие категории (бинарные колонки)
            ### необходимо добавить: заполним их просто нулями

            if len(missing_columns) != 0:

                zeros = np.zeros((X_.shape[0], len(missing_columns)))
                zeros = pd.DataFrame(zeros,
                                     columns=missing_columns,
                                     index=X_.index)

                X_ = pd.concat((X_, zeros), axis=1)

        return X_[sorted(X_.columns)]

