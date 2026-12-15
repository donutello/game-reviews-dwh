-- Каждая предсказанная вероятность лежит в [0, 1], а вероятности жалобы и похвалы по аспекту в сумме не больше 1.
select review_hk, model_run from {{ ref('sat_review_prediction') }} p
cross join lateral generate_subscripts(p.neg, 1) as i
where p.neg[i] < 0 or p.pos[i] < 0 or p.neg[i] + p.pos[i] > 1.0001
