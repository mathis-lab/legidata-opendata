{# Lecture des XML d'origine.

   an_text : texte du premier nœud qui répond au chemin XPath, dans l'espace de noms de l'AN
   (préfixe `a`), sinon sans espace de noms : les jeux de la 14e législature (et quelques
   documents plus récents) n'en déclarent pas. Les entités (&amp;…) sont décodées. Vide → null.
   an_nodes : nœuds qui répondent au chemin, avec ou sans espace de noms.
   an_path : chemin XPath pour XMLTABLE, indifférent à l'espace de noms (local-name()), qui
   prend le premier nœud trouvé parmi plusieurs chemins (schémas de législatures différentes).
   Un seul passage du XML pour toutes les colonnes, au lieu d'un xpath() par champ.
   date_plausible : null hors de 1789 → l'an prochain (coquilles des sources : 0021, 2999…).
   tag_text : contenu d'une balise d'un XML DILA gardé en texte (regex, plus rapide qu'un
   cast en xml sur des millions de lignes ; les balises lues n'ont ni attribut ni enfant). #}

{% macro an_ns() -%}
    array[array['a', 'http://schemas.assemblee-nationale.fr/referentiel'],
          array['xsi', 'http://www.w3.org/2001/XMLSchema-instance']]
{%- endmacro %}

{% macro an_text(path, col='xml') -%}
    coalesce(
        nullif({{ unescape("(xpath('" ~ path ~ "/text()', " ~ col ~ ", " ~ an_ns() ~ "))[1]::text") }}, ''),
        nullif({{ unescape("(xpath('" ~ path | replace('a:', '') ~ "/text()', " ~ col ~ ", " ~ an_ns() ~ "))[1]::text") }}, ''))
{%- endmacro %}

{% macro an_nodes(path, col='xml') -%}
    xpath('{{ path }}|{{ path | replace('a:', '') }}', {{ col }}, {{ an_ns() }})
{%- endmacro %}

{% macro an_path(paths) -%}
    {%- set alternatives = [] -%}
    {%- for path in paths -%}
        {%- set steps = [] -%}
        {%- for step in path.split('/') -%}
            {%- do steps.append("*[local-name()=''" ~ step ~ "'']") -%}
        {%- endfor -%}
        {%- do alternatives.append(steps | join('/')) -%}
    {%- endfor -%}
    '({{ alternatives | join(' | ') }})[1]'
{%- endmacro %}

{% macro date_plausible(expr) -%}
    case when ({{ expr }}) between date '1789-01-01' and current_date + 365 then ({{ expr }}) end
{%- endmacro %}

{% macro tag_text(tag, col='xml') -%}
    nullif({{ unescape("substring(" ~ col ~ " from '<" ~ tag ~ ">([^<]*)</" ~ tag ~ ">')") }}, '')
{%- endmacro %}

{% macro unescape(expr) -%}
    replace(replace(replace(replace(replace({{ expr }},
        '&lt;', '<'), '&gt;', '>'), '&quot;', '"'), '&apos;', ''''), '&amp;', '&')
{%- endmacro %}
