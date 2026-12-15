-- Дашборд, вкладка «Качество модели»: качество каждого метода относительно эталонной панели на контрольной выборке.
select e.method,
       case
           when e.method like 'LLM-учитель qwen%%' then 'qwen (учитель)'
           when e.method like 'Нейросеть ModernBERT (основная%%' then 'ModernBERT (основная)'
           when e.method like '%%эксперимент: метки одного%%' then 'ModernBERT: 1 учитель'
           when e.method like '%%эксперимент: мягкие%%' then 'ModernBERT: 2 учителя'
           when e.method like 'Нейросеть DistilBERT%%' then 'DistilBERT'
           when e.method like 'TF-IDF%%qwen%%' then 'TF-IDF (метки qwen)'
           when e.method like 'TF-IDF%%консенсус%%' then 'TF-IDF (консенсус)'
           else regexp_replace(regexp_replace(e.method, '^LLM ', ''), '\s*\(.*\)$', '')
       end as method_short,
       e.model_run, e.aspect, coalesce(a.aspect_ru, 'Среднее по аспектам') as aspect_ru, e.polarity,
       case e.polarity when 'neg' then 'Недовольство' when 'pos' then 'Похвала' else 'Обе' end as polarity_ru,
       e.precision, e.recall, e.f1, e.support, e.evaluated_on, e.n
from {{ source('ml', 'model_eval') }} e
left join {{ ref('dim_aspect') }} a on a.aspect = e.aspect
