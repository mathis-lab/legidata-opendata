{# division_lisible : libellé de la division visée par un amendement, harmonisé entre
   sources et législatures (« ARTICLE 12 BIS », « Article 12 bis » → « Article 12 bis » ;
   « Article PREMIER » → « Article 1er » ; « ETAT B », « ÉTAT B » → « État B »), pour que
   les statistiques et le filtre par article ne coupent pas un article en plusieurs.
   Une lettre finale isolée reste en capitale (« Article 12 A »). La mention finale d'un
   article (« Article 16 C (nouveau) », « Article 2 (supprimé) ») est retirée, comme sur les
   pages des textes : c'est un état de l'article, pas son nom. #}

{% macro division_lisible(col) -%}
(select case
    when x ~* '^[éÉeE]tat [a-z]$' then 'État ' || upper(right(x, 1))
    when a ~* '^article ' then 'Article ' || regexp_replace(
        case when a ~ ' [A-Z]$' then lower(substr(a, 9, length(a) - 9)) || right(a, 1)
             else lower(substr(a, 9)) end,
        '^(premier|1 ?er)\M', '1er')
    else x
 end
 from (select x, regexp_replace(x, '\s*\([^()]*\)$', '') as a
       from (select nullif(regexp_replace(trim({{ col }}), '\s+', ' ', 'g'), '') as x) n) m)
{%- endmacro %}

{# alinea_vise : premier numéro d'alinéa cité par un dispositif HTML (« Alinéa 4 »,
   « À l’alinéa 5, après… », entités comprises). Null si le dispositif n'en cite pas. #}

{% macro alinea_vise(col) -%}
substring(
    regexp_replace({{ col }}, '&(nbsp|#160|#xa0|#x00a0);', ' ', 'gi')
    from '(?i)alin(?:é|&eacute;|&#233;|&#xe9;|&#x00e9;|e)as?\s+(\d{1,4})')::int
{%- endmacro %}

{# cle_titre : titre de texte réduit pour comparer l'objet d'un scrutin au titre d'un
   document : minuscules sans accents ni ponctuation, sans la parenthèse finale
   (« (première lecture) ») ni la mention de transmission (« adoptée par le Sénat après
   engagement de la procédure accélérée »). #}

{% macro cle_titre(col) -%}
nullif(trim(regexp_replace(regexp_replace(regexp_replace(regexp_replace(
    translate(lower({{ col }}), 'àáâäãçèéêëìíîïñòóôöõùúûüýÿœ’‘`',
                                'aaaaaceeeeiiiinooooouuuuyyo'''''''),
    '\s*\(.*$', ''),
    '[^a-z0-9]+', ' ', 'g'),
    ' (adopte|modifie|rejete|transmis)e?s? par (l assemblee nationale|le senat)'
    || '( apres engagement de la procedure acceleree)?'
    || '( en (premiere|deuxieme|troisieme|nouvelle) lecture)?', '', 'g'),
    '\s+', ' ', 'g')), '')
{%- endmacro %}

{# nom_propre : nom de famille publié en capitales par le Sénat (« KHALIFÉ », « CARRÈRE-GÉE »)
   remis en casse de nom propre. Collation ICU : sous la collation C de la base, initcap ne
   connaît que l'ASCII et laissait « KhalifÉ ». #}

{% macro nom_propre(col) -%}
initcap(trim({{ col }}) collate "fr-x-icu")
{%- endmacro %}
