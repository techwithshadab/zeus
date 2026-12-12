{#-
  Crime category mapping from CPD `primary_type` (used by clean.crimes -> serving.area_crime_facts).

  violent  : HOMICIDE, CRIMINAL SEXUAL ASSAULT, ROBBERY, ASSAULT, BATTERY, KIDNAPPING,
             HUMAN TRAFFICKING
             (whole primary types — simple and aggravated assault/battery both count; this is
             broader than the FBI violent "index" crimes, which only count aggravated cases)
  property : BURGLARY, THEFT, MOTOR VEHICLE THEFT, ARSON, CRIMINAL DAMAGE
  other    : everything else (deceptive practice, narcotics, weapons violations, trespass,
             public peace, sex offense, stalking, etc.)
-#}
{% macro crime_category(primary_type) -%}
(case
    when upper(btrim({{ primary_type }})) in (
        'HOMICIDE', 'CRIMINAL SEXUAL ASSAULT', 'CRIM SEXUAL ASSAULT', 'ROBBERY', 'ASSAULT',
        'BATTERY', 'KIDNAPPING', 'HUMAN TRAFFICKING'
    ) then 'violent'
    when upper(btrim({{ primary_type }})) in (
        'BURGLARY', 'THEFT', 'MOTOR VEHICLE THEFT', 'ARSON', 'CRIMINAL DAMAGE'
    ) then 'property'
    else 'other'
end)
{%- endmacro %}
