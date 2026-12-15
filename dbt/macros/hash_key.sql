{# Хеш-ключ Data Vault: md5 от частей бизнес-ключа, соединённых через "|". #}
{% macro hash_key(cols) -%}
  md5({{ cols | join(" || '|' || ") }})
{%- endmacro %}
