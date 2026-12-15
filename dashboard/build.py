"""Сборка дашбордов Superset по описанию dashboard/spec.py и их импорт.

  python -m dashboard.build            # записать dashboard/bundle/*.yaml и bundle.zip и импортировать в Superset
  python -m dashboard.build --no-import

Выполняется в контейнере `tools` (compose run --rm tools python -m dashboard.build), откуда доступны PostgreSQL
(чтобы прочитать типы столбцов) и Superset. Каждый объект получает постоянный UUID, вычисленный из его имени,
поэтому повторная сборка перезаписывает те же наборы данных, графики и дашборды, а не создаёт копии.
"""

import io
import json
import os
import sys
import uuid
import zipfile
from pathlib import Path

import psycopg
import requests
import yaml

from dashboard import spec

HERE = Path(__file__).resolve().parent
OUT = HERE / "bundle"
NS = uuid.UUID("6f1c2d7e-3b1a-4c52-9a8e-2b9f0a7d5e11")
SUPERSET = os.environ.get("SUPERSET_URL", "http://superset:8088")
DB_NAME = "warehouse"
TEMPORAL = ("date", "timestamp", "time")


def uid(*parts) -> str:
    return str(uuid.uuid5(NS, "/".join(parts)))


def column_types(con, name, d) -> list[tuple[str, str]]:
    """(столбец, тип SQL) таблицы или запроса виртуального набора данных."""
    with con.cursor() as cur:
        if d.get("sql"):
            cur.execute(f"set search_path = {d['schema']}, public")  # как в Superset: схема набора данных
            cur.execute(f"create or replace temp view v_{name} as {d['sql']}")
            cur.execute("select column_name, data_type from information_schema.columns "
                        "where table_name = %s order by ordinal_position", (f"v_{name}",))
        else:
            cur.execute("select column_name, data_type from information_schema.columns "
                        "where table_schema = %s and table_name = %s order by ordinal_position", (d["schema"], name))
        rows = cur.fetchall()
    if not rows:
        raise SystemExit(f"dataset {name}: table or query not found")
    return rows


def dataset_yaml(name, d, types, db_uuid):
    verbose = d.get("cols", {})
    columns = [{
        "column_name": c, "verbose_name": verbose.get(c), "is_dttm": t.startswith(TEMPORAL), "is_active": True,
        "type": t.upper(), "advanced_data_type": None, "groupby": True, "filterable": True, "expression": None,
        "description": None, "python_date_format": None, "extra": {}} for c, t in types]
    metrics = [{
        "metric_name": m, "verbose_name": label, "metric_type": None, "expression": expr, "description": None,
        "d3format": fmt, "currency": None, "extra": {}, "warning_text": None}
        for m, (label, expr, fmt) in d.get("metrics", {}).items()]
    metrics.append({"metric_name": "count", "verbose_name": "Строк", "metric_type": "count", "expression": "COUNT(*)",
                    "description": None, "d3format": None, "currency": None, "extra": {}, "warning_text": None}) \
        if "count" not in d.get("metrics", {}) else None
    return {
        "table_name": name, "main_dttm_col": d.get("dttm"), "description": None, "default_endpoint": None,
        "offset": 0, "cache_timeout": None, "schema": d["schema"], "sql": d.get("sql"), "params": None,
        "template_params": None, "filter_select_enabled": True, "fetch_values_predicate": None, "extra": None,
        "normalize_columns": False, "always_filter_main_dttm": False, "uuid": uid("dataset", name),
        "metrics": metrics, "columns": columns, "version": "1.0.0", "database_uuid": db_uuid}


def chart_yaml(key, title, c):
    params = {"viz_type": c["viz"], **c["params"]}
    return {"slice_name": title, "description": None, "certified_by": None, "certification_details": None,
            "viz_type": c["viz"], "params": params, "query_context": None, "cache_timeout": None,
            "uuid": uid("chart", key), "version": "1.0.0", "dataset_uuid": uid("dataset", c["ds"])}


