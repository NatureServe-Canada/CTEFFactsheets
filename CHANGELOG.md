# Changelog

The system was built as a sequence of increments. This is what each added and why, at a level
useful to someone who did not live through it. Build numbers appear here and nowhere else.

## Foundations (builds 1 to 4)

Established the two-lane shape: a deterministic producer of numbers, a language model that only
writes prose, and a validator between them. Added the provider seam so the model is swappable by
configuration, the offline stub provider so the whole pipeline runs with no key, and the data
contract every stage passes around. Replaced placeholder metrics with the real per-ecodistrict
tables and the aggregation rules that go with them. Added the HTML development preview.

## Sources and provenance (builds 5 to 7)

Added the jurisdictional crosswalk, so the system could state what a new unit is composed of
instead of guessing. Made description sources crosswalk-driven: the crosswalk names which former
unit a new unit overlaps, and that decides which source text is fed. Added a whole-document voice
guide so all nine text blocks read consistently, and per-section provenance so a reader can see
which sections rest on a source document rather than on data.

## Correctness pass (builds 8 and 9)

A review found several defects that shared a root cause: the system described a **new**
delineation using logic that quietly assumed a one-to-one relationship with the old one.

- Two ecoregions sharing one former unit received the same change paragraph.
- An ecodistrict drawing from two former units was credited to only one.
- Two cross-border ecoregions were silently dropped from the pilot manifest.
- A source excerpt was labelled with the new unit's name, which no source document uses.

Fixed, and hardened: the change paragraph became per-unit and denominator-explicit, the manifest
gained an owning-jurisdiction concept so a region can be selected deliberately, and the output
formatting rules (percent signs, units, thousands separators, dash handling) were made explicit
and tested.

## Evidence (builds 10 and 11)

Added a tree-species indicator, rolled up with the same area weighting as every other continuous
variable. During integration, two of its five species groups were found to carry ecologically
impossible values for the region; they were withheld and flagged rather than published, and the
reasoning is recorded in `docs/DATA.md`.

Added the Quebec decode path, so the Quebec part of a cross-border unit is described from that
jurisdiction's own coded attributes rather than left as "pending". This was the first evidence
that the seams generalise to a second jurisdiction.

## Readability and references (build 12)

The sheets were factually right but read like internal engineering notes. The reader-facing
source note was reduced from a paragraph of stacked caveats to two sentences, with everything
else moved to internal notes. The change paragraph was rewritten to name every denominator in
words, which immediately exposed a real error: percentages that had been described as shares of
a unit's total area were in fact shares of its area within one jurisdiction. Constituent
ecodistricts became a table including the previously omitted cross-border names. An APA
reference list was added, built only from citations read out of the documentation shipped with
each dataset, with an explicit fallback and a flag where a dataset ships none.

## Source budget (build 13)

The descriptive source budget was a single shared pool consumed in rank order, so a large
first-ranked file could consume all of it. One ecoregion drawing 46 percent of its area from a
second former unit was being written entirely from the first unit's text, because the second
source was read as zero characters. Ten of twelve source files were also being truncated to a
fraction of their length.

The budget is now allocated: every contributing source is guaranteed a floor, the remainder is
split in proportion to how much of the unit each source accounts for, unused allocation is
redistributed, and rank is not an input. Truncation is recorded per source. Across the pilot the
text actually read roughly doubled.

## Final refinements and documentation (build 14)

Four output-quality fixes: the "distinguishing" section was constrained to physical character
rather than a restatement of measurements; the two land-cover classifications were separated so
no sentence mixes them; the hyphen and typographic-punctuation family was normalised behind a
character allowlist that fails the build on anything new; and class labels were required to read
as English rather than as database field names. Two categorical variables whose class labels are
unusable were withheld from prose, panel and reference list, with the reason recorded.

All project documentation was rewritten from scratch for a reader with no prior context, and
personal names were removed from project-authored files.
