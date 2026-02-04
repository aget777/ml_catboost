#!/usr/bin/env python
# coding: utf-8

# In[1]:


import os
# указываем путь к основной папке с доступами
file_path = os.getcwd()

storage_folder = 'storage'
storage_path = os.path.join(file_path, storage_folder)


# файл с данными для обучения модели
train_test_file = 'new_train_test_data.csv'
new_data = 'new_data.csv'


# In[ ]:


# список полей, котрые нам нужны для модели
df_approve_cols = ['adName', 'adNotes', 'advertiserListName', 'brandListName', 'subbrandListName', 
'modelListName', 'articleList2Name', 'articleList3Name', 'articleList4Name', 'audioSloganName', 'videoSloganName', 'year', ]

text_cols = ['adName', 'adNotes', 'audioSloganName', 'videoSloganName', ]
not_tv_text_cols = ['adName', 'adNotes']
cat_cols = ['advertiserListName', 'brandListName', 'subbrandListName', 'modelListName', 'articleList2Name', 
            'articleList3Name', 'articleList4Name', 'year']

scip_cols = ['media_key_id', 'adFirstIssueDate']


# In[ ]:







# In[ ]:


# формируем список полей, для которых будет применяться MeanTargetEncoding
mean_cols = ['advertiserListName','brandListName', 'subbrandListName', 'modelListName', 'articleList2Name', 'articleList3Name', 'articleList4Name']
# формируем список полей, для которых будет применяться OneHotEncoding
one_hot_cols = ['year']
# поля с текстом, для которых нужно применить TF-IDF
tf_idf_cols = ['adNotes', 'adName']
# поля с сохраненными значениями TF-IDF
tf_idf_mean_cols = ['tf_idf_desc', 'tf_idf_adName']


# In[ ]:


"""
Запрос к БД, чтобы получить словарь с названиями категорий из Медиаскоп и флагом чистки
для обучения на нем модели ML
"""
all_media_query = {
    'list_name': 
    """
    select t4.media_key_id, t4.media_type, t4.adName, t4.adNotes, t4.advertiserListName, t4.brandListName, t4.subbrandListName, 
t4.modelListName, t4.articleList2Name, t4.articleList3Name, t4.articleList4Name,
t4.audioSloganName, t4.videoSloganName, t4.adFirstIssueDate, t4.cleaning_flag
    from (
select t3.media_key_id, t3.media_type, t3.adName, t3.adNotes, t3.advertiserListName, t3.brandListName, t3.subbrandListName, 
t3.modelListName, t3.articleList2Name, t3.articleList3Name, t3.articleList4Name,
t3.audioSloganName, t3.videoSloganName, t3.adFirstIssueDate, t3.cleaning_flag,
ROW_NUMBER() OVER (PARTITION BY t3.media_key_id ORDER BY t3.media_key_id DESC) as cnt from (
select t1.media_key_id, t1.media_type, t1.adName, t1.adNotes, t1.advertiserListName, t1.brandListName, t1.subbrandListName, 
t1.modelListName, t1.articleList2Name, t1.articleList3Name, t1.articleList4Name, 
t1.adSloganAudioName as audioSloganName, t1.adSloganVideoName as videoSloganName, t1.adFirstIssueDate, t1.cleaning_flag 
from tv_index_ad_dict_cats_name_view t1
union all
select t2.media_key_id, t2.media_type, t2.adName, t2.adNotes, t2.advertiserListName, t2.brandListName, t2.subbrandListName, 
t2.modelListName, t2.articleList2Name, t2.articleList3Name, t2.articleList4Name, t2.audioSloganName, t2.videoSloganName, 
t2.adFirstIssueDate, t2.cleaning_flag from adex_ad_dict_cats_name_view t2) t3)t4
where t4.cnt=1
    """,
}

