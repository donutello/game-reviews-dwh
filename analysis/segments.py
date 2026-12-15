"""Многомерная статистика по профилям аспектов товаров.

Каждый товар, у которого не меньше 50 отзывов с предсказаниями, описан 32 числами: долей его отзывов, которые
ругают / хвалят каждый из 16 аспектов.
- Факторный анализ (вращение варимакс) сводит их к 3 скрытым факторам;
- k-средних делит товары на группы в пространстве факторов, k выбирается по коэффициенту силуэта;
- линейный дискриминантный анализ показывает, какие аспекты отличают товары с оценкой ниже 3,5 от остальных.
Результаты пишутся в analysis.product_segments, analysis.segment_factors и analysis.discriminant.
"""

import json

import numpy as np
import psycopg
from sklearn.cluster import KMeans
from sklearn.decomposition import FactorAnalysis
from sklearn.discriminant_analysis import LinearDiscriminantAnalysis
from sklearn.metrics import silhouette_score
from sklearn.preprocessing import StandardScaler

MIN_REVIEWS = 50
POL = {"neg": "−", "pos": "+"}

with psycopg.connect() as con:
    rows = con.execute(f"""
        select p.product_hk, p.n_predicted, p.avg_rating, a.aspect_id, a.aspect_ru, p.polarity, p.share
        from mart.product_aspect p join core.dim_aspect a using (aspect_id)
        where p.n_predicted >= {MIN_REVIEWS} order by p.product_hk, a.aspect_id, p.polarity""").fetchall()

products, features, info = {}, {}, {}
for hk, n, rating, aid, name, pol, share in rows:
    products.setdefault(hk, {})[(aid, pol)] = share
    features[(aid, pol)] = f"{name} {POL[pol]}"
    info[hk] = (n, float(rating) if rating is not None else None)
keys = sorted(features)
hks = [hk for hk in products if info[hk][1] is not None]
x = np.array([[products[hk].get(k, 0.0) for k in keys] for hk in hks])
z = StandardScaler().fit_transform(x)

fa = FactorAnalysis(n_components=3, rotation="varimax", random_state=0).fit(z)
scores = fa.transform(z)
loadings = fa.components_  # фактор x признак

sil = {}
for k in range(3, 9):
    labels = KMeans(n_clusters=k, n_init=10, random_state=0).fit_predict(scores)
    sil[k] = silhouette_score(scores, labels, sample_size=min(5000, len(scores)), random_state=0)
best_k = max(sil, key=sil.get)
km = KMeans(n_clusters=best_k, n_init=10, random_state=0).fit(scores)


def cluster_name(c):
    """Название — по признакам, которые в кластере сильнее всего выше среднего."""
    mean = z[km.labels_ == c].mean(0)
    top = [features[keys[i]] for i in np.argsort(-mean)[:2] if mean[i] > 0.3]
    return f"{c + 1}: " + (", ".join(top) if top else "без выраженных особенностей")


names = {c: cluster_name(c) for c in range(best_k)}

low = np.array([info[hk][1] < 3.5 for hk in hks])
lda = LinearDiscriminantAnalysis().fit(z, low)
lda_acc = float(lda.score(z, low))

with psycopg.connect() as con:
    con.execute("truncate analysis.product_segments, analysis.segment_factors, analysis.discriminant")
    with con.cursor() as cur:
        cur.executemany("insert into analysis.product_segments values (%s, %s, %s, %s, %s, %s, %s, %s)", [
            (hk, info[hk][0], info[hk][1], *map(float, scores[i]), int(km.labels_[i]), names[int(km.labels_[i])])
            for i, hk in enumerate(hks)])
        cur.executemany("insert into analysis.segment_factors values (%s, %s, %s)", [
            (f"Фактор {f + 1}", features[k], float(loadings[f, j])) for f in range(3) for j, k in enumerate(keys)])
        cur.executemany("insert into analysis.discriminant values (%s, %s, %s, %s, %s)", [
            (features[k].rsplit(" ", 1)[0], "Недовольство" if k[1] == "neg" else "Похвала", float(lda.coef_[0, j]),
             float(x[low, j].mean()), float(x[~low, j].mean())) for j, k in enumerate(keys)])
        cur.execute("insert into meta.load_log values (now(), 'segments', %s)", (json.dumps({
            "products": len(hks), "features": len(keys), "silhouette": {k: round(v, 3) for k, v in sil.items()},
            "k": best_k, "lda_accuracy": round(lda_acc, 3), "low_rated_share": round(float(low.mean()), 3),
            "clusters": {names[c]: int((km.labels_ == c).sum()) for c in range(best_k)},
            "top_loadings": {f"Фактор {f + 1}": [features[keys[i]] for i in np.argsort(-np.abs(loadings[f]))[:4]]
                             for f in range(3)}}, ensure_ascii=False),))
print(f"{len(hks)} products, k={best_k} (silhouette {sil[best_k]:.3f}), LDA accuracy {lda_acc:.3f}")
for c in range(best_k):
    print(names[c], int((km.labels_ == c).sum()))
