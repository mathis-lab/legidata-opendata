{# Schémas tels quels (staging, marts…) au lieu du préfixe dbt par défaut (public_staging). #}
{% macro generate_schema_name(custom_schema_name, node) -%}
    {{ custom_schema_name if custom_schema_name else target.schema }}
{%- endmacro %}
