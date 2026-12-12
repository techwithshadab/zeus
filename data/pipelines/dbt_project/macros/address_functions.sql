{#-
  Address normalization functions, created in schema `clean` at the start of every run.
  Mirror of zeus_pipelines/addresses.py — keep the two in sync (both are tested
  against the same cases: tests/assert_address_normalization.sql and
  data/pipelines/tests/test_addresses.py).

  clean.parse_address(text) -> text[]  = {number, direction, name, street_type, unit}
  clean.normalize_address(text) -> text = "<number> <dir> <name> <type>"
  clean.canonical_direction(text), clean.canonical_street_type(text)
-#}
{% macro create_address_functions() %}
create or replace function clean.canonical_direction(t text) returns text
language sql immutable parallel safe as $fn$
  select case upper(trim(t))
    when 'N' then 'N' when 'NORTH' then 'N'
    when 'S' then 'S' when 'SOUTH' then 'S'
    when 'E' then 'E' when 'EAST' then 'E'
    when 'W' then 'W' when 'WEST' then 'W'
  end
$fn$;

create or replace function clean.canonical_street_type(t text) returns text
language sql immutable parallel safe as $fn$
  select case upper(trim(t))
    when 'AVENUE' then 'AVE' when 'AVE' then 'AVE' when 'AV' then 'AVE' when 'AVN' then 'AVE'
    when 'STREET' then 'ST' when 'STR' then 'ST' when 'ST' then 'ST'
    when 'BOULEVARD' then 'BLVD' when 'BLVD' then 'BLVD' when 'BLV' then 'BLVD' when 'BL' then 'BLVD'
    when 'ROAD' then 'RD' when 'RD' then 'RD'
    when 'DRIVE' then 'DR' when 'DR' then 'DR' when 'DRV' then 'DR'
    when 'PLACE' then 'PL' when 'PL' then 'PL'
    when 'COURT' then 'CT' when 'CT' then 'CT'
    when 'PARKWAY' then 'PKWY' when 'PKWY' then 'PKWY' when 'PKY' then 'PKWY'
    when 'TERRACE' then 'TER' when 'TERR' then 'TER' when 'TER' then 'TER'
    when 'LANE' then 'LN' when 'LN' then 'LN'
    when 'HIGHWAY' then 'HWY' when 'HWY' then 'HWY'
    when 'EXPRESSWAY' then 'EXPY' when 'EXPY' then 'EXPY'
    when 'SQUARE' then 'SQ' when 'SQ' then 'SQ'
    when 'CIRCLE' then 'CIR' when 'CIR' then 'CIR'
    when 'PLAZA' then 'PLZ' when 'PLZ' then 'PLZ'
    when 'TRAIL' then 'TRL' when 'TRL' then 'TRL'
    when 'WAY' then 'WAY' when 'WY' then 'WAY'
    when 'ROW' then 'ROW'
  end
$fn$;

create or replace function clean.parse_address(raw text) returns text[]
language plpgsql immutable parallel safe as $fn$
declare
  s text;
  m text[];
  unit text;
  toks text[];
  num text;
  dir text;
  typ text;
  n int;
begin
  if raw is null then
    return array[null, null, null, null, null]::text[];
  end if;
  s := upper(btrim(raw));
  s := regexp_replace(s, '[.,]', ' ', 'g');
  s := btrim(regexp_replace(s, '\s+', ' ', 'g'));
  s := regexp_replace(s, '\s+CHICAGO(\s+IL(LINOIS)?)?(\s+\d{5}(-\d{4})?)?\s*$', '');
  s := regexp_replace(s, '\s+(IL(LINOIS)?\s+)?\d{5}(-\d{4})?\s*$', '');
  m := regexp_match(s, '\s(?:#\s*|(?:APT|APARTMENT|UNIT|STE|SUITE|FLOOR|FL|RM|ROOM)\M\s*#?\s*)([A-Z0-9-]*).*$');
  if m is not null then
    unit := nullif(m[1], '');
    s := regexp_replace(s, '\s(?:#\s*|(?:APT|APARTMENT|UNIT|STE|SUITE|FLOOR|FL|RM|ROOM)\M\s*#?\s*)([A-Z0-9-]*).*$', '');
  end if;
  s := btrim(regexp_replace(regexp_replace(s, '[^A-Z0-9 /-]', ' ', 'g'), '\s+', ' ', 'g'));
  if s = '' then
    return array[null, null, null, null, unit]::text[];
  end if;
  toks := string_to_array(s, ' ');
  m := regexp_match(toks[1], '^(\d+)[A-Z]?(-\d+[A-Z]?)?$');
  if m is not null then
    num := m[1];
    toks := toks[2:];
  end if;
  n := coalesce(array_length(toks, 1), 0);
  if n > 1 and clean.canonical_direction(toks[1]) is not null then
    dir := clean.canonical_direction(toks[1]);
    toks := toks[2:];
    n := n - 1;
  end if;
  -- Assessor style trailing unit: "1101 S STATE ST 1481" -> unit 1481
  if unit is null and n > 2 and toks[n] ~ '\d' and clean.canonical_street_type(toks[n - 1]) is not null then
    unit := toks[n];
    toks := toks[1:n - 1];
    n := n - 1;
  end if;
  if n > 1 and clean.canonical_street_type(toks[n]) is not null then
    typ := clean.canonical_street_type(toks[n]);
    toks := toks[1:n - 1];
  end if;
  return array[num, dir, nullif(array_to_string(toks, ' '), ''), typ, unit]::text[];
end
$fn$;

create or replace function clean.normalize_address(raw text) returns text
language sql immutable parallel safe as $fn$
  select nullif(concat_ws(' ', p[1], p[2], p[3], p[4]), '')
  from (select clean.parse_address(raw) as p) x
$fn$;
{% endmacro %}