def layout(title, tabs):
    """JSON размещения Superset: ROOT -> TABS -> TAB -> ROW -> CHART/MARKDOWN."""
    pos = {"DASHBOARD_VERSION_KEY": "v2",
           "ROOT_ID": {"type": "ROOT", "id": "ROOT_ID", "children": ["TABS-main"]},
           "GRID_ID": {"type": "GRID", "id": "GRID_ID", "children": [], "parents": ["ROOT_ID"]},
           "HEADER_ID": {"type": "HEADER", "id": "HEADER_ID", "meta": {"text": title}},
           "TABS-main": {"type": "TABS", "id": "TABS-main", "children": [], "parents": ["ROOT_ID"], "meta": {}}}
    tab_ids = {}
    for t, (tab_title, rows) in enumerate(tabs):
        tab = f"TAB-{t}"
        tab_ids[tab_title] = tab
        pos["TABS-main"]["children"].append(tab)
        pos[tab] = {"type": "TAB", "id": tab, "children": [], "parents": ["ROOT_ID", "TABS-main"],
                    "meta": {"text": tab_title, "defaultText": "Tab title", "placeholder": "Tab title"}}
        for r, row in enumerate(rows):
            row_id = f"ROW-{t}-{r}"
            parents = ["ROOT_ID", "TABS-main", tab, row_id]
            pos[tab]["children"].append(row_id)
            pos[row_id] = {"type": "ROW", "id": row_id, "children": [], "parents": parents[:-1],
                           "meta": {"background": "BACKGROUND_TRANSPARENT"}}
            for i, item in enumerate(row):
                if isinstance(item, dict):  # текстовый блок (markdown)
                    node = f"MARKDOWN-{t}-{r}-{i}"
                    pos[node] = {"type": "MARKDOWN", "id": node, "children": [], "parents": parents,
                                 "meta": {"width": item["width"], "height": item["height"], "code": item["markdown"]}}
                else:
                    key, width, height = item
                    node = f"CHART-{key}"
                    pos[node] = {"type": "CHART", "id": node, "children": [], "parents": parents,
                                 "meta": {"width": width, "height": height, "chartId": 0,
                                          "sliceName": spec.CHARTS[key][0], "uuid": uid("chart", key)}}
                pos[row_id]["children"].append(node)
    return pos, tab_ids


def native_filters(tab_ids, defaults):
    out = []
    for f in spec.FILTERS:
        fid = "NATIVE_FILTER-" + uid("filter", f["name"])[:8]
        scope = {"rootPath": [tab_ids[f["tab"]]] if f.get("tab") else ["ROOT_ID"], "excluded": []}
        base = {"id": fid, "name": f["name"], "type": "NATIVE_FILTER", "description": "", "cascadeParentIds": [],
                "scope": scope, "chartsInScope": [], "tabsInScope": []}
        if f.get("type") == "filter_time":
            out.append({**base, "filterType": "filter_time", "targets": [{}], "controlValues": {},
                        "defaultDataMask": {"extraFormData": {}, "filterState": {}, "ownState": {}}})
            continue
        default = defaults.get(f["name"])
        mask = {"extraFormData": {}, "filterState": {}, "ownState": {}}
        if default:
            mask = {"extraFormData": {"filters": [{"col": f["column"], "op": "IN", "val": [default]}]},
                    "filterState": {"value": [default], "label": default}, "ownState": {}}
        out.append({**base, "filterType": "filter_select",
                    "targets": [{"datasetUuid": uid("dataset", f["ds"]), "column": {"name": f["column"]}}],
                    "controlValues": {"enableEmptyFilter": bool(default), "defaultToFirstItem": False,
                                      "multiSelect": f.get("multi", True), "searchAllOptions": not f.get("multi", True),
                                      "inverseSelection": False},
                    "defaultDataMask": mask})
    return out


def dashboard_yaml(title, slug, tabs, defaults, refresh=0, filters=True):
    pos, tab_ids = layout(title, tabs)
    meta = {"color_scheme": "supersetColors", "refresh_frequency": refresh, "expanded_slices": {}, "label_colors": {},
            "timed_refresh_immune_slices": [], "cross_filters_enabled": True, "default_filters": "{}",
            "chart_configuration": {}, "shared_label_colors": [], "color_scheme_domain": [],
            "native_filter_configuration": native_filters(tab_ids, defaults) if filters else []}
    return {"dashboard_title": title, "description": None, "css": "", "slug": slug, "certified_by": None,
            "certification_details": None, "published": True, "uuid": uid("dashboard", slug), "position": pos,
            "metadata": meta, "version": "1.0.0"}


def default_product(con):
    """Товар, который вкладка «Товар» показывает первым: товар с наибольшим числом отзывов среди подходящих под значение по умолчанию из описания."""
    want = next(f.get("default") for f in spec.FILTERS if f["name"] == "Товар")
    with con.cursor() as cur:
        cur.execute("select title from mart.product_aspect where title ilike %s group by title "
                    "order by max(n_reviews) desc limit 1", (want + "%",))
        row = cur.fetchone()
        if not row:
            cur.execute("select title from mart.product_aspect group by title order by max(n_reviews) desc limit 1")
            row = cur.fetchone()
    return row[0] if row else None


