# Problems with a file pi writes

Each `##` heading names one sentence, and the text under it is sent to pi as an item of a correction.
Words in braces, such as `{path}`, are filled in by the code.

## file_missing
/out/{file} was not written; write it

## not_toml
the file is not valid TOML ({error}); write every text between ''' as in the example

## no_such_file
{where}: there is no file {path} in /bundle; give the path relative to /bundle

## quote_not_found
{where}: {passage} is not in {path} as written; copy the text character for character from the file, markup included

## quote_backslashes_doubled
{where}: {passage} is not in {path} as written, because the file has one backslash wherever your quote has two; between ''' write each backslash once, as the file has it

## quote_not_documentation
{where}: {path} is not documentation; quote the documentation here

## claim_id_wrong
claim_id is {given}, but this file is for {claim}

## record_rule
{where}: {rule}

# Problems with the three files of step 1

## claim_unaccounted
candidate {claim} is neither selected nor excluded; account for every candidate exactly once

## claim_unknown
{where}: there is no candidate {claim}; the candidates are {claims}

## claim_without_objective
{claim} answers no objective; explain why in open_questions

## id_twice
{field}: {value} is given more than once

## number_not_cited
{where}: the statement gives {numbers}, which none of the claim's cited lines contains; take every number from the lines the claim cites, or cite the lines that give it

## objective_both
objective {objective} is linked to a claim and also listed in unanswered_objectives; give one or the other

## objective_unaccounted
objective {objective} is neither linked to a claim nor listed in unanswered_objectives

## objective_unknown
{where}: there is no objective {objective}; the objectives are {objectives}

## too_many
{field} has {count} items; give at most {limit}

# Problems with an assessment (step 2)

## row_missing
row {row} is missing; give one row for the statement and one for each condition

## row_misstated_needs_documentation
{row}: a row marked misstated needs at least one cited documentation line that shows what the documentation says

## row_needs_evidence
{row}: a finding of {finding} needs at least one cited line of code or saved results; documentation, or what a web page shows its reader, cannot carry a finding alone

## row_twice
row {row} is given more than once; give each row exactly once

## row_unknown
rows[{index}]: there is no row {row}; the rows are {rows}

# Problems with the answer of the points call

## unknown_reference
{where}: there is no item {reference} in the message; use the IDs in brackets

## unknown_claim
{where}: there is no claim {claim}; the claims are {claims}

## reply_cut_off
Your reply was cut off at the output limit; give the whole answer more briefly.

## reply_unfinished
Your reply ended with {finish} instead of a complete answer.

# Messages of the driver


## cut_off
Your last reply was cut off before /out/{file} was complete.
Write /out/{file} now, keeping each text short.
