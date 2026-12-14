# ADR-0008: Write the streak catalogue as Parquet, with a VOTable export

- Status: Proposed (draft prepared with AI assistance from the maintainer's decisions of
  2026-12-14; becomes Accepted when the maintainer reviews and signs it)
- Date: 2026-12-14
- Deciders: Yassine Benosmane

## Context

The streak catalogue must be compact and typed for large batches, and open in the tools astronomers use (TOPCAT, Aladin).

## Decision

We will write Parquet as the main format and offer VOTable as an export, because Parquet suits large catalogues and data tools, and VOTable is the Virtual Observatory exchange format.

## Alternatives considered

| Option | Why it was not chosen |
| --- | --- |
| FITS tables only | less convenient outside astronomy tools |
| CSV | untyped, no nulls, large |

## Consequences

- Positive: one catalogue readable by pandas, DuckDB, astropy and TOPCAT.
- Negative: pyarrow as an optional dependency.
- Follow-up: publish the catalogue on Hugging Face (phase 4).

## Evidence

- Pull request #15.