def build():
    con = psycopg.connect(autocommit=True)  # параметры подключения из переменных окружения PG*
    db_uuid = uid("database", DB_NAME)
    files = {"metadata.yaml": {"version": "1.0.0", "type": "Dashboard", "timestamp": "2026-11-27T00:00:00+00:00"},
             f"databases/{DB_NAME}.yaml": {
                 "database_name": DB_NAME, "sqlalchemy_uri": f"postgresql+psycopg2://postgres:XXXXXXXXXX@postgres:5432/{DB_NAME}",
                 "cache_timeout": None, "expose_in_sqllab": True, "allow_run_async": False, "allow_ctas": False,
                 "allow_cvas": False, "allow_dml": False, "allow_file_upload": False,
                 "extra": {"allows_virtual_table_explore": True}, "impersonate_user": False, "uuid": db_uuid,
                 "version": "1.0.0"}}
    for name, d in spec.DATASETS.items():
        files[f"datasets/{DB_NAME}/{name}.yaml"] = dataset_yaml(name, d, column_types(con, name, d), db_uuid)
    for key, (title, c) in spec.CHARTS.items():
        files[f"charts/{key}.yaml"] = chart_yaml(key, title, c)
    defaults = {"Товар": default_product(con)}
    files["dashboards/main.yaml"] = dashboard_yaml("Почему у игры такая оценка: отзывы Amazon", "reviews", spec.TABS, defaults)
    files["dashboards/stream.yaml"] = dashboard_yaml("Поток отзывов (Kafka)", "stream", spec.STREAM_TABS, {},
                                                     refresh=10, filters=False)
    OUT.mkdir(exist_ok=True)
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for path, content in files.items():
            text = yaml.safe_dump(content, allow_unicode=True, sort_keys=False)
            z.writestr(f"bundle/{path}", text)
            (OUT / path).parent.mkdir(parents=True, exist_ok=True)
            (OUT / path).write_text(text)
    (HERE / "bundle.zip").write_bytes(buf.getvalue())
    print(f"{len(spec.DATASETS)} datasets, {len(spec.CHARTS)} charts, 2 dashboards; default product: {defaults['Товар']}")
    return buf.getvalue()


def sub_bundle(data: bytes, kind: str, folders: tuple[str, ...]) -> bytes:
    """Тот же архив с другим типом в metadata.yaml и только с указанными папками."""
    src, buf = zipfile.ZipFile(io.BytesIO(data)), io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for name in src.namelist():
            path = name.split("/", 1)[1]
            if path == "metadata.yaml":
                z.writestr(name, src.read(name).decode().replace("type: Dashboard", f"type: {kind}"))
            elif path.startswith(folders):
                z.writestr(name, src.read(name))
    return buf.getvalue()


def import_bundle(data: bytes):
    s = requests.Session()
    r = s.post(f"{SUPERSET}/api/v1/security/login", json={
        "username": "admin", "password": os.environ["SUPERSET_ADMIN_PASSWORD"], "provider": "db", "refresh": True})
    r.raise_for_status()
    s.headers["Authorization"] = f"Bearer {r.json()['access_token']}"
    passwords = json.dumps({f"databases/{DB_NAME}.yaml": os.environ["PGPASSWORD"]})
    # Импорт дашборда не перезаписывает уже существующие наборы данных и графики, поэтому они импортируются отдельно.
    for api, bundle in (("dataset", sub_bundle(data, "SqlaTable", ("databases/", "datasets/"))),
                        ("chart", sub_bundle(data, "Slice", ("databases/", "datasets/", "charts/"))),
                        ("dashboard", data)):
        r = s.post(f"{SUPERSET}/api/v1/{api}/import/", files={"formData": ("bundle.zip", bundle, "application/zip")},
                   data={"overwrite": "true", "passwords": passwords})
        print(f"import {api}:", r.status_code, r.text[:500])
        r.raise_for_status()
    dash = s.get(f"{SUPERSET}/api/v1/dashboard/", params={"q": "(page_size:50)"}).json()["result"]
    for d in dash:
        print(f"dashboard {d['id']}: {d['dashboard_title']} -> /superset/dashboard/{d['slug'] or d['id']}/")


if __name__ == "__main__":
    bundle = build()
    if "--no-import" not in sys.argv:
        import_bundle(bundle)
