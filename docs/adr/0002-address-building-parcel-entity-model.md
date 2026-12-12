# Address → Building → Parcel instead of a single "Property" entity

Chicago's datasets disagree about what a property is. Violations, 311 and vacancy records are keyed by street address and coordinates, which describe a physical building. Cook County Assessor data is keyed by a 14-digit PIN, which identifies a tax parcel, and a condo building has one PIN per unit. We model three entities: an **Address** (many can map to one Building), a **Building** (the physical structure, where violations, permits and 311 records attach) and a **Parcel** (the PIN, where tax, ownership and assessed value attach). "Property" is kept as the word Residents see. A single address-keyed Property table would be simpler, but it gets condos, corner lots and address ranges wrong, and those are common in Chicago.

## Consequences

- Entity resolution (address normalization, geocoding, building↔parcel linking) is a first-class part of the dbt clean layer and is covered by tests.
- A Watch targets either a Building or a Parcel, and a Property Dossier covers one Building plus the selected Parcel.
