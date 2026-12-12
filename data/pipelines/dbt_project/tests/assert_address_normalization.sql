-- The SQL normalizer must agree with zeus_pipelines/addresses.py on these cases
-- (the same cases are in data/pipelines/tests/test_addresses.py).
with cases (raw, expected, expected_unit) as (
    values
        ('1763 West Wellington Avenue', '1763 W WELLINGTON AVE', null),
        ('3414 W. Diversey Ave.', '3414 W DIVERSEY AVE', null),
        ('1133-1155 S State St', '1133 S STATE ST', null),
        ('2400 N Milwaukee Ave Apt 3R', '2400 N MILWAUKEE AVE', '3R'),
        ('1101 S STATE ST 1481', '1101 S STATE ST', '1481'),
        ('3300 W BELMONT AVE, CHICAGO, IL 60618', '3300 W BELMONT AVE', null),
        ('5 N Wabash Ave #400', '5 N WABASH AVE', '400'),
        ('9332 S LASALLE ', '9332 S LASALLE', null),
        ('1234 N Lake Shore Drive Unit 12B', '1234 N LAKE SHORE DR', '12B'),
        ('100 W Randolph Street Floor 9', '100 W RANDOLPH ST', '9'),
        ('4612 S CALIFORNIA AVENUE', '4612 S CALIFORNIA AVE', null),
        ('6000 N BROADWAY', '6000 N BROADWAY', null),
        ('2000 S MARTIN LUTHER KING JR DRIVE', '2000 S MARTIN LUTHER KING JR DR', null),
        ('N MICHIGAN AVE', 'N MICHIGAN AVE', null)
)

select raw, expected, clean.normalize_address(raw) as got, expected_unit, (clean.parse_address(raw))[5] as got_unit
from cases
where clean.normalize_address(raw) is distinct from expected
   or (clean.parse_address(raw))[5] is distinct from expected_unit
