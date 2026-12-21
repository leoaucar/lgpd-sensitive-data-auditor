-- The detectors, as SQL, so that values are checked inside Databricks and never leave it.
-- The patterns come from core/detectors.py, so there is only one copy of each.
-- Every function returns a number, a yes or no, or a character shape. None returns a value.

-- REVIEW: the same arithmetic as core/br_numbers.py: multiply each digit by its weight, add up, and
-- take modulo 11. A test runs the same cases through both. It works on a list because Databricks
-- can't call a SQL function for each item of a list.
CREATE OR REPLACE FUNCTION audit.valid_cpfs(numbers ARRAY<STRING>, cpf_offset INT)
RETURNS INT
COMMENT 'How many of these numbers are valid CPFs. Each must already have the format of one.'
RETURN array_size(
  filter(
    transform(
      transform(numbers, number -> translate(number, '.-', '')),
      digits -> named_struct(
        'digits', digits,
        -- Weights 10 to 2 for the first check digit.
        'first', aggregate(
          sequence(1, 9), 0, (total, i) -> total + CAST(substr(digits, i, 1) AS INT) * (11 - i)
        ) * 10 % 11 % 10,
        -- Weights 11 to 3 for the second one. The first check digit is added below, with weight 2.
        'partial', aggregate(
          sequence(1, 9), 0, (total, i) -> total + CAST(substr(digits, i, 1) AS INT) * (12 - i)
        )
      )
    ),
    cpf ->
      -- Removing the first digit everywhere leaves nothing when all digits are the same.
      replace(cpf.digits, left(cpf.digits, 1), '') <> ''
      AND right(cpf.digits, 2) = concat(
        (cpf.first + cpf_offset) % 10,
        ((cpf.partial + cpf.first * 2) * 10 % 11 % 10 + cpf_offset) % 10
      )
  )
);

CREATE OR REPLACE FUNCTION audit.cpf_is_valid(value STRING, cpf_offset INT)
RETURNS BOOLEAN
COMMENT 'True if the whole value is a CPF, with or without punctuation. Real CPFs use offset 0.'
RETURN CASE
  -- The length is checked too, because $ also matches just before a final line break.
  WHEN value RLIKE '^(?:{{cpf_pattern}})$' AND length(value) IN (11, 14)
    THEN audit.valid_cpfs(array(value), cpf_offset) = 1
  ELSE false
END;

CREATE OR REPLACE FUNCTION audit.cpf_candidates(value STRING)
RETURNS INT
COMMENT 'How many numbers in a text look like a CPF.'
RETURN coalesce(array_size(regexp_extract_all(value, '{{cpf_in_text}}', 0)), 0);

CREATE OR REPLACE FUNCTION audit.cpf_count(value STRING, cpf_offset INT)
RETURNS INT
COMMENT 'How many numbers in a text are a valid CPF.'
RETURN coalesce(audit.valid_cpfs(regexp_extract_all(value, '{{cpf_in_text}}', 0), cpf_offset), 0);

CREATE OR REPLACE FUNCTION audit.phone_count(value STRING)
RETURNS INT
COMMENT 'How many Brazilian phone numbers a text holds.'
RETURN coalesce(array_size(regexp_extract_all(value, '{{phone_in_text}}', 0)), 0);

-- REVIEW: every letter and digit is replaced, in any alphabet, so a shape can't hold a value.
CREATE OR REPLACE FUNCTION audit.char_shape(value STRING)
RETURNS STRING
COMMENT 'Letters become A, digits become 9 and unusual symbols become ?. F32.1 gives A99.9.'
RETURN regexp_replace(
  regexp_replace(regexp_replace(value, '[\\p{L}\\p{M}]', 'A'), '\\p{N}', '9'),
  '[^ -~]', '?'
);
