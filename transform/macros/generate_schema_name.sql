{#-
    Par défaut, dbt préfixe les schémas (« main_staging »).
    On veut des noms simples : « staging », « marts ».
-#}
{% macro generate_schema_name(custom_schema_name, node) -%}
    {{ custom_schema_name if custom_schema_name is not none else target.schema }}
{%- endmacro %}
