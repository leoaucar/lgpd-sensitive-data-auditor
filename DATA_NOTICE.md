# Data notice

**All data in this project is synthetic.** It describes no real person, and it was not copied, sampled or estimated from any real registry. The table and column names imitate a Brazilian social registry only to make the example realistic.

## Where it comes from

`uv run auditor generate` creates it from two inputs: a seed and a number of people. The generator reads no file and makes no network call, and a test checks this. The categories and proportions are invented, so they say nothing about any real population.

## Why it can't match a real person

| Field | What makes it unreal |
|---|---|
| CPF and NIS | Their check digits are wrong on purpose, so none is officially valid |
| Any other 11-digit number | Redrawn until it is neither a valid CPF nor a valid NIS |
| Phone | Uses area code 23, which is listed as never assigned |
| CEP | Starts with `00`, below the first assigned range |
| Notes | Built from sentences written for this project |
| Names, emails, street addresses | Not present at all |

## Why the CPFs look wrong

The check digits of each CPF are the correct ones plus 1. A CPF validator will reject every CPF here, and that is intended. The auditor recognizes them through a setting in the contract, `cpf_check_digit_offset: 1`. For real CPFs the setting is 0, the default.

## How it is labelled

- File names start with `synthetic_`.
- Every table has an `is_synthetic` column.
- The Databricks catalog is called `lgpd_demo_synthetic`.
- The generated files are never committed to this repo.

The problems planted in the data are listed in `eval/ground_truth.yaml`.
